"""
Integration tests for authentication API endpoints.

Tests cover:
- Registration endpoint
- Login endpoints (form and JSON)
- Token refresh
- Logout
- User profile
- API key management
- Auth status endpoint
- Role-based access control
"""

import os

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession

# Set test environment before imports
os.environ["RETIRE_ENV"] = "testing"
os.environ["RETIRE_AUTH_MODE"] = "optional"
os.environ["RETIRE_AUTH_SECRET_KEY"] = "test-secret-key-for-testing-only"
# Use PostgreSQL if RETIRE_DATABASE_URL is already set, otherwise fall back to SQLite
# Note: SQLite won't work with PostgreSQL-specific features like JSONB
if "RETIRE_DATABASE_URL" not in os.environ:
    os.environ["RETIRE_DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"

from tests.conftest_auth import (
    async_engine,
    db_session,
    auth_service,
    valid_user_create,
    test_user,
    owner_user,
    second_user,
    user_tokens,
    owner_tokens,
    test_api_key,
)


# TEST CLIENT FIXTURE

@pytest_asyncio.fixture
async def test_app(async_engine):
    """Create a test application with test database."""
    from retire.main import app
    from retire.db.engine import get_db
    from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

    # Create session factory for test database
    test_session_factory = async_sessionmaker(
        async_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    # Override the get_db dependency
    async def override_get_db():
        async with test_session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise
            else:
                await session.commit()

    app.dependency_overrides[get_db] = override_get_db

    yield app

    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def client(test_app) -> AsyncClient:
    """Create an async test client."""
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


# REGISTRATION TESTS

class TestRegistrationEndpoint:
    """Tests for POST /api/auth/register."""

    @pytest.mark.asyncio
    async def test_register_new_user(self, client: AsyncClient):
        """New user registration should succeed."""
        response = await client.post(
            "/api/auth/register",
            json={
                "email": "newuser@example.com",
                "password": "SecurePass123",
                "display_name": "New User",
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert data["email"] == "newuser@example.com"
        assert data["display_name"] == "New User"
        assert "id" in data

    @pytest.mark.asyncio
    async def test_register_first_user_is_owner(self, client: AsyncClient):
        """First registered user should be owner."""
        response = await client.post(
            "/api/auth/register",
            json={
                "email": "firstowner@example.com",
                "password": "OwnerPass123",
                "display_name": "First Owner",
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert data["role"] == "owner"

    @pytest.mark.asyncio
    async def test_register_duplicate_email_fails(self, client: AsyncClient):
        """Registering with existing email should fail."""
        # Register first user
        await client.post(
            "/api/auth/register",
            json={
                "email": "duplicate@example.com",
                "password": "FirstPass123",
            },
        )

        # Try to register with same email
        response = await client.post(
            "/api/auth/register",
            json={
                "email": "duplicate@example.com",
                "password": "SecondPass123",
            },
        )

        assert response.status_code == 409

    @pytest.mark.asyncio
    async def test_register_invalid_password(self, client: AsyncClient):
        """Registration with weak password should fail validation."""
        response = await client.post(
            "/api/auth/register",
            json={
                "email": "weakpass@example.com",
                "password": "weak",  # Too short, no uppercase, no digit
            },
        )

        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_register_invalid_email(self, client: AsyncClient):
        """Registration with invalid email should fail."""
        response = await client.post(
            "/api/auth/register",
            json={
                "email": "not-an-email",
                "password": "ValidPass123",
            },
        )

        assert response.status_code == 422


# LOGIN TESTS

class TestLoginEndpoints:
    """Tests for login endpoints."""

    @pytest.mark.asyncio
    async def test_login_form_success(self, client: AsyncClient):
        """Login with form data should return tokens."""
        # Register user first
        await client.post(
            "/api/auth/register",
            json={
                "email": "loginform@example.com",
                "password": "FormPass123",
            },
        )

        # Login with form data
        response = await client.post(
            "/api/auth/login",
            data={
                "username": "loginform@example.com",
                "password": "FormPass123",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"

    @pytest.mark.asyncio
    async def test_login_json_success(self, client: AsyncClient):
        """Login with JSON body should return tokens."""
        # Register user first
        await client.post(
            "/api/auth/register",
            json={
                "email": "loginjson@example.com",
                "password": "JsonPass123",
            },
        )

        # Login with JSON
        response = await client.post(
            "/api/auth/login/json",
            json={
                "email": "loginjson@example.com",
                "password": "JsonPass123",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data

    @pytest.mark.asyncio
    async def test_login_wrong_password(self, client: AsyncClient):
        """Login with wrong password should fail."""
        # Register user first
        await client.post(
            "/api/auth/register",
            json={
                "email": "wrongpass@example.com",
                "password": "CorrectPass123",
            },
        )

        # Try to login with wrong password
        response = await client.post(
            "/api/auth/login",
            data={
                "username": "wrongpass@example.com",
                "password": "WrongPass123",
            },
        )

        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_login_nonexistent_user(self, client: AsyncClient):
        """Login with non-existent user should fail."""
        response = await client.post(
            "/api/auth/login",
            data={
                "username": "nonexistent@example.com",
                "password": "AnyPass123",
            },
        )

        assert response.status_code == 401


# TOKEN REFRESH TESTS

class TestTokenRefresh:
    """Tests for POST /api/auth/refresh."""

    @pytest.mark.asyncio
    async def test_refresh_token_success(self, client: AsyncClient):
        """Valid refresh token should return new access token."""
        # Register and login
        await client.post(
            "/api/auth/register",
            json={
                "email": "refresh@example.com",
                "password": "RefreshPass123",
            },
        )

        login_response = await client.post(
            "/api/auth/login/json",
            json={
                "email": "refresh@example.com",
                "password": "RefreshPass123",
            },
        )
        tokens = login_response.json()

        # Refresh the token
        response = await client.post(
            "/api/auth/refresh",
            params={"refresh_token": tokens["refresh_token"]},
        )

        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        # The refresh token should remain the same
        assert data["refresh_token"] == tokens["refresh_token"]

    @pytest.mark.asyncio
    async def test_refresh_invalid_token(self, client: AsyncClient):
        """Invalid refresh token should fail."""
        response = await client.post(
            "/api/auth/refresh",
            params={"refresh_token": "invalid-token"},
        )

        assert response.status_code == 401


# USER PROFILE TESTS

class TestUserProfile:
    """Tests for GET /api/auth/me."""

    @pytest.mark.asyncio
    async def test_get_profile_authenticated(self, client: AsyncClient):
        """Authenticated user should get their profile."""
        # Register and login
        await client.post(
            "/api/auth/register",
            json={
                "email": "profile@example.com",
                "password": "ProfilePass123",
                "display_name": "Profile User",
            },
        )

        login_response = await client.post(
            "/api/auth/login/json",
            json={
                "email": "profile@example.com",
                "password": "ProfilePass123",
            },
        )
        tokens = login_response.json()

        # Get profile
        response = await client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["email"] == "profile@example.com"
        assert data["display_name"] == "Profile User"

    @pytest.mark.asyncio
    async def test_get_profile_unauthenticated(self, client: AsyncClient):
        """Unauthenticated request should fail."""
        response = await client.get("/api/auth/me")

        assert response.status_code == 401


# AUTH STATUS TESTS

class TestAuthStatus:
    """Tests for GET /api/auth/status."""

    @pytest.mark.asyncio
    async def test_auth_status_returns_config(self, client: AsyncClient):
        """Auth status should return authentication configuration."""
        response = await client.get("/api/auth/status")

        assert response.status_code == 200
        data = response.json()
        assert "auth_mode" in data
        assert "oauth_enabled" in data
        assert "registration_enabled" in data


# API KEY TESTS

class TestAPIKeyEndpoints:
    """Tests for API key management endpoints."""

    @pytest.mark.asyncio
    async def test_create_api_key(self, client: AsyncClient):
        """Authenticated user should be able to create API key."""
        # Register and login
        await client.post(
            "/api/auth/register",
            json={
                "email": "apikey@example.com",
                "password": "ApiKeyPass123",
            },
        )

        login_response = await client.post(
            "/api/auth/login/json",
            json={
                "email": "apikey@example.com",
                "password": "ApiKeyPass123",
            },
        )
        tokens = login_response.json()

        # Create API key
        response = await client.post(
            "/api/auth/api-keys",
            json={"name": "Test API Key", "expires_in_days": 30},
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )

        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "Test API Key"
        assert data["key"].startswith("rp_")
        assert "expires_at" in data

    @pytest.mark.asyncio
    async def test_list_api_keys(self, client: AsyncClient):
        """User should be able to list their API keys."""
        # Register and login
        await client.post(
            "/api/auth/register",
            json={
                "email": "listkeys@example.com",
                "password": "ListKeysPass123",
            },
        )

        login_response = await client.post(
            "/api/auth/login/json",
            json={
                "email": "listkeys@example.com",
                "password": "ListKeysPass123",
            },
        )
        tokens = login_response.json()

        # Create some API keys
        await client.post(
            "/api/auth/api-keys",
            json={"name": "Key 1"},
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )
        await client.post(
            "/api/auth/api-keys",
            json={"name": "Key 2"},
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )

        # List keys
        response = await client.get(
            "/api/auth/api-keys",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        assert all("key_prefix" in key for key in data)

    @pytest.mark.asyncio
    async def test_revoke_api_key(self, client: AsyncClient):
        """User should be able to revoke their API key."""
        # Register and login
        await client.post(
            "/api/auth/register",
            json={
                "email": "revokekey@example.com",
                "password": "RevokePass123",
            },
        )

        login_response = await client.post(
            "/api/auth/login/json",
            json={
                "email": "revokekey@example.com",
                "password": "RevokePass123",
            },
        )
        tokens = login_response.json()

        # Create API key
        create_response = await client.post(
            "/api/auth/api-keys",
            json={"name": "Revokable Key"},
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )
        key_data = create_response.json()

        # Revoke the key
        response = await client.delete(
            f"/api/auth/api-keys/{key_data['key_prefix']}",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )

        assert response.status_code == 204

    @pytest.mark.asyncio
    async def test_authenticate_with_api_key(self, client: AsyncClient):
        """API key should be usable for authentication."""
        # Register and login
        await client.post(
            "/api/auth/register",
            json={
                "email": "useapikey@example.com",
                "password": "UseApiPass123",
            },
        )

        login_response = await client.post(
            "/api/auth/login/json",
            json={
                "email": "useapikey@example.com",
                "password": "UseApiPass123",
            },
        )
        tokens = login_response.json()

        # Create API key
        create_response = await client.post(
            "/api/auth/api-keys",
            json={"name": "Auth Key"},
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )
        key_data = create_response.json()

        # Use API key to access profile
        response = await client.get(
            "/api/auth/me",
            headers={"X-API-Key": key_data["key"]},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["email"] == "useapikey@example.com"


# LOGOUT TESTS

class TestLogout:
    """Tests for POST /api/auth/logout."""

    @pytest.mark.asyncio
    async def test_logout_success(self, client: AsyncClient):
        """Logout should succeed for authenticated user."""
        # Register and login
        await client.post(
            "/api/auth/register",
            json={
                "email": "logout@example.com",
                "password": "LogoutPass123",
            },
        )

        login_response = await client.post(
            "/api/auth/login/json",
            json={
                "email": "logout@example.com",
                "password": "LogoutPass123",
            },
        )
        tokens = login_response.json()

        # Logout
        response = await client.post(
            "/api/auth/logout",
            params={"refresh_token": tokens["refresh_token"]},
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )

        assert response.status_code == 204

    @pytest.mark.asyncio
    async def test_logout_revokes_refresh_token(self, client: AsyncClient):
        """Logout should revoke the refresh token."""
        # Register and login
        await client.post(
            "/api/auth/register",
            json={
                "email": "logoutrevoke@example.com",
                "password": "RevokePass123",
            },
        )

        login_response = await client.post(
            "/api/auth/login/json",
            json={
                "email": "logoutrevoke@example.com",
                "password": "RevokePass123",
            },
        )
        tokens = login_response.json()

        # Logout with refresh token
        await client.post(
            "/api/auth/logout",
            params={"refresh_token": tokens["refresh_token"]},
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )

        # Try to use the refresh token
        response = await client.post(
            "/api/auth/refresh",
            params={"refresh_token": tokens["refresh_token"]},
        )

        assert response.status_code == 401


# ADMIN ENDPOINT TESTS

class TestAdminEndpoints:
    """Tests for admin-only endpoints."""

    @pytest.mark.asyncio
    async def test_list_users_as_owner(self, client: AsyncClient):
        """Owner should be able to list all users."""
        # Register owner (first user)
        await client.post(
            "/api/auth/register",
            json={
                "email": "ownerlist@example.com",
                "password": "OwnerPass123",
            },
        )

        # Register another user
        await client.post(
            "/api/auth/register",
            json={
                "email": "otheruser@example.com",
                "password": "OtherPass123",
            },
        )

        # Login as owner
        login_response = await client.post(
            "/api/auth/login/json",
            json={
                "email": "ownerlist@example.com",
                "password": "OwnerPass123",
            },
        )
        tokens = login_response.json()

        # List users
        response = await client.get(
            "/api/auth/users",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert len(data) >= 2

    @pytest.mark.asyncio
    async def test_list_users_as_regular_user_fails(self, client: AsyncClient):
        """Regular user should not be able to list users."""
        # Register owner (first user)
        await client.post(
            "/api/auth/register",
            json={
                "email": "owner2@example.com",
                "password": "OwnerPass123",
            },
        )

        # Register regular user
        await client.post(
            "/api/auth/register",
            json={
                "email": "regular@example.com",
                "password": "RegularPass123",
            },
        )

        # Login as regular user
        login_response = await client.post(
            "/api/auth/login/json",
            json={
                "email": "regular@example.com",
                "password": "RegularPass123",
            },
        )
        tokens = login_response.json()

        # Try to list users
        response = await client.get(
            "/api/auth/users",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )

        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_delete_user_as_owner(self, client: AsyncClient):
        """Owner should be able to delete other users."""
        # Register owner (first user)
        await client.post(
            "/api/auth/register",
            json={
                "email": "ownerdelete@example.com",
                "password": "OwnerPass123",
            },
        )

        # Register user to delete
        delete_response = await client.post(
            "/api/auth/register",
            json={
                "email": "todelete@example.com",
                "password": "DeletePass123",
            },
        )
        user_to_delete = delete_response.json()

        # Login as owner
        login_response = await client.post(
            "/api/auth/login/json",
            json={
                "email": "ownerdelete@example.com",
                "password": "OwnerPass123",
            },
        )
        tokens = login_response.json()

        # Delete the user
        response = await client.delete(
            f"/api/auth/users/{user_to_delete['id']}",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )

        assert response.status_code == 204

    @pytest.mark.asyncio
    async def test_cannot_delete_owner(self, client: AsyncClient):
        """Owner should not be able to delete themselves."""
        # Register owner (first user)
        register_response = await client.post(
            "/api/auth/register",
            json={
                "email": "selfdelete@example.com",
                "password": "SelfPass123",
            },
        )
        owner = register_response.json()

        # Login as owner
        login_response = await client.post(
            "/api/auth/login/json",
            json={
                "email": "selfdelete@example.com",
                "password": "SelfPass123",
            },
        )
        tokens = login_response.json()

        # Try to delete self
        response = await client.delete(
            f"/api/auth/users/{owner['id']}",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )

        assert response.status_code == 400
