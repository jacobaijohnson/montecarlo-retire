"""
Authentication Service

Core authentication logic using SQLAlchemy:
- Password hashing and verification
- JWT token creation and validation
- User management (CRUD)

Note: Primary authentication is handled by Better Auth in the Next.js frontend.
This service supports the FastAPI backend's own auth layer for direct API access.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import jwt
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from retire.config import settings
from retire.db.models import UserORM, RefreshTokenORM
from .models import (
    AuthProvider,
    Token,
    TokenData,
    User,
    UserCreate,
    UserRole,
)

logger = logging.getLogger(__name__)


class AuthService:
    """
    Authentication service providing user management and token handling.
    Uses SQLAlchemy for persistence.
    """

    def __init__(self):
        self.secret_key = settings.auth_secret_key
        self.algorithm = "HS256"
        self.access_token_expire_minutes = settings.access_token_expire_minutes
        self.refresh_token_expire_days = settings.refresh_token_expire_days
        self.max_login_attempts = 5
        self.lockout_duration_minutes = 15

    # Password Handling

    def hash_password(self, password: str) -> str:
        """Hash a password using bcrypt."""
        salt = bcrypt.gensalt()
        return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")

    # Dummy hash for constant-time comparison on errors (prevents timing attacks)
    _DUMMY_HASH = b"$2b$12$K4x5U8l6h8J2m3n4o5p6q7r8s9t0u1v2w3x4y5z6a7b8c9d0e1f2g3h4"

    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """
        Verify a password against its hash.

        Uses constant-time comparison to prevent timing attacks.
        On any error, performs a dummy bcrypt comparison to maintain
        consistent timing regardless of failure reason.
        """
        try:
            return bcrypt.checkpw(
                plain_password.encode("utf-8"),
                hashed_password.encode("utf-8")
            )
        except Exception:
            # Perform dummy comparison to maintain constant time
            # This prevents timing attacks that could detect invalid users
            bcrypt.checkpw(b"dummy_password", self._DUMMY_HASH)
            return False

    # JWT Token Handling

    def create_access_token(
        self,
        user_id: str,
        email: str,
        role: str,
        expires_delta: Optional[timedelta] = None,
    ) -> str:
        """Create a JWT access token for a user."""
        if expires_delta is None:
            expires_delta = timedelta(minutes=self.access_token_expire_minutes)

        expire = datetime.now(timezone.utc) + expires_delta

        payload = {
            "sub": user_id,
            "email": email,
            "role": role,
            "type": "access",
            "exp": expire,
            "iat": datetime.now(timezone.utc),
        }

        return jwt.encode(payload, self.secret_key, algorithm=self.algorithm)

    def create_refresh_token(self, user_id: str) -> tuple[str, str, datetime]:
        """Create a refresh token. Returns (token, hash, expires_at)."""
        expires_delta = timedelta(days=self.refresh_token_expire_days)
        expire = datetime.now(timezone.utc) + expires_delta

        payload = {
            "sub": user_id,
            "type": "refresh",
            "exp": expire,
            "iat": datetime.now(timezone.utc),
            "jti": str(uuid.uuid4()),
        }

        token = jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
        token_hash = hashlib.sha256(token.encode()).hexdigest()

        return token, token_hash, expire

    async def create_tokens(self, db: AsyncSession, user: UserORM) -> Token:
        """Create both access and refresh tokens."""
        access_token = self.create_access_token(user.id, user.email, user.role)
        refresh_token, token_hash, expires_at = self.create_refresh_token(user.id)

        # Store refresh token in database for revocation
        refresh_token_orm = RefreshTokenORM(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        db.add(refresh_token_orm)
        await db.flush()

        return Token(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type="bearer",
            expires_in=self.access_token_expire_minutes * 60,
        )

    def decode_token(self, token: str) -> Optional[TokenData]:
        """Decode and validate a JWT token."""
        try:
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])

            user_id = payload.get("sub")
            if user_id is None:
                return None

            return TokenData(
                user_id=user_id,
                email=payload.get("email"),
                role=UserRole(payload.get("role", "user")),
                exp=datetime.fromtimestamp(payload.get("exp", 0), tz=timezone.utc),
                token_type=payload.get("type", "access"),
            )
        except jwt.ExpiredSignatureError:
            logger.debug("Token expired")
            return None
        except jwt.InvalidTokenError as e:
            logger.debug(f"Invalid token: {e}")
            return None

    async def refresh_access_token(
        self,
        db: AsyncSession,
        refresh_token: str
    ) -> Optional[Token]:
        """Use a refresh token to get a new access token."""
        token_data = self.decode_token(refresh_token)
        if token_data is None or token_data.token_type != "refresh":
            return None

        # Check if refresh token is in database and not revoked
        token_hash = hashlib.sha256(refresh_token.encode()).hexdigest()
        result = await db.execute(
            select(RefreshTokenORM).where(
                and_(
                    RefreshTokenORM.token_hash == token_hash,
                    RefreshTokenORM.revoked.is_(False),
                    RefreshTokenORM.expires_at > datetime.now(timezone.utc),
                )
            )
        )
        stored_token = result.scalar_one_or_none()

        if stored_token is None:
            return None

        # Get user
        user = await self.get_user_by_id(db, token_data.user_id)
        if user is None or not user.is_active:
            return None

        # Create new access token (keep same refresh token)
        access_token = self.create_access_token(user.id, user.email, user.role)

        return Token(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type="bearer",
            expires_in=self.access_token_expire_minutes * 60,
        )

    async def revoke_refresh_token(self, db: AsyncSession, refresh_token: str) -> bool:
        """Revoke a refresh token (logout)."""
        token_hash = hashlib.sha256(refresh_token.encode()).hexdigest()
        result = await db.execute(
            select(RefreshTokenORM).where(RefreshTokenORM.token_hash == token_hash)
        )
        stored_token = result.scalar_one_or_none()

        if stored_token:
            stored_token.revoked = True
            await db.flush()
            return True
        return False

    # User Management

    async def create_user(self, db: AsyncSession, user_create: UserCreate) -> Optional[User]:
        """Create a new local user."""
        # Check if email already exists
        existing = await self.get_user_by_email(db, user_create.email)
        if existing:
            logger.warning(f"User with email {user_create.email} already exists")
            return None

        # Check if this is the first user (becomes owner)
        result = await db.execute(select(UserORM).limit(1))
        is_first_user = result.scalar_one_or_none() is None
        role = "owner" if is_first_user else "user"

        user_orm = UserORM(
            email=user_create.email.lower(),
            display_name=user_create.display_name or user_create.email.split("@")[0],
            hashed_password=self.hash_password(user_create.password),
            role=role,
            provider="local",
            is_active=True,
            is_verified=False,
        )

        db.add(user_orm)
        await db.flush()
        await db.refresh(user_orm)

        logger.info(f"Created user {user_orm.id} ({user_create.email}) with role {role}")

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

    async def authenticate_user(
        self,
        db: AsyncSession,
        email: str,
        password: str
    ) -> Optional[UserORM]:
        """Authenticate a user with email and password."""
        user = await self.get_user_by_email(db, email)

        if user is None:
            return None

        # Check if account is locked
        if user.locked_until and user.locked_until > datetime.now(timezone.utc):
            logger.warning(f"Account {email} is locked until {user.locked_until}")
            return None

        if user.hashed_password is None:
            logger.warning(f"User {email} has no password set")
            return None

        if not self.verify_password(password, user.hashed_password):
            # Increment failed attempts
            user.login_attempts += 1

            if user.login_attempts >= self.max_login_attempts:
                user.locked_until = datetime.now(timezone.utc) + timedelta(
                    minutes=self.lockout_duration_minutes
                )
                logger.warning(f"Account {email} locked after {user.login_attempts} failed attempts")

            await db.flush()
            return None

        # Successful login - reset attempts and update last login
        user.login_attempts = 0
        user.locked_until = None
        user.last_login = datetime.now(timezone.utc)
        user.updated_at = datetime.now(timezone.utc)
        await db.flush()

        return user

    async def get_user_by_id(self, db: AsyncSession, user_id: str) -> Optional[UserORM]:
        """Get a user by ID."""
        result = await db.execute(select(UserORM).where(UserORM.id == user_id))
        return result.scalar_one_or_none()

    async def get_user_by_email(self, db: AsyncSession, email: str) -> Optional[UserORM]:
        """Get a user by email."""
        result = await db.execute(
            select(UserORM).where(UserORM.email == email.lower())
        )
        return result.scalar_one_or_none()


# Singleton instance
_auth_service: Optional[AuthService] = None


def get_auth_service() -> AuthService:
    """Get the singleton auth service instance."""
    global _auth_service
    if _auth_service is None:
        _auth_service = AuthService()
    return _auth_service
