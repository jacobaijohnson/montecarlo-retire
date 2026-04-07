"""
Passkeys/WebAuthn Authentication

Implements FIDO2 WebAuthn for passwordless authentication:
- Registration: Create credential bound to device/browser
- Authentication: Verify credential signature
- Cross-platform: Works with platform authenticators (Touch ID, Windows Hello)
  and roaming authenticators (YubiKey)

Security benefits:
- Phishing-resistant: Credentials are bound to origin
- No shared secrets: Private keys never leave the authenticator
- Strong cryptography: Uses ECDSA or EdDSA signatures

Implementation based on W3C WebAuthn Level 2 specification.
Uses py_webauthn library for cryptographic verification.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Optional, Any

from pydantic import BaseModel, Field
from sqlalchemy import Column, String, DateTime, Boolean, Integer, LargeBinary, Text, select, and_
from sqlalchemy.ext.asyncio import AsyncSession

# WebAuthn library imports for proper cryptographic verification
from webauthn import (
    generate_registration_options,
    verify_registration_response,
    generate_authentication_options,
    verify_authentication_response,
    options_to_json,
)
from webauthn.helpers import (
    bytes_to_base64url,
    base64url_to_bytes,
)
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria as WebAuthnAuthenticatorSelection,
    UserVerificationRequirement as WebAuthnUserVerification,
    ResidentKeyRequirement,
    AuthenticatorAttachment as WebAuthnAuthenticatorAttachment,
    PublicKeyCredentialDescriptor as WebAuthnCredentialDescriptor,
    AuthenticatorTransport,
    RegistrationCredential as WebAuthnRegistrationCredential,
    AuthenticationCredential as WebAuthnAuthenticationCredential,
)

from retire.db.models import Base

logger = logging.getLogger(__name__)


# DATABASE MODELS

class PasskeyCredentialORM(Base):
    """Database model for WebAuthn credentials (passkeys)."""

    __tablename__ = "passkey_credentials"

    id: str = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: str = Column(String(36), nullable=False, index=True)

    # Credential identification
    credential_id: bytes = Column(LargeBinary, unique=True, nullable=False)
    credential_id_b64: str = Column(String(255), unique=True, nullable=False, index=True)

    # Public key (COSE format)
    public_key: bytes = Column(LargeBinary, nullable=False)

    # Authenticator data
    aaguid: Optional[str] = Column(String(36), nullable=True)  # Authenticator GUID
    sign_count: int = Column(Integer, default=0, nullable=False)

    # Metadata
    name: str = Column(String(100), default="Passkey", nullable=False)
    device_type: Optional[str] = Column(String(50), nullable=True)  # platform, cross-platform
    transports: Optional[str] = Column(String(255), nullable=True)  # JSON array: usb, nfc, ble, internal

    # Status
    is_active: bool = Column(Boolean, default=True, nullable=False)
    created_at: datetime = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_used_at: Optional[datetime] = Column(DateTime(timezone=True), nullable=True)

    # Backup eligibility (for credential backup state)
    backup_eligible: bool = Column(Boolean, default=False, nullable=False)
    backed_up: bool = Column(Boolean, default=False, nullable=False)


class PasskeyChallengeORM(Base):
    """Temporary storage for WebAuthn challenges."""

    __tablename__ = "passkey_challenges"

    id: str = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Optional[str] = Column(String(36), nullable=True, index=True)

    challenge: bytes = Column(LargeBinary, nullable=False)
    challenge_b64: str = Column(String(255), nullable=False, index=True)

    challenge_type: str = Column(String(20), nullable=False)  # registration, authentication

    created_at: datetime = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    expires_at: datetime = Column(DateTime(timezone=True), nullable=False)
    used: bool = Column(Boolean, default=False, nullable=False)


# PYDANTIC MODELS

class AttestationConveyancePreference(str, Enum):
    """WebAuthn attestation conveyance preference."""
    NONE = "none"
    INDIRECT = "indirect"
    DIRECT = "direct"
    ENTERPRISE = "enterprise"


class UserVerificationRequirement(str, Enum):
    """WebAuthn user verification requirement."""
    REQUIRED = "required"
    PREFERRED = "preferred"
    DISCOURAGED = "discouraged"


class AuthenticatorAttachment(str, Enum):
    """WebAuthn authenticator attachment."""
    PLATFORM = "platform"
    CROSS_PLATFORM = "cross-platform"


class PublicKeyCredentialDescriptor(BaseModel):
    """WebAuthn credential descriptor."""
    type: str = "public-key"
    id: str  # Base64URL encoded credential ID
    transports: Optional[list[str]] = None


class PublicKeyCredentialUserEntity(BaseModel):
    """WebAuthn user entity."""
    id: str  # Base64URL encoded user ID
    name: str  # User identifier (email)
    displayName: str


class PublicKeyCredentialRpEntity(BaseModel):
    """WebAuthn relying party entity."""
    id: str  # Domain name
    name: str


class AuthenticatorSelectionCriteria(BaseModel):
    """WebAuthn authenticator selection criteria."""
    authenticatorAttachment: Optional[AuthenticatorAttachment] = None
    residentKey: str = "preferred"  # required, preferred, discouraged
    requireResidentKey: bool = False  # Deprecated but still used
    userVerification: UserVerificationRequirement = UserVerificationRequirement.PREFERRED


class PublicKeyCredentialParameters(BaseModel):
    """WebAuthn credential parameters."""
    type: str = "public-key"
    alg: int  # COSE algorithm identifier


class RegistrationOptionsRequest(BaseModel):
    """Request to generate registration options."""
    user_id: str
    user_email: str
    user_display_name: Optional[str] = None
    authenticator_attachment: Optional[AuthenticatorAttachment] = None
    require_resident_key: bool = True


class RegistrationOptionsResponse(BaseModel):
    """WebAuthn registration options (sent to client)."""
    challenge: str  # Base64URL encoded
    rp: PublicKeyCredentialRpEntity
    user: PublicKeyCredentialUserEntity
    pubKeyCredParams: list[PublicKeyCredentialParameters]
    timeout: int = 300000  # 5 minutes in milliseconds
    excludeCredentials: list[PublicKeyCredentialDescriptor] = []
    authenticatorSelection: AuthenticatorSelectionCriteria
    attestation: AttestationConveyancePreference = AttestationConveyancePreference.NONE


class RegistrationCredential(BaseModel):
    """Credential received from client after registration."""
    id: str  # Base64URL encoded credential ID
    rawId: str  # Base64URL encoded raw credential ID
    type: str = "public-key"
    response: dict  # Contains attestationObject and clientDataJSON
    authenticatorAttachment: Optional[str] = None
    clientExtensionResults: dict = Field(default_factory=dict)


class AuthenticationOptionsRequest(BaseModel):
    """Request to generate authentication options."""
    user_id: Optional[str] = None  # Optional for discoverable credentials


class AuthenticationOptionsResponse(BaseModel):
    """WebAuthn authentication options (sent to client)."""
    challenge: str  # Base64URL encoded
    timeout: int = 300000  # 5 minutes
    rpId: str
    allowCredentials: list[PublicKeyCredentialDescriptor] = []
    userVerification: UserVerificationRequirement = UserVerificationRequirement.PREFERRED


class AuthenticationCredential(BaseModel):
    """Credential received from client after authentication."""
    id: str  # Base64URL encoded credential ID
    rawId: str  # Base64URL encoded raw credential ID
    type: str = "public-key"
    response: dict  # Contains authenticatorData, clientDataJSON, signature, userHandle
    authenticatorAttachment: Optional[str] = None
    clientExtensionResults: dict = Field(default_factory=dict)


class PasskeyInfo(BaseModel):
    """Public passkey information."""
    id: str
    name: str
    device_type: Optional[str]
    created_at: datetime
    last_used_at: Optional[datetime]
    backup_eligible: bool
    backed_up: bool


# WEBAUTHN SERVICE

class WebAuthnService:
    """
    WebAuthn/Passkey authentication service.

    Handles the server-side of WebAuthn registration and authentication.
    The client-side uses the browser's navigator.credentials API.

    Example registration flow:
        1. Client requests registration options
        2. Server generates challenge and returns options
        3. Client calls navigator.credentials.create()
        4. Client sends credential to server
        5. Server verifies and stores credential

    Example authentication flow:
        1. Client requests authentication options
        2. Server generates challenge and returns options
        3. Client calls navigator.credentials.get()
        4. Client sends assertion to server
        5. Server verifies signature and returns user
    """

    def __init__(
        self,
        db: AsyncSession,
        rp_id: str,
        rp_name: str,
        rp_origin: str,
    ):
        self.db = db
        self.rp_id = rp_id  # e.g., "retire.example.com"
        self.rp_name = rp_name  # e.g., "Monte Carlo Retire"
        self.rp_origin = rp_origin  # e.g., "https://retire.example.com"
        self.challenge_timeout_seconds = 300  # 5 minutes

        # Supported algorithms (in preference order)
        # -7: ES256 (ECDSA with P-256 and SHA-256)
        # -257: RS256 (RSASSA-PKCS1-v1_5 with SHA-256)
        # -8: EdDSA (Ed25519)
        self.supported_algorithms = [-7, -257, -8]

    # REGISTRATION

    async def generate_registration_options(
        self,
        request: RegistrationOptionsRequest,
    ) -> RegistrationOptionsResponse:
        """
        Generate WebAuthn registration options.

        Returns options that the client passes to navigator.credentials.create()
        """
        # Generate cryptographically secure challenge
        challenge = secrets.token_bytes(32)
        challenge_b64 = base64.urlsafe_b64encode(challenge).decode().rstrip('=')

        # Store challenge for later verification
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=self.challenge_timeout_seconds)
        challenge_orm = PasskeyChallengeORM(
            user_id=request.user_id,
            challenge=challenge,
            challenge_b64=challenge_b64,
            challenge_type="registration",
            expires_at=expires_at,
        )
        self.db.add(challenge_orm)
        await self.db.flush()

        # Get existing credentials to exclude
        existing_creds = await self._get_user_credentials(request.user_id)
        exclude_credentials = [
            PublicKeyCredentialDescriptor(
                id=cred.credential_id_b64,
                transports=json.loads(cred.transports) if cred.transports else None,
            )
            for cred in existing_creds
        ]

        # Encode user ID
        user_id_bytes = request.user_id.encode('utf-8')
        user_id_b64 = base64.urlsafe_b64encode(user_id_bytes).decode().rstrip('=')

        # Build authenticator selection
        auth_selection = AuthenticatorSelectionCriteria(
            authenticatorAttachment=request.authenticator_attachment,
            residentKey="required" if request.require_resident_key else "preferred",
            requireResidentKey=request.require_resident_key,
            userVerification=UserVerificationRequirement.PREFERRED,
        )

        return RegistrationOptionsResponse(
            challenge=challenge_b64,
            rp=PublicKeyCredentialRpEntity(id=self.rp_id, name=self.rp_name),
            user=PublicKeyCredentialUserEntity(
                id=user_id_b64,
                name=request.user_email,
                displayName=request.user_display_name or request.user_email.split('@')[0],
            ),
            pubKeyCredParams=[
                PublicKeyCredentialParameters(alg=alg)
                for alg in self.supported_algorithms
            ],
            excludeCredentials=exclude_credentials,
            authenticatorSelection=auth_selection,
            attestation=AttestationConveyancePreference.NONE,
        )

    async def verify_registration(
        self,
        user_id: str,
        credential: RegistrationCredential,
        expected_challenge: str,
        passkey_name: Optional[str] = None,
    ) -> PasskeyCredentialORM:
        """
        Verify a registration credential and store it.

        Uses py_webauthn for cryptographically secure verification of:
        - Challenge match
        - Origin validation
        - RP ID validation
        - Attestation signature (if provided)
        - Public key extraction
        """
        # Verify challenge exists and is valid
        challenge_record = await self._get_and_validate_challenge(
            expected_challenge,
            "registration",
            user_id,
        )

        if challenge_record is None:
            raise ValueError("Invalid or expired challenge")

        # Mark challenge as used immediately to prevent replay
        challenge_record.used = True
        await self.db.flush()

        try:
            # Build WebAuthn registration credential for verification
            webauthn_credential = WebAuthnRegistrationCredential(
                id=credential.id,
                raw_id=base64url_to_bytes(credential.rawId),
                response={
                    "attestation_object": base64url_to_bytes(
                        credential.response.get('attestationObject', '')
                    ),
                    "client_data_json": base64url_to_bytes(
                        credential.response.get('clientDataJSON', '')
                    ),
                    "transports": credential.response.get('transports', []),
                },
                authenticator_attachment=credential.authenticatorAttachment,
                client_extension_results=credential.clientExtensionResults,
                type=credential.type,
            )

            # Verify the registration response using py_webauthn
            verification = verify_registration_response(
                credential=webauthn_credential,
                expected_challenge=challenge_record.challenge,
                expected_rp_id=self.rp_id,
                expected_origin=self.rp_origin,
                require_user_verification=False,  # Allow UV-preferred
            )

            # Extract verified data
            credential_id = verification.credential_id
            credential_id_b64 = bytes_to_base64url(credential_id)
            public_key = verification.credential_public_key
            sign_count = verification.sign_count

            # Extract AAGUID if available
            aaguid = None
            if verification.aaguid:
                aaguid = str(verification.aaguid)

            # Create credential record with verified data
            passkey = PasskeyCredentialORM(
                user_id=user_id,
                credential_id=credential_id,
                credential_id_b64=credential_id_b64,
                public_key=public_key,
                aaguid=aaguid,
                sign_count=sign_count,
                name=passkey_name or "Passkey",
                device_type=credential.authenticatorAttachment,
                transports=json.dumps(credential.response.get('transports', [])),
                backup_eligible=verification.credential_backed_up is not None,
                backed_up=verification.credential_backed_up or False,
            )

            self.db.add(passkey)
            await self.db.flush()
            await self.db.refresh(passkey)

            logger.info(f"Registered passkey {passkey.id} for user {user_id}")

            return passkey

        except Exception as e:
            logger.error(f"WebAuthn registration verification failed: {e}")
            raise ValueError(f"Registration verification failed: {e}")

    # AUTHENTICATION

    async def generate_authentication_options(
        self,
        request: AuthenticationOptionsRequest,
    ) -> AuthenticationOptionsResponse:
        """
        Generate WebAuthn authentication options.

        Returns options that the client passes to navigator.credentials.get()
        """
        # Generate challenge
        challenge = secrets.token_bytes(32)
        challenge_b64 = base64.urlsafe_b64encode(challenge).decode().rstrip('=')

        # Store challenge
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=self.challenge_timeout_seconds)
        challenge_orm = PasskeyChallengeORM(
            user_id=request.user_id,
            challenge=challenge,
            challenge_b64=challenge_b64,
            challenge_type="authentication",
            expires_at=expires_at,
        )
        self.db.add(challenge_orm)
        await self.db.flush()

        # Get user's credentials (if user_id provided)
        allow_credentials = []
        if request.user_id:
            credentials = await self._get_user_credentials(request.user_id)
            allow_credentials = [
                PublicKeyCredentialDescriptor(
                    id=cred.credential_id_b64,
                    transports=json.loads(cred.transports) if cred.transports else None,
                )
                for cred in credentials
            ]

        return AuthenticationOptionsResponse(
            challenge=challenge_b64,
            rpId=self.rp_id,
            allowCredentials=allow_credentials,
            userVerification=UserVerificationRequirement.PREFERRED,
        )

    async def verify_authentication(
        self,
        credential: AuthenticationCredential,
        expected_challenge: str,
    ) -> tuple[str, PasskeyCredentialORM]:
        """
        Verify an authentication credential using py_webauthn.

        Performs cryptographically secure verification of:
        - Challenge match
        - Origin and RP ID validation
        - Signature over authenticatorData || SHA-256(clientDataJSON)
        - Sign count for replay protection

        Returns:
            Tuple of (user_id, credential) if successful

        Raises:
            ValueError: If verification fails
        """
        # Find the credential
        credential_id_b64 = credential.id
        passkey = await self._get_credential_by_id(credential_id_b64)

        if passkey is None:
            raise ValueError("Unknown credential")

        if not passkey.is_active:
            raise ValueError("Credential has been revoked")

        # Verify challenge
        challenge_record = await self._get_and_validate_challenge(
            expected_challenge,
            "authentication",
            passkey.user_id,
        )

        if challenge_record is None:
            raise ValueError("Invalid or expired challenge")

        # Mark challenge as used immediately to prevent replay
        challenge_record.used = True
        await self.db.flush()

        try:
            # Build WebAuthn authentication credential for verification
            webauthn_credential = WebAuthnAuthenticationCredential(
                id=credential.id,
                raw_id=base64url_to_bytes(credential.rawId),
                response={
                    "authenticator_data": base64url_to_bytes(
                        credential.response.get('authenticatorData', '')
                    ),
                    "client_data_json": base64url_to_bytes(
                        credential.response.get('clientDataJSON', '')
                    ),
                    "signature": base64url_to_bytes(
                        credential.response.get('signature', '')
                    ),
                    "user_handle": base64url_to_bytes(
                        credential.response.get('userHandle', '')
                    ) if credential.response.get('userHandle') else None,
                },
                authenticator_attachment=credential.authenticatorAttachment,
                client_extension_results=credential.clientExtensionResults,
                type=credential.type,
            )

            # Verify the authentication response using py_webauthn
            verification = verify_authentication_response(
                credential=webauthn_credential,
                expected_challenge=challenge_record.challenge,
                expected_rp_id=self.rp_id,
                expected_origin=self.rp_origin,
                credential_public_key=passkey.public_key,
                credential_current_sign_count=passkey.sign_count,
                require_user_verification=False,  # Allow UV-preferred
            )

            # Check sign count for replay attack protection
            new_sign_count = verification.new_sign_count
            if new_sign_count <= passkey.sign_count and passkey.sign_count > 0:
                logger.warning(
                    f"Passkey {passkey.id} sign count not increasing "
                    f"(current: {passkey.sign_count}, new: {new_sign_count}) - "
                    f"possible cloned authenticator or replay attack"
                )
                # Fail authentication on sign count mismatch (security best practice)
                raise ValueError("Sign count verification failed - possible credential cloning detected")

            # Update sign count and last used timestamp
            passkey.sign_count = new_sign_count
            passkey.last_used_at = datetime.now(timezone.utc)

            await self.db.flush()

            logger.info(f"Authenticated user {passkey.user_id} with passkey {passkey.id}")

            return passkey.user_id, passkey

        except ValueError:
            # Re-raise ValueError (our own errors)
            raise
        except Exception as e:
            logger.error(f"WebAuthn authentication verification failed: {e}")
            raise ValueError(f"Authentication verification failed: {e}")

    # CREDENTIAL MANAGEMENT

    async def list_user_passkeys(self, user_id: str) -> list[PasskeyInfo]:
        """List all passkeys for a user."""
        credentials = await self._get_user_credentials(user_id)

        return [
            PasskeyInfo(
                id=cred.id,
                name=cred.name,
                device_type=cred.device_type,
                created_at=cred.created_at,
                last_used_at=cred.last_used_at,
                backup_eligible=cred.backup_eligible,
                backed_up=cred.backed_up,
            )
            for cred in credentials
        ]

    async def rename_passkey(
        self,
        user_id: str,
        passkey_id: str,
        new_name: str,
    ) -> bool:
        """Rename a passkey."""
        passkey = await self.db.get(PasskeyCredentialORM, passkey_id)

        if passkey is None or passkey.user_id != user_id:
            return False

        passkey.name = new_name
        await self.db.flush()

        return True

    async def revoke_passkey(
        self,
        user_id: str,
        passkey_id: str,
    ) -> bool:
        """Revoke (disable) a passkey."""
        passkey = await self.db.get(PasskeyCredentialORM, passkey_id)

        if passkey is None or passkey.user_id != user_id:
            return False

        passkey.is_active = False
        await self.db.flush()

        logger.info(f"Revoked passkey {passkey_id} for user {user_id}")

        return True

    async def delete_passkey(
        self,
        user_id: str,
        passkey_id: str,
    ) -> bool:
        """Permanently delete a passkey."""
        passkey = await self.db.get(PasskeyCredentialORM, passkey_id)

        if passkey is None or passkey.user_id != user_id:
            return False

        await self.db.delete(passkey)
        await self.db.flush()

        logger.info(f"Deleted passkey {passkey_id} for user {user_id}")

        return True

    async def user_has_passkeys(self, user_id: str) -> bool:
        """Check if a user has any registered passkeys."""
        result = await self.db.execute(
            select(PasskeyCredentialORM)
            .where(and_(
                PasskeyCredentialORM.user_id == user_id,
                PasskeyCredentialORM.is_active == True,
            ))
            .limit(1)
        )
        return result.scalar_one_or_none() is not None

    # HELPER METHODS

    async def _get_user_credentials(self, user_id: str) -> list[PasskeyCredentialORM]:
        """Get all active credentials for a user."""
        result = await self.db.execute(
            select(PasskeyCredentialORM)
            .where(and_(
                PasskeyCredentialORM.user_id == user_id,
                PasskeyCredentialORM.is_active == True,
            ))
            .order_by(PasskeyCredentialORM.created_at.desc())
        )
        return list(result.scalars().all())

    async def _get_credential_by_id(
        self,
        credential_id_b64: str,
    ) -> Optional[PasskeyCredentialORM]:
        """Get a credential by its ID."""
        result = await self.db.execute(
            select(PasskeyCredentialORM)
            .where(PasskeyCredentialORM.credential_id_b64 == credential_id_b64)
        )
        return result.scalar_one_or_none()

    async def _get_and_validate_challenge(
        self,
        challenge_b64: str,
        challenge_type: str,
        user_id: Optional[str],
    ) -> Optional[PasskeyChallengeORM]:
        """Get and validate a challenge."""
        now = datetime.now(timezone.utc)

        query = select(PasskeyChallengeORM).where(and_(
            PasskeyChallengeORM.challenge_b64 == challenge_b64,
            PasskeyChallengeORM.challenge_type == challenge_type,
            PasskeyChallengeORM.expires_at > now,
            PasskeyChallengeORM.used == False,
        ))

        if user_id:
            query = query.where(PasskeyChallengeORM.user_id == user_id)

        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    def _b64url_decode(self, data: str) -> bytes:
        """Decode base64url-encoded data."""
        # Add padding if needed
        padding = 4 - (len(data) % 4)
        if padding != 4:
            data += '=' * padding
        return base64.urlsafe_b64decode(data)

    def _extract_public_key_from_attestation(self, attestation_object: bytes) -> bytes:
        """Extract the COSE public key from a CBOR-encoded attestation object."""
        import cbor2
        att_obj = cbor2.loads(attestation_object)
        auth_data = att_obj.get('authData', b'')
        # authData format: rpIdHash(32) + flags(1) + signCount(4) + attestedCredData(variable)
        # attestedCredData: aaguid(16) + credIdLen(2) + credId(credIdLen) + credentialPublicKey(CBOR)
        if len(auth_data) < 37:
            raise ValueError("Auth data too short")
        flags = auth_data[32]
        has_attested_data = bool(flags & 0x40)
        if not has_attested_data:
            raise ValueError("No attested credential data in attestation")
        offset = 37  # past rpIdHash + flags + signCount
        offset += 16  # past aaguid
        cred_id_len = int.from_bytes(auth_data[offset:offset+2], 'big')
        offset += 2 + cred_id_len  # past credId
        # Remaining bytes are the CBOR-encoded COSE public key
        return auth_data[offset:]

    def _parse_authenticator_data(self, auth_data: bytes) -> dict:
        """Parse binary authenticator data per WebAuthn spec §6.1."""
        if len(auth_data) < 37:
            raise ValueError("Authenticator data too short (min 37 bytes)")
        flags = auth_data[32]
        sign_count = int.from_bytes(auth_data[33:37], 'big')
        result = {
            'rp_id_hash': auth_data[:32],
            'flags': flags,
            'sign_count': sign_count,
            'user_present': bool(flags & 0x01),
            'user_verified': bool(flags & 0x04),
            'backup_eligible': bool(flags & 0x08),
            'backed_up': bool(flags & 0x10),
            'attested_credential_data': bool(flags & 0x40),
            'extension_data': bool(flags & 0x80),
        }
        if flags & 0x40 and len(auth_data) > 37:
            result['aaguid'] = auth_data[37:53]
        return result

    def _extract_sign_count(self, authenticator_data: bytes) -> int:
        """
        Extract sign count from authenticator data.

        The sign count is a 32-bit big-endian integer at bytes 33-36.
        """
        if len(authenticator_data) >= 37:
            return int.from_bytes(authenticator_data[33:37], 'big')
        return 0

    def _verify_signature(
        self,
        public_key: bytes,
        authenticator_data: bytes,
        client_data_json: bytes,
        signature: bytes,
    ) -> bool:
        """
        Verify WebAuthn signature using COSE key format.

        Supports ES256 (ECDSA P-256), RS256 (RSASSA-PKCS1-v1_5), and EdDSA (Ed25519).
        """
        import cbor2
        from cryptography.hazmat.primitives.asymmetric import ec, rsa, ed25519
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
        from cryptography.hazmat.backends import default_backend
        from cryptography.exceptions import InvalidSignature

        client_data_hash = hashlib.sha256(client_data_json).digest()
        signed_data = authenticator_data + client_data_hash

        try:
            cose_key = cbor2.loads(public_key)
        except Exception:
            logger.error("Failed to parse COSE key")
            return False

        kty = cose_key.get(1)  # Key type
        alg = cose_key.get(3)  # Algorithm

        try:
            if alg == -7:  # ES256 (ECDSA w/ SHA-256)
                if kty != 2:  # EC2 key type
                    return False
                x = cose_key.get(-2)
                y = cose_key.get(-3)
                if not x or not y:
                    return False
                pub_key = ec.EllipticCurvePublicKey.from_encoded_point(
                    ec.SECP256R1(), b'\x04' + x + y
                )
                r_len = len(signature) // 2
                r = int.from_bytes(signature[:r_len], 'big')
                s = int.from_bytes(signature[r_len:], 'big')
                from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
                der_sig = encode_dss_signature(r, s)
                pub_key.verify(der_sig, signed_data, ec.ECDSA(hashes.SHA256()))
                return True

            elif alg == -257:  # RS256 (RSASSA-PKCS1-v1_5 w/ SHA-256)
                if kty != 3:  # RSA key type
                    return False
                n = int.from_bytes(cose_key.get(-1), 'big')
                e = int.from_bytes(cose_key.get(-2), 'big')
                pub_key = rsa.RSAPublicNumbers(e, n).public_key(default_backend())
                from cryptography.hazmat.primitives.asymmetric import padding
                pub_key.verify(signature, signed_data, padding.PKCS1v15(), hashes.SHA256())
                return True

            elif alg == -8:  # EdDSA (Ed25519)
                if kty != 1:  # OKP key type
                    return False
                x = cose_key.get(-2)
                if not x:
                    return False
                pub_key = ed25519.Ed25519PublicKey.from_public_bytes(x)
                pub_key.verify(signature, signed_data)
                return True

            else:
                logger.warning(f"Unsupported COSE algorithm: {alg}")
                return False

        except InvalidSignature:
            logger.warning("WebAuthn signature verification failed")
            return False
        except Exception as e:
            logger.error(f"Signature verification error: {e}")
            return False


async def cleanup_expired_challenges(db: AsyncSession) -> int:
    """Remove expired challenges."""
    from sqlalchemy import delete

    now = datetime.now(timezone.utc)
    result = await db.execute(
        delete(PasskeyChallengeORM).where(
            PasskeyChallengeORM.expires_at < now
        )
    )
    return result.rowcount


# Factory function
def create_webauthn_service(
    db: AsyncSession,
    rp_id: str,
    rp_name: str,
    rp_origin: str,
) -> WebAuthnService:
    """Create a WebAuthn service instance."""
    return WebAuthnService(db, rp_id, rp_name, rp_origin)
