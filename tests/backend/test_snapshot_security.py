"""Tests for M2 Phase 2 stateless retry snapshot HMAC security, expiry, rate limiting, and evidence revalidation."""

from __future__ import annotations

import hashlib
import inspect
import logging
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import ValidationError

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings  # noqa: E402
from app.schemas.contract import (  # noqa: E402
    EvidenceLabel,
    EvidenceRef,
    PreAuditRequirementItem,
    PrimaryStatus,
    RequirementCategory,
    RequirementFlag,
    RetrySnapshot,
    RetrySnapshotEnvelope,
)
from app.schemas.errors import ErrorCode  # noqa: E402
from app.services import snapshot_security as snapshot_sec_mod  # noqa: E402
from app.services.snapshot_security import (  # noqa: E402
    RetryRateLimiter,
    SnapshotSecurityError,
    sign_retry_snapshot,
    verify_retry_snapshot,
)

VALID_TEST_HMAC_SECRET = "briefready-test-only-secret-change-before-deploy-2026"
EXAMPLE_B_CLOCK = datetime(2026, 12, 5, 0, 0, 0, tzinfo=timezone.utc)
EXAMPLE_B_RAW_TEXT = "Create a mobile-friendly site ASAP."
EXAMPLE_B_SIGNATURE = "9962ead42cc523a1b1b2e79879bb4b39bab09fdc2ee88b980c2dc54bfc38cf57"


def _make_settings(
    *,
    hmac_secret: str = VALID_TEST_HMAC_SECRET,
    ttl_seconds: int = 900,
) -> Settings:
    """Create isolated Settings for snapshot security tests."""
    return Settings(
        _env_file=None,
        retry_snapshot_hmac_secret=hmac_secret,
        retry_snapshot_ttl_seconds=ttl_seconds,
        gemini_api_key="AIzaSyFakeSecretValueNeverLeak987654321",
        gemini_call1_model="gemini-2.5-flash",
        gemini_call2_model="gemini-2.5-flash",
    )


def _error_code_value(exc: Exception) -> str:
    """Normalize ErrorCode enum or string attribute on SnapshotSecurityError."""
    code = getattr(exc, "code", None)
    return str(getattr(code, "value", code))


def _example_b_envelope_dict() -> dict[str, Any]:
    """Return the exact Example B retry_snapshot envelope from docs/api-contract.md."""
    return {
        "snapshot": {
            "schema_version": 1,
            "request_id": "req_demo_001",
            "raw_text_sha256": "e646fe4ea8a10df6521cb7ebe67ce567b21e0dd299cd4763e47dbe2daee0e6aa",
            "issued_at": "2026-12-05T00:00:00Z",
            "expires_at": "2026-12-05T00:15:00Z",
            "project_type_detected": "Website",
            "pre_audit_candidate_items": [
                {
                    "id": "r1",
                    "category": "deliverable",
                    "summary": "Website build requested",
                    "status": "Confirmed",
                    "flags": [],
                    "conflict_id": None,
                    "conflict_summary": None,
                    "unresolved_reason": None,
                    "evidence": {
                        "verbatim_phrase": "site",
                        "surrounding_context": "Create a mobile-friendly site ASAP.",
                        "occurrence_count": 1,
                        "matched_by_context": True,
                    },
                    "evidence_label": None,
                },
                {
                    "id": "r2",
                    "category": "constraint",
                    "summary": "Mobile-friendly experience requested; detailed acceptance criteria are unspecified",
                    "status": "Confirmed",
                    "flags": ["Vagueness"],
                    "conflict_id": None,
                    "conflict_summary": None,
                    "unresolved_reason": None,
                    "evidence": {
                        "verbatim_phrase": "mobile-friendly",
                        "surrounding_context": "Create a mobile-friendly site ASAP.",
                        "occurrence_count": 1,
                        "matched_by_context": True,
                    },
                    "evidence_label": None,
                },
                {
                    "id": "r3",
                    "category": "timeline",
                    "summary": "Urgent delivery requested without a calendar date",
                    "status": "Confirmed",
                    "flags": ["Vagueness"],
                    "conflict_id": None,
                    "conflict_summary": None,
                    "unresolved_reason": None,
                    "evidence": {
                        "verbatim_phrase": "ASAP",
                        "surrounding_context": "Create a mobile-friendly site ASAP.",
                        "occurrence_count": 1,
                        "matched_by_context": True,
                    },
                    "evidence_label": None,
                },
                {
                    "id": "r4",
                    "category": "timeline",
                    "summary": "Exact delivery date or milestone",
                    "status": "Missing",
                    "flags": [],
                    "conflict_id": None,
                    "conflict_summary": None,
                    "unresolved_reason": "No calendar date or milestone was supplied.",
                    "evidence": None,
                    "evidence_label": "Not provided",
                },
                {
                    "id": "r5",
                    "category": "acceptance",
                    "summary": "Target devices, breakpoints, and responsive acceptance criteria",
                    "status": "Missing",
                    "flags": [],
                    "conflict_id": None,
                    "conflict_summary": None,
                    "unresolved_reason": (
                        "The client requested a mobile-friendly site but did not specify target devices, "
                        "breakpoints, or testable responsive criteria."
                    ),
                    "evidence": None,
                    "evidence_label": "Not provided",
                },
            ],
            "suggestions": [],
            "questions": [
                {
                    "id": "q1",
                    "priority_rank": 1,
                    "question": "What exact date is the site expected to launch?",
                    "impact_areas": ["schedule"],
                    "related_item_ids": ["r3", "r4"],
                    "is_conflict_question": False,
                },
                {
                    "id": "q2",
                    "priority_rank": 2,
                    "question": (
                        "Which devices and screen widths must be supported, "
                        "and how will mobile-friendly be accepted?"
                    ),
                    "impact_areas": ["scope", "acceptance"],
                    "related_item_ids": ["r2", "r5"],
                    "is_conflict_question": False,
                },
            ],
            "model_call1": "example-call1-model-from-env",
            "call1_latency_ms": 1300,
        },
        "signature": EXAMPLE_B_SIGNATURE,
    }


def _sign_snapshot_compat(
    raw_text: str,
    snapshot: RetrySnapshot,
    settings: Any,
    now: datetime | None = None,
) -> RetrySnapshotEnvelope:
    """Call sign_retry_snapshot cleanly regardless of snapshot-object vs builder parameter style."""
    params = inspect.signature(sign_retry_snapshot).parameters
    if "snapshot" in params:
        result = sign_retry_snapshot(snapshot, settings)
        if isinstance(result, str):
            return RetrySnapshotEnvelope(snapshot=snapshot, signature=result)
        return result

    candidate_kwargs: dict[str, Any] = {
        "raw_text": raw_text,
        "request_id": snapshot.request_id,
        "project_type_detected": snapshot.project_type_detected,
        "pre_audit_candidate_items": snapshot.pre_audit_candidate_items,
        "suggestions": snapshot.suggestions,
        "questions": snapshot.questions,
        "model_call1": snapshot.model_call1,
        "call1_latency_ms": snapshot.call1_latency_ms,
        "settings": settings,
        "now": now or snapshot.issued_at,
        "issued_at": snapshot.issued_at,
        "expires_at": snapshot.expires_at,
    }
    filtered_kwargs = {k: v for k, v in candidate_kwargs.items() if k in params}
    return sign_retry_snapshot(**filtered_kwargs)


def _get_revalidate_fn() -> Any:
    """Resolve revalidate_pre_audit_evidence from snapshot_security or verbatim_gate."""
    fn = getattr(snapshot_sec_mod, "revalidate_pre_audit_evidence", None)
    if fn is not None:
        return fn
    from app.validators import verbatim_gate as verbatim_gate_mod  # noqa: E402

    return getattr(verbatim_gate_mod, "revalidate_pre_audit_evidence")


def _call_revalidate(fn: Any, raw_text: str, items: list[PreAuditRequirementItem]) -> Any:
    """Invoke revalidate_pre_audit_evidence matching its parameter order."""
    param_names = list(inspect.signature(fn).parameters.keys())
    if param_names and "item" in param_names[0]:
        return fn(items, raw_text)
    return fn(raw_text, items)


def _make_rate_limiter(max_attempts: int = 2, window_seconds: int = 60) -> RetryRateLimiter:
    """Instantiate RetryRateLimiter cleanly across minor constructor kwarg variations."""
    params = inspect.signature(RetryRateLimiter).parameters
    kwargs: dict[str, Any] = {}
    if "max_attempts" in params:
        kwargs["max_attempts"] = max_attempts
    elif "max_requests" in params:
        kwargs["max_requests"] = max_attempts
    elif "limit" in params:
        kwargs["limit"] = max_attempts
    if "window_seconds" in params:
        kwargs["window_seconds"] = window_seconds
    return RetryRateLimiter(**kwargs)


# ---------------------------------------------------------------------------
# 1. Canonical Example B HMAC Vector & Verification
# ---------------------------------------------------------------------------


def test_example_b_canonical_hmac_vector_signs_and_verifies() -> None:
    """Example B snapshot from docs/api-contract.md verifies with canonical HMAC-SHA256 at 2026-12-05T00:00:00Z."""
    settings = _make_settings()
    envelope = RetrySnapshotEnvelope.model_validate(_example_b_envelope_dict())

    assert (
        hashlib.sha256(EXAMPLE_B_RAW_TEXT.encode("utf-8")).hexdigest()
        == envelope.snapshot.raw_text_sha256
    )

    signed = _sign_snapshot_compat(
        EXAMPLE_B_RAW_TEXT,
        envelope.snapshot,
        settings,
        now=EXAMPLE_B_CLOCK,
    )
    assert signed.signature == EXAMPLE_B_SIGNATURE
    assert signed.snapshot.raw_text_sha256 == envelope.snapshot.raw_text_sha256

    verified = verify_retry_snapshot(
        EXAMPLE_B_RAW_TEXT,
        envelope,
        settings,
        now=EXAMPLE_B_CLOCK,
    )
    verified_snapshot = verified.snapshot if isinstance(verified, RetrySnapshotEnvelope) else verified
    assert verified_snapshot.request_id == "req_demo_001"
    assert len(verified_snapshot.pre_audit_candidate_items) == 5


# ---------------------------------------------------------------------------
# 2. Tamper Detection, Hash Mismatch & Expiry
# ---------------------------------------------------------------------------


def test_verify_retry_snapshot_rejects_invalid_hmac_signature() -> None:
    """Invalid HMAC signature is rejected with 400 INVALID_RETRY_SNAPSHOT."""
    settings = _make_settings()
    bad_dict = _example_b_envelope_dict()
    bad_dict["signature"] = "0" * 64
    envelope = RetrySnapshotEnvelope.model_validate(bad_dict)

    with pytest.raises(SnapshotSecurityError) as exc_info:
        verify_retry_snapshot(EXAMPLE_B_RAW_TEXT, envelope, settings, now=EXAMPLE_B_CLOCK)

    assert exc_info.value.status_code == 400
    assert _error_code_value(exc_info.value) == ErrorCode.INVALID_RETRY_SNAPSHOT.value
    assert exc_info.value.retryable is False


def test_verify_retry_snapshot_rejects_altered_payload_field() -> None:
    """Modifying any snapshot payload field invalidates HMAC and raises 400 INVALID_RETRY_SNAPSHOT."""
    settings = _make_settings()
    tampered_dict = _example_b_envelope_dict()
    tampered_dict["snapshot"]["project_type_detected"] = "E-commerce"
    envelope = RetrySnapshotEnvelope.model_validate(tampered_dict)

    with pytest.raises(SnapshotSecurityError) as exc_info:
        verify_retry_snapshot(EXAMPLE_B_RAW_TEXT, envelope, settings, now=EXAMPLE_B_CLOCK)

    assert exc_info.value.status_code == 400
    assert _error_code_value(exc_info.value) == ErrorCode.INVALID_RETRY_SNAPSHOT.value


def test_verify_retry_snapshot_rejects_altered_raw_text() -> None:
    """Altering raw_text (including whitespace or newline normalization) raises 400 INVALID_RETRY_SNAPSHOT."""
    settings = _make_settings()
    envelope = RetrySnapshotEnvelope.model_validate(_example_b_envelope_dict())

    for altered_text in (
        "Create a mobile-friendly site ASAP",  # dropped period
        "Create a mobile-friendly  site ASAP.",  # extra space
        "Create a mobile-friendly site ASAP.\n",  # trailing newline
    ):
        with pytest.raises(SnapshotSecurityError) as exc_info:
            verify_retry_snapshot(altered_text, envelope, settings, now=EXAMPLE_B_CLOCK)
        assert exc_info.value.status_code == 400
        assert _error_code_value(exc_info.value) == ErrorCode.INVALID_RETRY_SNAPSHOT.value


def test_verify_retry_snapshot_rejects_expired_snapshot_with_410() -> None:
    """Expired snapshot raises 410 SNAPSHOT_EXPIRED even when HMAC signature is valid."""
    settings = _make_settings()
    envelope = RetrySnapshotEnvelope.model_validate(_example_b_envelope_dict())
    expired_clock = datetime(2026, 12, 5, 0, 15, 1, tzinfo=timezone.utc)

    with pytest.raises(SnapshotSecurityError) as exc_info:
        verify_retry_snapshot(EXAMPLE_B_RAW_TEXT, envelope, settings, now=expired_clock)

    assert exc_info.value.status_code == 410
    assert _error_code_value(exc_info.value) == ErrorCode.SNAPSHOT_EXPIRED.value
    assert exc_info.value.retryable is False


# ---------------------------------------------------------------------------
# 3. Missing / Weak HMAC Secret Fails Closed & Never Leaks
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("weak_secret", ["", "   ", "too-short", "a" * 31, "🚀" * 7])
def test_weak_or_missing_hmac_secret_fails_closed_without_secret_leak(
    weak_secret: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Missing or < 32-byte HMAC secrets fail closed in Settings and snapshot_security without leaking secrets."""
    caplog.set_level(logging.DEBUG)

    with pytest.raises((ValidationError, ValueError)):
        Settings(
            _env_file=None,
            retry_snapshot_hmac_secret=weak_secret,
        )

    fake_weak_settings = SimpleNamespace(
        retry_snapshot_hmac_secret=weak_secret,
        retry_snapshot_ttl_seconds=900,
    )
    envelope = RetrySnapshotEnvelope.model_validate(_example_b_envelope_dict())

    with pytest.raises((SnapshotSecurityError, ValueError)) as sign_exc:
        _sign_snapshot_compat(EXAMPLE_B_RAW_TEXT, envelope.snapshot, fake_weak_settings, now=EXAMPLE_B_CLOCK)

    with pytest.raises((SnapshotSecurityError, ValueError)) as verify_exc:
        verify_retry_snapshot(EXAMPLE_B_RAW_TEXT, envelope, fake_weak_settings, now=EXAMPLE_B_CLOCK)

    combined = f"{sign_exc.value}\n{verify_exc.value}\n{caplog.text}"
    if weak_secret.strip():
        assert weak_secret not in combined
    assert VALID_TEST_HMAC_SECRET not in combined


def test_errors_and_logs_never_leak_valid_hmac_secret(caplog: pytest.LogCaptureFixture) -> None:
    """Snapshot verification error paths never expose the HMAC secret in messages or logs."""
    caplog.set_level(logging.DEBUG)
    settings = _make_settings()
    bad_dict = _example_b_envelope_dict()
    bad_dict["signature"] = "f" * 64
    envelope = RetrySnapshotEnvelope.model_validate(bad_dict)

    with pytest.raises(SnapshotSecurityError) as exc_info:
        verify_retry_snapshot("wrong text", envelope, settings, now=EXAMPLE_B_CLOCK)

    combined = f"{exc_info.value}\n{caplog.text}"
    assert VALID_TEST_HMAC_SECRET not in combined


# ---------------------------------------------------------------------------
# 4. RetryRateLimiter Replay Protection
# ---------------------------------------------------------------------------


def test_retry_rate_limiter_blocks_excessive_replay_attempts_with_429() -> None:
    """RetryRateLimiter raises 429 LLM_RATE_LIMIT (retryable=True, retry_after_seconds) after burst."""
    settings = _make_settings()
    envelope = RetrySnapshotEnvelope.model_validate(_example_b_envelope_dict())
    limiter = _make_rate_limiter(max_attempts=2, window_seconds=60)

    blocked_exc: SnapshotSecurityError | None = None
    for idx in range(25):
        try:
            verify_retry_snapshot(
                EXAMPLE_B_RAW_TEXT,
                envelope,
                settings,
                rate_limiter=limiter,
                now=EXAMPLE_B_CLOCK + timedelta(seconds=idx),
            )
        except SnapshotSecurityError as exc:
            blocked_exc = exc
            break

    assert blocked_exc is not None
    assert blocked_exc.status_code == 429
    assert _error_code_value(blocked_exc) == ErrorCode.LLM_RATE_LIMIT.value
    assert blocked_exc.retryable is True
    assert blocked_exc.retry_after_seconds is not None and blocked_exc.retry_after_seconds >= 1


# ---------------------------------------------------------------------------
# 5. Evidence Revalidation Inside Snapshot
# ---------------------------------------------------------------------------


def test_revalidate_pre_audit_evidence_rejects_tampered_phrase_or_counts() -> None:
    """revalidate_pre_audit_evidence rejects tampered verbatim phrases or counts with 400 INVALID_RETRY_SNAPSHOT."""
    revalidate_fn = _get_revalidate_fn()
    raw_text = "Create a mobile-friendly site ASAP."

    valid_items = [
        PreAuditRequirementItem(
            id="r1",
            category=RequirementCategory.DELIVERABLE,
            summary="Website build",
            status=PrimaryStatus.CONFIRMED,
            flags=[],
            evidence=EvidenceRef(
                verbatim_phrase="site",
                surrounding_context=raw_text,
                occurrence_count=1,
                matched_by_context=True,
            ),
            evidence_label=None,
        ),
        PreAuditRequirementItem(
            id="r2",
            category=RequirementCategory.TIMELINE,
            summary="Exact deadline",
            status=PrimaryStatus.MISSING,
            flags=[],
            unresolved_reason="No deadline provided.",
            evidence=None,
            evidence_label=EvidenceLabel.NOT_PROVIDED,
        ),
    ]
    _call_revalidate(revalidate_fn, raw_text, valid_items)

    # 1. Tampered verbatim_phrase not present in raw_text
    tampered_phrase_items = [
        PreAuditRequirementItem(
            id="r1",
            category=RequirementCategory.INTEGRATION,
            summary="Stripe integration",
            status=PrimaryStatus.CONFIRMED,
            flags=[],
            evidence=EvidenceRef(
                verbatim_phrase="Stripe",
                surrounding_context="Create a mobile-friendly Stripe site.",
                occurrence_count=1,
                matched_by_context=True,
            ),
            evidence_label=None,
        )
    ]
    with pytest.raises(SnapshotSecurityError) as phrase_exc:
        _call_revalidate(revalidate_fn, raw_text, tampered_phrase_items)
    assert phrase_exc.value.status_code == 400
    assert _error_code_value(phrase_exc.value) == ErrorCode.INVALID_RETRY_SNAPSHOT.value

    # 2. Tampered occurrence_count (claims 5 when actual is 1)
    tampered_count_items = [
        PreAuditRequirementItem(
            id="r1",
            category=RequirementCategory.DELIVERABLE,
            summary="Website build",
            status=PrimaryStatus.CONFIRMED,
            flags=[],
            evidence=EvidenceRef(
                verbatim_phrase="site",
                surrounding_context=raw_text,
                occurrence_count=5,
                matched_by_context=True,
            ),
            evidence_label=None,
        )
    ]
    with pytest.raises(SnapshotSecurityError) as count_exc:
        _call_revalidate(revalidate_fn, raw_text, tampered_count_items)
    assert count_exc.value.status_code == 400
    assert _error_code_value(count_exc.value) == ErrorCode.INVALID_RETRY_SNAPSHOT.value

    # 3. Tampered matched_by_context (claims True on repeated context)
    repeated_raw = "Need fast search.\nReminder: Need fast search."
    tampered_context_items = [
        PreAuditRequirementItem(
            id="r1",
            category=RequirementCategory.DELIVERABLE,
            summary="Fast search",
            status=PrimaryStatus.UNCLEAR,
            flags=[RequirementFlag.NEEDS_HUMAN_REVIEW],
            unresolved_reason="Ambiguous repeated phrase.",
            evidence=EvidenceRef(
                verbatim_phrase="fast search",
                surrounding_context="Need fast search.",
                occurrence_count=2,
                matched_by_context=True,
            ),
            evidence_label=None,
        )
    ]
    with pytest.raises(SnapshotSecurityError) as ctx_exc:
        _call_revalidate(revalidate_fn, repeated_raw, tampered_context_items)
    assert ctx_exc.value.status_code == 400
    assert _error_code_value(ctx_exc.value) == ErrorCode.INVALID_RETRY_SNAPSHOT.value
