"""
Authentication API Routes

Provides endpoints for:
- User registration (legacy backend auth)
- Login (local HS256 JWT)
- Token refresh
- Logout
- User profile
- Admin user management

Note: Primary authentication is handled by Better Auth in the Next.js frontend.
These routes provide the backend's own auth for direct API access and admin operations.
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from retire.config import settings, AuthMode
from retire.adapters.outbound.postgres.engine import get_db
from retire.auth.service import get_auth_service, AuthService
from retire.auth.models import (
    User,
    UserCreate,
    UserLogin,
    Token,
    UserRole,
    AuthProvider,
)
from retire.adapters.outbound.postgres.models import UserORM
from retire.auth.dependencies import (
    get_current_active_user,
    require_role,
)
from retire.adapters.inbound.http.rate_limit import rate_limit_login, rate_limit_register, rate_limit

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

    user = await auth_service.authenticate_user(
        db, form_data.username, form_data.password
    )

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

    user = await auth_service.authenticate_user(
        db, credentials.email, credentials.password
    )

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


class RefreshTokenRequest(BaseModel):
    """Request body for token refresh.

    The refresh token is accepted exclusively via the request body to prevent
    it from appearing in server access logs, browser history, or proxy caches.
    Do NOT accept it as a query parameter.
    """

    # repr=False prevents the token from appearing in repr() / logging output.
    refresh_token: str = Field(..., repr=False)


@router.post("/refresh", response_model=Token)
async def refresh_token(
    request: Request,
    payload: RefreshTokenRequest,
    db: AsyncSession = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
    _: None = Depends(
        rate_limit(
            limit=10,
            window_seconds=60,
            error_message="Too many refresh attempts. Please wait before trying again.",
        )
    ),
) -> Token:
    """
    Rotate refresh tokens
    Rotate refresh tokens — issues a new access token and a new refresh token.

    The incoming refresh token is invalidated on use. If it has already been
    used (replay), all tokens for the user are revoked immediately to limit
    the blast radius of token theft.

    Security: refresh_token must be sent in the request body only.
    """
    # NOTE: do NOT log payload.refresh_token — it must not appear in logs.
    tokens = await auth_service.refresh_access_token(db, payload.refresh_token)

    if tokens is None:
        await db.commit()  # persist any revocations from replay detection
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    await db.commit()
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
        "registration_enabled": settings.auth_mode != AuthMode.LOCAL,
    }


# Setup Routes (first-boot wizard)


@router.get("/setup/status")
async def setup_status(
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Check if first-time setup is needed.

    Returns setupRequired=true if no admin/owner user exists.
    Used by the frontend setup wizard to decide whether to show
    the admin creation form or redirect to login.
    """
    result = await db.execute(
        select(UserORM).where(UserORM.role.in_(["admin", "owner"]))
    )
    has_admin = result.scalar_one_or_none() is not None
    return {
        "setupRequired": not has_admin,
        "hasAdmin": has_admin,
    }


class SetupCreateAdmin(BaseModel):
    """Request body for first-boot admin creation."""

    email: EmailStr
    password: str = Field(..., min_length=8)
    name: Optional[str] = None


@router.post("/setup/create-admin")
async def setup_create_admin(
    body: SetupCreateAdmin,
    db: AsyncSession = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
    _: None = Depends(
        rate_limit(
            limit=3,
            window_seconds=60,
            error_message="Too many setup attempts. Please wait before trying again.",
        )
    ),
) -> Token:
    """
    Rotate refresh tokens
    Create the initial admin account during first-boot setup.

    SECURITY: This endpoint only works when NO admin/owner user exists.
    Once an admin is created, this endpoint returns 403.

    This is the interactive alternative to setting ADMIN_EMAIL and
    ADMIN_PASSWORD environment variables for automated deployments.
    """
    # Guard: only allow if no admin exists
    result = await db.execute(
        select(UserORM).where(UserORM.role.in_(["admin", "owner"]))
    )
    if result.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Setup already completed. An admin account exists.",
        )

    # Create the admin user directly (bypass registration restrictions)
    user_orm = UserORM(
        email=body.email.lower(),
        display_name=body.name or body.email.split("@")[0],
        hashed_password=auth_service.hash_password(body.password),
        role="owner",  # First admin is always the owner
        provider="local",
        is_active=True,
        is_verified=True,  # Admin is pre-verified
    )

    db.add(user_orm)
    try:
        await db.flush()
        await db.refresh(user_orm)
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An owner account already exists (concurrent setup race).",
        )

    logger.info(
        "[setup] Created admin account via setup wizard: %s (id=%s)",
        user_orm.email,
        user_orm.id,
    )

    # Also register the user in Better Auth (frontend auth system) so that
    # the login page works. Better Auth has its own "user" table.
    import httpx
    frontend_url = settings.frontend_url.rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            ba_resp = await client.post(
                f"{frontend_url}/api/auth/sign-up/email",
                json={
                    "email": body.email.lower(),
                    "password": body.password,
                    "name": body.name or body.email.split("@")[0],
                },
            )
            if ba_resp.status_code < 300:
                logger.info("[setup] Better Auth account created for %s", body.email)
            else:
                logger.warning(
                    "[setup] Better Auth sign-up returned %s: %s",
                    ba_resp.status_code,
                    ba_resp.text[:200],
                )
    except Exception as e:
        logger.warning("[setup] Better Auth sign-up call failed: %s", e)

    # Auto-login: issue tokens so the frontend can redirect to the dashboard
    return await auth_service.create_tokens(db, user_orm)


# Admin Routes


@router.get("/users", response_model=list[User])
async def list_users(
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_role(UserRole.ADMIN, UserRole.OWNER)),
) -> list[User]:
    """
    List all users (admin only).
    """
    from sqlalchemy import select
    from retire.adapters.outbound.postgres.models import UserORM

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
    _admin: User = Depends(require_role(UserRole.OWNER)),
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
    _admin: User = Depends(require_role(UserRole.OWNER)),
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
