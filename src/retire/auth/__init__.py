"""
Authentication and Authorization Module

Provides flexible authentication supporting:
- JWT with local user accounts (HS256)
- Better Auth JWKS verification (primary auth via Next.js frontend)
- Multi-user support with per-user scenarios

Architecture supports:
- Local deployment (single user, optional auth)
- Home server (multi-user, Better Auth)
- Cloud deployment (full auth with Better Auth)
"""

from .config import AuthConfig, get_auth_config
from .dependencies import (
    get_current_active_user,
    get_current_user,
    get_current_user_optional,
    require_auth,
)
from .models import Token, TokenData, User, UserCreate, UserLogin
from .service import AuthService, get_auth_service

__all__ = [
    # Models
    "User",
    "UserCreate",
    "UserLogin",
    "Token",
    "TokenData",
    # Service
    "AuthService",
    "get_auth_service",
    # Dependencies
    "get_current_user",
    "get_current_user_optional",
    "get_current_active_user",
    "require_auth",
    # Config
    "AuthConfig",
    "get_auth_config",
]
