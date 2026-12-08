"""Deterministic tests for POST /api/analyze IP resolution, bounded rate limiting, and secret safety."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import logging
import sys
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.schemas.errors import ErrorCode, ErrorResponse  # noqa: E402
from app.services.gemini_client import GeminiClient  # noqa: E402
from app.services.rate_limiter import (  # noqa: E402
    FALLBACK_CLIENT_KEY,
    BoundedSlidingWindowRateLimiter,
    TrustedClientIPResolver,
)

VALID_TEST_HMAC_SECRET = "briefready-test-only-secret-change-before-deploy-2026"
FAKE_GEMINI_API_KEY = "AIzaSyFakeSecretValueNeverLeak987654321"
RENDER_INTERNAL_PROXY_IP = "10.226.90.65"
CLOUDFLARE_EDGE_IP = "172.71.195.123"
SAMPLE_RAW_TEXT = "Create a mobile-friendly site ASAP. Secret marker: CLIENT_TEXT_DO_NOT_LOG."


class _FakeClock:
    """Deterministic monotonic clock for rate-limit expiry and reset tests."""

    def __init__(self, initial: float = 100.0) -> None:
        self.now = initial

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> float:
        self.now += seconds
        return self.now


def _simple_call1_payload() -> dict[str, Any]:
    return {
        "project_type_detected": "Website",
        "candidate_items": [
            {
                "id": "r1",
                "category": "deliverable",
                "summary": "Website build requested",
                "status": "Confirmed",
                "flags": [],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": None,
                "evidence_candidate": {
                    "verbatim_phrase": "site",
                    "surrounding_context": "Create a mobile-friendly site ASAP.",
                },
            },
            {
                "id": "r2",
                "category": "timeline",
                "summary": "Exact launch date",
                "status": "Missing",
                "flags": [],
                "conflict_id": None,
                "conflict_summary": None,
                "unresolved_reason": "No launch date was supplied.",
                "evidence_candidate": None,
            },
        ],
        "suggestions": [],
        "questions": [
            {
                "id": "q1",
                "priority_rank": 1,
                "question": "What launch date do you need?",
                "impact_areas": ["schedule"],
                "related_item_ids": ["r2"],
                "is_conflict_question": False,
            }
        ],
    }


def _simple_call2_payload() -> dict[str, Any]:
    return {
        "audits": [
            {
                "item_id": "r1",
                "decision": "PASS",
                "reason": "Explicit site deliverable.",
                "conflict_id": None,
            }
        ],
        "conflict_pairs": [],
    }


class _CountingFakeModels:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.call1_count = 0
        self.call2_count = 0

    def generate_content(self, *args: Any, **kwargs: Any) -> Any:
        config = kwargs.get("config")
        json_schema = getattr(config, "response_json_schema", None)
        props = json_schema.get("properties", {}) if isinstance(json_schema, dict) else {}
        if "candidate_items" in props:
            with self._lock:
                self.call1_count += 1
            return SimpleNamespace(text=json.dumps(_simple_call1_payload()))
        if "audits" in props:
            with self._lock:
                self.call2_count += 1
            return SimpleNamespace(text=json.dumps(_simple_call2_payload()))
        raise AssertionError(f"Unexpected Gemini config: {config!r}")


class _CountingFakeSDK:
    def __init__(self) -> None:
        self.models = _CountingFakeModels()


def _make_settings(
    *,
    max_requests: int = 3,
    window_seconds: int = 60,
    max_keys: int = 100,
    enabled: bool = True,
) -> Settings:
    return Settings(
        _env_file=None,
        retry_snapshot_hmac_secret=VALID_TEST_HMAC_SECRET,
        gemini_api_key=FAKE_GEMINI_API_KEY,
        gemini_call1_model="gemini-2.5-flash",
        gemini_call2_model="gemini-2.5-flash",
        allowed_origins="http://localhost:3000,https://briefready-frontend.vercel.app",
        analyze_rate_limit_enabled=enabled,
        analyze_rate_limit_max_requests=max_requests,
        analyze_rate_limit_window_seconds=window_seconds,
        analyze_rate_limit_max_keys=max_keys,
    )


def _create_rate_limited_app(
    *,
    max_requests: int = 3,
    window_seconds: int = 60,
    max_keys: int = 100,
    clock: _FakeClock | None = None,
) -> tuple[Any, _CountingFakeSDK, _FakeClock]:
    resolved_clock = clock or _FakeClock(100.0)
    settings = _make_settings(
        max_requests=max_requests,
        window_seconds=window_seconds,
        max_keys=max_keys,
    )
    app = create_app(settings)
    app.state.analyze_rate_limiter = BoundedSlidingWindowRateLimiter(
        max_requests=max_requests,
        window_seconds=window_seconds,
        max_keys=max_keys,
        clock=resolved_clock,
    )
    fake_sdk = _CountingFakeSDK()
    app.state.gemini_client = GeminiClient(
        settings,
        sdk_client=fake_sdk,
        sleep_fn=lambda _: None,
        max_attempts=2,
    )
    return app, fake_sdk, resolved_clock


def _assert_no_internal_details_in_response(response: Any, *extra_forbidden: str) -> None:
    headers_blob = " ".join(f"{k.lower()}:{v.lower()}" for k, v in response.headers.items())
    body_lower = response.text.lower()
    combined = f"{headers_blob}\n{body_lower}"
    forbidden = (
        "render",
        "cloudflare",
        "uvicorn",
        "redis",
        "x-forwarded-for",
        "true-client-ip",
        "cf-connecting-ip",
        "in-memory",
        "process-local",
        RENDER_INTERNAL_PROXY_IP.lower(),
        CLOUDFLARE_EDGE_IP.lower(),
        VALID_TEST_HMAC_SECRET.lower(),
        FAKE_GEMINI_API_KEY.lower(),
        *(item.lower() for item in extra_forbidden),
    )
    for token in forbidden:
        assert token not in combined


# ---------------------------------------------------------------------------
# 1. Requests Below and Exceeding Limit
# ---------------------------------------------------------------------------


def test_requests_below_limit_succeed_with_rate_limit_headers() -> None:
    """Requests within quota succeed with standard RateLimit-* headers and call Gemini."""
    app, fake_sdk, _ = _create_rate_limited_app(max_requests=3, window_seconds=60)
    client = TestClient(app, client=(RENDER_INTERNAL_PROXY_IP, 443))
    headers = {"X-Forwarded-For": f"198.51.100.10, {CLOUDFLARE_EDGE_IP}, {RENDER_INTERNAL_PROXY_IP}"}

    expected_remaining = [2, 1, 0]
    for idx, remaining in enumerate(expected_remaining, start=1):
        resp = client.post("/api/analyze", json={"raw_text": SAMPLE_RAW_TEXT}, headers=headers)
        assert resp.status_code == 200
        assert resp.headers.get("RateLimit-Limit") == "3"
        assert resp.headers.get("RateLimit-Remaining") == str(remaining)
        assert resp.headers.get("RateLimit-Reset") == "60"
        assert fake_sdk.models.call1_count == idx


def test_requests_exceeding_limit_return_429_without_calling_gemini_or_leaking_internals() -> None:
    """Exceeding quota returns clear 429 ErrorResponse with CORS headers, skips Gemini, and preserves /health."""
    app, fake_sdk, _ = _create_rate_limited_app(max_requests=2, window_seconds=60)
    client = TestClient(app, client=(RENDER_INTERNAL_PROXY_IP, 443))
    headers = {
        "Origin": "https://briefready-frontend.vercel.app",
        "X-Forwarded-For": f"198.51.100.10, {CLOUDFLARE_EDGE_IP}",
    }

    assert client.post("/api/analyze", json={"raw_text": SAMPLE_RAW_TEXT}, headers=headers).status_code == 200
    assert client.post("/api/analyze", json={"raw_text": SAMPLE_RAW_TEXT}, headers=headers).status_code == 200
    assert fake_sdk.models.call1_count == 2

    blocked = client.post("/api/analyze", json={"raw_text": SAMPLE_RAW_TEXT}, headers=headers)
    assert blocked.status_code == 429
    assert fake_sdk.models.call1_count == 2  # Gemini must not be invoked when rate-limited.

    parsed = ErrorResponse.model_validate(blocked.json())
    assert parsed.error.code == ErrorCode.LLM_RATE_LIMIT
    assert parsed.error.retryable is True
    assert parsed.error.retry_after_seconds == 60
    assert parsed.error.details == {}
    assert "wait 60 seconds" in parsed.error.message.lower()
    assert parsed.request_id.startswith("req_")

    assert blocked.headers.get("Retry-After") == "60"
    assert blocked.headers.get("RateLimit-Limit") == "2"
    assert blocked.headers.get("RateLimit-Remaining") == "0"
    assert blocked.headers.get("RateLimit-Reset") == "60"
    assert blocked.headers.get("access-control-allow-origin") == "https://briefready-frontend.vercel.app"

    _assert_no_internal_details_in_response(blocked, "198.51.100.10")

    # GET /health and OPTIONS /api/analyze must remain accessible while client is rate-limited.
    health = client.get("/health", headers=headers)
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}

    preflight = client.options(
        "/api/analyze",
        headers={
            "Origin": "https://briefready-frontend.vercel.app",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert preflight.status_code in (200, 204)


# ---------------------------------------------------------------------------
# 2. Independent Client Quotas & Reverse-Proxy Spoofing Resistance
# ---------------------------------------------------------------------------


def test_different_clients_receive_independent_limits_behind_render_proxy() -> None:
    """Exhausting Client A's quota behind Render does not affect Client B."""
    app, fake_sdk, _ = _create_rate_limited_app(max_requests=2, window_seconds=60)
    client = TestClient(app, client=(RENDER_INTERNAL_PROXY_IP, 443))

    client_a_headers = {"X-Forwarded-For": f"198.51.100.10, {CLOUDFLARE_EDGE_IP}, {RENDER_INTERNAL_PROXY_IP}"}
    client_b_headers = {"X-Forwarded-For": f"198.51.100.20, {CLOUDFLARE_EDGE_IP}, {RENDER_INTERNAL_PROXY_IP}"}

    assert client.post("/api/analyze", json={"raw_text": SAMPLE_RAW_TEXT}, headers=client_a_headers).status_code == 200
    assert client.post("/api/analyze", json={"raw_text": SAMPLE_RAW_TEXT}, headers=client_a_headers).status_code == 200
    assert client.post("/api/analyze", json={"raw_text": SAMPLE_RAW_TEXT}, headers=client_a_headers).status_code == 429

    resp_b1 = client.post("/api/analyze", json={"raw_text": SAMPLE_RAW_TEXT}, headers=client_b_headers)
    assert resp_b1.status_code == 200
    assert resp_b1.headers.get("RateLimit-Remaining") == "1"
    assert fake_sdk.models.call1_count == 3


def test_spoofed_leftmost_xff_and_untrusted_peer_headers_cannot_bypass_limits() -> None:
    """Spoofed leftmost X-Forwarded-For or headers from untrusted peers are ignored."""
    app, _, _ = _create_rate_limited_app(max_requests=2, window_seconds=60)

    # 1. Behind Render/Cloudflare: rotating spoofed leftmost XFF entries still hits real client IP bucket.
    proxied_client = TestClient(app, client=(RENDER_INTERNAL_PROXY_IP, 443))
    r1 = proxied_client.post(
        "/api/analyze",
        json={"raw_text": SAMPLE_RAW_TEXT},
        headers={"X-Forwarded-For": f"203.0.113.1, 198.51.100.10, {CLOUDFLARE_EDGE_IP}, {RENDER_INTERNAL_PROXY_IP}"},
    )
    r2 = proxied_client.post(
        "/api/analyze",
        json={"raw_text": SAMPLE_RAW_TEXT},
        headers={"X-Forwarded-For": f"203.0.113.2, 198.51.100.10, {CLOUDFLARE_EDGE_IP}, {RENDER_INTERNAL_PROXY_IP}"},
    )
    r3 = proxied_client.post(
        "/api/analyze",
        json={"raw_text": SAMPLE_RAW_TEXT},
        headers={"X-Forwarded-For": f"203.0.113.3, 198.51.100.10, {CLOUDFLARE_EDGE_IP}, {RENDER_INTERNAL_PROXY_IP}"},
    )
    assert (r1.status_code, r2.status_code, r3.status_code) == (200, 200, 429)

    # 2. Direct untrusted peer (not in trusted_proxy_cidrs): all forwarding headers ignored.
    direct_client = TestClient(app, client=("203.0.113.50", 51000))
    d1 = direct_client.post(
        "/api/analyze",
        json={"raw_text": SAMPLE_RAW_TEXT},
        headers={"X-Forwarded-For": "203.0.113.71", "True-Client-IP": "203.0.113.71"},
    )
    d2 = direct_client.post(
        "/api/analyze",
        json={"raw_text": SAMPLE_RAW_TEXT},
        headers={"X-Forwarded-For": "203.0.113.72", "True-Client-IP": "203.0.113.72"},
    )
    d3 = direct_client.post(
        "/api/analyze",
        json={"raw_text": SAMPLE_RAW_TEXT},
        headers={"X-Forwarded-For": "203.0.113.73", "True-Client-IP": "203.0.113.73"},
    )
    assert (d1.status_code, d2.status_code, d3.status_code) == (200, 200, 429)


def test_ip_resolver_canonicalizes_ipv6_ports_and_multiple_xff_headers() -> None:
    """TrustedClientIPResolver normalizes IPv6, strips ports, joins multiple XFF headers, and ignores True-Client-IP spoofs."""
    settings = _make_settings()
    resolver = TrustedClientIPResolver(settings.trusted_proxy_cidrs_list)

    # Multiple XFF header lines + spoofed True-Client-IP behind non-Cloudflare local proxy.
    scope_multi = {
        "type": "http",
        "client": ("127.0.0.1", 8000),
        "headers": [
            (b"x-forwarded-for", b"203.0.113.99"),
            (b"x-forwarded-for", b"198.51.100.44:55123, 172.71.195.123"),
            (b"true-client-ip", b"203.0.113.200"),
        ],
    }
    assert resolver.resolve_scope(scope_multi).key == "ip:198.51.100.44"

    # Uncompressed IPv6 and bracketed IPv6:port normalize identically.
    scope_v6_a = {
        "type": "http",
        "client": (RENDER_INTERNAL_PROXY_IP, 443),
        "headers": [(b"x-forwarded-for", b"2001:0db8:0000:0000:0000:0000:0000:0001, 2400:cb00::1")],
    }
    scope_v6_b = {
        "type": "http",
        "client": (RENDER_INTERNAL_PROXY_IP, 443),
        "headers": [(b"x-forwarded-for", b"[2001:db8::1]:9000, 2400:cb00::1")],
    }
    assert resolver.resolve_scope(scope_v6_a).key == "ip:2001:db8::1"
    assert resolver.resolve_scope(scope_v6_b).key == "ip:2001:db8::1"

    # Wildcard '*' in TRUSTED_PROXY_CIDRS fails closed.
    with pytest.raises((ValidationError, ValueError)):
        Settings(_env_file=None, retry_snapshot_hmac_secret=VALID_TEST_HMAC_SECRET, trusted_proxy_cidrs="*")
    with pytest.raises(ValueError):
        TrustedClientIPResolver(["*"])


# ---------------------------------------------------------------------------
# 3. Concurrent Requests
# ---------------------------------------------------------------------------


def test_concurrent_requests_enforce_exact_quota_without_race() -> None:
    """Simultaneous requests from the same client allow exactly max_requests and reject the rest."""
    app, fake_sdk, _ = _create_rate_limited_app(max_requests=4, window_seconds=60)
    total_threads = 12
    barrier = threading.Barrier(total_threads)
    headers = {"X-Forwarded-For": f"198.51.100.88, {CLOUDFLARE_EDGE_IP}, {RENDER_INTERNAL_PROXY_IP}"}

    def worker() -> int:
        client = TestClient(app, client=(RENDER_INTERNAL_PROXY_IP, 443))
        barrier.wait(timeout=5)
        resp = client.post("/api/analyze", json={"raw_text": SAMPLE_RAW_TEXT}, headers=headers)
        return resp.status_code

    with ThreadPoolExecutor(max_workers=total_threads) as pool:
        statuses = list(pool.map(lambda _: worker(), range(total_threads)))

    assert statuses.count(200) == 4
    assert statuses.count(429) == 8
    assert fake_sdk.models.call1_count == 4


def test_limiter_unit_concurrency_is_atomic() -> None:
    """BoundedSlidingWindowRateLimiter enforces strict atomic counts under barrier contention."""
    limiter = BoundedSlidingWindowRateLimiter(max_requests=5, window_seconds=60, max_keys=10)
    threads = 20
    barrier = threading.Barrier(threads)

    def check() -> bool:
        barrier.wait(timeout=5)
        return limiter.check_and_record("ip:198.51.100.1").allowed

    with ThreadPoolExecutor(max_workers=threads) as pool:
        results = list(pool.map(lambda _: check(), range(threads)))

    assert results.count(True) == 5
    assert results.count(False) == 15


# ---------------------------------------------------------------------------
# 4. Missing or Malformed Client-IP Information
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("client_addr", "headers"),
    [
        (None, {}),
        (("", 0), {}),
        (("not-an-ip", 1234), {"X-Forwarded-For": "198.51.100.10"}),
        ((RENDER_INTERNAL_PROXY_IP, 443), {}),
        ((RENDER_INTERNAL_PROXY_IP, 443), {"X-Forwarded-For": ""}),
        ((RENDER_INTERNAL_PROXY_IP, 443), {"X-Forwarded-For": " , , "}),
        ((RENDER_INTERNAL_PROXY_IP, 443), {"X-Forwarded-For": f"not-an-ip, {CLOUDFLARE_EDGE_IP}"}),
        ((RENDER_INTERNAL_PROXY_IP, 443), {"X-Forwarded-For": f"198.51.100.10, bad-hop, {CLOUDFLARE_EDGE_IP}"}),
        ((RENDER_INTERNAL_PROXY_IP, 443), {"X-Forwarded-For": f"10.0.0.5, {CLOUDFLARE_EDGE_IP}"}),
    ],
)
def test_missing_or_malformed_client_ip_uses_bounded_fallback_without_crashing_or_bypass(
    client_addr: Any,
    headers: dict[str, str],
) -> None:
    """Missing or malformed client IP info never crashes or bypasses rate limiting."""
    settings = _make_settings()
    resolver = TrustedClientIPResolver(settings.trusted_proxy_cidrs_list)
    asgi_headers = [(k.lower().encode("latin1"), v.encode("latin1")) for k, v in headers.items()]
    identity = resolver.resolve_scope({"type": "http", "client": client_addr, "headers": asgi_headers})
    assert identity.is_fallback is True
    assert identity.key == FALLBACK_CLIENT_KEY

    app, fake_sdk, _ = _create_rate_limited_app(max_requests=2, window_seconds=60)
    client = TestClient(app, client=client_addr if client_addr is not None else ("", 0))
    assert client.post("/api/analyze", json={"raw_text": SAMPLE_RAW_TEXT}, headers=headers).status_code == 200
    assert client.post("/api/analyze", json={"raw_text": SAMPLE_RAW_TEXT}, headers=headers).status_code == 200
    blocked = client.post("/api/analyze", json={"raw_text": SAMPLE_RAW_TEXT}, headers=headers)
    assert blocked.status_code == 429
    assert fake_sdk.models.call1_count == 2


# ---------------------------------------------------------------------------
# 5. Rate-Limit Expiry, Reset & Memory Bounds
# ---------------------------------------------------------------------------


def test_rate_limit_expiry_and_reset_with_deterministic_clock() -> None:
    """Blocked client regains quota once the sliding window expires."""
    clock = _FakeClock(100.0)
    app, fake_sdk, _ = _create_rate_limited_app(max_requests=2, window_seconds=60, clock=clock)
    client = TestClient(app, client=(RENDER_INTERNAL_PROXY_IP, 443))
    headers = {"X-Forwarded-For": f"198.51.100.55, {CLOUDFLARE_EDGE_IP}"}

    assert client.post("/api/analyze", json={"raw_text": SAMPLE_RAW_TEXT}, headers=headers).status_code == 200
    clock.advance(10.0)  # t = 110.0
    assert client.post("/api/analyze", json={"raw_text": SAMPLE_RAW_TEXT}, headers=headers).status_code == 200

    clock.advance(20.0)  # t = 130.0 (first request at 100.0 expires at 160.0 -> 30s left)
    blocked = client.post("/api/analyze", json={"raw_text": SAMPLE_RAW_TEXT}, headers=headers)
    assert blocked.status_code == 429
    assert blocked.headers.get("Retry-After") == "30"
    assert ErrorResponse.model_validate(blocked.json()).error.retry_after_seconds == 30

    # At t = 160.0, the 100.0 entry has expired; 110.0 remains, so 1 slot opens.
    clock.advance(30.0)  # t = 160.0
    recovered = client.post("/api/analyze", json={"raw_text": SAMPLE_RAW_TEXT}, headers=headers)
    assert recovered.status_code == 200
    assert recovered.headers.get("RateLimit-Remaining") == "0"

    # After full window passes (t = 225.0), both entries expired -> full quota restored.
    clock.advance(65.0)  # t = 225.0
    fresh = client.post("/api/analyze", json={"raw_text": SAMPLE_RAW_TEXT}, headers=headers)
    assert fresh.status_code == 200
    assert fresh.headers.get("RateLimit-Remaining") == "1"
    assert fake_sdk.models.call1_count == 4


def test_rate_limiter_enforces_max_keys_memory_bound_and_prunes_expired() -> None:
    """Tracked bucket count never exceeds max_keys and expired buckets are pruned."""
    clock = _FakeClock(10.0)
    limiter = BoundedSlidingWindowRateLimiter(
        max_requests=2,
        window_seconds=60,
        max_keys=3,
        clock=clock,
    )

    for idx in range(10):
        decision = limiter.check_and_record(f"ip:198.51.100.{idx + 1}")
        assert decision.allowed is True
        assert limiter.tracked_key_count() <= 3

    assert limiter.tracked_key_count() == 3

    # Advance past window and record one new key -> stale buckets at front are evicted.
    clock.advance(61.0)
    assert limiter.check_and_record("ip:198.51.100.250").allowed is True
    assert limiter.tracked_key_count() == 1


# ---------------------------------------------------------------------------
# 6. No Sensitive Data in Logs
# ---------------------------------------------------------------------------


def test_rate_limiter_logs_contain_no_secrets_ips_headers_or_raw_text(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Rate-limit logs never expose secrets, raw client IPs, proxy headers, or user raw_text."""
    caplog.set_level(logging.DEBUG)
    app, _, _ = _create_rate_limited_app(max_requests=1, window_seconds=60)
    client = TestClient(app, client=(RENDER_INTERNAL_PROXY_IP, 443))

    client_ip = "198.51.100.77"
    spoofed_ip = "203.0.113.222"
    headers = {
        "X-Forwarded-For": f"{spoofed_ip}, {client_ip}, {CLOUDFLARE_EDGE_IP}",
        "True-Client-IP": spoofed_ip,
    }

    assert client.post("/api/analyze", json={"raw_text": SAMPLE_RAW_TEXT}, headers=headers).status_code == 200
    blocked = client.post("/api/analyze", json={"raw_text": SAMPLE_RAW_TEXT}, headers=headers)
    assert blocked.status_code == 429

    # Malformed IP request also triggers rate-limit warning after 1st request.
    malformed_client = TestClient(app, client=(RENDER_INTERNAL_PROXY_IP, 443))
    malformed_headers = {"X-Forwarded-For": "MALFORMED_HEADER_TOKEN"}
    assert malformed_client.post("/api/analyze", json={"raw_text": SAMPLE_RAW_TEXT}, headers=malformed_headers).status_code == 200
    assert malformed_client.post("/api/analyze", json={"raw_text": SAMPLE_RAW_TEXT}, headers=malformed_headers).status_code == 429

    log_text = caplog.text
    assert "Rate limit exceeded for POST /api/analyze" in log_text

    sensitive_tokens = (
        VALID_TEST_HMAC_SECRET,
        FAKE_GEMINI_API_KEY,
        SAMPLE_RAW_TEXT,
        "CLIENT_TEXT_DO_NOT_LOG",
        client_ip,
        spoofed_ip,
        RENDER_INTERNAL_PROXY_IP,
        CLOUDFLARE_EDGE_IP,
        "MALFORMED_HEADER_TOKEN",
        "X-Forwarded-For",
        "True-Client-IP",
    )
    for token in sensitive_tokens:
        assert token not in log_text
