"""
Authentication test fixtures and utilities.

Provides async database sessions, test users, and mock auth services
for testing the PostgreSQL-backed authentication system.

Note: Tests requiring database access need PostgreSQL running.
Run: docker-compose up -d postgres
"""

from __future__ import annotations

import asyncio
import os
from datetime import datetime, timedelta, timezone
from typing import AsyncGenerator, Generator
from unittest.mock import MagicMock, AsyncMock

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

# Set test environment before importing app modules
os.environ["RETIRE_ENV"] = "testing"
os.environ["RETIRE_AUTH_MODE"] = "optional"
os.environ["RETIRE_AUTH_SECRET_KEY"] = "test-secret-key-for-testing-only-32chars!"
# Use PostgreSQL for tests - requires docker-compose up -d postgres
# Use env var for credentials, not hardcoded password
os.environ.setdefault(
    "RETIRE_DATABASE_URL",
    "postgresql+asyncpg://retire:test_password@localhost:5432/retire_test"
)

from retire.db.models import Base, UserORM
from retire.auth.service import AuthService
from retire.auth.models import (
    UserCreate,
    APIKeyCreate,
    Token,
)


# DATABASE CONNECTION HELPERS

async def check_postgres_available() -> bool:
    """Check if PostgreSQL is available."""
    try:
        engine = create_async_engine(
            os.environ["RETIRE_DATABASE_URL"],
            echo=False,
        )
        async with engine.connect() as conn:
            from sqlalchemy import text
            await conn.execute(text("SELECT 1"))
        await engine.dispose()
        return True
    except Exception:
        return False


# DATABASE FIXTURES

@pytest.fixture(scope="session")
def event_loop() -> Generator[asyncio.AbstractEventLoop, None, None]:
    """Create event loop for async tests."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def async_engine():
    """
    Create a PostgreSQL engine for testing.

    Tests using this fixture require PostgreSQL to be running.
    Start it with: docker-compose up -d postgres
    """
    db_url = os.environ["RETIRE_DATABASE_URL"]

    engine = create_async_engine(
        db_url,
        echo=False,
    )

    # Create tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    # Clean up - drop tables after test
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def db_session(async_engine) -> AsyncGenerator[AsyncSession, None]:
    """Create a new database session for each test."""
    async_session_factory = async_sessionmaker(
        async_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    async with async_session_factory() as session:
        yield session
        await session.rollback()


# MOCK SESSION FIXTURES (for unit tests without database)

@pytest.fixture
def mock_db_session() -> MagicMock:
    """
    Create a mock database session for unit tests that don't need real DB.

    Use this when testing business logic that doesn't require actual persistence.
    """
    session = MagicMock(spec=AsyncSession)
    session.flush = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.refresh = AsyncMock()
    session.execute = AsyncMock()
    session.add = MagicMock()
    session.delete = AsyncMock()
    session.get = AsyncMock(return_value=None)
    return session


# AUTH SERVICE FIXTURES

@pytest.fixture
def auth_service() -> AuthService:
    """Create an AuthService instance for testing."""
    service = AuthService()
    # Override settings for testing
    service.secret_key = "test-secret-key-for-testing-only-32chars!"
    service.access_token_expire_minutes = 15
    service.refresh_token_expire_days = 7
    return service


# USER FIXTURES

@pytest.fixture
def valid_user_create() -> UserCreate:
    """Create a valid UserCreate model."""
    return UserCreate(
        email="testuser@example.com",
        password="SecurePass123",
        display_name="Test User",
    )


@pytest.fixture
def admin_user_create() -> UserCreate:
    """Create an admin UserCreate model."""
    return UserCreate(
        email="admin@example.com",
        password="AdminPass123",
        display_name="Admin User",
    )


@pytest_asyncio.fixture
async def test_user(db_session: AsyncSession, auth_service: AuthService, valid_user_create: UserCreate) -> UserORM:
    """Create a test user in the database."""
    await auth_service.create_user(db_session, valid_user_create)
    await db_session.commit()

    # Fetch the ORM object
    user_orm = await auth_service.get_user_by_email(db_session, valid_user_create.email)
    return user_orm


@pytest_asyncio.fixture
async def owner_user(db_session: AsyncSession, auth_service: AuthService) -> UserORM:
    """Create an owner user (first user in system)."""
    user_create = UserCreate(
        email="owner@example.com",
        password="OwnerPass123",
        display_name="System Owner",
    )
    await auth_service.create_user(db_session, user_create)
    await db_session.commit()

    user_orm = await auth_service.get_user_by_email(db_session, user_create.email)
    return user_orm


@pytest_asyncio.fixture
async def second_user(db_session: AsyncSession, auth_service: AuthService, owner_user: UserORM) -> UserORM:  # noqa: ARG001
    """Create a second (non-owner) user."""
    user_create = UserCreate(
        email="user2@example.com",
        password="User2Pass123",
        display_name="Second User",
    )
    await auth_service.create_user(db_session, user_create)
    await db_session.commit()

    user_orm = await auth_service.get_user_by_email(db_session, user_create.email)
    return user_orm


# TOKEN FIXTURES

@pytest_asyncio.fixture
async def user_tokens(db_session: AsyncSession, auth_service: AuthService, test_user: UserORM) -> Token:
    """Create tokens for the test user."""
    tokens = await auth_service.create_tokens(db_session, test_user)
    await db_session.commit()
    return tokens


@pytest_asyncio.fixture
async def owner_tokens(db_session: AsyncSession, auth_service: AuthService, owner_user: UserORM) -> Token:
    """Create tokens for the owner user."""
    tokens = await auth_service.create_tokens(db_session, owner_user)
    await db_session.commit()
    return tokens


# API KEY FIXTURES

@pytest_asyncio.fixture
async def test_api_key(
    db_session: AsyncSession,
    auth_service: AuthService,
    test_user: UserORM,
) -> tuple[str, str]:
    """Create an API key for the test user. Returns (full_key, key_prefix)."""
    key_create = APIKeyCreate(name="Test API Key", expires_in_days=30)
    response = await auth_service.create_api_key(db_session, test_user, key_create)
    await db_session.commit()
    return response.key, response.key_prefix


# MOCK FIXTURES

@pytest.fixture
def mock_google_oauth_response() -> dict:
    """Mock Google OAuth token response."""
    return {
        "access_token": "mock_google_access_token",
        "id_token": "mock_google_id_token",
        "token_type": "Bearer",
        "expires_in": 3600,
    }


@pytest.fixture
def mock_google_userinfo() -> dict:
    """Mock Google userinfo response."""
    return {
        "id": "google_user_123456",
        "email": "google_user@gmail.com",
        "name": "Google User",
        "picture": "https://example.com/avatar.jpg",
        "verified_email": True,
    }


# HELPER FUNCTIONS

def create_expired_token(auth_service: AuthService, user_id: str) -> str:
    """Create an expired JWT token for testing."""
    import jwt

    payload = {
        "sub": user_id,
        "email": "test@example.com",
        "role": "user",
        "type": "access",
        "exp": datetime.now(timezone.utc) - timedelta(hours=1),
        "iat": datetime.now(timezone.utc) - timedelta(hours=2),
    }
    return jwt.encode(payload, auth_service.secret_key, algorithm="HS256")


def create_invalid_signature_token(user_id: str) -> str:
    """Create a token with an invalid signature."""
    import jwt

    payload = {
        "sub": user_id,
        "email": "test@example.com",
        "role": "user",
        "type": "access",
        "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        "iat": datetime.now(timezone.utc),
    }
    # Use a longer key to avoid InsecureKeyLengthWarning
    return jwt.encode(payload, "wrong-secret-key-that-is-long-enough!!", algorithm="HS256")


async def create_locked_user(
    db_session: AsyncSession,
    auth_service: AuthService,
) -> UserORM:
    """Create a user with a locked account."""
    user_create = UserCreate(
        email="locked@example.com",
        password="LockedPass123",
        display_name="Locked User",
    )
    await auth_service.create_user(db_session, user_create)
    await db_session.commit()

    user_orm = await auth_service.get_user_by_email(db_session, user_create.email)
    user_orm.login_attempts = 5
    user_orm.locked_until = datetime.now(timezone.utc) + timedelta(minutes=15)
    await db_session.commit()

    return user_orm


# SKIP MARKER FOR TESTS REQUIRING DATABASE

# This can be used to skip tests when PostgreSQL is not available
requires_postgres = pytest.mark.skipif(
    not os.environ.get("RUN_DB_TESTS", "").lower() in ("true", "1", "yes"),
    reason="PostgreSQL not available. Set RUN_DB_TESTS=true and run docker-compose up -d postgres"
)
