"""
Integration tests for the authentication service.

Tests cover:
- User registration and management
- Password hashing and verification
- JWT token creation, validation, and refresh
- API key management
- Account lockout on failed logins
- Token revocation
- OAuth user creation
"""

import hashlib
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest_auth import (
    async_engine,
    db_session,
    auth_service,
    valid_user_create,
    test_user,
    owner_user,
    second_user,
    user_tokens,
    test_api_key,
    create_expired_token,
    create_locked_user,
)
from retire.db.models import UserORM, APIKeyORM, RefreshTokenORM
from retire.auth.service import AuthService
from retire.auth.models import (
    UserCreate,
    UserRole,
    AuthProvider,
    APIKeyCreate,
    OAuthUserInfo,
)


# USER REGISTRATION TESTS

class TestUserRegistration:
    """Tests for user registration."""

    @pytest.mark.asyncio
    async def test_create_first_user_becomes_owner(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
    ):
        """First user in the system should become owner."""
        user_create = UserCreate(
            email="first@example.com",
            password="FirstPass123",
            display_name="First User",
        )

        user = await auth_service.create_user(db_session, user_create)
        await db_session.commit()

        assert user is not None
        assert user.role == UserRole.OWNER
        assert user.email == "first@example.com"

    @pytest.mark.asyncio
    async def test_create_second_user_is_regular_user(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
        owner_user: UserORM,
    ):
        """Second user should be a regular user, not owner."""
        user_create = UserCreate(
            email="second@example.com",
            password="SecondPass123",
            display_name="Second User",
        )

        user = await auth_service.create_user(db_session, user_create)
        await db_session.commit()

        assert user is not None
        assert user.role == UserRole.USER

    @pytest.mark.asyncio
    async def test_create_user_with_duplicate_email_fails(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
        test_user: UserORM,
    ):
        """Attempting to create a user with existing email should fail."""
        duplicate_create = UserCreate(
            email=test_user.email,
            password="DuplicatePass123",
            display_name="Duplicate User",
        )

        user = await auth_service.create_user(db_session, duplicate_create)

        assert user is None

    @pytest.mark.asyncio
    async def test_create_user_email_is_lowercased(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
    ):
        """Email should be stored in lowercase."""
        user_create = UserCreate(
            email="UPPERCASE@EXAMPLE.COM",
            password="UpperPass123",
            display_name="Uppercase User",
        )

        user = await auth_service.create_user(db_session, user_create)
        await db_session.commit()

        assert user.email == "uppercase@example.com"

    @pytest.mark.asyncio
    async def test_user_password_is_hashed(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
        valid_user_create: UserCreate,
    ):
        """Password should be stored as a hash, not plaintext."""
        await auth_service.create_user(db_session, valid_user_create)
        await db_session.commit()

        user_orm = await auth_service.get_user_by_email(db_session, valid_user_create.email)

        assert user_orm.hashed_password is not None
        assert user_orm.hashed_password != valid_user_create.password
        assert user_orm.hashed_password.startswith("$2b$")  # bcrypt hash


# PASSWORD VERIFICATION TESTS

class TestPasswordVerification:
    """Tests for password hashing and verification."""

    def test_hash_password(self, auth_service: AuthService):
        """Password hashing should produce bcrypt hash."""
        password = "TestPassword123"
        hashed = auth_service.hash_password(password)

        assert hashed != password
        assert hashed.startswith("$2b$")

    def test_verify_password_correct(self, auth_service: AuthService):
        """Correct password should verify successfully."""
        password = "TestPassword123"
        hashed = auth_service.hash_password(password)

        assert auth_service.verify_password(password, hashed) is True

    def test_verify_password_incorrect(self, auth_service: AuthService):
        """Incorrect password should fail verification."""
        password = "TestPassword123"
        hashed = auth_service.hash_password(password)

        assert auth_service.verify_password("WrongPassword", hashed) is False


# AUTHENTICATION TESTS

class TestAuthentication:
    """Tests for user authentication."""

    @pytest.mark.asyncio
    async def test_authenticate_with_correct_credentials(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
        valid_user_create: UserCreate,
    ):
        """User should authenticate with correct email and password."""
        await auth_service.create_user(db_session, valid_user_create)
        await db_session.commit()

        user = await auth_service.authenticate_user(
            db_session,
            valid_user_create.email,
            valid_user_create.password,
        )

        assert user is not None
        assert user.email == valid_user_create.email.lower()

    @pytest.mark.asyncio
    async def test_authenticate_with_wrong_password(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
        test_user: UserORM,
    ):
        """Authentication should fail with wrong password."""
        user = await auth_service.authenticate_user(
            db_session,
            test_user.email,
            "WrongPassword123",
        )

        assert user is None

    @pytest.mark.asyncio
    async def test_authenticate_nonexistent_user(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
    ):
        """Authentication should fail for non-existent user."""
        user = await auth_service.authenticate_user(
            db_session,
            "nonexistent@example.com",
            "AnyPassword123",
        )

        assert user is None

    @pytest.mark.asyncio
    async def test_authenticate_updates_last_login(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
        valid_user_create: UserCreate,
    ):
        """Successful authentication should update last_login timestamp."""
        await auth_service.create_user(db_session, valid_user_create)
        await db_session.commit()

        before = datetime.now(timezone.utc)

        await auth_service.authenticate_user(
            db_session,
            valid_user_create.email,
            valid_user_create.password,
        )
        await db_session.commit()

        user_orm = await auth_service.get_user_by_email(db_session, valid_user_create.email)

        assert user_orm.last_login is not None
        # Compare timezone-aware datetimes (PostgreSQL returns tz-aware)
        last_login = user_orm.last_login
        if last_login.tzinfo is None:
            last_login = last_login.replace(tzinfo=timezone.utc)
        assert last_login >= before

    @pytest.mark.asyncio
    async def test_failed_login_increments_attempts(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
        test_user: UserORM,
    ):
        """Failed login should increment login_attempts counter."""
        initial_attempts = test_user.login_attempts

        await auth_service.authenticate_user(
            db_session,
            test_user.email,
            "WrongPassword",
        )
        await db_session.commit()

        await db_session.refresh(test_user)
        assert test_user.login_attempts == initial_attempts + 1

    @pytest.mark.asyncio
    async def test_account_lockout_after_max_attempts(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
        valid_user_create: UserCreate,
    ):
        """Account should be locked after max failed attempts."""
        await auth_service.create_user(db_session, valid_user_create)
        await db_session.commit()

        # Attempt to login with wrong password 5 times
        for _ in range(5):
            await auth_service.authenticate_user(
                db_session,
                valid_user_create.email,
                "WrongPassword",
            )
            await db_session.commit()

        user_orm = await auth_service.get_user_by_email(db_session, valid_user_create.email)

        assert user_orm.login_attempts >= 5
        assert user_orm.locked_until is not None
        # Compare timezone-aware datetimes (PostgreSQL returns tz-aware)
        locked_until = user_orm.locked_until
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        assert locked_until > datetime.now(timezone.utc)

    @pytest.mark.asyncio
    async def test_locked_account_cannot_login(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
    ):
        """Locked account should not be able to login even with correct password."""
        locked_user = await create_locked_user(db_session, auth_service)

        user = await auth_service.authenticate_user(
            db_session,
            locked_user.email,
            "LockedPass123",
        )

        assert user is None


# JWT TOKEN TESTS

class TestJWTTokens:
    """Tests for JWT token creation and validation."""

    def test_create_access_token(self, auth_service: AuthService):
        """Access token should be created with correct claims."""
        token = auth_service.create_access_token(
            user_id="user-123",
            email="test@example.com",
            role="user",
        )

        assert token is not None
        assert isinstance(token, str)

        # Decode and verify
        token_data = auth_service.decode_token(token)
        assert token_data is not None
        assert token_data.user_id == "user-123"
        assert token_data.email == "test@example.com"
        assert token_data.role == UserRole.USER
        assert token_data.token_type == "access"

    def test_create_refresh_token(self, auth_service: AuthService):
        """Refresh token should be created with hash and expiry."""
        token, token_hash, expires_at = auth_service.create_refresh_token("user-123")

        assert token is not None
        assert token_hash is not None
        assert expires_at > datetime.now(timezone.utc)

        # Verify hash matches
        expected_hash = hashlib.sha256(token.encode()).hexdigest()
        assert token_hash == expected_hash

    @pytest.mark.asyncio
    async def test_create_tokens_stores_refresh_in_db(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
        test_user: UserORM,
    ):
        """Creating tokens should store refresh token hash in database."""
        tokens = await auth_service.create_tokens(db_session, test_user)
        await db_session.commit()

        # Check refresh token is stored
        result = await db_session.execute(
            select(RefreshTokenORM).where(RefreshTokenORM.user_id == test_user.id)
        )
        stored_token = result.scalar_one_or_none()

        assert stored_token is not None
        assert stored_token.revoked is False

    def test_decode_valid_token(self, auth_service: AuthService):
        """Valid token should decode successfully."""
        token = auth_service.create_access_token(
            user_id="user-123",
            email="test@example.com",
            role="user",
        )

        token_data = auth_service.decode_token(token)

        assert token_data is not None
        assert token_data.user_id == "user-123"

    def test_decode_expired_token_returns_none(self, auth_service: AuthService):
        """Expired token should return None."""
        expired_token = create_expired_token(auth_service, "user-123")

        token_data = auth_service.decode_token(expired_token)

        assert token_data is None

    def test_decode_invalid_signature_returns_none(self, auth_service: AuthService):
        """Token with invalid signature should return None."""
        # Create token with a different (but sufficiently long) secret key
        import jwt as pyjwt
        payload = {
            "sub": "user-123",
            "email": "test@example.com",
            "role": "user",
            "type": "access",
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
            "iat": datetime.now(timezone.utc),
        }
        invalid_token = pyjwt.encode(
            payload,
            "this-is-a-wrong-secret-key-that-is-long-enough-for-hs256",
            algorithm="HS256"
        )

        token_data = auth_service.decode_token(invalid_token)

        assert token_data is None

    @pytest.mark.asyncio
    async def test_refresh_access_token(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
        test_user: UserORM,
    ):
        """Valid refresh token should generate new access token."""
        tokens = await auth_service.create_tokens(db_session, test_user)
        await db_session.commit()

        new_tokens = await auth_service.refresh_access_token(
            db_session,
            tokens.refresh_token,
        )

        assert new_tokens is not None
        assert new_tokens.access_token is not None
        # Refresh token should remain the same
        assert new_tokens.refresh_token == tokens.refresh_token

    @pytest.mark.asyncio
    async def test_revoke_refresh_token(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
        test_user: UserORM,
    ):
        """Revoking refresh token should prevent future use."""
        tokens = await auth_service.create_tokens(db_session, test_user)
        await db_session.commit()

        # Revoke the token
        result = await auth_service.revoke_refresh_token(db_session, tokens.refresh_token)
        await db_session.commit()

        assert result is True

        # Try to use revoked token
        new_tokens = await auth_service.refresh_access_token(
            db_session,
            tokens.refresh_token,
        )

        assert new_tokens is None


# API KEY TESTS

class TestAPIKeys:
    """Tests for API key management."""

    @pytest.mark.asyncio
    async def test_create_api_key(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
        test_user: UserORM,
    ):
        """API key should be created with correct prefix."""
        key_create = APIKeyCreate(name="Test Key", expires_in_days=30)

        response = await auth_service.create_api_key(db_session, test_user, key_create)
        await db_session.commit()

        assert response.key.startswith("rp_")
        assert response.name == "Test Key"
        assert response.expires_at is not None

    @pytest.mark.asyncio
    async def test_validate_api_key(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
        test_user: UserORM,
    ):
        """Valid API key should return the associated user."""
        key_create = APIKeyCreate(name="Test Key")
        response = await auth_service.create_api_key(db_session, test_user, key_create)
        await db_session.commit()

        validated_user = await auth_service.validate_api_key(db_session, response.key)

        assert validated_user is not None
        assert validated_user.id == test_user.id

    @pytest.mark.asyncio
    async def test_validate_invalid_api_key(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
    ):
        """Invalid API key should return None."""
        validated_user = await auth_service.validate_api_key(
            db_session,
            "rp_invalid_key_12345",
        )

        assert validated_user is None

    @pytest.mark.asyncio
    async def test_validate_api_key_without_prefix(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
    ):
        """API key without proper prefix should return None."""
        validated_user = await auth_service.validate_api_key(
            db_session,
            "no_prefix_key",
        )

        assert validated_user is None

    @pytest.mark.asyncio
    async def test_revoke_api_key(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
        test_user: UserORM,
    ):
        """Revoked API key should no longer validate."""
        key_create = APIKeyCreate(name="Revokable Key")
        response = await auth_service.create_api_key(db_session, test_user, key_create)
        await db_session.commit()

        # Revoke the key
        result = await auth_service.revoke_api_key(
            db_session,
            response.key_prefix,
            test_user,
        )
        await db_session.commit()

        assert result is True

        # Key should no longer validate
        validated_user = await auth_service.validate_api_key(db_session, response.key)
        assert validated_user is None

    @pytest.mark.asyncio
    async def test_api_key_updates_last_used(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
        test_user: UserORM,
    ):
        """Validating API key should update last_used timestamp."""
        key_create = APIKeyCreate(name="Track Usage Key")
        response = await auth_service.create_api_key(db_session, test_user, key_create)
        await db_session.commit()

        before = datetime.now(timezone.utc)

        await auth_service.validate_api_key(db_session, response.key)
        await db_session.commit()

        # Check last_used was updated
        result = await db_session.execute(
            select(APIKeyORM).where(APIKeyORM.key_prefix == response.key_prefix)
        )
        api_key = result.scalar_one()

        assert api_key.last_used is not None
        # Compare timezone-aware datetimes (PostgreSQL returns tz-aware)
        last_used = api_key.last_used
        if last_used.tzinfo is None:
            last_used = last_used.replace(tzinfo=timezone.utc)
        assert last_used >= before


# OAUTH USER TESTS

class TestOAuthUsers:
    """Tests for OAuth user creation and management."""

    @pytest.mark.asyncio
    async def test_create_oauth_user(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
    ):
        """OAuth user should be created from provider info."""
        oauth_info = OAuthUserInfo(
            provider=AuthProvider.GOOGLE,
            provider_id="google_123456",
            email="oauth@gmail.com",
            display_name="OAuth User",
            verified=True,
        )

        user = await auth_service.create_oauth_user(db_session, oauth_info)
        await db_session.commit()

        assert user is not None
        assert user.email == "oauth@gmail.com"
        assert user.provider == AuthProvider.GOOGLE
        assert user.is_verified is True

    @pytest.mark.asyncio
    async def test_oauth_user_has_no_password(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
    ):
        """OAuth user should not have a password hash."""
        oauth_info = OAuthUserInfo(
            provider=AuthProvider.GOOGLE,
            provider_id="google_789",
            email="nopass@gmail.com",
            display_name="No Password User",
            verified=True,
        )

        await auth_service.create_oauth_user(db_session, oauth_info)
        await db_session.commit()

        user_orm = await auth_service.get_user_by_email(db_session, "nopass@gmail.com")

        assert user_orm.hashed_password is None

    @pytest.mark.asyncio
    async def test_oauth_user_cannot_password_auth(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
    ):
        """OAuth-only user should not authenticate with password."""
        oauth_info = OAuthUserInfo(
            provider=AuthProvider.GOOGLE,
            provider_id="google_456",
            email="oauth_only@gmail.com",
            display_name="OAuth Only",
            verified=True,
        )

        await auth_service.create_oauth_user(db_session, oauth_info)
        await db_session.commit()

        # Try password authentication
        user = await auth_service.authenticate_user(
            db_session,
            "oauth_only@gmail.com",
            "AnyPassword123",
        )

        assert user is None

    @pytest.mark.asyncio
    async def test_existing_oauth_user_updates_last_login(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
    ):
        """Re-authenticating OAuth user should update last_login."""
        oauth_info = OAuthUserInfo(
            provider=AuthProvider.GOOGLE,
            provider_id="google_repeat",
            email="repeat@gmail.com",
            display_name="Repeat User",
            verified=True,
        )

        # First login
        await auth_service.create_oauth_user(db_session, oauth_info)
        await db_session.commit()

        first_user = await auth_service.get_user_by_email(db_session, "repeat@gmail.com")
        first_login = first_user.last_login

        # Second login (simulating re-auth)
        await auth_service.create_oauth_user(db_session, oauth_info)
        await db_session.commit()

        await db_session.refresh(first_user)

        assert first_user.last_login >= first_login


# USER LOOKUP TESTS

class TestUserLookup:
    """Tests for user lookup functions."""

    @pytest.mark.asyncio
    async def test_get_user_by_id(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
        test_user: UserORM,
    ):
        """User should be retrievable by ID."""
        found_user = await auth_service.get_user_by_id(db_session, test_user.id)

        assert found_user is not None
        assert found_user.id == test_user.id

    @pytest.mark.asyncio
    async def test_get_user_by_email(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
        test_user: UserORM,
    ):
        """User should be retrievable by email."""
        found_user = await auth_service.get_user_by_email(db_session, test_user.email)

        assert found_user is not None
        assert found_user.email == test_user.email

    @pytest.mark.asyncio
    async def test_get_user_by_email_case_insensitive(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
        test_user: UserORM,
    ):
        """Email lookup should be case-insensitive."""
        found_user = await auth_service.get_user_by_email(
            db_session,
            test_user.email.upper(),
        )

        assert found_user is not None

    @pytest.mark.asyncio
    async def test_get_nonexistent_user_returns_none(
        self,
        db_session: AsyncSession,
        auth_service: AuthService,
    ):
        """Looking up non-existent user should return None."""
        by_id = await auth_service.get_user_by_id(db_session, "nonexistent-id")
        by_email = await auth_service.get_user_by_email(db_session, "nonexistent@example.com")

        assert by_id is None
        assert by_email is None
