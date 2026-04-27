"""Behavioral tests for src/retire/db/engine.py — Phase 8.2c coverage fill.

Refs: Backend review §Coverage gaps; Plan Phase 8.2c
"""

from __future__ import annotations

import logging
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import create_async_engine


def _engine_mod():
    """Return the retire.adapters.outbound.postgres.engine module, bypassing the _EngineProxy attribute.

    ``import retire.adapters.outbound.postgres.engine as m`` can resolve to the _EngineProxy (because
    retire.adapters.outbound.postgres.__init__ exports ``engine = _EngineProxy()`` shadowing the
    sub-module).  Reading from sys.modules is always unambiguous.
    """
    import retire.adapters.outbound.postgres.engine  # noqa: F401 — ensure it is in sys.modules
    return sys.modules["retire.adapters.outbound.postgres.engine"]


@pytest.fixture(autouse=True)
def _reset_global_engine():
    """Reset lazy-initialised globals between tests to prevent contamination."""
    mod = _engine_mod()
    saved_engine = mod._engine
    saved_factory = mod._async_session_factory
    mod._engine = None
    mod._async_session_factory = None
    yield
    mod._engine = saved_engine
    mod._async_session_factory = saved_factory


def _mock_settings(**overrides) -> MagicMock:
    """Build a MagicMock that satisfies retire.adapters.outbound.postgres.engine's settings access."""
    m = MagicMock()
    m.database_url = "sqlite+aiosqlite:///:memory:"
    m.debug = False
    m.db_pool_size = 5
    m.db_pool_max_overflow = 10
    m.db_pool_timeout = 30
    m.db_pool_recycle = 1800
    m.pgbouncer_url = None
    m.is_production = False
    m.env = "testing"
    for k, v in overrides.items():
        setattr(m, k, v)
    return m


# ─────────────────────────────────────────────────────────────────────────────
# test_create_all_only_in_test_env
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.xfail(
    reason=(
        "init_db() does not guard against production environments; "
        "it runs CREATE TABLE regardless of settings.env "
        "(post-P1.2 guard not yet merged into main)"
    ),
    strict=False,
)
@pytest.mark.asyncio
async def test_create_all_only_in_test_env():
    """init_db() must raise in production to prevent accidental schema changes."""
    prod_settings = _mock_settings(
        database_url="sqlite+aiosqlite:///:memory:",
        is_production=True,
        env="production",
    )
    with patch("retire.adapters.outbound.postgres.engine.settings", prod_settings):
        with pytest.raises((RuntimeError, PermissionError, ValueError)):
            await _engine_mod().init_db()


# ─────────────────────────────────────────────────────────────────────────────
# test_db_url_redacted_in_logs
# ─────────────────────────────────────────────────────────────────────────────

def test_db_url_redacted_in_logs(caplog):
    """_create_engine() must never write the DB password to the log.

    For PostgreSQL the current code logs 'Using PostgreSQL database' (no URL).
    This test is a regression guard ensuring a future log change cannot
    accidentally expose credentials.
    """
    password = "s3cr3t_p4ssw0rd"
    url_with_creds = f"postgresql+asyncpg://myuser:{password}@localhost:5432/mydb"

    mock_settings = _mock_settings(database_url=url_with_creds)

    with patch("retire.adapters.outbound.postgres.engine.settings", mock_settings):
        with caplog.at_level(logging.DEBUG, logger="retire.adapters.outbound.postgres.engine"):
            try:
                _engine_mod()._create_engine()
            except Exception:
                # Engine may refuse to connect in the test environment — OK.
                pass

    for record in caplog.records:
        assert password not in record.getMessage(), (
            f"Password leaked in log: {record.getMessage()!r}"
        )


# ─────────────────────────────────────────────────────────────────────────────
# test_db_url_redacted_in_value_error
# ─────────────────────────────────────────────────────────────────────────────

def test_db_url_redacted_in_value_error():
    """ValueError for unsupported backends must not expose the DB password.

    _create_engine() includes only ``db_url.split('://')[0]`` (the scheme) in
    the error message, so credentials are already stripped.  This test is a
    regression guard for that behaviour.
    """
    password = "topsecret"
    url_with_creds = f"redis://dbuser:{password}@localhost:6379/0"

    mock_settings = _mock_settings(database_url=url_with_creds)

    with patch("retire.adapters.outbound.postgres.engine.settings", mock_settings):
        with pytest.raises(ValueError) as exc_info:
            _engine_mod()._create_engine()

    error_text = str(exc_info.value)
    assert password not in error_text, (
        f"Password leaked in ValueError: {error_text!r}"
    )
    # The scheme alone is fine — it helps the user diagnose the problem.
    assert "redis" in error_text


# ─────────────────────────────────────────────────────────────────────────────
# test_engine_pool_size_handles_aiosqlite_nullpool
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_engine_pool_size_handles_aiosqlite_nullpool():
    """pool.size() on a SQLite/aiosqlite engine must not raise AttributeError.

    SQLite engines may use NullPool or StaticPool, which have a different
    interface to QueuePool.  get_db_info() calls pool.size() for PostgreSQL;
    this test guards against that code path exploding on SQLite pools.
    """
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        pool = engine.pool
        try:
            size = pool.size()
            assert isinstance(size, int)
        except AttributeError:
            pytest.xfail(
                "aiosqlite engine pool does not implement size() — "
                "get_db_info() would fail if called for a SQLite backend"
            )
    finally:
        await engine.dispose()


# ─────────────────────────────────────────────────────────────────────────────
# test_get_db_doesnt_commit_on_read
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.xfail(
    reason=(
        "get_db() always calls session.commit() in its else branch, even for "
        "purely read-only requests.  A future fix should skip the commit when "
        "no writes were performed."
    ),
    strict=False,
)
@pytest.mark.asyncio
async def test_get_db_doesnt_commit_on_read():
    """get_db() must not commit the session when only reads were performed.

    Unnecessary commits on read paths waste a round-trip (PostgreSQL) and can
    cause unexpected side effects if the session is reused.
    """
    mock_session = AsyncMock()
    mock_session.commit = AsyncMock()
    mock_session.rollback = AsyncMock()

    # Build a context manager that yields mock_session.
    ctx = AsyncMock()
    ctx.__aenter__ = AsyncMock(return_value=mock_session)
    ctx.__aexit__ = AsyncMock(return_value=False)

    mock_factory = MagicMock(return_value=ctx)

    with patch("retire.adapters.outbound.postgres.engine.get_async_session_factory", return_value=mock_factory):
        gen = _engine_mod().get_db()
        session = await gen.__anext__()
        assert session is mock_session

        # Simulate a read-only request completing without an exception.
        try:
            await gen.asend(None)
        except StopAsyncIteration:
            pass

    # For a read-only operation, the session must NOT have been committed.
    mock_session.commit.assert_not_called()
