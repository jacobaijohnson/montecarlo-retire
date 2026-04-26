# Database Migrations

Schema migrations for Monte Carlo Retire are managed by [Alembic](https://alembic.sqlalchemy.org/).

## Configuration

The database URL is read from the `RETIRE_DATABASE_URL` environment variable via
`retire.config.settings`. You do **not** need to set `sqlalchemy.url` in `alembic.ini`;
it is intentionally absent.

## Common commands

### Apply all pending migrations (upgrade to latest)

```bash
alembic upgrade head
```

### Create a new migration

Always use `--autogenerate` so Alembic compares your models against the live schema:

```bash
alembic revision --autogenerate -m "brief description of change"
```

Review the generated file in `migrations/versions/` before committing — autogenerate
is a starting point, not a guarantee.

### Downgrade one revision

```bash
alembic downgrade -1
```

### Downgrade to the very beginning (drops all managed tables)

```bash
alembic downgrade base
```

### Show current revision

```bash
alembic current
```

### Show migration history

```bash
alembic history --verbose
```

## Existing installations (pre-Alembic)

Databases created before Alembic was introduced (before commit `603cce3`) were
initialized by `Base.metadata.create_all`. Their schema matches the initial revision
but the `alembic_version` table does not exist.

**Run this once before the first `alembic upgrade`:**

```bash
alembic stamp head
```

This records the current head revision in `alembic_version` without running any DDL,
so subsequent upgrades apply correctly.

## Notes

- `render_as_batch=True` is set in `migrations/env.py` for SQLite compatibility
  (SQLite does not support `ALTER TABLE ... ADD COLUMN ... NOT NULL` without a default).
- For PostgreSQL, batch mode is a no-op; native `ALTER TABLE` is used directly.
- `init_db()` in `src/retire/db/engine.py` is restricted to `settings.env == "testing"`.
  Never call it in production; always use `alembic upgrade head` instead.
