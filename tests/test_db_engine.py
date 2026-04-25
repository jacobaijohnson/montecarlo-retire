"""Unit tests for DB URL credential redaction."""

import pytest

from retire.db.engine import redact_db_url


class TestRedactDbUrl:
    def test_redacts_password_in_netloc(self):
        url = "postgresql+asyncpg://user:s3cr3t@localhost:5432/mydb"
        result = redact_db_url(url)
        assert "s3cr3t" not in result
        assert ":***@" in result

    def test_preserves_scheme_host_db(self):
        url = "postgresql+asyncpg://user:s3cr3t@localhost:5432/mydb"
        result = redact_db_url(url)
        assert result.startswith("postgresql+asyncpg://")
        assert "localhost:5432" in result
        assert "/mydb" in result

    def test_no_password_unchanged(self):
        url = "postgresql+asyncpg://user@localhost:5432/mydb"
        assert redact_db_url(url) == url

    def test_sqlite_url_unchanged(self):
        url = "sqlite+aiosqlite:///./retire.db"
        assert redact_db_url(url) == url

    def test_special_chars_in_password(self):
        url = "postgresql+asyncpg://user:p%40ss!@db.example.com:5432/retire"
        result = redact_db_url(url)
        assert "p%40ss!" not in result
        assert ":***@" in result

    def test_pgbouncer_url(self):
        url = "postgresql+asyncpg://retire:hunter2@pgbouncer:6432/retire"
        result = redact_db_url(url)
        assert "hunter2" not in result
        assert "pgbouncer:6432" in result
