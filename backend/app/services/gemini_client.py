"""Stateless Google Gemini SDK client with bounded retries and normalized errors."""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Callable, Literal, Optional, TypeVar

import httpx
from google import genai
from google.genai import errors as genai_errors, types
from pydantic import BaseModel, ValidationError

from app.config import Settings
from app.schemas.errors import ErrorCode

T = TypeVar("T", bound=BaseModel)

MAX_ALLOWED_ATTEMPTS = 2
DEFAULT_RETRY_DELAY_SECONDS = 0.25
MAX_RETRY_DELAY_SECONDS = 1.0

logger = logging.getLogger("briefready.gemini")
_SAFE_STATUS_TOKEN_RE = re.compile(r"^[A-Z][A-Z0-9_]{1,40}$")
GeminiCallStage = Literal["call1", "call2", "unknown"]

_GEMINI_STRIPPED_SCHEMA_KEYS: frozenset[str] = frozenset(
    {
        "additionalProperties",
        "minItems",
        "maxItems",
        "minLength",
        "maxLength",
        "pattern",
        "format",
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "multipleOf",
        "title",
        "description",
        "default",
    }
)


def _sanitize_json_schema_node(node: Any) -> Any:
    """Recursively strip heavy/unsupported schema keywords for Gemini FSM serving."""
    if isinstance(node, list):
        return [_sanitize_json_schema_node(item) for item in node]
    if isinstance(node, dict):
        sanitized: dict[str, Any] = {}
        for key, value in node.items():
            if key in _GEMINI_STRIPPED_SCHEMA_KEYS:
                continue
            if key == "const":
                sanitized["enum"] = [value]
                continue
            sanitized[key] = _sanitize_json_schema_node(value)
        return sanitized
    return node


def build_gemini_compatible_json_schema(schema_model: type[BaseModel]) -> dict[str, Any]:
    """Build a Gemini-compatible JSON Schema while preserving Pydantic as the strict validator."""
    raw_schema = schema_model.model_json_schema()
    sanitized = _sanitize_json_schema_node(raw_schema)
    if not isinstance(sanitized, dict):
        raise ValueError("Sanitized JSON schema must be a JSON object.")
    return sanitized


def _is_schema_constraint_error(exc: Exception) -> bool:
    """Return True if an HTTP 400 provider error indicates constrained-schema rejection."""
    if _extract_status_code(exc) != 400:
        return False
    lowered = str(exc).lower()
    return any(
        token in lowered
        for token in (
            "response_schema",
            "response_json_schema",
            "additional_properties",
            "too many states",
            "constraint",
            "schema",
        )
    )


class GeminiServiceError(Exception):
    """Normalized, secret-safe error raised by GeminiClient."""

    def __init__(
        self,
        *,
        code: ErrorCode,
        status_code: int,
        message: str,
        retryable: bool = True,
        retry_after_seconds: Optional[int] = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code
        self.message = message
        self.retryable = retryable
        self.retry_after_seconds = retry_after_seconds


def _extract_status_code(exc: Exception) -> Optional[int]:
    """Extract an integer HTTP status code from a real or mocked provider error."""
    for attr in ("code", "status_code"):
        val = getattr(exc, attr, None)
        if isinstance(val, int) and not isinstance(val, bool):
            return val
    return None


def _safe_upstream_status_category(
    exc: Exception,
    *,
    upstream_http_status: Optional[int],
    schema_constraint_rejected: bool = False,
) -> str:
    """Return a bounded, secret-safe status category without reading raw exception messages."""
    if schema_constraint_rejected:
        return "SCHEMA_CONSTRAINT_REJECTED"

    raw_status = getattr(exc, "status", None)
    if isinstance(raw_status, str):
        candidate = raw_status.strip()
        if _SAFE_STATUS_TOKEN_RE.fullmatch(candidate):
            return candidate

    status_map = {
        400: "INVALID_ARGUMENT",
        401: "UNAUTHENTICATED",
        403: "PERMISSION_DENIED",
        404: "NOT_FOUND",
        408: "DEADLINE_EXCEEDED",
        429: "RESOURCE_EXHAUSTED",
        500: "INTERNAL",
        502: "BAD_GATEWAY",
        503: "UNAVAILABLE",
        504: "DEADLINE_EXCEEDED",
    }
    if upstream_http_status in status_map:
        return status_map[upstream_http_status]
    if upstream_http_status is not None:
        if 400 <= upstream_http_status < 500:
            return "HTTP_4XX"
        if 500 <= upstream_http_status < 600:
            return "HTTP_5XX"

    if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
        return "DEADLINE_EXCEEDED"
    if isinstance(exc, (httpx.HTTPError, OSError)):
        return "NETWORK_ERROR"
    if isinstance(exc, (ValidationError, json.JSONDecodeError, ValueError, TypeError)):
        return "INVALID_STRUCTURED_RESPONSE"
    return "UNKNOWN_ERROR"


def _emit_gemini_failure_log(
    *,
    request_id: Optional[str],
    stage: GeminiCallStage,
    model: str,
    exception_class: str,
    upstream_http_status: Optional[int],
    upstream_status_category: str,
    retry_attempt: int,
    retryable: bool,
    duration_ms: int,
) -> None:
    """Emit a safe, structured `gemini_request_failed` server log without risking request crashes."""
    payload = {
        "event": "gemini_request_failed",
        "request_id": request_id,
        "stage": stage,
        "model": model,
        "exception_class": exception_class,
        "upstream_http_status": upstream_http_status,
        "upstream_status_category": upstream_status_category,
        "retry_attempt": retry_attempt,
        "retryable": retryable,
        "duration_ms": duration_ms,
    }
    try:
        logger.warning(json.dumps(payload, sort_keys=True, separators=(",", ":")))
    except Exception:
        # Logging failures must never obscure or crash API error handling.
        pass


def _extract_retry_after_seconds(exc: Exception) -> Optional[int]:
    """Safely parse Retry-After header from an APIError response if present."""
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    if headers is None or not hasattr(headers, "get"):
        return None
    raw_value = headers.get("retry-after") or headers.get("Retry-After")
    if raw_value is None:
        return None
    try:
        parsed = int(float(str(raw_value).strip()))
    except (TypeError, ValueError):
        return None
    return max(0, parsed)


def _map_api_error(exc: Exception) -> tuple[GeminiServiceError, bool]:
    """Map google-genai APIError (or status-bearing provider error) and retry flag."""
    status_code = _extract_status_code(exc)
    if status_code == 429:
        return (
            GeminiServiceError(
                code=ErrorCode.LLM_RATE_LIMIT,
                status_code=429,
                message="The analysis service is temporarily busy. Please retry shortly.",
                retryable=True,
                retry_after_seconds=_extract_retry_after_seconds(exc),
            ),
            True,
        )
    if status_code in (408, 504):
        return (
            GeminiServiceError(
                code=ErrorCode.LLM_TIMEOUT,
                status_code=504,
                message="The analysis service timed out. Please retry.",
                retryable=True,
            ),
            True,
        )
    if isinstance(status_code, int) and 500 <= status_code < 600:
        return (
            GeminiServiceError(
                code=ErrorCode.LLM_UNAVAILABLE,
                status_code=503,
                message="The analysis service is temporarily unavailable. Please retry.",
                retryable=True,
            ),
            True,
        )
    return (
        GeminiServiceError(
            code=ErrorCode.LLM_UNAVAILABLE,
            status_code=503,
            message="The analysis service request could not be completed.",
            retryable=False,
        ),
        False,
    )


def _validate_structured_response(response: Any, response_schema: type[T]) -> T:
    """Validate a Gemini GenerateContentResponse strictly against `response_schema`."""
    raw_text = getattr(response, "text", None)
    if isinstance(raw_text, str) and raw_text.strip():
        return response_schema.model_validate_json(raw_text)

    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, BaseModel):
        return response_schema.model_validate(parsed.model_dump())
    if isinstance(parsed, dict):
        return response_schema.model_validate(parsed)

    raise ValueError("Gemini response contained neither structured JSON text nor parsed payload.")


class GeminiClient:
    """Thin wrapper over the official `google-genai` SDK with strict schema validation."""

    def __init__(
        self,
        settings: Settings,
        sdk_client: Any = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        max_attempts: int = MAX_ALLOWED_ATTEMPTS,
    ) -> None:
        if max_attempts < 1 or max_attempts > MAX_ALLOWED_ATTEMPTS:
            raise ValueError(f"max_attempts must be between 1 and {MAX_ALLOWED_ATTEMPTS}.")
        self._settings = settings
        self._sdk_client = sdk_client
        self._sleep_fn = sleep_fn
        self._max_attempts = max_attempts

    def generate_structured(
        self,
        system_instruction: str,
        user_content: str,
        response_schema: type[T],
        model_id: Optional[str] = None,
        *,
        stage: GeminiCallStage = "unknown",
        request_id: Optional[str] = None,
    ) -> tuple[T, int]:
        """Generate and validate a structured Pydantic model from Gemini with bounded retry."""
        api_key = (self._settings.gemini_api_key or "").strip()
        resolved_model = (
            model_id if model_id is not None else (self._settings.gemini_call1_model or "")
        ).strip()
        if not api_key or not resolved_model:
            _emit_gemini_failure_log(
                request_id=request_id,
                stage=stage,
                model=resolved_model,
                exception_class="ConfigurationError",
                upstream_http_status=None,
                upstream_status_category="MISCONFIGURED",
                retry_attempt=0,
                retryable=False,
                duration_ms=0,
            )
            raise GeminiServiceError(
                code=ErrorCode.LLM_UNAVAILABLE,
                status_code=503,
                message="Gemini analysis service is not configured.",
                retryable=False,
            )

        timeout_ms = max(1, int(round(self._settings.gemini_timeout_seconds * 1000)))
        http_options = types.HttpOptions(timeout=timeout_ms)
        sanitized_json_schema = build_gemini_compatible_json_schema(response_schema)
        use_json_schema = True
        client = (
            self._sdk_client
            if self._sdk_client is not None
            else genai.Client(api_key=api_key, http_options=http_options)
        )

        started_at = time.monotonic()
        last_error: Optional[GeminiServiceError] = None

        for attempt in range(1, self._max_attempts + 1):
            attempt_started_at = time.monotonic()
            should_retry = False
            config_kwargs: dict[str, Any] = {
                "system_instruction": system_instruction,
                "response_mime_type": "application/json",
                "temperature": 0.1,
                "http_options": http_options,
            }
            if use_json_schema:
                config_kwargs["response_json_schema"] = sanitized_json_schema
            config = types.GenerateContentConfig(**config_kwargs)

            failed_exc: Optional[Exception] = None
            schema_constraint_rejected = False
            try:
                response = client.models.generate_content(
                    model=resolved_model,
                    contents=user_content,
                    config=config,
                )
            except genai_errors.APIError as exc:
                failed_exc = exc
                if use_json_schema and _is_schema_constraint_error(exc):
                    use_json_schema = False
                    schema_constraint_rejected = True
                    last_error = GeminiServiceError(
                        code=ErrorCode.LLM_INVALID_OUTPUT,
                        status_code=502,
                        message="The analysis service rejected the structured schema constraint. Please retry.",
                        retryable=True,
                    )
                    should_retry = True
                else:
                    last_error, should_retry = _map_api_error(exc)
            except (TimeoutError, httpx.TimeoutException) as exc:
                failed_exc = exc
                last_error = GeminiServiceError(
                    code=ErrorCode.LLM_TIMEOUT,
                    status_code=504,
                    message="The analysis service timed out. Please retry.",
                    retryable=True,
                )
                should_retry = True
            except (httpx.HTTPError, OSError) as exc:
                failed_exc = exc
                last_error = GeminiServiceError(
                    code=ErrorCode.LLM_UNAVAILABLE,
                    status_code=503,
                    message="The analysis service is temporarily unavailable. Please retry.",
                    retryable=True,
                )
                should_retry = True
            except (ValidationError, json.JSONDecodeError) as exc:
                failed_exc = exc
                last_error = GeminiServiceError(
                    code=ErrorCode.LLM_INVALID_OUTPUT,
                    status_code=502,
                    message="The analysis service returned malformed structured output. Please retry.",
                    retryable=True,
                )
                should_retry = True
            except Exception as exc:
                failed_exc = exc
                if use_json_schema and _is_schema_constraint_error(exc):
                    use_json_schema = False
                    schema_constraint_rejected = True
                    last_error = GeminiServiceError(
                        code=ErrorCode.LLM_INVALID_OUTPUT,
                        status_code=502,
                        message="The analysis service rejected the structured schema constraint. Please retry.",
                        retryable=True,
                    )
                    should_retry = True
                elif _extract_status_code(exc) is not None:
                    last_error, should_retry = _map_api_error(exc)
                else:
                    last_error = GeminiServiceError(
                        code=ErrorCode.LLM_UNAVAILABLE,
                        status_code=503,
                        message="The analysis service encountered an unexpected error. Please retry.",
                        retryable=True,
                    )
                    should_retry = False
            else:
                try:
                    validated = _validate_structured_response(response, response_schema)
                    latency_ms = max(0, int(round((time.monotonic() - started_at) * 1000)))
                    return validated, latency_ms
                except (ValidationError, json.JSONDecodeError, ValueError, TypeError) as exc:
                    failed_exc = exc
                    last_error = GeminiServiceError(
                        code=ErrorCode.LLM_INVALID_OUTPUT,
                        status_code=502,
                        message="The analysis service returned malformed structured output. Please retry.",
                        retryable=True,
                    )
                    should_retry = True

            if failed_exc is not None and last_error is not None:
                upstream_status = _extract_status_code(failed_exc)
                _emit_gemini_failure_log(
                    request_id=request_id,
                    stage=stage,
                    model=resolved_model,
                    exception_class=type(failed_exc).__name__,
                    upstream_http_status=upstream_status,
                    upstream_status_category=_safe_upstream_status_category(
                        failed_exc,
                        upstream_http_status=upstream_status,
                        schema_constraint_rejected=schema_constraint_rejected,
                    ),
                    retry_attempt=attempt,
                    retryable=last_error.retryable,
                    duration_ms=max(0, int(round((time.monotonic() - attempt_started_at) * 1000))),
                )

            if not should_retry or attempt >= self._max_attempts:
                break

            delay_seconds = (
                DEFAULT_RETRY_DELAY_SECONDS
                if last_error.retry_after_seconds is None
                else min(float(last_error.retry_after_seconds), MAX_RETRY_DELAY_SECONDS)
            )
            self._sleep_fn(delay_seconds)

        assert last_error is not None
        raise last_error
