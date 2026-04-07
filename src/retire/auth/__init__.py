"""
Authentication and Authorization Module

Provides flexible authentication supporting:
- JWT with local user accounts
- OAuth (Google) integration
- API key authentication for programmatic access
- Multi-user support with per-user scenarios

Architecture supports:
- Local deployment (single user, optional auth)
- Home server (multi-user, local auth)
- Cloud deployment (full auth with OAuth)
"""

from .models import User, UserCreate, UserLogin, Token, TokenData
from .service import AuthService, get_auth_service
from .dependencies import (
    get_current_user,
    get_current_user_optional,
    get_current_active_user,
    require_auth,
)
from .config import AuthConfig, get_auth_config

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
