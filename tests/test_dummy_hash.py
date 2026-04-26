"""
tests/test_dummy_hash.py

Tests for the _DUMMY_HASH timing fix (change D).

Covers:
- _DUMMY_HASH is a valid bcrypt hash (bcrypt.checkpw does not raise).
- Verifying a wrong password against _DUMMY_HASH takes a similar amount of
  wall-clock time as a normal bcrypt verification (~within 50 ms).
"""

from __future__ import annotations

import os
import time

import bcrypt
import pytest

os.environ.setdefault("RETIRE_ENV", "testing")
os.environ.setdefault("RETIRE_AUTH_SECRET_KEY", "test-secret-key-dummy-hash-tests32c!")
os.environ.setdefault("RETIRE_DATABASE_URL", "sqlite+aiosqlite:///:memory:")

from retire.auth.service import _DUMMY_HASH


class TestDummyHash:
    def test_dummy_hash_is_valid_bcrypt(self):
        """_DUMMY_HASH must be parseable by bcrypt without raising."""
        # If the hash is malformed, bcrypt.checkpw raises ValueError.
        try:
            result = bcrypt.checkpw(b"some_password", _DUMMY_HASH.encode())
        except Exception as exc:
            pytest.fail(f"_DUMMY_HASH is not a valid bcrypt hash: {exc}")
        # It should return False (wrong password), not raise.
        assert result is False

    def test_dummy_hash_starts_with_bcrypt_prefix(self):
        """Bcrypt hashes always start with '$2b$' (or $2a$/$2y$)."""
        assert _DUMMY_HASH.startswith(("$2b$", "$2a$", "$2y$")), (
            f"_DUMMY_HASH does not look like a bcrypt hash: {_DUMMY_HASH[:10]!r}"
        )

    def test_dummy_hash_timing_comparable_to_real_bcrypt(self):
        """
        Timing guard: verifying against _DUMMY_HASH should take roughly the same
        time as verifying against a freshly hashed password (both go through the
        full bcrypt cost factor).  We allow a generous 50 ms tolerance.
        """
        real_hash = bcrypt.hashpw(b"RealPassword1!", bcrypt.gensalt()).decode()

        # Warm up (avoid cold-start noise)
        bcrypt.checkpw(b"x", real_hash.encode())
        bcrypt.checkpw(b"x", _DUMMY_HASH.encode())

        iterations = 3

        t0 = time.perf_counter()
        for _ in range(iterations):
            bcrypt.checkpw(b"wrong_password_1234", real_hash.encode())
        real_time = (time.perf_counter() - t0) / iterations

        t0 = time.perf_counter()
        for _ in range(iterations):
            bcrypt.checkpw(b"wrong_password_1234", _DUMMY_HASH.encode())
        dummy_time = (time.perf_counter() - t0) / iterations

        diff_ms = abs(real_time - dummy_time) * 1000
        assert diff_ms < 50, (
            f"_DUMMY_HASH timing differs from real bcrypt by {diff_ms:.1f} ms (>50 ms). "
            "This may indicate _DUMMY_HASH is not a proper bcrypt hash."
        )
