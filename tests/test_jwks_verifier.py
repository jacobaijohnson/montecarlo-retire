"""
Tests for JWKS verifier security hardening.

Covers:
- Algorithm allowlist (algorithm confusion prevention)
- JWKS host validation (SSRF prevention)
- Token-type enforcement (access vs refresh)
"""

from __future__ import annotations

import base64
import json
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_fake_token(alg: str, kid: str = "test-kid", extra_claims: dict | None = None) -> str:
    """Build a structurally valid JWT with arbitrary alg/kid — signature is fake."""
    header = base64.urlsafe_b64encode(
        json.dumps({"alg": alg, "kid": kid, "typ": "JWT"}).encode()
    ).rstrip(b"=").decode()
    payload_data = {
        "sub": "user-123",
        "email": "test@example.com",
        "iss": "http://localhost:3000",
        "aud": "http://localhost:8000",
        "iat": int(time.time()),
        "exp": int(time.time()) + 3600,
        "token_type": "access",
    }
    if extra_claims:
        payload_data.update(extra_claims)
    payload = base64.urlsafe_b64encode(
        json.dumps(payload_data).encode()
    ).rstrip(b"=").decode()
    return f"{header}.{payload}.fakesig"


# ---------------------------------------------------------------------------
# Algorithm allowlist
# ---------------------------------------------------------------------------


class TestAlgorithmAllowlist:
    """REQ-SEC-001: Algorithm confusion — only RS256/ES256 accepted."""

    @pytest.mark.asyncio
    async def test_algorithm_allowlist_rejects_hs256(self):
        """
        Feed a JWKS where signing_key has alg=HS256; verify decode fails
        with InvalidAlgorithmError BEFORE jwt.decode is reached.

        This prevents algorithm-confusion attacks where an attacker swaps an
        RS256 token to HS256 and signs it with the public key as an HMAC secret.
        """
        from jwt import InvalidAlgorithmError
        from retire.adapters.outbound.better_auth.jwks_verifier import JWKSVerifier

        verifier = JWKSVerifier(
            jwks_url="http://localhost:3000/api/auth/.well-known/jwks.json",
        )
        # Pre-load the key cache with an HS256 key.
        verifier._keys = {
            "test-kid": {"kty": "oct", "alg": "HS256", "kid": "test-kid"},
        }
        verifier._last_fetch = time.time()

        token = _make_fake_token(alg="HS256")

        # Should raise InvalidAlgorithmError (not silently return None).
        with pytest.raises(InvalidAlgorithmError):
            await verifier.verify_token(token)

    @pytest.mark.asyncio
    async def test_algorithm_allowlist_rejects_none_alg(self):
        """Algorithm 'none' must be rejected."""
        from jwt import InvalidAlgorithmError
        from retire.adapters.outbound.better_auth.jwks_verifier import JWKSVerifier

        verifier = JWKSVerifier(
            jwks_url="http://localhost:3000/api/auth/.well-known/jwks.json",
        )
        verifier._keys = {"k": {"kty": "oct", "alg": "none", "kid": "k"}}
        verifier._last_fetch = time.time()

        token = _make_fake_token(alg="none", kid="k")
        with pytest.raises(InvalidAlgorithmError):
            await verifier.verify_token(token)

    @pytest.mark.asyncio
    async def test_algorithm_allowlist_accepts_rs256_header(self):
        """RS256 in the header passes the allowlist gate (may fail later on sig)."""
        from retire.adapters.outbound.better_auth.jwks_verifier import JWKSVerifier

        verifier = JWKSVerifier(
            jwks_url="http://localhost:3000/api/auth/.well-known/jwks.json",
        )
        # No keys loaded — will fail at the signing-key lookup, not the alg check.
        verifier._keys = {}
        verifier._last_fetch = time.time()

        token = _make_fake_token(alg="RS256")
        # Should return None (no key) rather than raise InvalidAlgorithmError.
        with patch.object(verifier, "_fetch_jwks", new_callable=AsyncMock) as mock_fetch:
            mock_fetch.return_value = {}
            result = await verifier.verify_token(token)
        assert result is None  # No key found — not an algorithm rejection

    def test_allowed_jwks_algorithms_constant(self):
        """ALLOWED_JWKS_ALGORITHMS must contain exactly RS256 and ES256."""
        from retire.adapters.outbound.better_auth.jwks_verifier import ALLOWED_JWKS_ALGORITHMS

        assert "RS256" in ALLOWED_JWKS_ALGORITHMS
        assert "ES256" in ALLOWED_JWKS_ALGORITHMS
        # HS256 and 'none' must NOT be present.
        assert "HS256" not in ALLOWED_JWKS_ALGORITHMS
        assert "none" not in ALLOWED_JWKS_ALGORITHMS


# ---------------------------------------------------------------------------
# JWKS host validation (SSRF)
# ---------------------------------------------------------------------------


class TestValidateJwksHost:
    """REQ-SEC-002: SSRF — private/link-local/metadata IPs and hosts are rejected."""

    def test_validate_jwks_host_rejects_private_ip(self):
        """Private RFC-1918 IP must raise ValueError."""
        from retire.adapters.outbound.better_auth.jwks_verifier import _validate_jwks_host

        with pytest.raises(ValueError, match="private"):
            _validate_jwks_host("https://192.168.1.1/jwks.json")

    def test_validate_jwks_host_rejects_metadata(self):
        """AWS/GCP IMDS IP must raise ValueError."""
        from retire.adapters.outbound.better_auth.jwks_verifier import _validate_jwks_host

        with pytest.raises(ValueError):
            _validate_jwks_host("http://169.254.169.254/jwks.json")

    def test_validate_jwks_host_rejects_loopback(self):
        """Loopback IP must raise ValueError (unless allow_internal_jwks)."""
        from retire.adapters.outbound.better_auth.jwks_verifier import _validate_jwks_host
        from retire.config import settings

        original = settings.allow_internal_jwks
        try:
            object.__setattr__(settings, "allow_internal_jwks", False)
            with pytest.raises(ValueError):
                _validate_jwks_host("https://127.0.0.1/jwks.json")
        finally:
            object.__setattr__(settings, "allow_internal_jwks", original)

    def test_validate_jwks_host_rejects_gcp_metadata_hostname(self):
        """GCP metadata hostname must raise ValueError."""
        from retire.adapters.outbound.better_auth.jwks_verifier import _validate_jwks_host

        with pytest.raises(ValueError, match="reserved"):
            _validate_jwks_host("https://metadata.google.internal/jwks.json")

    def test_validate_jwks_host_rejects_http_in_production(self):
        """http:// scheme must raise ValueError when allow_insecure_jwks=False."""
        from retire.adapters.outbound.better_auth.jwks_verifier import _validate_jwks_host
        from retire.config import settings

        original = settings.allow_insecure_jwks
        try:
            object.__setattr__(settings, "allow_insecure_jwks", False)
            with pytest.raises(ValueError, match="https"):
                _validate_jwks_host("http://example.com/jwks.json")
        finally:
            object.__setattr__(settings, "allow_insecure_jwks", original)

    def test_validate_jwks_host_accepts_public_https(self):
        """A legitimate public HTTPS URL must pass."""
        from retire.adapters.outbound.better_auth.jwks_verifier import _validate_jwks_host

        result = _validate_jwks_host("https://auth.example.com/.well-known/jwks.json")
        assert result == "https://auth.example.com/.well-known/jwks.json"

    def test_validate_jwks_host_accepts_http_when_flag_set(self):
        """http:// URL is accepted when allow_insecure_jwks=True (dev mode)."""
        from retire.adapters.outbound.better_auth.jwks_verifier import _validate_jwks_host
        from retire.config import settings

        original = settings.allow_insecure_jwks
        try:
            object.__setattr__(settings, "allow_insecure_jwks", True)
            result = _validate_jwks_host("http://localhost:3000/jwks.json")
            assert result == "http://localhost:3000/jwks.json"
        finally:
            object.__setattr__(settings, "allow_insecure_jwks", original)


# ---------------------------------------------------------------------------
# Token-type enforcement
# ---------------------------------------------------------------------------


class TestTokenTypeEnforcement:
    """REQ-SEC-003: Only access tokens accepted as Bearer tokens."""

    @pytest.mark.asyncio
    async def test_token_type_enforcement(self):
        """A refresh token (token_type='refresh') must be rejected as Bearer."""
        from fastapi import HTTPException
        from retire.auth.dependencies import _verify_jwt_token
        from retire.config import settings, AuthMode

        original_mode = settings.auth_mode
        original_jwks = settings.jwks_enabled
        try:
            object.__setattr__(settings, "auth_mode", AuthMode.REQUIRED)
            object.__setattr__(settings, "jwks_enabled", True)

            # Mock the JWKS verifier to return claims with token_type="refresh".
            mock_verifier = MagicMock()
            mock_verifier.verify_token = AsyncMock(
                return_value={
                    "sub": "user-123",
                    "email": "test@example.com",
                    "token_type": "refresh",
                    "iss": "http://localhost:3000",
                    "aud": "http://localhost:8000",
                    "iat": int(time.time()),
                    "exp": int(time.time()) + 3600,
                }
            )

            with patch(
                "retire.adapters.outbound.better_auth.jwks_verifier.get_jwks_verifier",
                return_value=mock_verifier,
            ):
                with pytest.raises(HTTPException) as exc_info:
                    await _verify_jwt_token(
                        token="fake.token.here",
                        auth_service=MagicMock(),
                        db=AsyncMock(),
                    )
                assert exc_info.value.status_code == 401
                assert "access token" in exc_info.value.detail.lower()
        finally:
            object.__setattr__(settings, "auth_mode", original_mode)
            object.__setattr__(settings, "jwks_enabled", original_jwks)

    @pytest.mark.asyncio
    async def test_access_token_type_is_accepted(self):
        """A token with token_type='access' is not rejected by the type check."""
        from retire.auth.dependencies import _verify_jwt_token
        from retire.config import settings, AuthMode
        from unittest.mock import AsyncMock, MagicMock, patch

        original_mode = settings.auth_mode
        original_jwks = settings.jwks_enabled
        try:
            object.__setattr__(settings, "auth_mode", AuthMode.REQUIRED)
            object.__setattr__(settings, "jwks_enabled", True)

            mock_verifier = MagicMock()
            mock_verifier.verify_token = AsyncMock(
                return_value={
                    "sub": "user-123",
                    "email": "test@example.com",
                    "token_type": "access",
                    "iss": "http://localhost:3000",
                    "aud": "http://localhost:8000",
                    "iat": int(time.time()),
                    "exp": int(time.time()) + 3600,
                }
            )

            # Provide a mock DB session that finds no user (returns None)
            # so the function falls through to local HS256 — we just care it
            # doesn't raise on token_type.
            mock_db = AsyncMock()
            execute_result = MagicMock()
            execute_result.scalar_one_or_none.return_value = None
            mock_db.execute = AsyncMock(return_value=execute_result)

            with patch(
                "retire.adapters.outbound.better_auth.jwks_verifier.get_jwks_verifier",
                return_value=mock_verifier,
            ):
                mock_auth_service = MagicMock()
                mock_auth_service.decode_token = MagicMock(return_value=None)
                # Should NOT raise HTTPException for token_type enforcement.
                result = await _verify_jwt_token(
                    token="fake.token.here",
                    auth_service=mock_auth_service,
                    db=mock_db,
                )
                # Result may be None (user not found), but NOT a 401 from type check.
                assert result is None
        finally:
            object.__setattr__(settings, "auth_mode", original_mode)
            object.__setattr__(settings, "jwks_enabled", original_jwks)


# ---------------------------------------------------------------------------
# Negative-cache / lock
# ---------------------------------------------------------------------------


class TestNegativeCacheAndLock:
    """REQ-SEC-004: Failed JWKS fetch engages 30 s backoff."""

    @pytest.mark.asyncio
    async def test_negative_cache_prevents_repeated_fetches(self):
        """After a failed fetch, _get_signing_key should not call _fetch_jwks again."""
        from retire.adapters.outbound.better_auth.jwks_verifier import JWKSVerifier, _NEGATIVE_CACHE_TTL

        verifier = JWKSVerifier(
            jwks_url="http://localhost:3000/api/auth/.well-known/jwks.json",
        )
        # Simulate a recent failed fetch.
        verifier._last_failed_fetch = time.time()
        verifier._last_fetch = 0  # Force stale

        with patch.object(verifier, "_fetch_jwks", new_callable=AsyncMock) as mock_fetch:
            await verifier._get_signing_key("some-kid")
            # Fetch should be suppressed by negative cache.
            mock_fetch.assert_not_called()

    @pytest.mark.asyncio
    async def test_negative_cache_expires_after_ttl(self):
        """After TTL expires, _get_signing_key should attempt a fetch again."""
        from retire.adapters.outbound.better_auth.jwks_verifier import JWKSVerifier, _NEGATIVE_CACHE_TTL

        verifier = JWKSVerifier(
            jwks_url="http://localhost:3000/api/auth/.well-known/jwks.json",
        )
        # Simulate an expired negative cache entry.
        verifier._last_failed_fetch = time.time() - (_NEGATIVE_CACHE_TTL + 5)
        verifier._last_fetch = 0  # Force stale

        with patch.object(verifier, "_fetch_jwks", new_callable=AsyncMock) as mock_fetch:
            mock_fetch.return_value = {}
            await verifier._get_signing_key("some-kid")
            mock_fetch.assert_called()

    def test_verifier_has_asyncio_lock(self):
        """JWKSVerifier must initialise with an asyncio.Lock."""
        import asyncio
        from retire.adapters.outbound.better_auth.jwks_verifier import JWKSVerifier

        verifier = JWKSVerifier(jwks_url="http://localhost:3000/.well-known/jwks.json")
        assert isinstance(verifier._lock, asyncio.Lock)
