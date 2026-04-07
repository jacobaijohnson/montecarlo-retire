"""
Authentication Configuration

Supports flexible deployment modes:
- LOCAL: No authentication required (single user, localhost only)
- OPTIONAL: Auth available but not required
- REQUIRED: Full authentication required (production)
"""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from enum import Enum
from functools import lru_cache
from typing import Optional


class AuthMode(str, Enum):
    """Authentication mode for the application."""

    LOCAL = "local"  # No auth, localhost only (development/personal use)
    OPTIONAL = "optional"  # Auth available but not required
    REQUIRED = "required"  # Full auth required (production/multi-user)


@dataclass
class AuthConfig:
    """Authentication configuration."""

    # Core settings
    mode: AuthMode = AuthMode.OPTIONAL

    # JWT settings
    secret_key: str = field(default_factory=lambda: os.getenv(
        "AUTH_SECRET_KEY",
        secrets.token_urlsafe(32)  # Generate if not provided
    ))
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24  # 24 hours
    refresh_token_expire_days: int = 30

    # OAuth settings (Google)
    google_client_id: Optional[str] = field(default_factory=lambda: os.getenv("GOOGLE_CLIENT_ID"))
    google_client_secret: Optional[str] = field(default_factory=lambda: os.getenv("GOOGLE_CLIENT_SECRET"))
    oauth_redirect_uri: str = field(default_factory=lambda: os.getenv(
        "OAUTH_REDIRECT_URI",
        "http://localhost:8000/auth/callback/google"
    ))

    # API key settings
    allow_api_keys: bool = True
    api_key_prefix: str = "rp_"  # retirement-planner prefix

    # Security settings
    password_min_length: int = 8
    max_login_attempts: int = 5
    lockout_duration_minutes: int = 15

    # CORS settings (security-critical)
    cors_origins: list[str] = field(default_factory=lambda: _get_cors_origins())

    # Session settings
    session_cookie_name: str = "retire_session"
    session_cookie_secure: bool = field(default_factory=lambda: os.getenv("ENV", "development") == "production")
    session_cookie_httponly: bool = True
    session_cookie_samesite: str = "lax"

    @property
    def oauth_enabled(self) -> bool:
        """Check if OAuth is properly configured."""
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def is_production(self) -> bool:
        """Check if running in production mode."""
        return os.getenv("ENV", "development") == "production"

    def validate(self) -> list[str]:
        """Validate configuration and return any warnings."""
        warnings = []

        if self.mode == AuthMode.REQUIRED:
            if self.secret_key == "development-secret-key-change-in-production":
                warnings.append("CRITICAL: Using default secret key in REQUIRED auth mode!")

            if not self.is_production and "localhost" not in str(self.cors_origins):
                warnings.append("Auth REQUIRED but not in production mode")

        if self.mode == AuthMode.LOCAL and self.is_production:
            warnings.append("WARNING: LOCAL auth mode in production environment!")

        return warnings


def _get_cors_origins() -> list[str]:
    """
    Get CORS origins from environment or use safe defaults.

    Security note: In production, this MUST be set explicitly via
    CORS_ORIGINS environment variable to prevent unauthorized access.
    """
    env_origins = os.getenv("CORS_ORIGINS", "")

    if env_origins:
        # Parse comma-separated origins from environment
        return [origin.strip() for origin in env_origins.split(",") if origin.strip()]

    # Safe defaults for development/local use
    env = os.getenv("ENV", "development")

    if env == "production":
        # In production with no CORS_ORIGINS set, be restrictive
        return []  # Will cause CORS errors - forces explicit configuration

    # Development/local defaults
    return [
        "http://localhost:8501",  # Streamlit default
        "http://127.0.0.1:8501",
        "http://localhost:8000",  # FastAPI default
        "http://127.0.0.1:8000",
        "http://localhost:3000",  # Common frontend dev port
    ]


@lru_cache()
def get_auth_config() -> AuthConfig:
    """
    Get cached authentication configuration.

    Configuration is loaded from environment variables:
    - AUTH_MODE: local, optional, required
    - AUTH_SECRET_KEY: JWT signing key (MUST set in production)
    - GOOGLE_CLIENT_ID: OAuth client ID
    - GOOGLE_CLIENT_SECRET: OAuth client secret
    - CORS_ORIGINS: Comma-separated allowed origins
    - ENV: development, production
    """
    mode_str = os.getenv("AUTH_MODE", "optional").lower()

    try:
        mode = AuthMode(mode_str)
    except ValueError:
        mode = AuthMode.OPTIONAL

    config = AuthConfig(mode=mode)

    # Log warnings during startup
    warnings = config.validate()
    if warnings:
        import logging
        logger = logging.getLogger(__name__)
        for warning in warnings:
            logger.warning(warning)

    return config
