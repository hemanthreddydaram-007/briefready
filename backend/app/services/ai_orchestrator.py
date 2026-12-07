"""Two-call AI pipeline orchestration for analysis and Call 2 retry recovery."""

from __future__ import annotations

import time
from typing import Optional, Sequence
from uuid import uuid4

from app.config import Settings
from app.prompts import build_call1_prompt, build_call2_prompt
from app.schemas.contract import (
    UNVERIFIED_BANNER_TEXT,
    AnalyzeMeta,
    AnalyzeResponse,
    AuditFailureCode,
    AuditStatus,
    Call1Output,
    Call2AuditOutput,
    ClientQuestion,
    PreAuditRequirementItem,
    RequirementItem,
    RetryAuditRequest,
    SuggestionItem,
)
from app.schemas.errors import ErrorCode
from app.services.brief_builder import build_draft_brief, rank_questions
from app.services.gemini_client import GeminiClient, GeminiServiceError
from app.services.snapshot_security import (
    RetryRateLimiter,
    sign_retry_snapshot,
    verify_retry_snapshot,
)
from app.validators.audit_gate import (
    AuditGateError,
    apply_call2_audit,
    downgrade_for_unavailable_audit,
)
from app.validators.verbatim_gate import verify_call1_evidence

_ERROR_TO_AUDIT_FAILURE_MAP: dict[ErrorCode, AuditFailureCode] = {
    ErrorCode.LLM_RATE_LIMIT: AuditFailureCode.LLM_RATE_LIMIT,
    ErrorCode.LLM_TIMEOUT: AuditFailureCode.LLM_TIMEOUT,
    ErrorCode.LLM_UNAVAILABLE: AuditFailureCode.LLM_UNAVAILABLE,
    ErrorCode.LLM_INVALID_OUTPUT: AuditFailureCode.LLM_INVALID_OUTPUT,
}


def _elapsed_ms(started_at: float) -> int:
    """Return non-negative elapsed milliseconds since `started_at`."""
    return max(0, int(round((time.monotonic() - started_at) * 1000)))


def _failure_code_from_error(exc: Exception) -> tuple[AuditFailureCode, Optional[int]]:
    """Map Call 2 service or audit-gate errors to `(AuditFailureCode, retry_after_seconds)`."""
    if isinstance(exc, GeminiServiceError):
        mapped = _ERROR_TO_AUDIT_FAILURE_MAP.get(exc.code, AuditFailureCode.LLM_UNAVAILABLE)
        return mapped, exc.retry_after_seconds
    if isinstance(exc, AuditGateError):
        return AuditFailureCode.LLM_INVALID_OUTPUT, None
    return AuditFailureCode.LLM_UNAVAILABLE, None


def _assemble_analyze_response(
    *,
    request_id: str,
    raw_text: str,
    project_type_detected: str,
    pre_audit_items: Sequence[PreAuditRequirementItem],
    final_items: list[RequirementItem],
    suggestions: Sequence[SuggestionItem],
    questions: Sequence[ClientQuestion],
    audit_status: AuditStatus,
    model_call1: str,
    model_call2: Optional[str],
    call1_latency_ms: int,
    call2_latency_ms: Optional[int],
    request_started_at: float,
    settings: Settings,
    audit_failure_code: Optional[AuditFailureCode] = None,
    retry_after_seconds: Optional[int] = None,
) -> AnalyzeResponse:
    """Build a verified or degraded `AnalyzeResponse` with ranked questions and deterministic brief."""
    ranked_questions = rank_questions(list(questions), final_items)
    brief = build_draft_brief(final_items, audit_status)

    if audit_status == AuditStatus.UNAVAILABLE:
        warning_banner = UNVERIFIED_BANNER_TEXT
        retry_audit_available = True
        retry_snapshot = sign_retry_snapshot(
            request_id=request_id,
            raw_text=raw_text,
            project_type_detected=project_type_detected,
            pre_audit_candidate_items=list(pre_audit_items),
            suggestions=list(suggestions),
            questions=list(questions),
            model_call1=model_call1,
            call1_latency_ms=call1_latency_ms,
            settings=settings,
        )
    else:
        warning_banner = None
        retry_audit_available = False
        retry_snapshot = None

    return AnalyzeResponse(
        request_id=request_id,
        project_type_detected=project_type_detected,
        audit_status=audit_status,
        warning_banner=warning_banner,
        retry_audit_available=retry_audit_available,
        retry_snapshot=retry_snapshot,
        items=final_items,
        suggestions=list(suggestions),
        questions=ranked_questions,
        brief=brief,
        meta=AnalyzeMeta(
            model_call1=model_call1,
            model_call2=model_call2,
            latency_ms=_elapsed_ms(request_started_at),
            call1_latency_ms=call1_latency_ms,
            call2_latency_ms=call2_latency_ms,
            audit_failure_code=audit_failure_code,
            retry_after_seconds=retry_after_seconds,
        ),
    )


def _execute_call2_and_build(
    *,
    request_id: str,
    raw_text: str,
    project_type_detected: str,
    pre_audit_items: Sequence[PreAuditRequirementItem],
    suggestions: Sequence[SuggestionItem],
    questions: Sequence[ClientQuestion],
    model_call1: str,
    call1_latency_ms: int,
    request_started_at: float,
    settings: Settings,
    client: GeminiClient,
) -> AnalyzeResponse:
    """Run Call 2 semantic audit with safe outage/invalid-output fallback and brief assembly."""
    call2_model = (settings.gemini_call2_model or "").strip()
    call2_latency_ms: Optional[int] = None
    call2_started_at = time.monotonic()

    try:
        if not call2_model:
            raise GeminiServiceError(
                code=ErrorCode.LLM_UNAVAILABLE,
                status_code=503,
                message="Gemini Call 2 model is not configured.",
                retryable=False,
            )
        call2_sys, call2_user = build_call2_prompt(raw_text, pre_audit_items)
        call2_output, call2_latency_ms = client.generate_structured(
            call2_sys,
            call2_user,
            response_schema=Call2AuditOutput,
            model_id=call2_model,
            stage="call2",
            request_id=request_id,
        )
        final_items = apply_call2_audit(pre_audit_items, call2_output)
    except (GeminiServiceError, AuditGateError) as exc:
        if call2_model and call2_latency_ms is None:
            call2_latency_ms = _elapsed_ms(call2_started_at)
        audit_failure_code, retry_after_seconds = _failure_code_from_error(exc)
        degraded_items = downgrade_for_unavailable_audit(pre_audit_items)
        return _assemble_analyze_response(
            request_id=request_id,
            raw_text=raw_text,
            project_type_detected=project_type_detected,
            pre_audit_items=pre_audit_items,
            final_items=degraded_items,
            suggestions=suggestions,
            questions=questions,
            audit_status=AuditStatus.UNAVAILABLE,
            model_call1=model_call1,
            model_call2=call2_model or None,
            call1_latency_ms=call1_latency_ms,
            call2_latency_ms=call2_latency_ms,
            request_started_at=request_started_at,
            settings=settings,
            audit_failure_code=audit_failure_code,
            retry_after_seconds=retry_after_seconds,
        )

    return _assemble_analyze_response(
        request_id=request_id,
        raw_text=raw_text,
        project_type_detected=project_type_detected,
        pre_audit_items=pre_audit_items,
        final_items=final_items,
        suggestions=suggestions,
        questions=questions,
        audit_status=AuditStatus.VERIFIED,
        model_call1=model_call1,
        model_call2=call2_model,
        call1_latency_ms=call1_latency_ms,
        call2_latency_ms=call2_latency_ms,
        request_started_at=request_started_at,
        settings=settings,
    )


def analyze_request(
    raw_text: str,
    settings: Settings,
    gemini_client: Optional[GeminiClient] = None,
    request_id: Optional[str] = None,
) -> AnalyzeResponse:
    """Execute Call 1 extraction, verbatim evidence verification, Call 2 audit, and brief build."""
    request_started_at = time.monotonic()
    resolved_request_id = (
        request_id.strip() if isinstance(request_id, str) and request_id.strip() else f"req_{uuid4().hex[:16]}"
    )
    client = gemini_client if gemini_client is not None else GeminiClient(settings)

    call1_sys, call1_user = build_call1_prompt(raw_text)
    call1_output, call1_latency_ms = client.generate_structured(
        call1_sys,
        call1_user,
        response_schema=Call1Output,
        model_id=settings.gemini_call1_model,
        stage="call1",
        request_id=resolved_request_id,
    )
    pre_audit_items = verify_call1_evidence(
        raw_text,
        call1_output,
        request_id=resolved_request_id,
    )
    model_call1 = (settings.gemini_call1_model or "").strip() or "unconfigured"

    return _execute_call2_and_build(
        request_id=resolved_request_id,
        raw_text=raw_text,
        project_type_detected=call1_output.project_type_detected,
        pre_audit_items=pre_audit_items,
        suggestions=call1_output.suggestions,
        questions=call1_output.questions,
        model_call1=model_call1,
        call1_latency_ms=call1_latency_ms,
        request_started_at=request_started_at,
        settings=settings,
        client=client,
    )


def retry_semantic_audit(
    request: RetryAuditRequest,
    settings: Settings,
    gemini_client: Optional[GeminiClient] = None,
    rate_limiter: Optional[RetryRateLimiter] = None,
) -> AnalyzeResponse:
    """Verify signed `RetrySnapshot` and rerun Call 2 semantic audit only."""
    request_started_at = time.monotonic()
    snapshot = verify_retry_snapshot(
        request.raw_text,
        request.retry_snapshot,
        settings,
        rate_limiter=rate_limiter,
    )
    client = gemini_client if gemini_client is not None else GeminiClient(settings)

    return _execute_call2_and_build(
        request_id=snapshot.request_id,
        raw_text=request.raw_text,
        project_type_detected=snapshot.project_type_detected,
        pre_audit_items=snapshot.pre_audit_candidate_items,
        suggestions=snapshot.suggestions,
        questions=snapshot.questions,
        model_call1=snapshot.model_call1,
        call1_latency_ms=snapshot.call1_latency_ms,
        request_started_at=request_started_at,
        settings=settings,
        client=client,
    )
