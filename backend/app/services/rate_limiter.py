"""Trustworthy reverse-proxy client IP resolution and bounded rate limiting for POST /api/analyze.

Limitations of process-local in-memory storage:
- Counters are scoped to a single Python process and reset on application restart,
  redeploy, or Render free-tier idle spin-down.
- In multi-worker or multi-instance deployments, each process tracks its own
  sliding-window buckets independently, so effective per-client allowance scales
  with the number of active processes unless replaced by shared external state
  (for example, Redis).
"""

from __future__ import annotations

from collections import OrderedDict, deque
from dataclasses import dataclass
import ipaddress
import logging
import math
import threading
import time
from typing import Callable, Iterable, Optional

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.schemas.errors import ErrorCode, ErrorDetail, ErrorResponse

logger = logging.getLogger(__name__)

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network

FALLBACK_CLIENT_KEY = "fallback:unknown"
RATE_LIMIT_GUARDED_PATHS = frozenset({"/api/analyze", "/api/analyze/"})
MAX_IP_TOKEN_LENGTH = 128


@dataclass(frozen=True)
class ClientIdentity:
    """Resolved client rate-limit bucket key without leaking raw infrastructure internals."""

    key: str
    source: str
    is_fallback: bool


@dataclass(frozen=True)
class RateLimitDecision:
    """Outcome of a single atomic rate-limit check."""

    allowed: bool
    limit: int
    remaining: int
    reset_seconds: int
    retry_after_seconds: Optional[int] = None


def _parse_ip_token(raw_value: Optional[str]) -> Optional[IPAddress]:
    """Parse and canonicalize an IPv4/IPv6 string (with optional port), or return None."""
    if not isinstance(raw_value, str):
        return None
    token = raw_value.strip()
    if not token or len(token) > MAX_IP_TOKEN_LENGTH:
        return None

    # Handle bracketed IPv6 such as "[2001:db8::1]" or "[2001:db8::1]:443".
    if token.startswith("["):
        closing = token.find("]")
        if closing <= 1:
            return None
        host_part = token[1:closing]
        rest = token[closing + 1 :]
        if rest:
            if not rest.startswith(":") or not rest[1:].isdigit():
                return None
        token = host_part
    elif token.count(":") == 1:
        # Handle IPv4 with port such as "198.51.100.10:54321".
        host_part, port_part = token.rsplit(":", 1)
        if not port_part.isdigit():
            return None
        token = host_part

    try:
        parsed = ipaddress.ip_address(token)
    except ValueError:
        return None

    # Normalize IPv4-mapped IPv6 addresses (e.g. ::ffff:192.0.2.1 -> 192.0.2.1).
    if isinstance(parsed, ipaddress.IPv6Address) and parsed.ipv4_mapped is not None:
        return parsed.ipv4_mapped
    return parsed


class TrustedClientIPResolver:
    """Resolve client IPs safely behind trusted reverse proxies (Render + Cloudflare).

    Never blindly trusts the leftmost X-Forwarded-For entry. Forwarding headers are
    honored only when the direct TCP peer belongs to `trusted_proxy_cidrs`, and
    X-Forwarded-For is traversed right-to-left, stopping at the first untrusted IP.
    Missing or malformed client IP data falls back to a shared fallback key so
    rate limiting cannot be bypassed or crashed.
    """

    def __init__(self, trusted_proxy_cidrs: Iterable[str]) -> None:
        networks: list[IPNetwork] = []
        for raw_cidr in trusted_proxy_cidrs:
            cidr = raw_cidr.strip()
            if not cidr:
                continue
            if cidr == "*":
                raise ValueError("Wildcard '*' is not allowed in trusted_proxy_cidrs.")
            networks.append(ipaddress.ip_network(cidr, strict=False))
        self._trusted_networks: tuple[IPNetwork, ...] = tuple(networks)

    def is_trusted_proxy(self, ip: IPAddress) -> bool:
        """Return True if `ip` belongs to a configured trusted reverse-proxy network."""
        return any(ip in network for network in self._trusted_networks)

    def resolve_scope(self, scope: Scope) -> ClientIdentity:
        """Resolve a deterministic client bucket key from an ASGI HTTP scope."""
        client_addr = scope.get("client")
        peer_host = (
            client_addr[0]
            if isinstance(client_addr, (tuple, list)) and len(client_addr) >= 1
            else None
        )
        peer_ip = _parse_ip_token(peer_host)
        if peer_ip is None:
            return ClientIdentity(key=FALLBACK_CLIENT_KEY, source="fallback", is_fallback=True)

        if not self.is_trusted_proxy(peer_ip):
            return ClientIdentity(
                key=f"ip:{peer_ip.compressed}",
                source="peer",
                is_fallback=False,
            )

        xff_values: list[str] = []
        for raw_name, raw_value in scope.get("headers", ()):
            if raw_name.lower() == b"x-forwarded-for":
                xff_values.append(raw_value.decode("latin1"))

        if not xff_values:
            return ClientIdentity(key=FALLBACK_CLIENT_KEY, source="fallback", is_fallback=True)

        combined_xff = ", ".join(xff_values)
        entries = [part.strip() for part in combined_xff.split(",") if part.strip()]
        if not entries:
            return ClientIdentity(key=FALLBACK_CLIENT_KEY, source="fallback", is_fallback=True)

        for raw_entry in reversed(entries):
            candidate = _parse_ip_token(raw_entry)
            if candidate is None:
                return ClientIdentity(key=FALLBACK_CLIENT_KEY, source="fallback", is_fallback=True)
            if not self.is_trusted_proxy(candidate):
                return ClientIdentity(
                    key=f"ip:{candidate.compressed}",
                    source="x_forwarded_for",
                    is_fallback=False,
                )

        # All entries in X-Forwarded-For belonged to trusted proxy networks.
        return ClientIdentity(key=FALLBACK_CLIENT_KEY, source="fallback", is_fallback=True)


class BoundedSlidingWindowRateLimiter:
    """Thread-safe, memory-bounded sliding-window rate limiter keyed by client identity."""

    def __init__(
        self,
        max_requests: int = 10,
        window_seconds: int = 60,
        max_keys: int = 10000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_requests <= 0:
            raise ValueError("max_requests must be greater than 0.")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be greater than 0.")
        if max_keys <= 0:
            raise ValueError("max_keys must be greater than 0.")
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._max_keys = max_keys
        self._clock = clock
        self._lock = threading.Lock()
        self._buckets: OrderedDict[str, deque[float]] = OrderedDict()

    @property
    def max_requests(self) -> int:
        return self._max_requests

    @property
    def window_seconds(self) -> int:
        return self._window_seconds

    @property
    def max_keys(self) -> int:
        return self._max_keys

    def tracked_key_count(self) -> int:
        """Return the number of currently tracked client buckets (for tests/metrics)."""
        with self._lock:
            return len(self._buckets)

    def check_and_record(self, key: str) -> RateLimitDecision:
        """Atomically check quota for `key` and record the attempt if permitted."""
        now = self._clock()
        cutoff = now - self._window_seconds

        with self._lock:
            self._evict_expired_from_front(cutoff)

            bucket = self._buckets.get(key)
            if bucket is not None:
                while bucket and bucket[0] <= cutoff:
                    bucket.popleft()
                if not bucket:
                    del self._buckets[key]
                    bucket = None

            if bucket is not None and len(bucket) >= self._max_requests:
                retry_after = max(1, math.ceil((bucket[0] + self._window_seconds) - now))
                return RateLimitDecision(
                    allowed=False,
                    limit=self._max_requests,
                    remaining=0,
                    reset_seconds=retry_after,
                    retry_after_seconds=retry_after,
                )

            if bucket is None:
                while len(self._buckets) >= self._max_keys:
                    self._buckets.popitem(last=False)
                bucket = deque()
                self._buckets[key] = bucket

            bucket.append(now)
            self._buckets.move_to_end(key)

            remaining = max(0, self._max_requests - len(bucket))
            reset_seconds = max(1, math.ceil((bucket[0] + self._window_seconds) - now))
            return RateLimitDecision(
                allowed=True,
                limit=self._max_requests,
                remaining=remaining,
                reset_seconds=reset_seconds,
                retry_after_seconds=None,
            )

    def _evict_expired_from_front(self, cutoff: float) -> None:
        """Evict fully expired buckets from the least-recently-active front of OrderedDict."""
        while self._buckets:
            _, timestamps = next(iter(self._buckets.items()))
            if not timestamps or timestamps[-1] <= cutoff:
                self._buckets.popitem(last=False)
            else:
                break


def _format_rate_limit_message(retry_after_seconds: int) -> str:
    """Build a clear, user-facing 429 message without exposing internal infrastructure."""
    unit = "second" if retry_after_seconds == 1 else "seconds"
    return (
        f"Too many analysis requests received. Please wait {retry_after_seconds} {unit} "
        "before trying again."
    )


class AnalyzeRateLimitMiddleware:
    """ASGI middleware enforcing bounded per-client rate limits on POST /api/analyze."""

    def __init__(
        self,
        app: ASGIApp,
        limiter: BoundedSlidingWindowRateLimiter,
        ip_resolver: TrustedClientIPResolver,
        *,
        enabled: bool = True,
        request_id_getter: Optional[Callable[[Scope], str]] = None,
    ) -> None:
        self.app = app
        self._limiter = limiter
        self._ip_resolver = ip_resolver
        self._enabled = enabled
        self._request_id_getter = request_id_getter

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = str(scope.get("method", "")).upper()
        path = str(scope.get("path", ""))
        if method != "POST" or path not in RATE_LIMIT_GUARDED_PATHS:
            await self.app(scope, receive, send)
            return

        app_obj = scope.get("app")
        app_state = getattr(app_obj, "state", None)
        enabled = getattr(app_state, "analyze_rate_limit_enabled", self._enabled)
        if not enabled:
            await self.app(scope, receive, send)
            return

        limiter: BoundedSlidingWindowRateLimiter = getattr(
            app_state, "analyze_rate_limiter", self._limiter
        )
        ip_resolver: TrustedClientIPResolver = getattr(
            app_state, "client_ip_resolver", self._ip_resolver
        )

        identity = ip_resolver.resolve_scope(scope)
        decision = limiter.check_and_record(identity.key)

        if not decision.allowed:
            retry_after = decision.retry_after_seconds or 1
            request_id = (
                self._request_id_getter(scope)
                if self._request_id_getter is not None
                else _ensure_scope_request_id(scope)
            )
            logger.warning(
                "Rate limit exceeded for POST /api/analyze request_id=%s retry_after=%s",
                request_id,
                retry_after,
            )
            payload = ErrorResponse(
                request_id=request_id,
                error=ErrorDetail(
                    code=ErrorCode.LLM_RATE_LIMIT,
                    message=_format_rate_limit_message(retry_after),
                    retryable=True,
                    retry_after_seconds=retry_after,
                    details={},
                ),
            )
            headers = {
                "Retry-After": str(retry_after),
                "RateLimit-Limit": str(decision.limit),
                "RateLimit-Remaining": "0",
                "RateLimit-Reset": str(decision.reset_seconds),
            }
            response = JSONResponse(
                status_code=429,
                content=payload.model_dump(mode="json"),
                headers=headers,
            )
            await response(scope, receive, send)
            return

        async def send_with_rate_limit_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["RateLimit-Limit"] = str(decision.limit)
                headers["RateLimit-Remaining"] = str(decision.remaining)
                headers["RateLimit-Reset"] = str(decision.reset_seconds)
            await send(message)

        await self.app(scope, receive, send_with_rate_limit_headers)


def _ensure_scope_request_id(scope: Scope) -> str:
    """Fallback request ID generator if no custom request_id_getter was provided."""
    from uuid import uuid4

    state = scope.setdefault("state", {})
    existing = state.get("request_id")
    if isinstance(existing, str) and existing:
        return existing
    generated = f"req_{uuid4().hex[:16]}"
    state["request_id"] = generated
    return generated
