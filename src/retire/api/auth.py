"""
Authentication API Routes

Provides endpoints for:
- User registration
- Login (local and OAuth)
- Token refresh
- Logout
- API key management
- User profile
"""

from __future__ import annotations

import logging
import secrets
from typing import Optional

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession

from retire.config import settings, AuthMode
from retire.db.engine import get_db
from retire.auth.service import get_auth_service, AuthService
from retire.auth.models import (
    User,
    UserCreate,
    UserLogin,
    Token,
    APIKeyCreate,
    APIKeyResponse,
    UserRole,
    AuthProvider,
)
from retire.auth.dependencies import (
    get_current_active_user,
    require_role,
)
from retire.api.rate_limit import rate_limit_login, rate_limit_register

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="",
    tags=["Authentication"],
    responses={
        401: {"description": "Unauthorized"},
        429: {"description": "Too many requests"},
    },
)


# Registration

@router.post("/register", response_model=User, status_code=status.HTTP_201_CREATED)
async def register(
    request: Request,
    user_create: UserCreate,
    db: AsyncSession = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
    _: None = Depends(rate_limit_register()),
) -> User:
    """
    Register a new user account.

    The first user to register becomes the instance owner with admin privileges.

    Password requirements:
    - Minimum 8 characters
    - At least one uppercase letter
    - At least one lowercase letter
    - At least one digit
    """
    if settings.auth_mode == AuthMode.LOCAL:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Registration disabled in LOCAL auth mode",
        )

    user = await auth_service.create_user(db, user_create)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User with this email already exists",
        )

    await db.commit()
    logger.info(f"New user registered: {user.email}")
    return user


# Login

@router.post("/login", response_model=Token)
async def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
    _: None = Depends(rate_limit_login()),
) -> Token:
    """
    Authenticate with email and password.

    Returns JWT access and refresh tokens.

    Account will be locked after 5 failed attempts for 15 minutes.
    """
    if settings.auth_mode == AuthMode.LOCAL:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Login disabled in LOCAL auth mode",
        )

    user = await auth_service.authenticate_user(db, form_data.username, form_data.password)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    tokens = await auth_service.create_tokens(db, user)
    await db.commit()

    logger.info(f"User logged in: {user.email}")
    return tokens


@router.post("/login/json", response_model=Token)
async def login_json(
    request: Request,
    credentials: UserLogin,
    db: AsyncSession = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
    _: None = Depends(rate_limit_login()),
) -> Token:
    """
    Authenticate with JSON body (alternative to form data).

    Useful for programmatic access from frontends.
    """
    if settings.auth_mode == AuthMode.LOCAL:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Login disabled in LOCAL auth mode",
        )

    user = await auth_service.authenticate_user(db, credentials.email, credentials.password)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    tokens = await auth_service.create_tokens(db, user)
    await db.commit()

    return tokens


# Token Refresh

@router.post("/refresh", response_model=Token)
async def refresh_token(
    refresh_token: str,
    db: AsyncSession = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
) -> Token:
    """
    Get a new access token using a refresh token.

    The refresh token remains valid until it expires or is revoked.
    """
    tokens = await auth_service.refresh_access_token(db, refresh_token)

    if tokens is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return tokens


# Logout

@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    refresh_token: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
    current_user: User = Depends(get_current_active_user),
) -> Response:
    """
    Logout the current user by revoking the refresh token.

    If refresh_token is provided, only that token is revoked.
    Client should also discard the access token.
    """
    if refresh_token:
        await auth_service.revoke_refresh_token(db, refresh_token)
        await db.commit()

    logger.info(f"User logged out: {current_user.email}")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# User Profile

@router.get("/me", response_model=User)
async def get_current_user_profile(
    current_user: User = Depends(get_current_active_user),
) -> User:
    """Get the current user's profile."""
    return current_user


@router.get("/status")
async def get_auth_status() -> dict:
    """
    Get authentication status and configuration.

    Useful for frontends to know whether to show login UI.
    """
    return {
        "auth_mode": settings.auth_mode.value,
        "oauth_enabled": settings.oauth_enabled,
        "registration_enabled": settings.auth_mode != AuthMode.LOCAL,
    }


# API Key Management

@router.post("/api-keys", response_model=APIKeyResponse, status_code=status.HTTP_201_CREATED)
async def create_api_key(
    key_create: APIKeyCreate,
    db: AsyncSession = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
    current_user: User = Depends(get_current_active_user),
) -> APIKeyResponse:
    """
    Create a new API key for programmatic access.

    The full key is only returned once at creation - store it securely!

    API keys can optionally expire after a specified number of days.
    """
    from retire.db.models import UserORM

    # Get the full user ORM object
    user_orm = await auth_service.get_user_by_id(db, current_user.id)
    if user_orm is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    api_key = await auth_service.create_api_key(db, user_orm, key_create)
    await db.commit()

    logger.info(f"API key created: {api_key.key_prefix} for user {current_user.email}")
    return api_key


@router.get("/api-keys")
async def list_api_keys(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> list[dict]:
    """
    List all API keys for the current user.

    Only key prefixes are returned (not the full keys).
    """
    from sqlalchemy import select
    from retire.db.models import APIKeyORM

    result = await db.execute(
        select(APIKeyORM).where(
            APIKeyORM.user_id == current_user.id,
            APIKeyORM.is_active == True,
        )
    )
    keys = result.scalars().all()

    return [
        {
            "id": key.id,
            "name": key.name,
            "key_prefix": key.key_prefix,
            "created_at": key.created_at.isoformat(),
            "last_used": key.last_used.isoformat() if key.last_used else None,
            "expires_at": key.expires_at.isoformat() if key.expires_at else None,
        }
        for key in keys
    ]


@router.delete("/api-keys/{key_prefix}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_key(
    key_prefix: str,
    db: AsyncSession = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
    current_user: User = Depends(get_current_active_user),
) -> Response:
    """
    Revoke an API key by its prefix.

    The key will no longer be valid for authentication.
    """
    from retire.db.models import UserORM

    user_orm = await auth_service.get_user_by_id(db, current_user.id)
    if user_orm is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    success = await auth_service.revoke_api_key(db, key_prefix, user_orm)

    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="API key not found or already revoked",
        )

    await db.commit()
    logger.info(f"API key revoked: {key_prefix}")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# OAuth Routes (Google)

@router.get("/oauth/google")
async def google_oauth_redirect(response: Response) -> dict:
    """
    Get the Google OAuth authorization URL.

    Redirect the user to this URL to initiate OAuth flow.
    Sets a secure cookie with state parameter for CSRF protection.
    """
    if not settings.oauth_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OAuth is not configured",
        )

    # Generate CSRF state token
    state = secrets.token_urlsafe(32)

    # Store state in secure cookie for validation on callback
    response.set_cookie(
        key="oauth_state",
        value=state,
        max_age=600,  # 10 minutes
        httponly=True,
        samesite="lax",
        secure=settings.is_production,
    )

    # Build Google OAuth URL
    import urllib.parse

    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.oauth_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "access_type": "offline",
        "prompt": "consent",
        "state": state,  # Include state for CSRF protection
    }

    auth_url = f"https://accounts.google.com/o/oauth2/v2/auth?{urllib.parse.urlencode(params)}"

    return {"auth_url": auth_url}


@router.get("/callback/google", response_model=Token)
async def google_oauth_callback(
    response: Response,
    code: str,
    state: Optional[str] = None,
    oauth_state: Optional[str] = Cookie(default=None),
    db: AsyncSession = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
) -> Token:
    """
    Handle Google OAuth callback.

    Exchanges the authorization code for tokens and creates/updates the user.
    Validates state parameter for CSRF protection.
    """
    if not settings.oauth_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OAuth is not configured",
        )

    # Validate state parameter to prevent CSRF
    if state is None or oauth_state is None or state != oauth_state:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid OAuth state parameter. Please try logging in again.",
        )

    # Clear the state cookie
    response.delete_cookie("oauth_state")

    import httpx
    from retire.auth.models import OAuthUserInfo, AuthProvider

    # Exchange code for tokens
    async with httpx.AsyncClient() as client:
        token_response = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": settings.oauth_redirect_uri,
                "grant_type": "authorization_code",
            },
        )

        if token_response.status_code != 200:
            logger.error(f"Google token exchange failed: {token_response.text}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to exchange authorization code",
            )

        token_data = token_response.json()

        # Get user info
        userinfo_response = await client.get(
            "https://www.googleapis.com/oauth2/v2/userinfo",
            headers={"Authorization": f"Bearer {token_data['access_token']}"},
        )

        if userinfo_response.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to get user info from Google",
            )

        userinfo = userinfo_response.json()

    # Create or update user
    oauth_info = OAuthUserInfo(
        provider=AuthProvider.GOOGLE,
        provider_id=userinfo["id"],
        email=userinfo["email"],
        display_name=userinfo.get("name"),
        avatar_url=userinfo.get("picture"),
        verified=userinfo.get("verified_email", False),
    )

    user = await auth_service.create_oauth_user(db, oauth_info)

    # Get ORM for token creation
    user_orm = await auth_service.get_user_by_email(db, user.email)
    tokens = await auth_service.create_tokens(db, user_orm)
    await db.commit()

    logger.info(f"OAuth login successful: {user.email}")
    return tokens


# Admin Routes

@router.get("/users", response_model=list[User])
async def list_users(
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(UserRole.ADMIN, UserRole.OWNER)),
) -> list[User]:
    """
    List all users (admin only).
    """
    from sqlalchemy import select
    from retire.db.models import UserORM

    result = await db.execute(select(UserORM))
    users = result.scalars().all()

    return [
        User(
            id=u.id,
            email=u.email,
            display_name=u.display_name,
            role=UserRole(u.role),
            provider=AuthProvider(u.provider),
            is_active=u.is_active,
            is_verified=u.is_verified,
            created_at=u.created_at,
        )
        for u in users
    ]


@router.patch("/users/{user_id}/role")
async def update_user_role(
    user_id: str,
    role: UserRole,
    db: AsyncSession = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
    admin: User = Depends(require_role(UserRole.OWNER)),
) -> User:
    """
    Update a user's role (owner only).
    """
    user_orm = await auth_service.get_user_by_id(db, user_id)

    if user_orm is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    # Can't change owner's role
    if user_orm.role == "owner" and role != UserRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot change the owner's role",
        )

    user_orm.role = role.value
    await db.flush()
    await db.commit()

    return User(
        id=user_orm.id,
        email=user_orm.email,
        display_name=user_orm.display_name,
        role=UserRole(user_orm.role),
        provider=AuthProvider(user_orm.provider),
        is_active=user_orm.is_active,
        is_verified=user_orm.is_verified,
        created_at=user_orm.created_at,
    )


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: str,
    db: AsyncSession = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
    admin: User = Depends(require_role(UserRole.OWNER)),
) -> Response:
    """
    Delete a user (owner only).

    This will also delete all the user's scenarios and data.
    """
    user_orm = await auth_service.get_user_by_id(db, user_id)

    if user_orm is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    if user_orm.role == "owner":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete the owner account",
        )

    await db.delete(user_orm)
    await db.commit()

    logger.info(f"User deleted: {user_orm.email}")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
