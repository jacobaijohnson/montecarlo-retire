"""
Comprehensive WebAuthn/Passkey Tests

Tests for the passkeys module covering:
- Registration flow
- Authentication flow
- Challenge expiry
- Sign count validation
- Credential revocation
"""

import base64
import json
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from retire.auth.passkeys import (
    WebAuthnService,
    PasskeyCredentialORM,
    PasskeyChallengeORM,
    RegistrationOptionsRequest,
    RegistrationCredential,
    AuthenticationOptionsRequest,
    AuthenticationCredential,
    PasskeyInfo,
)


@pytest.fixture
def mock_db():
    """Create a mock database session."""
    db = AsyncMock(spec=AsyncSession)
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.refresh = AsyncMock()
    db.delete = AsyncMock()
    db.get = AsyncMock(return_value=None)

    # Create a mock result object for execute() that returns sync scalars/all
    mock_result = MagicMock()
    mock_scalars = MagicMock()
    mock_scalars.all.return_value = []
    mock_result.scalars.return_value = mock_scalars
    mock_result.scalar_one_or_none.return_value = None
    db.execute = AsyncMock(return_value=mock_result)

    # Store the mock result for tests to modify
    db._mock_result = mock_result
    db._mock_scalars = mock_scalars
    return db


@pytest.fixture
def webauthn_service(mock_db):
    """Create a WebAuthn service instance."""
    return WebAuthnService(
        db=mock_db,
        rp_id="retire.example.com",
        rp_name="Monte Carlo Retire",
        rp_origin="https://retire.example.com",
    )


@pytest.fixture
def sample_user_id():
    """Sample user ID for testing."""
    return str(uuid.uuid4())


@pytest.fixture
def sample_challenge():
    """Sample challenge bytes."""
    import secrets
    challenge = secrets.token_bytes(32)
    challenge_b64 = base64.urlsafe_b64encode(challenge).decode().rstrip('=')
    return challenge, challenge_b64


# REGISTRATION TESTS

class TestRegistrationOptions:
    """Test registration options generation."""

    @pytest.mark.asyncio
    async def test_generate_registration_options_basic(self, webauthn_service, sample_user_id, mock_db):
        """Test basic registration options generation."""
        # Setup mock for no existing credentials
        mock_db.execute.return_value.scalars.return_value.all.return_value = []

        request = RegistrationOptionsRequest(
            user_id=sample_user_id,
            user_email="test@example.com",
            user_display_name="Test User",
        )

        options = await webauthn_service.generate_registration_options(request)

        # Verify options structure
        assert options.challenge is not None
        assert len(options.challenge) > 20  # Base64 encoded 32 bytes
        assert options.rp.id == "retire.example.com"
        assert options.rp.name == "Monte Carlo Retire"
        assert options.user.name == "test@example.com"
        assert options.user.displayName == "Test User"
        assert len(options.pubKeyCredParams) > 0

        # Verify challenge was stored
        assert mock_db.add.called

    @pytest.mark.asyncio
    async def test_generate_registration_options_excludes_existing(self, webauthn_service, sample_user_id, mock_db):
        """Test that existing credentials are excluded."""
        # Setup mock with existing credential
        existing_cred = MagicMock(spec=PasskeyCredentialORM)
        existing_cred.credential_id_b64 = "existing_cred_id_base64"
        existing_cred.transports = '["internal"]'
        mock_db.execute.return_value.scalars.return_value.all.return_value = [existing_cred]

        request = RegistrationOptionsRequest(
            user_id=sample_user_id,
            user_email="test@example.com",
        )

        options = await webauthn_service.generate_registration_options(request)

        assert len(options.excludeCredentials) == 1
        assert options.excludeCredentials[0].id == "existing_cred_id_base64"

    @pytest.mark.asyncio
    async def test_generate_registration_options_resident_key(self, webauthn_service, sample_user_id, mock_db):
        """Test registration with resident key requirement."""
        mock_db.execute.return_value.scalars.return_value.all.return_value = []

        request = RegistrationOptionsRequest(
            user_id=sample_user_id,
            user_email="test@example.com",
            require_resident_key=True,
        )

        options = await webauthn_service.generate_registration_options(request)

        assert options.authenticatorSelection.residentKey == "required"
        assert options.authenticatorSelection.requireResidentKey is True


class TestRegistrationVerification:
    """Test registration verification."""

    @pytest.mark.asyncio
    async def test_verify_registration_invalid_challenge(self, webauthn_service, sample_user_id, mock_db):
        """Test verification with invalid challenge."""
        # Mock no challenge found
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_db.execute.return_value = mock_result

        credential = RegistrationCredential(
            id="cred_id",
            rawId="cred_id",
            type="public-key",
            response={
                "attestationObject": "YXR0ZXN0YXRpb24=",
                "clientDataJSON": "Y2xpZW50RGF0YQ==",
            },
        )

        with pytest.raises(ValueError, match="Invalid or expired challenge"):
            await webauthn_service.verify_registration(
                user_id=sample_user_id,
                credential=credential,
                expected_challenge="invalid_challenge",
            )

    @pytest.mark.asyncio
    async def test_verify_registration_expired_challenge(self, webauthn_service, sample_user_id, mock_db):
        """Test verification with expired challenge."""
        # Mock expired challenge
        expired_challenge = MagicMock(spec=PasskeyChallengeORM)
        expired_challenge.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
        expired_challenge.used = False

        # Return None because query filters by expires_at > now
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_db.execute.return_value = mock_result

        credential = RegistrationCredential(
            id="cred_id",
            rawId="cred_id",
            type="public-key",
            response={
                "attestationObject": "YXR0ZXN0YXRpb24=",
                "clientDataJSON": "Y2xpZW50RGF0YQ==",
            },
        )

        with pytest.raises(ValueError, match="Invalid or expired challenge"):
            await webauthn_service.verify_registration(
                user_id=sample_user_id,
                credential=credential,
                expected_challenge="expired_challenge",
            )


# AUTHENTICATION TESTS

class TestAuthenticationOptions:
    """Test authentication options generation."""

    @pytest.mark.asyncio
    async def test_generate_authentication_options_with_user(self, webauthn_service, sample_user_id, mock_db):
        """Test authentication options with known user."""
        # Setup mock credentials
        cred = MagicMock(spec=PasskeyCredentialORM)
        cred.credential_id_b64 = "user_cred_id"
        cred.transports = '["internal", "hybrid"]'
        mock_db.execute.return_value.scalars.return_value.all.return_value = [cred]

        request = AuthenticationOptionsRequest(user_id=sample_user_id)

        options = await webauthn_service.generate_authentication_options(request)

        assert options.challenge is not None
        assert options.rpId == "retire.example.com"
        assert len(options.allowCredentials) == 1
        assert options.allowCredentials[0].id == "user_cred_id"

    @pytest.mark.asyncio
    async def test_generate_authentication_options_discoverable(self, webauthn_service, mock_db):
        """Test authentication options for discoverable credentials (no user_id)."""
        request = AuthenticationOptionsRequest(user_id=None)

        options = await webauthn_service.generate_authentication_options(request)

        assert options.challenge is not None
        assert len(options.allowCredentials) == 0  # Empty for discoverable


class TestAuthenticationVerification:
    """Test authentication verification."""

    @pytest.mark.asyncio
    async def test_verify_authentication_unknown_credential(self, webauthn_service, mock_db):
        """Test verification with unknown credential."""
        # Mock no credential found
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_db.execute.return_value = mock_result

        credential = AuthenticationCredential(
            id="unknown_cred_id",
            rawId="unknown_cred_id",
            type="public-key",
            response={
                "authenticatorData": "YXV0aERhdGE=",
                "clientDataJSON": "Y2xpZW50RGF0YQ==",
                "signature": "c2lnbmF0dXJl",
            },
        )

        with pytest.raises(ValueError, match="Unknown credential"):
            await webauthn_service.verify_authentication(
                credential=credential,
                expected_challenge="some_challenge",
            )

    @pytest.mark.asyncio
    async def test_verify_authentication_revoked_credential(self, webauthn_service, sample_user_id, mock_db):
        """Test verification with revoked credential."""
        # Mock revoked credential
        revoked_cred = MagicMock(spec=PasskeyCredentialORM)
        revoked_cred.is_active = False
        revoked_cred.user_id = sample_user_id

        # First call returns the credential
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = revoked_cred
        mock_db.execute.return_value = mock_result

        credential = AuthenticationCredential(
            id="revoked_cred_id",
            rawId="revoked_cred_id",
            type="public-key",
            response={
                "authenticatorData": "YXV0aERhdGE=",
                "clientDataJSON": "Y2xpZW50RGF0YQ==",
                "signature": "c2lnbmF0dXJl",
            },
        )

        with pytest.raises(ValueError, match="Credential has been revoked"):
            await webauthn_service.verify_authentication(
                credential=credential,
                expected_challenge="some_challenge",
            )


# SIGN COUNT TESTS

class TestSignCountValidation:
    """Test sign count validation for replay protection."""

    def test_extract_sign_count_valid(self, webauthn_service):
        """Test extracting sign count from authenticator data."""
        # Authenticator data with sign count at bytes 33-36
        # First 32 bytes: rpIdHash, 1 byte flags, then 4 bytes sign count
        auth_data = b'\x00' * 33 + b'\x00\x00\x00\x05'  # Sign count = 5

        sign_count = webauthn_service._extract_sign_count(auth_data)

        assert sign_count == 5

    def test_extract_sign_count_short_data(self, webauthn_service):
        """Test extracting sign count from truncated data."""
        auth_data = b'\x00' * 20  # Too short

        sign_count = webauthn_service._extract_sign_count(auth_data)

        assert sign_count == 0  # Default when data too short


# CREDENTIAL MANAGEMENT TESTS

class TestCredentialManagement:
    """Test credential management operations."""

    @pytest.mark.asyncio
    async def test_list_user_passkeys(self, webauthn_service, sample_user_id, mock_db):
        """Test listing user passkeys."""
        # Mock credentials
        cred1 = MagicMock(spec=PasskeyCredentialORM)
        cred1.id = "cred1"
        cred1.name = "MacBook Touch ID"
        cred1.device_type = "platform"
        cred1.created_at = datetime.now(timezone.utc)
        cred1.last_used_at = datetime.now(timezone.utc)
        cred1.backup_eligible = True
        cred1.backed_up = True

        mock_db.execute.return_value.scalars.return_value.all.return_value = [cred1]

        passkeys = await webauthn_service.list_user_passkeys(sample_user_id)

        assert len(passkeys) == 1
        assert passkeys[0].name == "MacBook Touch ID"
        assert passkeys[0].device_type == "platform"

    @pytest.mark.asyncio
    async def test_rename_passkey(self, webauthn_service, sample_user_id, mock_db):
        """Test renaming a passkey."""
        passkey = MagicMock(spec=PasskeyCredentialORM)
        passkey.user_id = sample_user_id
        passkey.name = "Old Name"
        mock_db.get.return_value = passkey

        result = await webauthn_service.rename_passkey(
            user_id=sample_user_id,
            passkey_id="passkey_id",
            new_name="New Name",
        )

        assert result is True
        assert passkey.name == "New Name"

    @pytest.mark.asyncio
    async def test_rename_passkey_wrong_user(self, webauthn_service, sample_user_id, mock_db):
        """Test renaming a passkey owned by another user."""
        passkey = MagicMock(spec=PasskeyCredentialORM)
        passkey.user_id = "different_user_id"
        mock_db.get.return_value = passkey

        result = await webauthn_service.rename_passkey(
            user_id=sample_user_id,
            passkey_id="passkey_id",
            new_name="New Name",
        )

        assert result is False

    @pytest.mark.asyncio
    async def test_revoke_passkey(self, webauthn_service, sample_user_id, mock_db):
        """Test revoking a passkey."""
        passkey = MagicMock(spec=PasskeyCredentialORM)
        passkey.user_id = sample_user_id
        passkey.is_active = True
        mock_db.get.return_value = passkey

        result = await webauthn_service.revoke_passkey(
            user_id=sample_user_id,
            passkey_id="passkey_id",
        )

        assert result is True
        assert passkey.is_active is False

    @pytest.mark.asyncio
    async def test_delete_passkey(self, webauthn_service, sample_user_id, mock_db):
        """Test deleting a passkey."""
        passkey = MagicMock(spec=PasskeyCredentialORM)
        passkey.user_id = sample_user_id
        mock_db.get.return_value = passkey

        result = await webauthn_service.delete_passkey(
            user_id=sample_user_id,
            passkey_id="passkey_id",
        )

        assert result is True
        mock_db.delete.assert_called_once_with(passkey)

    @pytest.mark.asyncio
    async def test_user_has_passkeys_true(self, webauthn_service, sample_user_id, mock_db):
        """Test checking if user has passkeys (true case)."""
        mock_db.execute.return_value.scalar_one_or_none.return_value = MagicMock()

        result = await webauthn_service.user_has_passkeys(sample_user_id)

        assert result is True

    @pytest.mark.asyncio
    async def test_user_has_passkeys_false(self, webauthn_service, sample_user_id, mock_db):
        """Test checking if user has passkeys (false case)."""
        mock_db.execute.return_value.scalar_one_or_none.return_value = None

        result = await webauthn_service.user_has_passkeys(sample_user_id)

        assert result is False


# HELPER METHOD TESTS

class TestHelperMethods:
    """Test helper methods."""

    def test_b64url_decode_with_padding(self, webauthn_service):
        """Test base64url decoding with padding added."""
        # "hello" encoded without padding
        encoded = "aGVsbG8"

        decoded = webauthn_service._b64url_decode(encoded)

        assert decoded == b"hello"

    def test_b64url_decode_already_padded(self, webauthn_service):
        """Test base64url decoding with existing padding."""
        # "hello" encoded with padding
        encoded = "aGVsbG8="

        decoded = webauthn_service._b64url_decode(encoded)

        assert decoded == b"hello"
