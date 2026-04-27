"""Behavioral tests for admin account seeding (seed_admin).

Phase 8.2b — coverage gap fill (auth module).

Refs: Backend review §Coverage gaps; Plan Phase 8.2b
"""

import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

pytestmark = pytest.mark.asyncio

from retire.auth.seed import seed_admin
from retire.adapters.outbound.postgres.models import UserORM


# ── Shared fixtures ───────────────────────────────────────────────────────────


@pytest.fixture
def mock_session() -> AsyncMock:
    """Mock async DB session (no real database required)."""
    session = AsyncMock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()
    session.execute = AsyncMock()
    return session


@pytest.fixture(autouse=True)
def _clear_admin_env(monkeypatch):
    """Remove admin env vars before and after each test to avoid bleed-through."""
    monkeypatch.delenv("ADMIN_EMAIL", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("ADMIN_NAME", raising=False)


# ── Helper: build mock execute results ───────────────────────────────────────


def _user_lookup(user: "UserORM | None") -> MagicMock:
    """Return a mock execute result whose scalar_one_or_none() returns *user*."""
    result = MagicMock()
    result.scalar_one_or_none.return_value = user
    return result


def _count_result(n: int) -> MagicMock:
    """Return a mock execute result whose scalar() returns *n*."""
    result = MagicMock()
    result.scalar.return_value = n
    return result


# ── Tests ────────────────────────────────────────────────────────────────────


class TestSeedAdminNoOp:
    async def test_seed_skips_when_env_vars_absent(self, mock_session):
        """seed_admin is silent when ADMIN_EMAIL / ADMIN_PASSWORD are not set."""
        await seed_admin(mock_session)

        mock_session.add.assert_not_called()
        mock_session.flush.assert_not_called()

    async def test_seed_skips_when_only_email_set(self, mock_session, monkeypatch):
        """Missing ADMIN_PASSWORD → skip (both vars are required)."""
        monkeypatch.setenv("ADMIN_EMAIL", "admin@example.com")

        await seed_admin(mock_session)

        mock_session.add.assert_not_called()

    async def test_seed_skips_when_only_password_set(self, mock_session, monkeypatch):
        """Missing ADMIN_EMAIL → skip."""
        monkeypatch.setenv("ADMIN_PASSWORD", "S3cure!")

        await seed_admin(mock_session)

        mock_session.add.assert_not_called()


class TestSeedFirstOwner:
    async def test_seed_first_owner(self, mock_session, monkeypatch):
        """Empty DB → seed_admin creates the first user with role='owner'."""
        monkeypatch.setenv("ADMIN_EMAIL", "Admin@Example.COM")  # should be lowercased
        monkeypatch.setenv("ADMIN_PASSWORD", "S3curePass!")

        # No existing admin; zero users in DB
        mock_session.execute.side_effect = [
            _user_lookup(None),
            _count_result(0),
        ]

        with patch("retire.auth.service.get_auth_service") as mock_svc:
            mock_auth = MagicMock()
            mock_auth.hash_password.return_value = "hashed_pw"
            mock_svc.return_value = mock_auth

            await seed_admin(mock_session)

        mock_session.add.assert_called_once()
        created: UserORM = mock_session.add.call_args[0][0]

        assert created.role == "owner"
        assert created.email == "admin@example.com"  # lowercased
        assert created.is_active is True
        assert created.is_verified is True
        assert created.hashed_password == "hashed_pw"

    async def test_seed_admin_role_when_users_exist(self, mock_session, monkeypatch):
        """When other users already exist, admin is created with role='admin' not 'owner'."""
        monkeypatch.setenv("ADMIN_EMAIL", "lateadmin@example.com")
        monkeypatch.setenv("ADMIN_PASSWORD", "S3curePass!")

        mock_session.execute.side_effect = [
            _user_lookup(None),
            _count_result(3),  # 3 existing users
        ]

        with patch("retire.auth.service.get_auth_service") as mock_svc:
            mock_auth = MagicMock()
            mock_auth.hash_password.return_value = "hashed_pw"
            mock_svc.return_value = mock_auth

            await seed_admin(mock_session)

        created: UserORM = mock_session.add.call_args[0][0]
        assert created.role == "admin"


class TestSeedIdempotent:
    async def test_seed_idempotent(self, mock_session, monkeypatch):
        """seed_admin called twice does not create a second owner."""
        monkeypatch.setenv("ADMIN_EMAIL", "admin@example.com")
        monkeypatch.setenv("ADMIN_PASSWORD", "S3curePass!")

        # First call: no existing user → create owner
        mock_session.execute.side_effect = [
            _user_lookup(None),
            _count_result(0),
        ]

        with patch("retire.auth.service.get_auth_service") as mock_svc:
            mock_auth = MagicMock()
            mock_auth.hash_password.return_value = "hashed_pw"
            mock_svc.return_value = mock_auth

            await seed_admin(mock_session)

        assert mock_session.add.call_count == 1

        # Second call: admin now exists → no-op
        existing = MagicMock(spec=UserORM)
        existing.role = "owner"
        existing.is_active = True

        mock_session.add.reset_mock()
        mock_session.execute.reset_mock(side_effect=True)  # clear exhausted iterator
        mock_session.execute.return_value = _user_lookup(existing)

        await seed_admin(mock_session)

        mock_session.add.assert_not_called()

    async def test_seed_idempotent_owner_already_exists(self, mock_session, monkeypatch):
        """When an owner already has the right role, seed_admin is a no-op."""
        monkeypatch.setenv("ADMIN_EMAIL", "admin@example.com")
        monkeypatch.setenv("ADMIN_PASSWORD", "S3curePass!")

        existing = MagicMock(spec=UserORM)
        existing.role = "owner"
        existing.is_active = True

        mock_session.execute.return_value = _user_lookup(existing)

        await seed_admin(mock_session)

        mock_session.add.assert_not_called()
        mock_session.flush.assert_not_called()


class TestSeedConflictHandling:
    async def test_seed_409_on_existing_owner_via_partial_index(
        self, mock_session, monkeypatch
    ):
        """Existing user with wrong role is promoted, not duplicated.

        This exercises the post-P2.3 idempotency path: the unique index on
        (email) means a duplicate INSERT cannot happen. When seed_admin finds an
        existing user that lacks admin/owner role, it promotes them and flushes —
        it must NOT call session.add().
        """
        monkeypatch.setenv("ADMIN_EMAIL", "admin@example.com")
        monkeypatch.setenv("ADMIN_PASSWORD", "S3curePass!")

        existing = MagicMock(spec=UserORM)
        existing.role = "user"  # demoted / wrong role
        existing.is_active = False
        existing.email = "admin@example.com"

        mock_session.execute.return_value = _user_lookup(existing)

        await seed_admin(mock_session)

        # Must promote — not insert a duplicate
        mock_session.add.assert_not_called()
        mock_session.flush.assert_called_once()
        assert existing.role == "admin"
        assert existing.is_active is True


class TestSeedSecurityBehaviour:
    @pytest.mark.xfail(
        reason=(
            "TODO (post-P2.3): seed_admin currently leaves ADMIN_PASSWORD in "
            "os.environ after use. Desired behaviour: clear the env var once the "
            "password has been hashed so it does not linger in the process environment."
        ),
        strict=False,
    )
    async def test_admin_password_not_persisted_in_env(
        self, mock_session, monkeypatch
    ):
        """ADMIN_PASSWORD must be cleared from os.environ after seed completes.

        Rationale: the plaintext password should not remain accessible to any
        code that inspects os.environ after startup (e.g. health-check endpoints,
        debug dumps, crash reporters).

        Current status: NOT implemented — this test is xfail to document the gap.
        Remove the xfail marker once seed_admin calls os.environ.pop("ADMIN_PASSWORD").
        """
        monkeypatch.setenv("ADMIN_EMAIL", "admin@example.com")
        monkeypatch.setenv("ADMIN_PASSWORD", "S3curePass!")

        mock_session.execute.side_effect = [
            _user_lookup(None),
            _count_result(0),
        ]

        with patch("retire.auth.service.get_auth_service") as mock_svc:
            mock_auth = MagicMock()
            mock_auth.hash_password.return_value = "hashed"
            mock_svc.return_value = mock_auth

            await seed_admin(mock_session)

        # After seed, the plaintext password must NOT remain in the environment.
        assert "ADMIN_PASSWORD" not in os.environ
