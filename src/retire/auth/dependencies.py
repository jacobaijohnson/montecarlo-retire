"""
FastAPI Authentication Dependencies

Provides dependency injection functions for handling authentication
in API endpoints. Supports multiple authentication modes:
- LOCAL: No authentication required
- OPTIONAL: Auth available but not required
- REQUIRED: Full authentication required

Token verification supports two methods:
1. JWKS (Better Auth): Verifies JWTs signed by Better Auth using public keys
2. Local HS256: Verifies JWTs signed with the local auth secret (legacy/API)
3. API Keys: Validates static API keys (rp_* prefix)
"""

from __future__ import annotations

import logging
from typing import Annotated, Optional

from fastapi import Depends, HTTPException, Header, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials, OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from retire.config import settings, AuthMode
from retire.db.engine import get_db
from .service import get_auth_service, AuthService
from .models import User, UserRole

logger = logging.getLogger(__name__)

# Security schemes
http_bearer = HTTPBearer(auto_error=False)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


async def get_token_from_header(
    bearer: Optional[HTTPAuthorizationCredentials] = Depends(http_bearer),
    oauth_token: Optional[str] = Depends(oauth2_scheme),
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
) -> Optional[str]:
    """Extract authentication token from various sources."""
    if bearer and bearer.credentials:
        return bearer.credentials
    if oauth_token:
        return oauth_token
    if x_api_key:
        return x_api_key
    return None


async def _verify_jwt_token(
    token: str,
    auth_service: AuthService,
    db: AsyncSession,
) -> Optional[User]:
    """
    Verify a JWT token using JWKS (Better Auth) first, then fall back to local HS256.

    This dual verification allows:
    - Better Auth JWTs from the Next.js frontend (verified via JWKS)
    - Legacy local JWTs from direct API access (verified via HS256 secret)
    """
    # Try JWKS verification first (Better Auth tokens)
    if settings.jwks_enabled:
        try:
            from .jwks_verifier import get_jwks_verifier
            verifier = get_jwks_verifier()
            claims = await verifier.verify_token(token)
            if claims:
                # Better Auth JWT verified successfully
                user_id = claims.get("sub")
                email = claims.get("email")

                if user_id:
                    # Try to find user by Better Auth user ID
                    user_orm = await auth_service.get_user_by_id(db, user_id)
                    if user_orm and user_orm.is_active:
                        return User(
                            id=user_orm.id,
                            email=user_orm.email,
                            display_name=user_orm.display_name,
                            role=UserRole(user_orm.role),
                            provider=user_orm.provider,
                            is_active=user_orm.is_active,
                            is_verified=user_orm.is_verified,
                            created_at=user_orm.created_at,
                        )

                if email:
                    # Fall back to email lookup (Better Auth user may have different ID)
                    user_orm = await auth_service.get_user_by_email(db, email)
                    if user_orm and user_orm.is_active:
                        return User(
                            id=user_orm.id,
                            email=user_orm.email,
                            display_name=user_orm.display_name,
                            role=UserRole(user_orm.role),
                            provider=user_orm.provider,
                            is_active=user_orm.is_active,
                            is_verified=user_orm.is_verified,
                            created_at=user_orm.created_at,
                        )

                # If JWKS verified but user not in local DB, create a
                # synthetic user from the JWT claims (Better Auth is the
                # source of truth for user identity)
                if user_id and email:
                    return User(
                        id=user_id,
                        email=email,
                        display_name=claims.get("name", email.split("@")[0]),
                        role=UserRole.USER,
                        provider="better_auth",
                        is_active=True,
                        is_verified=True,
                        created_at=None,
                    )
        except RuntimeError:
            # JWKS verifier not initialized — skip JWKS verification
            logger.debug("JWKS verifier not initialized, falling back to local JWT")
        except Exception as e:
            logger.debug(f"JWKS verification failed: {e}, trying local JWT")

    # Fall back to local HS256 JWT verification
    token_data = auth_service.decode_token(token)
    if token_data is not None:
        user_orm = await auth_service.get_user_by_id(db, token_data.user_id)
        if user_orm and user_orm.is_active:
            return User(
                id=user_orm.id,
                email=user_orm.email,
                display_name=user_orm.display_name,
                role=UserRole(user_orm.role),
                provider=user_orm.provider,
                is_active=user_orm.is_active,
                is_verified=user_orm.is_verified,
                created_at=user_orm.created_at,
            )

    return None


async def get_current_user(
    token: Optional[str] = Depends(get_token_from_header),
    db: AsyncSession = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
) -> User:
    """
    Get the current authenticated user.

    Raises HTTPException 401 if:
    - No token provided (in REQUIRED mode)
    - Token is invalid or expired
    - User not found or inactive
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    # In LOCAL mode, return a mock user
    if settings.auth_mode == AuthMode.LOCAL:
        return User(
            id="local-user",
            email="local@retire-planner.app",
            display_name="Local User",
            role=UserRole.OWNER,
            provider="local",
            is_active=True,
            is_verified=True,
            created_at=None,
        )

    if token is None:
        raise credentials_exception

    # Check if it's an API key (starts with prefix)
    if token.startswith("rp_"):
        user_orm = await auth_service.validate_api_key(db, token)
        if user_orm is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired API key",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return User(
            id=user_orm.id,
            email=user_orm.email,
            display_name=user_orm.display_name,
            role=UserRole(user_orm.role),
            provider=user_orm.provider,
            is_active=user_orm.is_active,
            is_verified=user_orm.is_verified,
            created_at=user_orm.created_at,
        )

    # Verify JWT (JWKS first, then local HS256)
    user = await _verify_jwt_token(token, auth_service, db)
    if user is None:
        raise credentials_exception

    return user


async def get_current_user_optional(
    token: Optional[str] = Depends(get_token_from_header),
    db: AsyncSession = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
) -> Optional[User]:
    """
    Get the current user if authenticated, None otherwise.

    Use this for endpoints that work differently for authenticated
    vs unauthenticated users (e.g., showing user-specific data if logged in).
    """
    # In LOCAL mode, return a mock user
    if settings.auth_mode == AuthMode.LOCAL:
        return User(
            id="local-user",
            email="local@retire-planner.app",
            display_name="Local User",
            role=UserRole.OWNER,
            provider="local",
            is_active=True,
            is_verified=True,
            created_at=None,
        )

    if token is None:
        return None

    # Check if it's an API key
    if token.startswith("rp_"):
        user_orm = await auth_service.validate_api_key(db, token)
        if user_orm:
            return User(
                id=user_orm.id,
                email=user_orm.email,
                display_name=user_orm.display_name,
                role=UserRole(user_orm.role),
                provider=user_orm.provider,
                is_active=user_orm.is_active,
                is_verified=user_orm.is_verified,
                created_at=user_orm.created_at,
            )
        return None

    # Verify JWT (JWKS first, then local HS256)
    return await _verify_jwt_token(token, auth_service, db)


async def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """Get the current active user, raising an error if inactive."""
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled",
        )
    return current_user


def require_auth(
    required: bool = True,
) -> callable:
    """
    Dependency factory that respects auth mode settings.

    Usage:
        @router.get("/protected")
        async def protected_endpoint(user: User = Depends(require_auth())):
            ...
    """
    async def dependency(
        token: Optional[str] = Depends(get_token_from_header),
        db: AsyncSession = Depends(get_db),
        auth_service: AuthService = Depends(get_auth_service),
    ) -> Optional[User]:
        # In LOCAL mode, always return mock user regardless of required setting
        if settings.auth_mode == AuthMode.LOCAL:
            return User(
                id="local-user",
                email="local@retire-planner.app",
                display_name="Local User",
                role=UserRole.OWNER,
                provider="local",
                is_active=True,
                is_verified=True,
                created_at=None,
            )

        # In OPTIONAL mode, auth is only required if explicitly requested
        if settings.auth_mode == AuthMode.OPTIONAL and not required:
            if token is None:
                return None

        # In REQUIRED mode or when explicitly required, enforce auth
        if (settings.auth_mode == AuthMode.REQUIRED or required) and token is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if token is None:
            return None

        # Validate the token
        if token.startswith("rp_"):
            user_orm = await auth_service.validate_api_key(db, token)
            if user_orm is None or not user_orm.is_active:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or expired API key",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            return User(
                id=user_orm.id,
                email=user_orm.email,
                display_name=user_orm.display_name,
                role=UserRole(user_orm.role),
                provider=user_orm.provider,
                is_active=user_orm.is_active,
                is_verified=user_orm.is_verified,
                created_at=user_orm.created_at,
            )

        # Verify JWT (JWKS first, then local HS256)
        user = await _verify_jwt_token(token, auth_service, db)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired token",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return user

    return dependency


def require_role(
    *roles: UserRole,
) -> callable:
    """
    Dependency factory that requires the user to have one of the specified roles.

    Usage:
        @router.delete("/user/{user_id}")
        async def delete_user(
            user_id: str,
            admin: User = Depends(require_role(UserRole.ADMIN, UserRole.OWNER))
        ):
            ...
    """
    async def dependency(
        current_user: User = Depends(get_current_user),
    ) -> User:
        if current_user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required roles: {[r.value for r in roles]}",
            )
        return current_user

    return dependency


# Type aliases for cleaner endpoint signatures
CurrentUser = Annotated[User, Depends(get_current_user)]
OptionalUser = Annotated[Optional[User], Depends(get_current_user_optional)]
ActiveUser = Annotated[User, Depends(get_current_active_user)]
