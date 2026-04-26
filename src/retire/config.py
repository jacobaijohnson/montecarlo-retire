"""Application configuration."""

import secrets
from enum import Enum
from pathlib import Path
from typing import Optional

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings


class Environment(str, Enum):
    """Application environment."""

    DEVELOPMENT = "development"
    PRODUCTION = "production"
    TESTING = "testing"


class AuthMode(str, Enum):
    """Authentication mode."""

    LOCAL = "local"  # No auth required (personal use)
    OPTIONAL = "optional"  # Auth available but not required
    REQUIRED = "required"  # Full auth required (multi-user)


class Settings(BaseSettings):
    """Application settings loaded from environment."""

    # Core settings
    app_name: str = "Monte Carlo Retire"
    env: Environment = Environment.DEVELOPMENT
    debug: bool = False
    host: str = "127.0.0.1"
    port: int = 8000

    # Database - supports PostgreSQL (production) and SQLite (self-hosted)
    # Set RETIRE_DATABASE_URL env var to configure.
    # PostgreSQL: "postgresql+asyncpg://user:pass@host:5432/retire"
    # SQLite: "sqlite+aiosqlite:///path/to/db.sqlite" (default for LSIO)
    database_url: str = "sqlite+aiosqlite:////config/db/retire.db"

    # Database connection pool settings (configurable via environment)
    db_pool_size: int = 20
    db_pool_max_overflow: int = 30
    db_pool_timeout: int = 30
    db_pool_recycle: int = 1800

    # PgBouncer URL (optional) - set to route app connections through PgBouncer
    # Use direct database_url for migrations/admin; pgbouncer_url for app traffic.
    # Example: postgresql+asyncpg://user:pass@localhost:6432/retire
    pgbouncer_url: Optional[str] = None

    # Legacy SQLite path (for migration reference only)
    legacy_db_path: Path = Path.home() / ".retire" / "retire.db"

    # Authentication settings
    auth_mode: AuthMode = AuthMode.OPTIONAL

    # JWT secret key configuration.
    # REQUIRED in production — must be set via RETIRE_AUTH_SECRET_KEY env var.
    # In dev/testing, a stable random key is generated once at startup (tokens
    # still won't survive a restart, but at least they're consistent within a
    # single process lifetime). Never auto-generate in production.
    auth_secret_key: Optional[str] = None
    access_token_expire_minutes: int = 60 * 24  # 24 hours
    refresh_token_expire_days: int = 30

    # Better Auth / JWKS configuration
    # URL of the Next.js frontend where Better Auth is running
    # FastAPI fetches JWKS public keys from this URL to verify JWTs
    frontend_url: str = "http://localhost:3000"
    # Enable JWKS-based token verification (Better Auth JWT bridge)
    # When True, FastAPI verifies tokens via JWKS in addition to local HS256 JWTs
    jwks_enabled: bool = True
    # Allow JWKS endpoints on private/internal IPs (dev only)
    allow_internal_jwks: bool = False
    # Allow JWKS over plain HTTP instead of HTTPS (dev only)
    allow_insecure_jwks: bool = False

    # CORS - security critical
    # In production, set RETIRE_CORS_ORIGINS to your actual domains
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:8000,http://127.0.0.1:8000"

    # Simulation settings
    default_random_seed: int = 42  # Default seed for reproducible simulations
    simulation_max_workers: int = 4  # Max concurrent simulation workers

    # Rate limiting settings
    rate_limit_enabled: bool = True
    rate_limit_login_attempts: int = 5  # Per minute
    rate_limit_register_attempts: int = 3  # Per minute
    rate_limit_api_requests: int = 100  # Per minute for general API
    rate_limit_window_seconds: int = 60  # Sliding window size (used for TTLCache TTL)

    # Trusted proxy allowlist for X-Forwarded-For resolution.
    # Only IPs listed here may set X-Forwarded-For headers that are trusted.
    # Leave empty (default) to always use request.client.host directly.
    # Example: RETIRE_TRUSTED_PROXIES='["10.0.0.1","10.0.0.2"]'
    trusted_proxies: list[str] = []

    model_config = {"env_prefix": "RETIRE_"}

    @model_validator(mode="after")
    def _validate_auth_secret_key(self) -> "Settings":
        """Validate auth_secret_key based on environment.

        Production: RETIRE_AUTH_SECRET_KEY must be explicitly set — refuse to
        start with an auto-generated secret because every restart would
        invalidate all outstanding JWTs and user sessions.

        Dev/testing: generate a stable random key once so tokens remain valid
        for the lifetime of this process.
        """
        if self.auth_secret_key:
            return self

        if self.env == Environment.PRODUCTION:
            raise ValueError(
                "AUTH_SECRET_KEY must be explicitly set in production. "
                "Auto-generated keys invalidate all JWTs on restart. "
                'Generate one with: python -c "import secrets; print(secrets.token_urlsafe(32))"'
            )

        # Non-production: generate a stable key once at startup
        object.__setattr__(self, "auth_secret_key", secrets.token_urlsafe(32))
        object.__setattr__(self, "_auth_secret_key_auto_generated", True)
        return self

    @property
    def auth_secret_key_is_auto_generated(self) -> bool:
        """Check if auth secret key was auto-generated (not set in environment)."""
        return getattr(self, "_auth_secret_key_auto_generated", False)

    @property
    def cors_origins_list(self) -> list[str]:
        """Get CORS origins as a list."""
        if not self.cors_origins:
            # Production with no CORS set = restrictive
            return (
                []
                if self.env == Environment.PRODUCTION
                else [
                    "http://localhost:3000",
                    "http://127.0.0.1:3000",
                ]
            )
        return [
            origin.strip() for origin in self.cors_origins.split(",") if origin.strip()
        ]

    @property
    def is_production(self) -> bool:
        """Check if running in production."""
        return self.env == Environment.PRODUCTION

    @field_validator("database_url")
    @classmethod
    def _validate_database_url_no_hardcoded_creds(cls, v: str) -> str:
        """Reject database URLs that still contain the old hardcoded credentials."""
        if "retire_secure_pw" in v:
            raise ValueError(
                "database_url contains hardcoded credentials. "
                "Set RETIRE_DATABASE_URL with proper credentials via environment variables."
            )
        return v

    def validate_production(self) -> list[str]:
        """Validate settings for production deployment."""
        warnings = []

        if self.is_production:
            if self.debug:
                warnings.append("DEBUG is enabled in production!")
            if self.auth_mode == AuthMode.LOCAL:
                warnings.append("AUTH_MODE is LOCAL in production - security risk!")
            if "localhost" in self.database_url:
                warnings.append("DATABASE_URL points to localhost in production")
            if not self.cors_origins:
                warnings.append(
                    "CORS_ORIGINS not set - API will reject all cross-origin requests"
                )
            if self.database_url == "postgresql+asyncpg://localhost:5432/retire":
                warnings.append(
                    "DATABASE_URL appears to be the placeholder default - set proper credentials"
                )
            if self.database_url.startswith("sqlite") and self.is_production:
                warnings.append(
                    "SQLite is not recommended for high-traffic production deployments"
                )

        return warnings


settings = Settings()

# Log warnings on startup
_warnings = settings.validate_production()
if _warnings:
    import logging

    logger = logging.getLogger(__name__)
    for w in _warnings:
        logger.warning(f"Configuration warning: {w}")
