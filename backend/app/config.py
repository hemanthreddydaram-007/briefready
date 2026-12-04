"""Application configuration for the BriefReady backend."""

from functools import lru_cache
from typing import Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_ALLOWED_ORIGINS = "http://localhost:3000,http://127.0.0.1:3000"
DEFAULT_MAX_REQUEST_BODY_BYTES = 262144
DEFAULT_RETRY_SNAPSHOT_TTL_SECONDS = 900
DEFAULT_RETRY_MAX_ATTEMPTS_PER_SNAPSHOT = 5
DEFAULT_RETRY_RATE_LIMIT_WINDOW_SECONDS = 900
DEFAULT_GEMINI_TIMEOUT_SECONDS = 25.0
MIN_HMAC_SECRET_BYTES = 32


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables and optional .env file."""

    retry_snapshot_hmac_secret: str = Field(repr=False)
    retry_snapshot_ttl_seconds: int = Field(default=DEFAULT_RETRY_SNAPSHOT_TTL_SECONDS, gt=0)
    retry_max_attempts_per_snapshot: int = Field(
        default=DEFAULT_RETRY_MAX_ATTEMPTS_PER_SNAPSHOT, gt=0
    )
    retry_rate_limit_window_seconds: int = Field(
        default=DEFAULT_RETRY_RATE_LIMIT_WINDOW_SECONDS, gt=0
    )
    allowed_origins: str = Field(default=DEFAULT_ALLOWED_ORIGINS)
    max_request_body_bytes: int = Field(default=DEFAULT_MAX_REQUEST_BODY_BYTES, gt=0)
    gemini_api_key: Optional[str] = Field(default=None, repr=False)
    gemini_call1_model: Optional[str] = None
    gemini_call2_model: Optional[str] = None
    gemini_timeout_seconds: float = Field(default=DEFAULT_GEMINI_TIMEOUT_SECONDS, gt=0)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("retry_snapshot_hmac_secret")
    @classmethod
    def validate_hmac_secret(cls, value: str) -> str:
        """Fail closed unless the HMAC secret is non-blank and >= 32 UTF-8 bytes."""
        if not value or not value.strip():
            raise ValueError("RETRY_SNAPSHOT_HMAC_SECRET must be set and non-blank.")
        if len(value.encode("utf-8")) < MIN_HMAC_SECRET_BYTES:
            raise ValueError(
                f"RETRY_SNAPSHOT_HMAC_SECRET must be at least {MIN_HMAC_SECRET_BYTES} UTF-8 bytes."
            )
        return value

    @property
    def allowed_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings, failing closed if invalid."""
    return Settings()
