"""
Authentication Models

Pydantic models for authentication data structures.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional
from enum import Enum

from pydantic import BaseModel, EmailStr, Field, field_validator


class AuthProvider(str, Enum):
    """Authentication provider types."""
    LOCAL = "local"
    GOOGLE = "google"
    API_KEY = "api_key"


class UserRole(str, Enum):
    """User role levels."""
    USER = "user"  # Standard user
    ADMIN = "admin"  # Can manage users
    OWNER = "owner"  # Instance owner (first user or designated)


class UserBase(BaseModel):
    """Base user model with common fields."""
    email: EmailStr
    display_name: Optional[str] = None

    @field_validator("display_name", mode="before")
    @classmethod
    def set_display_name(cls, v, info):
        """Default display name to email prefix if not provided."""
        if v is None and "email" in info.data:
            return info.data["email"].split("@")[0]
        return v


class UserCreate(UserBase):
    """Model for creating a new user."""
    password: str = Field(..., min_length=8)

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        """Validate password meets security requirements."""
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        if not any(c.isupper() for c in v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not any(c.islower() for c in v):
            raise ValueError("Password must contain at least one lowercase letter")
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        return v


class UserLogin(BaseModel):
    """Model for user login."""
    email: EmailStr
    password: str


class UserInDB(UserBase):
    """User model as stored in database."""
    id: str
    hashed_password: Optional[str] = None  # None for OAuth users
    role: UserRole = UserRole.USER
    provider: AuthProvider = AuthProvider.LOCAL
    provider_id: Optional[str] = None  # External provider user ID
    is_active: bool = True
    is_verified: bool = False
    created_at: datetime
    updated_at: datetime
    last_login: Optional[datetime] = None
    login_attempts: int = 0
    locked_until: Optional[datetime] = None


class User(UserBase):
    """User model returned to clients (excludes sensitive data)."""
    id: str
    role: UserRole = UserRole.USER
    provider: str = "local"  # Accepts AuthProvider values + "better_auth"
    is_active: bool = True
    is_verified: bool = False
    created_at: Optional[datetime] = None  # None for synthetic Better Auth users

    model_config = {"from_attributes": True}


class Token(BaseModel):
    """JWT token response."""
    access_token: str
    refresh_token: Optional[str] = None
    token_type: str = "bearer"
    expires_in: int  # seconds


class TokenData(BaseModel):
    """Data encoded in JWT token."""
    user_id: str
    email: Optional[str] = None
    role: UserRole = UserRole.USER
    exp: Optional[datetime] = None
    token_type: str = "access"  # access or refresh


class APIKey(BaseModel):
    """API key model."""
    id: str
    user_id: str
    name: str
    key_prefix: str  # First 8 chars for identification (e.g., "rp_abc123")
    hashed_key: str
    created_at: datetime
    last_used: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    is_active: bool = True


class APIKeyCreate(BaseModel):
    """Model for creating a new API key."""
    name: str = Field(..., min_length=1, max_length=100)
    expires_in_days: Optional[int] = Field(None, ge=1, le=365)


class APIKeyResponse(BaseModel):
    """Response when creating an API key (includes the full key once)."""
    id: str
    name: str
    key: str  # Full key, only shown once at creation
    key_prefix: str
    created_at: datetime
    expires_at: Optional[datetime] = None


class OAuthCallback(BaseModel):
    """OAuth callback data."""
    code: str
    state: Optional[str] = None


class OAuthUserInfo(BaseModel):
    """User info from OAuth provider."""
    provider: AuthProvider
    provider_id: str
    email: EmailStr
    display_name: Optional[str] = None
    avatar_url: Optional[str] = None
    verified: bool = False
