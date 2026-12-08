"""FastAPI application factory, middleware, and unified error handling."""

from typing import Any, Sequence
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import Settings, get_settings
from app.routes.analyze import router as analyze_router
from app.routes.health import router as health_router
from app.schemas.errors import ErrorCode, ErrorDetail, ErrorResponse
from app.services.gemini_client import GeminiServiceError
from app.services.rate_limiter import (
    AnalyzeRateLimitMiddleware,
    BoundedSlidingWindowRateLimiter,
    TrustedClientIPResolver,
)
from app.services.snapshot_security import RetryRateLimiter, SnapshotSecurityError

BODY_GUARDED_METHODS = frozenset({"POST", "PUT", "PATCH"})


def _generate_request_id() -> str:
    """Generate a unique non-empty request identifier."""
    return f"req_{uuid4().hex[:16]}"


def _get_scope_request_id(scope: Scope) -> str:
    """Retrieve or initialize the request ID in ASGI scope state."""
    state = scope.setdefault("state", {})
    request_id = state.get("request_id")
    if isinstance(request_id, str) and request_id:
        return request_id
    request_id = _generate_request_id()
    state["request_id"] = request_id
    return request_id


def _get_request_id(request: Request) -> str:
    """Retrieve or initialize the request ID for a FastAPI Request."""
    return _get_scope_request_id(request.scope)


def _build_error_response(
    request_id: str,
    status_code: int,
    code: ErrorCode,
    message: str,
    retryable: bool,
    retry_after_seconds: int | None = None,
    details: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Build a unified ErrorResponse JSONResponse."""
    payload = ErrorResponse(
        request_id=request_id,
        error=ErrorDetail(
            code=code,
            message=message,
            retryable=retryable,
            retry_after_seconds=retry_after_seconds,
            details=details or {},
        ),
    )
    response_headers = dict(headers) if headers else {}
    if retry_after_seconds is not None:
        response_headers["Retry-After"] = str(retry_after_seconds)
    return JSONResponse(
        status_code=status_code,
        content=payload.model_dump(mode="json"),
        headers=response_headers or None,
    )


def _sanitize_validation_errors(errors: Sequence[Any]) -> list[dict[str, Any]]:
    """Convert Pydantic/FastAPI validation errors into safe JSON-serializable summaries."""
    sanitized: list[dict[str, Any]] = []
    for err in errors:
        sanitized.append(
            {
                "loc": [str(part) for part in err.get("loc", ())],
                "msg": str(err.get("msg", "Invalid value")),
                "type": str(err.get("type", "validation_error")),
            }
        )
    return sanitized


class BodySizeLimitMiddleware:
    """ASGI middleware enforcing maximum HTTP request body size with buffered replay."""

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = str(scope.get("method", "")).upper()
        if method not in BODY_GUARDED_METHODS:
            await self.app(scope, receive, send)
            return

        if self._content_length_exceeds_limit(scope):
            await self._send_too_large(scope, receive, send)
            return

        chunks: list[bytes] = []
        total_bytes = 0
        while True:
            message = await receive()
            msg_type = message.get("type")
            if msg_type == "http.disconnect":
                return
            if msg_type != "http.request":
                continue

            chunk = message.get("body", b"")
            if chunk:
                total_bytes += len(chunk)
                if total_bytes > self.max_bytes:
                    await self._send_too_large(scope, receive, send)
                    return
                chunks.append(chunk)

            if not message.get("more_body", False):
                break

        buffered_body = b"".join(chunks)
        body_replayed = False

        async def replay_receive() -> Message:
            nonlocal body_replayed
            if not body_replayed:
                body_replayed = True
                return {"type": "http.request", "body": buffered_body, "more_body": False}
            return await receive()

        await self.app(scope, replay_receive, send)

    def _content_length_exceeds_limit(self, scope: Scope) -> bool:
        raw_value = Headers(scope=scope).get("content-length")
        if raw_value is None:
            return False
        try:
            return int(raw_value) > self.max_bytes
        except ValueError:
            return False

    async def _send_too_large(self, scope: Scope, receive: Receive, send: Send) -> None:
        response = _build_error_response(
            request_id=_get_scope_request_id(scope),
            status_code=422,
            code=ErrorCode.REQUEST_BODY_TOO_LARGE,
            message=f"Request body exceeds maximum allowed size of {self.max_bytes} bytes.",
            retryable=False,
            details={"max_bytes": self.max_bytes},
        )
        await response(scope, receive, send)


def _classify_validation_error(request: Request, errors: Sequence[Any]) -> tuple[ErrorCode, str]:
    """Map Pydantic/FastAPI validation errors to contract-specific 422 error codes."""
    for err in errors:
        err_type = str(err.get("type", ""))
        if err_type == "json_invalid" or err_type.startswith("json_"):
            return ErrorCode.INVALID_JSON, "Request body must be valid JSON."

    for err in errors:
        msg = str(err.get("msg", ""))
        if "non-whitespace character" in msg:
            return ErrorCode.INPUT_EMPTY, "Input text must contain at least 1 non-whitespace character."
        if "Unicode code points" in msg or "must not exceed" in msg:
            return ErrorCode.INPUT_TOO_LARGE, "Input text exceeds maximum allowed length."

    if request.url.path == "/api/analyze/retry-audit":
        for err in errors:
            loc = [str(part) for part in err.get("loc", ())]
            if "retry_snapshot" in loc:
                return ErrorCode.INVALID_RETRY_SNAPSHOT, "Retry snapshot payload is invalid."

    return ErrorCode.VALIDATION_ERROR, "Request validation failed."


def _register_exception_handlers(app: FastAPI) -> None:
    """Register unified ErrorResponse handlers for validation, service, HTTP, and unexpected errors."""

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        errors = exc.errors()
        code, message = _classify_validation_error(request, errors)
        return _build_error_response(
            request_id=_get_request_id(request),
            status_code=422,
            code=code,
            message=message,
            retryable=False,
            details={"errors": _sanitize_validation_errors(errors)},
        )

    @app.exception_handler(GeminiServiceError)
    async def handle_gemini_error(
        request: Request,
        exc: GeminiServiceError,
    ) -> JSONResponse:
        return _build_error_response(
            request_id=_get_request_id(request),
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            retryable=exc.retryable,
            retry_after_seconds=exc.retry_after_seconds,
            details={},
        )

    @app.exception_handler(SnapshotSecurityError)
    async def handle_snapshot_security_error(
        request: Request,
        exc: SnapshotSecurityError,
    ) -> JSONResponse:
        return _build_error_response(
            request_id=_get_request_id(request),
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            retryable=exc.retryable,
            retry_after_seconds=exc.retry_after_seconds,
            details={},
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        if exc.status_code >= 500:
            code = ErrorCode.INTERNAL_ERROR
            retryable = True
        elif exc.status_code == 429:
            code = ErrorCode.LLM_RATE_LIMIT
            retryable = True
        else:
            code = ErrorCode.VALIDATION_ERROR
            retryable = False

        message = exc.detail if isinstance(exc.detail, str) and exc.detail.strip() else "Request failed."
        return _build_error_response(
            request_id=_get_request_id(request),
            status_code=exc.status_code,
            code=code,
            message=message,
            retryable=retryable,
            details={"status_code": exc.status_code},
            headers=dict(exc.headers) if exc.headers else None,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(
        request: Request,
        _exc: Exception,
    ) -> JSONResponse:
        return _build_error_response(
            request_id=_get_request_id(request),
            status_code=500,
            code=ErrorCode.INTERNAL_ERROR,
            message="An unexpected internal error occurred.",
            retryable=True,
        )


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the BriefReady FastAPI application."""
    resolved_settings = settings if settings is not None else get_settings()

    application = FastAPI(title="BriefReady API", version="0.1.0")
    application.state.settings = resolved_settings
    application.state.retry_rate_limiter = RetryRateLimiter(
        max_attempts=resolved_settings.retry_max_attempts_per_snapshot,
        window_seconds=resolved_settings.retry_rate_limit_window_seconds,
    )
    client_ip_resolver = TrustedClientIPResolver(resolved_settings.trusted_proxy_cidrs_list)
    analyze_rate_limiter = BoundedSlidingWindowRateLimiter(
        max_requests=resolved_settings.analyze_rate_limit_max_requests,
        window_seconds=resolved_settings.analyze_rate_limit_window_seconds,
        max_keys=resolved_settings.analyze_rate_limit_max_keys,
    )
    application.state.client_ip_resolver = client_ip_resolver
    application.state.analyze_rate_limiter = analyze_rate_limiter
    application.state.analyze_rate_limit_enabled = resolved_settings.analyze_rate_limit_enabled

    _register_exception_handlers(application)

    # Body guard wraps routes; rate limiter stops abuse before body buffering; CORS wraps outermost.
    application.add_middleware(
        BodySizeLimitMiddleware,
        max_bytes=resolved_settings.max_request_body_bytes,
    )
    application.add_middleware(
        AnalyzeRateLimitMiddleware,
        limiter=analyze_rate_limiter,
        ip_resolver=client_ip_resolver,
        enabled=resolved_settings.analyze_rate_limit_enabled,
        request_id_getter=_get_scope_request_id,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.allowed_origins_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type"],
        expose_headers=[
            "Retry-After",
            "RateLimit-Limit",
            "RateLimit-Remaining",
            "RateLimit-Reset",
        ],
    )

    application.include_router(health_router)
    application.include_router(analyze_router)
    return application


def __getattr__(name: str) -> Any:
    """Provide module-level `app` on attribute access while allowing safe test imports."""
    if name == "app":
        return create_app()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
