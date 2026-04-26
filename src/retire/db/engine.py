"""
Database Engine

SQLAlchemy async engine setup supporting both PostgreSQL and SQLite.
- PostgreSQL: Production multi-container deployments (via asyncpg)
- SQLite: Self-hosted single-container deployments (via aiosqlite)

The database backend is determined by the RETIRE_DATABASE_URL environment variable.
"""

import logging
from typing import AsyncGenerator, Optional
from urllib.parse import urlparse

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker

from retire.config import settings

logger = logging.getLogger(__name__)


def redact_db_url(url: str) -> str:
    """Return *url* with the password component replaced by '***'."""
    parsed = urlparse(url)
    if parsed.password:
        netloc = parsed.netloc.replace(f":{parsed.password}", ":***")
        url = parsed._replace(netloc=netloc).geturl()
    return url


def _is_sqlite(url: str) -> bool:
    """Check if the database URL points to SQLite."""
    return url.startswith("sqlite")


def _create_engine():
    """
    Create the async engine based on the configured database URL.

    Supports:
    - postgresql+asyncpg://... (PostgreSQL)
    - sqlite+aiosqlite:///path/to/db.sqlite (SQLite)
    """
    db_url = settings.database_url

    if _is_sqlite(db_url):
        # SQLite mode: simpler config, no connection pooling
        logger.info(f"Using SQLite database: {redact_db_url(db_url)}")
        return create_async_engine(
            db_url,
            echo=settings.debug,
            # SQLite doesn't support pool_pre_ping or pool_size the same way
            connect_args={"check_same_thread": False},
        )
    elif db_url.startswith("postgresql"):
        # PostgreSQL mode: full production config
        logger.info("Using PostgreSQL database")
        # Use PgBouncer URL for app traffic if configured, else direct connection
        effective_url = getattr(settings, "pgbouncer_url", None) or db_url

        return create_async_engine(
            effective_url,
            echo=settings.debug,
            pool_pre_ping=True,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_pool_max_overflow,
            pool_timeout=settings.db_pool_timeout,
            pool_recycle=settings.db_pool_recycle,
        )
    else:
        raise ValueError(
            f"Unsupported database backend: {redact_db_url(db_url).split('://')[0]}. "
            f"Set RETIRE_DATABASE_URL to a PostgreSQL or SQLite connection string."
        )


# Global engine instance - lazy initialization to allow import without DB connection
_engine = None


def _get_engine():
    """Get or create the database engine lazily."""
    global _engine
    if _engine is None:
        _engine = _create_engine()
    return _engine


# Property-like access to engine for backward compatibility
class _EngineProxy:
    """Proxy to lazily initialize the engine on first access."""

    def __getattr__(self, name):
        return getattr(_get_engine(), name)

    def __repr__(self):
        return repr(_get_engine())


engine = _EngineProxy()


def _get_async_session():
    """Get the async session factory, creating engine if needed."""
    return async_sessionmaker(
        _get_engine(),
        class_=AsyncSession,
        expire_on_commit=False,
    )


# Async session factory - also lazy
_async_session_factory = None


def get_async_session_factory():
    """Get the async session factory."""
    global _async_session_factory
    if _async_session_factory is None:
        _async_session_factory = _get_async_session()
    return _async_session_factory


# Alias for backward compatibility - callable that returns the factory
async_session = get_async_session_factory


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency for FastAPI to get database session.

    Usage:
        @app.get("/items")
        async def get_items(db: AsyncSession = Depends(get_db)):
            ...
    """
    factory = get_async_session_factory()
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        else:
            await session.commit()


async def init_db() -> None:
    """
    Initialize database tables — TEST ENVIRONMENT ONLY.

    In production and development, schema management is handled exclusively
    by Alembic (``alembic upgrade head``). Calling ``create_all`` in those
    environments would silently bypass migration tracking and leave the
    alembic_version table out of sync.

    This function is intentionally restricted to ``settings.env == "testing"``
    so that the test suite can spin up a fresh in-memory SQLite database
    without requiring a real migration run. Do NOT call this from application
    startup code.

    Creates all tables defined in the ORM models.
    Safe to call multiple times (uses CREATE TABLE IF NOT EXISTS).

    Handles the race condition when multiple uvicorn workers start
    simultaneously and both try to create tables on the same SQLite
    file. SQLAlchemy's create_all uses checkfirst=True, but with
    concurrent connections the check-then-create is not atomic,
    so we catch and retry on "already exists" errors.
    """
    if settings.env != "testing":
        raise RuntimeError(
            "init_db() must only be called in the testing environment. "
            "Use 'alembic upgrade head' to manage schema in production/development."
        )

    import asyncio
    from sqlalchemy.exc import OperationalError
    from retire.db.models import Base, SimulationJobORM
    from retire.db.audit import AuditLogORM
    from retire.db.jobs import JobORM

    # Force model registration
    _ = AuditLogORM, JobORM, SimulationJobORM

    max_retries = 3
    for attempt in range(max_retries):
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            logger.info("Database tables initialized")
            return
        except OperationalError as e:
            if "already exists" in str(e) and attempt < max_retries - 1:
                # Race condition with another worker — wait briefly and retry.
                # On retry, checkfirst=True will see the table exists and skip it.
                logger.warning(
                    f"Table creation race detected (attempt {attempt + 1}/{max_retries}), "
                    f"retrying in {0.5 * (attempt + 1)}s..."
                )
                await asyncio.sleep(0.5 * (attempt + 1))
            else:
                raise

    logger.info("Database tables initialized")


async def drop_db() -> None:
    """
    Drop all database tables.

    WARNING: This is destructive! Only use for testing or development reset.
    """
    from retire.db.models import Base

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

    logger.warning("All database tables dropped")


async def check_db_connection() -> bool:
    """
    Check if database is accessible.

    Returns:
        True if connection successful, False otherwise
    """
    from sqlalchemy import text

    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception as e:
        logger.error(f"Database connection failed: {e}")
        return False


async def get_db_info() -> dict:
    """
    Get database connection information.

    Returns:
        Dict with database name, version, and connection stats
    """
    from sqlalchemy import text

    db_url = settings.database_url

    try:
        if _is_sqlite(db_url):
            async with engine.connect() as conn:
                result = await conn.execute(text("SELECT sqlite_version()"))
                version = result.scalar()
                return {
                    "database": "SQLite",
                    "version": version,
                    "backend": "aiosqlite",
                    "path": db_url.split("///")[-1] if "///" in db_url else "in-memory",
                }
        else:
            async with engine.connect() as conn:
                result = await conn.execute(text("SELECT version()"))
                version = result.scalar()
                result = await conn.execute(text("SELECT current_database()"))
                db_name = result.scalar()
                result = await conn.execute(
                    text(
                        "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database()"
                    )
                )
                connections = result.scalar()
                return {
                    "database": db_name,
                    "version": version,
                    "connections": connections,
                    "pool_size": engine.pool.size(),
                    "pool_checked_out": engine.pool.checkedout(),
                }
    except Exception as e:
        logger.error(f"Failed to get database info: {e}")
        return {"error": str(e)}


# TRANSACTION MANAGER

try:
    from retire.db.transactions import (
        TransactionManager,
        create_transaction_manager,
        IsolationLevel,
    )

    _tx_manager: Optional[TransactionManager] = None

    def get_transaction_manager() -> TransactionManager:
        """
        Get the transaction manager instance (singleton).
        """
        global _tx_manager
        if _tx_manager is None:
            _tx_manager = create_transaction_manager(async_session)
        return _tx_manager
except ImportError:
    # Transaction manager may not be available in all configurations
    IsolationLevel = None
    TransactionManager = None

    def get_transaction_manager():
        raise NotImplementedError("Transaction manager not available")


# EXPORTS

__all__ = [
    # Core
    "engine",
    "async_session",
    "get_db",
    # Utilities
    "redact_db_url",
    # Lifecycle
    "init_db",
    "drop_db",
    "check_db_connection",
    "get_db_info",
    # Transactions
    "get_transaction_manager",
    "IsolationLevel",
    "TransactionManager",
]
