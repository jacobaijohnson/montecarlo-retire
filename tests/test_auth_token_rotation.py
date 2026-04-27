"""
tests/test_auth_token_rotation.py

Tests for refresh-token rotation (change B).

Covers:
- Issue refresh, use it once → get new tokens.
- Try to use the *original* refresh token again → 401 (replay = theft assumed).
- After replay, ALL tokens for that user are revoked.

These tests use an in-memory SQLite database so they run without PostgreSQL.
"""

from __future__ import annotations

import asyncio
import os

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

# Provide required env vars before importing app modules.
os.environ.setdefault("RETIRE_ENV", "testing")
os.environ.setdefault(
    "RETIRE_AUTH_SECRET_KEY", "test-secret-key-for-rotation-tests-32c!"
)
os.environ.setdefault("RETIRE_DATABASE_URL", "sqlite+aiosqlite:///:memory:")

from retire.adapters.outbound.postgres.models import Base, UserORM, RefreshTokenORM
from retire.auth.service import AuthService
from retire.auth.models import UserCreate


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def engine():
    eng = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await eng.dispose()


@pytest_asyncio.fixture(scope="function")
async def db(engine) -> AsyncSession:
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session
        await session.rollback()


@pytest.fixture
def auth_service() -> AuthService:
    svc = AuthService()
    svc.secret_key = "test-secret-key-for-rotation-tests-32c!"
    svc.access_token_expire_minutes = 15
    svc.refresh_token_expire_days = 7
    return svc


@pytest_asyncio.fixture
async def test_user(db: AsyncSession, auth_service: AuthService) -> UserORM:
    user_create = UserCreate(
        email="rotation@example.com",
        password="Passw0rdSecure",
        display_name="Rotation User",
    )
    await auth_service.create_user(db, user_create)
    await db.commit()
    return await auth_service.get_user_by_email(db, "rotation@example.com")


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_refresh_token_rotates_on_use(
    db: AsyncSession,
    auth_service: AuthService,
    test_user: UserORM,
):
    """Using a refresh token once must return NEW tokens (rotation)."""
    original_tokens = await auth_service.create_tokens(db, test_user)
    await db.commit()

    rotated = await auth_service.refresh_access_token(db, original_tokens.refresh_token)
    await db.commit()

    assert rotated is not None, "Expected new tokens after first use"
    # New refresh token must differ from the original — that's the core invariant.
    assert rotated.refresh_token != original_tokens.refresh_token
    # Both are real JWT tokens
    assert rotated.access_token is not None and len(rotated.access_token) > 20


@pytest.mark.asyncio
async def test_refresh_token_replay_returns_none(
    db: AsyncSession,
    auth_service: AuthService,
    test_user: UserORM,
):
    """Replaying a used refresh token must return None (→ 401)."""
    tokens = await auth_service.create_tokens(db, test_user)
    await db.commit()

    # First use — valid
    rotated = await auth_service.refresh_access_token(db, tokens.refresh_token)
    await db.commit()
    assert rotated is not None

    # Second use (replay) — must be rejected
    replayed = await auth_service.refresh_access_token(db, tokens.refresh_token)
    await db.commit()
    assert replayed is None, "Replay of used refresh token must be rejected"


@pytest.mark.asyncio
async def test_refresh_token_replay_revokes_all_user_tokens(
    db: AsyncSession,
    auth_service: AuthService,
    test_user: UserORM,
):
    """
    On replay, ALL active refresh tokens for the user must be revoked
    (theft mitigation — the attacker may have the token, so burn everything).
    """
    # Create two separate token sets for the same user
    tokens_a = await auth_service.create_tokens(db, test_user)
    tokens_b = await auth_service.create_tokens(db, test_user)
    await db.commit()

    # Use tokens_a once (valid rotation)
    rotated = await auth_service.refresh_access_token(db, tokens_a.refresh_token)
    await db.commit()
    assert rotated is not None

    # Replay tokens_a → triggers mass revocation
    replayed = await auth_service.refresh_access_token(db, tokens_a.refresh_token)
    await db.commit()
    assert replayed is None, "Replay must be rejected"

    # tokens_b should now also be revoked
    still_valid = await auth_service.refresh_access_token(db, tokens_b.refresh_token)
    await db.commit()
    assert still_valid is None, (
        "All user tokens should be revoked after a replay attack is detected"
    )

    # Confirm DB rows are all revoked
    result = await db.execute(
        select(RefreshTokenORM).where(RefreshTokenORM.user_id == test_user.id)
    )
    all_tokens = result.scalars().all()
    assert all_tokens, "Expected token rows in DB"
    assert all(t.revoked for t in all_tokens), (
        "Every refresh token for the user must be revoked after replay"
    )


@pytest.mark.asyncio
async def test_original_token_invalid_after_rotation(
    db: AsyncSession,
    auth_service: AuthService,
    test_user: UserORM,
):
    """After rotation the OLD token must be rejected even without a replay attack."""
    tokens = await auth_service.create_tokens(db, test_user)
    await db.commit()

    rotated = await auth_service.refresh_access_token(db, tokens.refresh_token)
    await db.commit()
    assert rotated is not None

    # Old token should now be in revoked state → rejected
    result = await auth_service.refresh_access_token(db, tokens.refresh_token)
    await db.commit()
    assert result is None, "Original token must be invalid after rotation"
