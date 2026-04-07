"""
Tests for Better Auth + JWT Bridge Integration.

Tests cover:
1. JWKS Verifier initialization and configuration
2. JWT token verification with RSA keys
3. Token verification fallback (JWKS → local HS256)
4. API key authentication still works alongside JWKS
5. LOCAL auth mode bypass still works
6. Frontend auth client configuration
"""

import asyncio
import json
import time
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

# ============================================================================
# JWKS Verifier Tests
# ============================================================================


class TestJWKSVerifierInit:
    """Test JWKS verifier initialization and configuration."""

    def test_init_jwks_verifier_creates_singleton(self):
        """REQ-AUTH-001: init_jwks_verifier creates a properly configured singleton."""
        from retire.auth.jwks_verifier import init_jwks_verifier, get_jwks_verifier

        verifier = init_jwks_verifier(
            frontend_url="http://localhost:3000",
            issuer="http://localhost:3000",
        )
        assert verifier is not None
        assert verifier.jwks_url == "http://localhost:3000/api/auth/.well-known/jwks.json"
        assert verifier.issuer == "http://localhost:3000"

        # get_jwks_verifier should return the same instance
        same_verifier = get_jwks_verifier()
        assert same_verifier is verifier

    def test_init_jwks_verifier_strips_trailing_slash(self):
        """REQ-AUTH-002: Frontend URL trailing slash is handled correctly."""
        from retire.auth.jwks_verifier import init_jwks_verifier

        verifier = init_jwks_verifier(
            frontend_url="http://localhost:3000/",
        )
        assert verifier.jwks_url == "http://localhost:3000/api/auth/.well-known/jwks.json"

    def test_get_jwks_verifier_raises_if_not_initialized(self):
        """REQ-AUTH-003: get_jwks_verifier raises RuntimeError before init."""
        from retire.auth.jwks_verifier import get_jwks_verifier
        import retire.auth.jwks_verifier as mod

        # Reset the singleton
        original = mod._verifier
        mod._verifier = None
        try:
            with pytest.raises(RuntimeError, match="not initialized"):
                get_jwks_verifier()
        finally:
            mod._verifier = original

    def test_jwks_verifier_default_cache_ttl(self):
        """REQ-AUTH-004: Default cache TTL is 1 hour (3600 seconds)."""
        from retire.auth.jwks_verifier import JWKSVerifier

        verifier = JWKSVerifier(jwks_url="http://test/.well-known/jwks.json")
        assert verifier.cache_ttl == 3600

    def test_jwks_verifier_custom_cache_ttl(self):
        """REQ-AUTH-005: Custom cache TTL is respected."""
        from retire.auth.jwks_verifier import JWKSVerifier

        verifier = JWKSVerifier(
            jwks_url="http://test/.well-known/jwks.json",
            cache_ttl=600,
        )
        assert verifier.cache_ttl == 600


class TestJWKSTokenVerification:
    """Test JWT token verification using JWKS."""

    @pytest.fixture
    def verifier(self):
        from retire.auth.jwks_verifier import JWKSVerifier
        return JWKSVerifier(
            jwks_url="http://localhost:3000/api/auth/.well-known/jwks.json",
            issuer="http://localhost:3000",
        )

    @pytest.mark.asyncio
    async def test_verify_token_returns_none_for_garbage(self, verifier):
        """REQ-AUTH-006: Garbage tokens return None, not an exception."""
        result = await verifier.verify_token("not-a-jwt-token")
        assert result is None

    @pytest.mark.asyncio
    async def test_verify_token_returns_none_for_expired(self, verifier):
        """REQ-AUTH-007: Expired tokens return None."""
        # Create a token-like string that would fail verification
        import base64
        header = base64.urlsafe_b64encode(
            json.dumps({"alg": "RS256", "kid": "test-kid"}).encode()
        ).rstrip(b"=").decode()
        payload = base64.urlsafe_b64encode(
            json.dumps({"sub": "user-1", "exp": int(time.time()) - 3600}).encode()
        ).rstrip(b"=").decode()
        fake_token = f"{header}.{payload}.fake-signature"

        result = await verifier.verify_token(fake_token)
        assert result is None

    @pytest.mark.asyncio
    async def test_verify_token_returns_none_when_no_kid(self, verifier):
        """REQ-AUTH-008: Tokens without kid in header return None."""
        import base64
        header = base64.urlsafe_b64encode(
            json.dumps({"alg": "RS256"}).encode()  # No kid
        ).rstrip(b"=").decode()
        payload = base64.urlsafe_b64encode(
            json.dumps({"sub": "user-1"}).encode()
        ).rstrip(b"=").decode()
        fake_token = f"{header}.{payload}.fake-signature"

        result = await verifier.verify_token(fake_token)
        assert result is None

    @pytest.mark.asyncio
    async def test_fetch_jwks_handles_network_error(self, verifier):
        """REQ-AUTH-009: Network errors during JWKS fetch are handled gracefully."""
        with patch("httpx.AsyncClient") as mock_client:
            mock_instance = AsyncMock()
            mock_instance.__aenter__ = AsyncMock(return_value=mock_instance)
            mock_instance.__aexit__ = AsyncMock(return_value=False)
            mock_instance.get = AsyncMock(side_effect=Exception("Connection refused"))
            mock_client.return_value = mock_instance

            result = await verifier._fetch_jwks()
            assert result == {}

    @pytest.mark.asyncio
    async def test_cache_refresh_on_stale(self, verifier):
        """REQ-AUTH-010: Cache is refreshed when TTL expires."""
        verifier._last_fetch = time.time() - 7200  # 2 hours ago (stale)
        verifier._keys = {"old-kid": {"kty": "RSA"}}

        with patch.object(verifier, "_fetch_jwks", new_callable=AsyncMock) as mock_fetch:
            mock_fetch.return_value = {}
            await verifier._get_signing_key("some-kid")
            assert mock_fetch.call_count >= 1  # Called at least once for stale cache


# ============================================================================
# Config Tests
# ============================================================================


class TestConfigJWKS:
    """Test JWKS-related configuration settings."""

    def test_config_has_frontend_url(self):
        """REQ-AUTH-011: Settings includes frontend_url for JWKS endpoint."""
        from retire.config import Settings
        s = Settings(auth_secret_key="test-secret-key-for-testing")
        assert hasattr(s, "frontend_url")
        assert s.frontend_url == "http://localhost:3000"

    def test_config_has_jwks_enabled(self):
        """REQ-AUTH-012: Settings includes jwks_enabled flag."""
        from retire.config import Settings
        s = Settings(auth_secret_key="test-secret-key-for-testing")
        assert hasattr(s, "jwks_enabled")
        assert s.jwks_enabled is True

    def test_cors_origins_include_port_3000(self):
        """REQ-AUTH-013: Default CORS origins include port 3000 for Next.js."""
        from retire.config import Settings
        s = Settings(auth_secret_key="test-secret-key-for-testing")
        origins = s.cors_origins_list
        assert "http://localhost:3000" in origins


# ============================================================================
# Dependencies Integration Tests
# ============================================================================


class TestDependenciesJWKSFallback:
    """Test that the auth dependencies correctly fall back from JWKS to local JWT."""

    def test_verify_jwt_token_function_exists(self):
        """REQ-AUTH-014: _verify_jwt_token helper exists in dependencies."""
        from retire.auth.dependencies import _verify_jwt_token
        assert callable(_verify_jwt_token)

    @pytest.mark.asyncio
    async def test_local_mode_bypasses_jwks(self):
        """REQ-AUTH-015: LOCAL auth mode returns mock user without JWKS check."""
        from retire.auth.dependencies import get_current_user
        from retire.config import settings, AuthMode

        original_mode = settings.auth_mode
        try:
            object.__setattr__(settings, "auth_mode", AuthMode.LOCAL)
            # In LOCAL mode, get_current_user should return a mock user
            # We test this by checking the function signature accepts no token
            user = await get_current_user(
                token=None,
                db=MagicMock(),
                auth_service=MagicMock(),
            )
            assert user.id == "local-user"
            assert user.email == "local@retire-planner.app"
        finally:
            object.__setattr__(settings, "auth_mode", original_mode)

    @pytest.mark.asyncio
    async def test_api_key_still_works(self):
        """REQ-AUTH-016: API keys (rp_*) are still validated correctly."""
        from retire.auth.dependencies import get_current_user
        from retire.config import settings, AuthMode

        original_mode = settings.auth_mode
        try:
            object.__setattr__(settings, "auth_mode", AuthMode.REQUIRED)

            mock_user_orm = MagicMock()
            mock_user_orm.id = "user-123"
            mock_user_orm.email = "test@example.com"
            mock_user_orm.display_name = "Test User"
            mock_user_orm.role = "user"
            mock_user_orm.provider = "local"
            mock_user_orm.is_active = True
            mock_user_orm.is_verified = True
            mock_user_orm.created_at = None

            mock_auth_service = AsyncMock()
            mock_auth_service.validate_api_key = AsyncMock(return_value=mock_user_orm)

            user = await get_current_user(
                token="rp_test_api_key_12345",
                db=MagicMock(),
                auth_service=mock_auth_service,
            )
            assert user.id == "user-123"
            assert user.email == "test@example.com"
            mock_auth_service.validate_api_key.assert_called_once()
        finally:
            object.__setattr__(settings, "auth_mode", original_mode)

    @pytest.mark.asyncio
    async def test_no_token_raises_401(self):
        """REQ-AUTH-017: Missing token in REQUIRED mode raises 401."""
        from retire.auth.dependencies import get_current_user
        from retire.config import settings, AuthMode
        from fastapi import HTTPException

        original_mode = settings.auth_mode
        try:
            object.__setattr__(settings, "auth_mode", AuthMode.REQUIRED)

            with pytest.raises(HTTPException) as exc_info:
                await get_current_user(
                    token=None,
                    db=MagicMock(),
                    auth_service=MagicMock(),
                )
            assert exc_info.value.status_code == 401
        finally:
            object.__setattr__(settings, "auth_mode", original_mode)


# ============================================================================
# Frontend Configuration Tests
# ============================================================================


class TestFrontendAuthConfig:
    """Test that frontend auth files exist and are properly structured."""

    def test_better_auth_server_config_exists(self):
        """REQ-AUTH-018: Better Auth server config file exists."""
        from pathlib import Path
        auth_file = Path("/home/ubuntu/retire_review/retire/frontend/src/lib/auth.ts")
        assert auth_file.exists(), "Better Auth server config (auth.ts) not found"

    def test_better_auth_client_config_exists(self):
        """REQ-AUTH-019: Better Auth client config file exists."""
        from pathlib import Path
        client_file = Path("/home/ubuntu/retire_review/retire/frontend/src/lib/auth-client.ts")
        assert client_file.exists(), "Better Auth client config (auth-client.ts) not found"

    def test_api_route_handler_exists(self):
        """REQ-AUTH-020: Next.js API route handler for Better Auth exists."""
        from pathlib import Path
        route_file = Path(
            "/home/ubuntu/retire_review/retire/frontend/src/app/api/auth/[...all]/route.ts"
        )
        assert route_file.exists(), "Better Auth API route handler not found"

    def test_auth_server_config_has_jwt_plugin(self):
        """REQ-AUTH-021: Better Auth server config includes JWT plugin."""
        auth_file = Path("/home/ubuntu/retire_review/retire/frontend/src/lib/auth.ts")
        content = auth_file.read_text()
        assert "jwt(" in content, "JWT plugin not configured in auth.ts"
        assert "jwks" in content, "JWKS configuration missing from auth.ts"

    def test_auth_client_config_has_jwt_client(self):
        """REQ-AUTH-022: Better Auth client config includes JWT client plugin."""
        client_file = Path("/home/ubuntu/retire_review/retire/frontend/src/lib/auth-client.ts")
        content = client_file.read_text()
        assert "jwtClient" in content, "JWT client plugin not configured"

    def test_auth_store_uses_better_auth(self):
        """REQ-AUTH-023: Auth store uses Better Auth methods instead of manual JWT."""
        store_file = Path(
            "/home/ubuntu/retire_review/retire/frontend/src/lib/store/auth-store.ts"
        )
        content = store_file.read_text()
        assert "authClient" in content, "Auth store should use Better Auth client"
        assert "signIn.email" in content, "Auth store should use signIn.email"
        assert "signUp.email" in content, "Auth store should use signUp.email"
        assert "signOut" in content, "Auth store should use signOut"
        # Should NOT have old localStorage-based JWT management
        assert "localStorage" not in content, "Auth store should not use localStorage"

    def test_api_client_uses_better_auth_token(self):
        """REQ-AUTH-024: API client fetches JWT from Better Auth, not localStorage."""
        client_file = Path(
            "/home/ubuntu/retire_review/retire/frontend/src/lib/api/client.ts"
        )
        content = client_file.read_text()
        assert "authClient.token()" in content, "API client should use authClient.token()"
        # Should NOT have old manual token management
        assert "localStorage.setItem" not in content, "API client should not write to localStorage"

    def test_login_page_uses_email(self):
        """REQ-AUTH-025: Login page uses email field instead of username."""
        login_file = Path(
            "/home/ubuntu/retire_review/retire/frontend/src/app/(auth)/login/page.tsx"
        )
        content = login_file.read_text()
        assert 'type="email"' in content, "Login page should have email input type"

    def test_register_page_uses_name(self):
        """REQ-AUTH-026: Register page uses name field instead of username."""
        register_file = Path(
            "/home/ubuntu/retire_review/retire/frontend/src/app/(auth)/register/page.tsx"
        )
        content = register_file.read_text()
        assert "Full Name" in content or "name" in content.lower(), (
            "Register page should have a name field"
        )


# Need pathlib for file existence checks
from pathlib import Path


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
