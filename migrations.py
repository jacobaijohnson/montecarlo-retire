#!/usr/bin/env python3
"""
PostgreSQL Database Migration Script

Comprehensive migration script for PostgreSQL databases.
This is the only supported database for production use.

Usage:
    python migrations.py init          # Initialize database with all tables
    python migrations.py status        # Check database status and missing tables
    python migrations.py migrate       # Run pending migrations
    python migrations.py pgaudit       # Set up pgaudit extension (optional)
    python migrations.py --help        # Show help

Environment:
    RETIRE_DATABASE_URL  PostgreSQL connection string (required)
                         Example: postgresql+asyncpg://user:pass@localhost:5432/retire

Docker:
    docker-compose up -d postgres      # Start PostgreSQL
    python migrations.py migrate       # Run migrations
"""

import asyncio
import sys
import os
from datetime import datetime, timezone

# Add project root to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))


async def get_engine():
    """Get database engine based on environment."""
    from retire.db.engine import engine
    return engine


async def get_existing_tables(engine) -> set[str]:
    """Get list of existing tables in database."""
    from sqlalchemy import text

    async with engine.connect() as conn:
        result = await conn.execute(text(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
        ))
        rows = result.fetchall()
        return {row[0] for row in rows}


async def get_required_tables() -> set[str]:
    """Get list of all tables defined in ORM models."""
    from retire.db.models import Base, SimulationJobORM
    from retire.db.audit import AuditLogORM
    from retire.db.jobs import JobORM
    from retire.auth.passkeys import PasskeyCredentialORM, PasskeyChallengeORM

    # Force model registration
    _ = AuditLogORM, JobORM, SimulationJobORM, PasskeyCredentialORM, PasskeyChallengeORM

    return set(Base.metadata.tables.keys())


async def init_database():
    """Initialize database with all tables."""
    from retire.db.models import Base, SimulationJobORM
    from retire.db.audit import AuditLogORM
    from retire.db.jobs import JobORM
    from retire.auth.passkeys import PasskeyCredentialORM, PasskeyChallengeORM

    # Ensure all models are imported
    _ = AuditLogORM, JobORM, SimulationJobORM, PasskeyCredentialORM, PasskeyChallengeORM

    engine = await get_engine()

    print("🔧 Initializing database...")
    print(f"   Database: {engine.url}")

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Verify tables were created
    tables = await get_existing_tables(engine)
    required = await get_required_tables()

    print(f"\n✅ Created {len(tables)} tables:")
    for table in sorted(tables):
        marker = "🆕" if table in required else "  "
        print(f"   {marker} {table}")

    return True


async def check_status():
    """Check database status and report missing tables."""
    engine = await get_engine()

    print("📊 Database Status")
    print(f"   URL: {engine.url}")
    print()

    existing = await get_existing_tables(engine)
    required = await get_required_tables()

    missing = required - existing
    extra = existing - required
    present = required & existing

    if present:
        print(f"✅ Present tables ({len(present)}):")
        for table in sorted(present):
            print(f"   • {table}")

    if missing:
        print(f"\n❌ Missing tables ({len(missing)}):")
        for table in sorted(missing):
            print(f"   • {table}")

    if extra:
        print(f"\n⚠️  Extra tables (not in models) ({len(extra)}):")
        for table in sorted(extra):
            print(f"   • {table}")

    if not missing:
        print("\n✅ Database is up to date!")
        return True
    else:
        print(f"\n⚠️  Run 'python migrations.py migrate' to create missing tables")
        return False


async def run_migrations():
    """Run pending migrations to create missing tables."""
    from retire.db.models import Base, SimulationJobORM
    from retire.db.audit import AuditLogORM
    from retire.db.jobs import JobORM
    from retire.auth.passkeys import PasskeyCredentialORM, PasskeyChallengeORM

    # Ensure all models are imported
    _ = AuditLogORM, JobORM, SimulationJobORM, PasskeyCredentialORM, PasskeyChallengeORM

    engine = await get_engine()

    print("🔄 Running migrations...")
    print(f"   Database: {engine.url}")
    print()

    existing_before = await get_existing_tables(engine)
    required = await get_required_tables()
    missing = required - existing_before

    if not missing:
        print("✅ No migrations needed - database is up to date!")
        return True

    print(f"📝 Creating {len(missing)} missing table(s):")
    for table in sorted(missing):
        print(f"   • {table}")

    # Create all tables (create_all is idempotent)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Verify
    existing_after = await get_existing_tables(engine)
    created = existing_after - existing_before

    print(f"\n✅ Migration complete! Created {len(created)} table(s)")

    # Record migration
    await record_migration(engine, f"Created tables: {', '.join(sorted(created))}")

    return True


async def record_migration(engine, description: str):
    """Record migration in migrations table."""
    from sqlalchemy import text

    async with engine.begin() as conn:
        # Create migrations tracking table if not exists
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS _migrations (
                id SERIAL PRIMARY KEY,
                applied_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
                description TEXT NOT NULL
            )
        """))

        await conn.execute(
            text("INSERT INTO _migrations (description) VALUES (:desc)"),
            {"desc": description}
        )


async def show_migration_history(engine):
    """Show migration history if available."""
    from sqlalchemy import text

    try:
        async with engine.connect() as conn:
            result = await conn.execute(text(
                "SELECT applied_at, description FROM _migrations ORDER BY applied_at DESC LIMIT 10"
            ))
            rows = result.fetchall()

            if rows:
                print("\n📜 Recent migrations:")
                for row in rows:
                    print(f"   {row[0]} - {row[1]}")
    except Exception:
        pass  # Table doesn't exist yet


async def setup_pgaudit(engine):
    """Set up pgaudit extension if available (PostgreSQL only)."""
    from sqlalchemy import text

    if engine.dialect.name != "postgresql":
        print("⚠️  pgaudit is only available for PostgreSQL")
        return False

    print("🔧 Setting up pgaudit extension...")

    try:
        async with engine.begin() as conn:
            # Try to create extension
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pgaudit"))
            print("✅ pgaudit extension enabled")

            # Check if extension is loaded
            result = await conn.execute(text(
                "SELECT * FROM pg_extension WHERE extname = 'pgaudit'"
            ))
            if result.fetchone():
                print("   Extension is active")
            else:
                print("   ⚠️  Extension created but may need server restart")

            return True
    except Exception as e:
        print(f"⚠️  Could not enable pgaudit: {e}")
        print("   This is optional - the app will work without it")
        return False


def print_help():
    """Print help message."""
    print(__doc__)
    print("\nCommands:")
    print("  init      Initialize database with all tables (same as migrate)")
    print("  status    Check which tables exist and which are missing")
    print("  migrate   Create missing tables (safe to run multiple times)")
    print("  pgaudit   Set up pgaudit extension")
    print()
    print("Environment:")
    print("  RETIRE_DATABASE_URL  PostgreSQL connection string (required)")
    print("                       Example: postgresql+asyncpg://user:pass@localhost:5432/retire")
    print()
    print("Quick Start:")
    print("  docker-compose up -d postgres")
    print("  python migrations.py migrate")


async def main():
    """Main entry point."""
    if len(sys.argv) < 2:
        print_help()
        return

    command = sys.argv[1].lower()

    if command in ("--help", "-h", "help"):
        print_help()
    elif command == "init":
        await init_database()
    elif command == "status":
        await check_status()
    elif command == "migrate":
        await run_migrations()
    elif command == "pgaudit":
        engine = await get_engine()
        await setup_pgaudit(engine)
    else:
        print(f"Unknown command: {command}")
        print_help()
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
