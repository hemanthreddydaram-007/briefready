"""Stateless HMAC-SHA256 RetrySnapshot signing, verification, and abuse rate limiting."""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional, Sequence

from app.config import Settings
from app.schemas.contract import (
    ClientQuestion,
    EvidenceLabel,
    PreAuditRequirementItem,
    PrimaryStatus,
    RequirementFlag,
    RetrySnapshot,
    RetrySnapshotEnvelope,
    SuggestionItem,
)
from app.schemas.errors import ErrorCode
from app.validators.verbatim_gate import count_overlapping

SNAPSHOT_DOMAIN_PREFIX = b"briefready-retry-snapshot:v1\n"


class SnapshotSecurityError(Exception):
    """Normalized, secret-safe error raised during RetrySnapshot verification or rate limiting."""

    def __init__(
        self,
        *,
        code: ErrorCode,
        status_code: int,
        message: str,
        retryable: bool = False,
        retry_after_seconds: Optional[int] = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code
        self.message = message
        self.retryable = retryable
        self.retry_after_seconds = retry_after_seconds


class RetryRateLimiter:
    """Thread-safe sliding-window rate limiter keyed by snapshot request_id."""

    def __init__(
        self,
        max_attempts: int = 5,
        window_seconds: int = 900,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_attempts <= 0:
            raise ValueError("max_attempts must be greater than 0.")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be greater than 0.")
        self._max_attempts = max_attempts
        self._window_seconds = window_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._attempts: dict[str, deque[float]] = {}

    def check_and_record(
        self,
        request_id: str,
        signature: Optional[str] = None,
    ) -> None:
        """Enforce max_attempts per window_seconds for a snapshot request_id."""
        # Key by request_id (not signature alone) so refreshed outage snapshots cannot reset the quota.
        _ = signature
        key = request_id
        now = self._clock()
        cutoff = now - self._window_seconds

        with self._lock:
            self._prune_stale(cutoff)
            bucket = self._attempts.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= self._max_attempts:
                retry_after = max(1, math.ceil((bucket[0] + self._window_seconds) - now))
                raise SnapshotSecurityError(
                    code=ErrorCode.LLM_RATE_LIMIT,
                    status_code=429,
                    message="Too many audit retry attempts for this snapshot. Please wait before retrying.",
                    retryable=True,
                    retry_after_seconds=retry_after,
                )

            bucket.append(now)

    def _prune_stale(self, cutoff: float) -> None:
        stale_keys = [
            key
            for key, timestamps in self._attempts.items()
            if not timestamps or timestamps[-1] <= cutoff
        ]
        for key in stale_keys:
            del self._attempts[key]


def compute_raw_text_sha256(raw_text: str) -> str:
    """Compute lowercase SHA-256 hex digest of exact UTF-8 raw_text without normalization."""
    return hashlib.sha256(raw_text.encode("utf-8")).hexdigest()


def canonicalize_snapshot_bytes(snapshot: RetrySnapshot) -> bytes:
    """Serialize RetrySnapshot into deterministic canonical UTF-8 JSON bytes."""
    payload = snapshot.model_dump(mode="json")
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _validate_signing_secret(secret: str) -> bytes:
    """Validate that HMAC signing secret is non-blank and >= 32 UTF-8 bytes."""
    if not isinstance(secret, str) or not secret.strip():
        raise ValueError("RETRY_SNAPSHOT_HMAC_SECRET must be set and non-blank.")
    secret_bytes = secret.encode("utf-8")
    if len(secret_bytes) < 32:
        raise ValueError("RETRY_SNAPSHOT_HMAC_SECRET must be at least 32 UTF-8 bytes.")
    return secret_bytes


def _compute_snapshot_signature(snapshot: RetrySnapshot, secret: str) -> str:
    """Compute domain-separated HMAC-SHA256 hex signature over canonical snapshot bytes."""
    secret_bytes = _validate_signing_secret(secret)
    canonical = canonicalize_snapshot_bytes(snapshot)
    return hmac.new(
        secret_bytes,
        SNAPSHOT_DOMAIN_PREFIX + canonical,
        hashlib.sha256,
    ).hexdigest()


def _normalize_utc(dt: datetime) -> datetime:
    """Validate timezone awareness and convert a datetime to UTC."""
    if dt.tzinfo is None:
        raise ValueError("Datetime must be timezone-aware.")
    return dt.astimezone(timezone.utc)


def sign_retry_snapshot(
    request_id: str,
    raw_text: str,
    project_type_detected: str,
    pre_audit_candidate_items: Sequence[PreAuditRequirementItem],
    suggestions: Sequence[SuggestionItem],
    questions: Sequence[ClientQuestion],
    model_call1: str,
    call1_latency_ms: int,
    settings: Settings,
    now: Optional[datetime] = None,
) -> RetrySnapshotEnvelope:
    """Build and HMAC-sign a stateless RetrySnapshotEnvelope for Call 2 outage recovery."""
    issued_at = _normalize_utc(now) if now is not None else datetime.now(timezone.utc)
    expires_at = issued_at + timedelta(seconds=settings.retry_snapshot_ttl_seconds)

    snapshot = RetrySnapshot(
        schema_version=1,
        request_id=request_id,
        raw_text_sha256=compute_raw_text_sha256(raw_text),
        issued_at=issued_at,
        expires_at=expires_at,
        project_type_detected=project_type_detected,
        pre_audit_candidate_items=list(pre_audit_candidate_items),
        suggestions=list(suggestions),
        questions=list(questions),
        model_call1=model_call1,
        call1_latency_ms=call1_latency_ms,
    )
    signature = _compute_snapshot_signature(snapshot, settings.retry_snapshot_hmac_secret)
    return RetrySnapshotEnvelope(snapshot=snapshot, signature=signature)


def _invalid_snapshot_error(message: str) -> SnapshotSecurityError:
    """Create a uniform 400 INVALID_RETRY_SNAPSHOT error."""
    return SnapshotSecurityError(
        code=ErrorCode.INVALID_RETRY_SNAPSHOT,
        status_code=400,
        message=message,
        retryable=False,
    )


def revalidate_pre_audit_evidence(
    raw_text: str,
    items: Sequence[PreAuditRequirementItem],
) -> None:
    """Re-verify every snapshot item's evidence substrings and counts against exact raw_text."""
    for item in items:
        if item.status == PrimaryStatus.MISSING:
            if item.evidence is not None or item.evidence_label != EvidenceLabel.NOT_PROVIDED:
                raise _invalid_snapshot_error("Retry snapshot contains invalid Missing evidence state.")
            continue

        if item.evidence is None:
            if (
                item.status != PrimaryStatus.UNCLEAR
                or item.evidence_label != EvidenceLabel.SOURCE_MATCH_FAILED
                or RequirementFlag.NEEDS_HUMAN_REVIEW not in item.flags
            ):
                raise _invalid_snapshot_error("Retry snapshot contains invalid null-evidence state.")
            continue

        phrase = item.evidence.verbatim_phrase
        context = item.evidence.surrounding_context
        if phrase not in raw_text or context not in raw_text or phrase not in context:
            raise _invalid_snapshot_error("Retry snapshot evidence does not match the submitted text.")

        occurrence_count = count_overlapping(raw_text, phrase)
        context_count = count_overlapping(raw_text, context)
        phrase_in_context_count = count_overlapping(context, phrase)
        matched_by_context = context_count == 1 and phrase_in_context_count == 1

        if (
            occurrence_count < 1
            or item.evidence.occurrence_count != occurrence_count
            or item.evidence.matched_by_context != matched_by_context
        ):
            raise _invalid_snapshot_error("Retry snapshot evidence counts failed integrity verification.")

        if item.status == PrimaryStatus.CONFIRMED and not matched_by_context:
            raise _invalid_snapshot_error("Retry snapshot contains Confirmed item with ambiguous evidence.")


def verify_retry_snapshot(
    raw_text: str,
    envelope: RetrySnapshotEnvelope,
    settings: Settings,
    rate_limiter: Optional[RetryRateLimiter] = None,
    now: Optional[datetime] = None,
) -> RetrySnapshot:
    """Verify HMAC signature, raw_text hash, UTC expiry, rate limit, and evidence integrity."""
    expected_signature = _compute_snapshot_signature(
        envelope.snapshot,
        settings.retry_snapshot_hmac_secret,
    )
    if not hmac.compare_digest(expected_signature, envelope.signature):
        raise _invalid_snapshot_error("Retry snapshot signature verification failed.")

    expected_hash = compute_raw_text_sha256(raw_text)
    if not hmac.compare_digest(expected_hash, envelope.snapshot.raw_text_sha256):
        raise _invalid_snapshot_error("Retry snapshot does not match the submitted request text.")

    current_utc = _normalize_utc(now) if now is not None else datetime.now(timezone.utc)
    expires_at_utc = _normalize_utc(envelope.snapshot.expires_at)
    if expires_at_utc <= current_utc:
        raise SnapshotSecurityError(
            code=ErrorCode.SNAPSHOT_EXPIRED,
            status_code=410,
            message="The retry snapshot has expired. Please run a fresh analysis.",
            retryable=False,
        )

    if rate_limiter is not None:
        rate_limiter.check_and_record(envelope.snapshot.request_id, envelope.signature)

    revalidate_pre_audit_evidence(raw_text, envelope.snapshot.pre_audit_candidate_items)
    return envelope.snapshot
