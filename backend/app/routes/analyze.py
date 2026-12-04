"""API routes for /api/analyze and /api/analyze/retry-audit."""

from __future__ import annotations

import inspect
import sys
from typing import Any, Callable, Optional

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool

from app.config import Settings
from app.schemas.contract import AnalyzeRequest, AnalyzeResponse, RetryAuditRequest
from app.services.gemini_client import GeminiClient
from app.services.snapshot_security import RetryRateLimiter

try:
    from app.services import ai_orchestrator as _ai_orchestrator
except ImportError:  # pragma: no cover - ai_orchestrator may be absent in isolated lane tests
    _ai_orchestrator = None

analyze_request: Any = getattr(_ai_orchestrator, "analyze_request", None)
retry_semantic_audit: Any = getattr(_ai_orchestrator, "retry_semantic_audit", None)
_ORIGINAL_ANALYZE_REQUEST = analyze_request
_ORIGINAL_RETRY_SEMANTIC_AUDIT = retry_semantic_audit

router = APIRouter(tags=["analyze"])


def _resolve_orchestrator_fn(name: str, local_ref: Any, original_ref: Any) -> Callable[..., Any]:
    """Resolve an orchestrator function, honoring test monkeypatches on route or service module."""
    if local_ref is not original_ref and local_ref is not None:
        return local_ref
    module = sys.modules.get("app.services.ai_orchestrator")
    if module is not None:
        candidate = getattr(module, name, None)
        if candidate is not None:
            return candidate
    if local_ref is not None:
        return local_ref
    raise RuntimeError(f"Orchestrator function {name!r} is not available.")


def _resolve_gemini_client(request: Request, settings: Settings) -> Optional[GeminiClient]:
    """Resolve an optional GeminiClient override from app.state for test injection."""
    factory = getattr(request.app.state, "gemini_client_factory", None)
    if callable(factory):
        sig = inspect.signature(factory)
        positional = [
            param
            for param in sig.parameters.values()
            if param.kind in (param.POSITIONAL_ONLY, param.POSITIONAL_OR_KEYWORD)
        ]
        has_varargs = any(param.kind == param.VAR_POSITIONAL for param in sig.parameters.values())
        if positional or has_varargs:
            return factory(settings)
        return factory()

    client = getattr(request.app.state, "gemini_client", None)
    if client is not None:
        return client
    return None


def _build_call_kwargs(
    fn: Callable[..., Any],
    candidates: dict[str, Any],
    *,
    payload: Any = None,
    rate_limiter: Optional[RetryRateLimiter] = None,
) -> dict[str, Any]:
    """Filter invocation kwargs to match the target callable signature."""
    sig = inspect.signature(fn)
    params = sig.parameters
    accepts_var_kwargs = any(param.kind == param.VAR_KEYWORD for param in params.values())

    resolved = dict(candidates)
    if "retry_rate_limiter" in params and "rate_limiter" not in params:
        resolved["retry_rate_limiter"] = rate_limiter
        resolved.pop("rate_limiter", None)
    if payload is not None and "request" in params and "raw_text" not in params:
        resolved["request"] = payload

    if accepts_var_kwargs:
        return {key: value for key, value in resolved.items() if value is not None or key in params}

    return {
        key: value
        for key, value in resolved.items()
        if key in params and (value is not None or params[key].default is not inspect.Parameter.empty)
    }


async def _invoke_orchestrator(fn: Callable[..., Any], kwargs: dict[str, Any]) -> AnalyzeResponse:
    """Invoke a sync or async orchestrator callable without blocking the event loop."""
    if inspect.iscoroutinefunction(fn):
        result = await fn(**kwargs)
    else:
        result = await run_in_threadpool(fn, **kwargs)
        if inspect.isawaitable(result):
            result = await result

    if isinstance(result, AnalyzeResponse):
        return result
    return AnalyzeResponse.model_validate(result)


@router.post("/api/analyze", response_model=AnalyzeResponse)
async def analyze_endpoint(payload: AnalyzeRequest, request: Request) -> AnalyzeResponse:
    """Run input validation, Gemini Call 1, verbatim gate, Call 2 audit, and brief builder."""
    settings: Settings = request.app.state.settings
    gemini_client = _resolve_gemini_client(request, settings)
    request_id: Optional[str] = getattr(request.state, "request_id", None)

    fn = _resolve_orchestrator_fn(
        "analyze_request",
        analyze_request,
        _ORIGINAL_ANALYZE_REQUEST,
    )
    kwargs = _build_call_kwargs(
        fn,
        {
            "raw_text": payload.raw_text,
            "settings": settings,
            "gemini_client": gemini_client,
            "request_id": request_id,
        },
        payload=payload,
    )
    return await _invoke_orchestrator(fn, kwargs)


@router.post("/api/analyze/retry-audit", response_model=AnalyzeResponse)
async def retry_audit_endpoint(payload: RetryAuditRequest, request: Request) -> AnalyzeResponse:
    """Verify signed RetrySnapshot, revalidate evidence, and rerun Gemini Call 2 only."""
    settings: Settings = request.app.state.settings
    rate_limiter: Optional[RetryRateLimiter] = getattr(request.app.state, "retry_rate_limiter", None)
    gemini_client = _resolve_gemini_client(request, settings)
    request_id: Optional[str] = getattr(request.state, "request_id", None)

    fn = _resolve_orchestrator_fn(
        "retry_semantic_audit",
        retry_semantic_audit,
        _ORIGINAL_RETRY_SEMANTIC_AUDIT,
    )
    kwargs = _build_call_kwargs(
        fn,
        {
            "raw_text": payload.raw_text,
            "retry_snapshot": payload.retry_snapshot,
            "settings": settings,
            "rate_limiter": rate_limiter,
            "gemini_client": gemini_client,
            "request_id": request_id,
        },
        payload=payload,
        rate_limiter=rate_limiter,
    )
    return await _invoke_orchestrator(fn, kwargs)
