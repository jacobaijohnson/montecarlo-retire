"""
tests/test_cors_validation.py

Tests for the CORS wildcard-origin guard (change E).

Covers:
- _validate_cors_origins(["*"], allow_credentials=True) → raises ValueError
- _validate_cors_origins(["null"], allow_credentials=True) → raises ValueError
- _validate_cors_origins(["https://example.com"], allow_credentials=True) → ok
- _validate_cors_origins(["*"], allow_credentials=False) → ok (no credentials)
"""

from __future__ import annotations

import pytest

from retire.main import _validate_cors_origins


class TestValidateCorsOrigins:
    def test_wildcard_with_credentials_raises(self):
        with pytest.raises(
            ValueError, match="cannot be combined with allow_credentials=True"
        ):
            _validate_cors_origins(["*"], allow_credentials=True)

    def test_null_origin_with_credentials_raises(self):
        with pytest.raises(
            ValueError, match="cannot be combined with allow_credentials=True"
        ):
            _validate_cors_origins(["null"], allow_credentials=True)

    def test_mixed_wildcard_in_list_with_credentials_raises(self):
        """Wildcard anywhere in the list should be caught."""
        with pytest.raises(ValueError):
            _validate_cors_origins(["https://example.com", "*"], allow_credentials=True)

    def test_explicit_origin_with_credentials_ok(self):
        origins = ["https://app.example.com", "https://admin.example.com"]
        result = _validate_cors_origins(origins, allow_credentials=True)
        assert result == origins

    def test_wildcard_without_credentials_ok(self):
        """Wildcard is allowed when credentials are not required."""
        result = _validate_cors_origins(["*"], allow_credentials=False)
        assert result == ["*"]

    def test_empty_list_ok(self):
        result = _validate_cors_origins([], allow_credentials=True)
        assert result == []

    def test_localhost_origins_with_credentials_ok(self):
        """Localhost is an explicit origin (not a wildcard), should be allowed."""
        origins = ["http://localhost:3000", "http://127.0.0.1:3000"]
        result = _validate_cors_origins(origins, allow_credentials=True)
        assert result == origins
