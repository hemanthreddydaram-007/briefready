"""Application configuration for the BriefReady backend."""

from functools import lru_cache
import ipaddress
from typing import Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_ALLOWED_ORIGINS = "http://localhost:3000,http://127.0.0.1:3000"
DEFAULT_MAX_REQUEST_BODY_BYTES = 262144
DEFAULT_RETRY_SNAPSHOT_TTL_SECONDS = 900
DEFAULT_RETRY_MAX_ATTEMPTS_PER_SNAPSHOT = 5
DEFAULT_RETRY_RATE_LIMIT_WINDOW_SECONDS = 900
DEFAULT_GEMINI_TIMEOUT_SECONDS = 25.0
DEFAULT_ANALYZE_RATE_LIMIT_ENABLED = True
DEFAULT_ANALYZE_RATE_LIMIT_MAX_REQUESTS = 10
DEFAULT_ANALYZE_RATE_LIMIT_WINDOW_SECONDS = 60
DEFAULT_ANALYZE_RATE_LIMIT_MAX_KEYS = 10000
# Loopback, private/CGNAT reverse-proxy hops (Render internal proxies), and Cloudflare edge ranges.
DEFAULT_TRUSTED_PROXY_CIDRS = ",".join(
    [
        "127.0.0.0/8",
        "::1/128",
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "100.64.0.0/10",
        "fc00::/7",
        "fe80::/10",
        # Cloudflare IPv4 ranges (https://www.cloudflare.com/ips-v4)
        "173.245.48.0/20",
        "103.21.244.0/22",
        "103.22.200.0/22",
        "103.31.4.0/22",
        "141.101.64.0/18",
        "108.162.192.0/18",
        "190.93.240.0/20",
        "188.114.96.0/20",
        "197.234.240.0/22",
        "198.41.128.0/17",
        "162.158.0.0/15",
        "104.16.0.0/13",
        "104.24.0.0/14",
        "172.64.0.0/13",
        "131.0.72.0/22",
        # Cloudflare IPv6 ranges (https://www.cloudflare.com/ips-v6)
        "2400:cb00::/32",
        "2606:4700::/32",
        "2803:f800::/32",
        "2405:b500::/32",
        "2405:8100::/32",
        "2a06:98c0::/29",
        "2c0f:f248::/32",
    ]
)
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
    analyze_rate_limit_enabled: bool = Field(default=DEFAULT_ANALYZE_RATE_LIMIT_ENABLED)
    analyze_rate_limit_max_requests: int = Field(
        default=DEFAULT_ANALYZE_RATE_LIMIT_MAX_REQUESTS, gt=0
    )
    analyze_rate_limit_window_seconds: int = Field(
        default=DEFAULT_ANALYZE_RATE_LIMIT_WINDOW_SECONDS, gt=0
    )
    analyze_rate_limit_max_keys: int = Field(default=DEFAULT_ANALYZE_RATE_LIMIT_MAX_KEYS, gt=0)
    trusted_proxy_cidrs: str = Field(default=DEFAULT_TRUSTED_PROXY_CIDRS)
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

    @field_validator("trusted_proxy_cidrs")
    @classmethod
    def validate_trusted_proxy_cidrs(cls, value: str) -> str:
        """Validate comma-separated trusted proxy IP/CIDR entries at startup."""
        for raw_entry in value.split(","):
            entry = raw_entry.strip()
            if not entry:
                continue
            if entry == "*":
                raise ValueError("TRUSTED_PROXY_CIDRS must not use wildcard '*'.")
            ipaddress.ip_network(entry, strict=False)
        return value

    @property
    def allowed_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    @property
    def trusted_proxy_cidrs_list(self) -> list[str]:
        """Parse comma-separated trusted proxy CIDRs into a clean list."""
        return [entry.strip() for entry in self.trusted_proxy_cidrs.split(",") if entry.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings, failing closed if invalid."""
    return Settings()
