import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context

# ---------------------------------------------------------------------------
# Project imports — prepend_sys_path = . in alembic.ini puts the repo root
# on sys.path so these imports resolve whether alembic is run from the repo
# root or from inside the migrations/ directory.
# ---------------------------------------------------------------------------
from retire.config import settings  # noqa: E402  (after sys.path is set)
from retire.db.models import Base  # noqa: E402

# Force registration of models that live outside models.py but share Base.
# Without these imports, autogenerate would miss those tables.
import retire.db.audit  # noqa: F401  registers AuditLogORM
import retire.db.jobs   # noqa: F401  registers JobORM

# ---------------------------------------------------------------------------

# Alembic Config object — provides access to values in the .ini file.
config = context.config

# Interpret the config file for Python logging.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# The metadata object that autogenerate compares against.
target_metadata = Base.metadata


def _get_database_url() -> str:
    """Return the effective database URL for migrations.

    Priority:
    1. RETIRE_DATABASE_URL environment variable (via settings)
    2. Falls back to the default in settings (SQLite self-hosted path)

    Note: for autogenerate / alembic upgrade against PostgreSQL, set
    RETIRE_DATABASE_URL to a postgresql+asyncpg:// connection string.
    For local verification against SQLite, use sqlite+aiosqlite:///....
    """
    return settings.database_url


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    Configures the context with just a URL so we can emit SQL to stdout
    without requiring a live database connection.
    """
    url = _get_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,  # required for SQLite ALTER TABLE emulation
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_as_batch=True,  # required for SQLite ALTER TABLE emulation
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Create an async engine from settings and run migrations online."""
    url = _get_database_url()

    # Build a minimal config dict understood by async_engine_from_config.
    # We bypass config.get_section() because sqlalchemy.url is intentionally
    # absent from alembic.ini (the URL comes from the application settings).
    configuration = {
        "sqlalchemy.url": url,
    }

    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
