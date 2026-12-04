"""Unified HTTP error codes and response envelope for BriefReady."""

from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field


class ErrorCode(str, Enum):
    """Canonical error codes defined in M0 API Contract v2.0."""

    INPUT_EMPTY = "INPUT_EMPTY"
    INPUT_TOO_LARGE = "INPUT_TOO_LARGE"
    REQUEST_BODY_TOO_LARGE = "REQUEST_BODY_TOO_LARGE"
    INVALID_JSON = "INVALID_JSON"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    INVALID_RETRY_SNAPSHOT = "INVALID_RETRY_SNAPSHOT"
    SNAPSHOT_EXPIRED = "SNAPSHOT_EXPIRED"
    LLM_RATE_LIMIT = "LLM_RATE_LIMIT"
    LLM_TIMEOUT = "LLM_TIMEOUT"
    LLM_UNAVAILABLE = "LLM_UNAVAILABLE"
    LLM_INVALID_OUTPUT = "LLM_INVALID_OUTPUT"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class ErrorDetail(BaseModel):
    """Structured error payload safe for browser display."""

    model_config = ConfigDict(extra="forbid")

    code: ErrorCode
    message: str = Field(min_length=1)
    retryable: bool
    retry_after_seconds: Optional[int] = Field(default=None, ge=0)
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    """Unified error envelope returned on all 4xx/5xx responses."""

    model_config = ConfigDict(extra="forbid")

    request_id: str = Field(min_length=1)
    error: ErrorDetail
