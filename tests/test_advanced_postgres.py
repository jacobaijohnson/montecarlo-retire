"""Tests for advanced PostgreSQL features."""

import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy import text


# TRANSACTION ISOLATION TESTS

class TestTransactionIsolation:
    """Tests for transaction isolation levels."""

    def test_isolation_level_enum(self):
        """Test IsolationLevel enum values."""
        from retire.db.transactions import IsolationLevel

        assert IsolationLevel.READ_COMMITTED.value == "READ COMMITTED"
        assert IsolationLevel.REPEATABLE_READ.value == "REPEATABLE READ"
        assert IsolationLevel.SERIALIZABLE.value == "SERIALIZABLE"

    def test_transaction_manager_creation(self):
        """Test TransactionManager instantiation."""
        from retire.db.transactions import TransactionManager

        mock_factory = MagicMock()
        manager = TransactionManager(mock_factory)

        assert manager.session_factory == mock_factory
        assert manager.max_retries == 3
        assert manager.base_delay_ms == 100


class TestLedgerTransaction:
    """Tests for double-entry ledger transactions."""

    def test_ledger_transaction_add_entry(self):
        """Test adding entries to a ledger transaction."""
        from retire.db.transactions import LedgerTransaction

        mock_session = MagicMock()
        tx = LedgerTransaction(mock_session)

        tx.add_entry("acc-1", 100.0, "debit", "Test debit")
        tx.add_entry("acc-2", 100.0, "credit", "Test credit")

        assert len(tx.entries) == 2
        assert tx.entries[0]['entry_type'] == 'debit'
        assert tx.entries[1]['entry_type'] == 'credit'

    def test_ledger_transaction_debit_credit_helpers(self):
        """Test debit() and credit() helper methods."""
        from retire.db.transactions import LedgerTransaction

        mock_session = MagicMock()
        tx = LedgerTransaction(mock_session)

        tx.debit("cash", 500.0, "Deposit")
        tx.credit("bank", 500.0, "Bank transfer")

        assert tx.entries[0]['amount'] == 500.0
        assert tx.entries[0]['entry_type'] == 'debit'
        assert tx.entries[1]['entry_type'] == 'credit'

    def test_ledger_transaction_validates_balance(self):
        """Test that validation checks debits == credits."""
        from retire.db.transactions import LedgerTransaction

        mock_session = MagicMock()
        tx = LedgerTransaction(mock_session)

        # Balanced transaction
        tx.debit("acc-1", 100.0, "Test")
        tx.credit("acc-2", 100.0, "Test")
        assert tx.validate() is True

        # Unbalanced transaction
        tx.debit("acc-3", 50.0, "Test")
        assert tx.validate() is False

    def test_ledger_transaction_prevents_double_commit(self):
        """Test that committed transactions cannot add more entries."""
        from retire.db.transactions import LedgerTransaction

        mock_session = MagicMock()
        tx = LedgerTransaction(mock_session)
        tx._committed = True

        with pytest.raises(ValueError, match="already committed"):
            tx.add_entry("acc-1", 100.0, "debit", "Test")


# AUDIT LOGGING TESTS

class TestAuditAction:
    """Tests for audit action types."""

    def test_audit_actions_defined(self):
        """Test that all expected audit actions exist."""
        from retire.db.audit import AuditAction

        # Authentication events
        assert AuditAction.LOGIN.value == "login"
        assert AuditAction.LOGOUT.value == "logout"
        assert AuditAction.LOGIN_FAILED.value == "login_failed"

        # Financial operations
        assert AuditAction.LEDGER_ENTRY.value == "ledger_entry"
        assert AuditAction.TRANSFER.value == "transfer"

        # User management
        assert AuditAction.USER_CREATED.value == "user_created"
        assert AuditAction.ROLE_CHANGED.value == "role_changed"

    def test_audit_severity_levels(self):
        """Test audit severity enum values."""
        from retire.db.audit import AuditSeverity

        assert AuditSeverity.INFO.value == "info"
        assert AuditSeverity.WARNING.value == "warning"
        assert AuditSeverity.ERROR.value == "error"
        assert AuditSeverity.CRITICAL.value == "critical"


class TestAuditLogORM:
    """Tests for the AuditLogORM model."""

    def test_audit_log_has_retention_field(self):
        """Test that audit log model has retention_days column defined."""
        from retire.db.audit import AuditLogORM

        # Check that the model has the retention_days column
        assert hasattr(AuditLogORM, 'retention_days')
        # The column default is 2555 (7 years)
        assert AuditLogORM.retention_days.default.arg == 2555


class TestAuditLogger:
    """Tests for the AuditLogger service."""

    def test_audit_logger_set_request_context(self):
        """Test setting request context."""
        from retire.db.audit import AuditLogger

        mock_db = MagicMock()
        logger = AuditLogger(mock_db)

        logger.set_request_context(
            request_id="req-123",
            ip_address="192.168.1.1",
            user_agent="TestBrowser",
            session_id="sess-456",
        )

        assert logger._request_context['request_id'] == "req-123"
        assert logger._request_context['ip_address'] == "192.168.1.1"


class TestPgAuditConfig:
    """Tests for pgaudit configuration helper."""

    def test_pgaudit_sql_templates_defined(self):
        """Test that SQL templates are defined."""
        from retire.db.audit import PgAuditConfig

        assert "CREATE EXTENSION" in PgAuditConfig.ENABLE_SESSION_AUDIT
        assert "pgaudit.log" in PgAuditConfig.ENABLE_SESSION_AUDIT
        assert "auditor" in PgAuditConfig.ENABLE_OBJECT_AUDIT_SQL


# JOB QUEUE TESTS

class TestJobStatus:
    """Tests for job status enum."""

    def test_job_status_values(self):
        """Test all job status values."""
        from retire.db.jobs import JobStatus

        assert JobStatus.PENDING.value == "pending"
        assert JobStatus.RUNNING.value == "running"
        assert JobStatus.COMPLETED.value == "completed"
        assert JobStatus.FAILED.value == "failed"
        assert JobStatus.CANCELLED.value == "cancelled"
        assert JobStatus.RETRY.value == "retry"


class TestJobPriority:
    """Tests for job priority levels."""

    def test_job_priority_ordering(self):
        """Test that priorities are ordered correctly."""
        from retire.db.jobs import JobPriority

        # Lower number = higher priority
        assert JobPriority.CRITICAL.value < JobPriority.HIGH.value
        assert JobPriority.HIGH.value < JobPriority.NORMAL.value
        assert JobPriority.NORMAL.value < JobPriority.LOW.value
        assert JobPriority.LOW.value < JobPriority.BACKGROUND.value


class TestRetirementJobTypes:
    """Tests for pre-defined job types."""

    def test_job_types_defined(self):
        """Test that standard job types are defined."""
        from retire.db.jobs import RetirementJobTypes

        assert RetirementJobTypes.MONTE_CARLO_SIMULATION == "monte_carlo_simulation"
        assert RetirementJobTypes.REPORT_GENERATION == "report_generation"
        assert RetirementJobTypes.DATA_EXPORT == "data_export"
        assert RetirementJobTypes.RMD_CALCULATION == "rmd_calculation"


class TestJobWorker:
    """Tests for the JobWorker class."""

    def test_job_worker_register_decorator(self):
        """Test handler registration decorator."""
        from retire.db.jobs import JobWorker

        mock_factory = MagicMock()
        worker = JobWorker(mock_factory, worker_id="test-worker")

        @worker.register("test_job")
        async def test_handler(job):
            return {"result": "ok"}

        assert "test_job" in worker.handlers
        assert worker.handlers["test_job"] == test_handler

    def test_job_worker_generates_id(self):
        """Test that worker generates ID if not provided."""
        from retire.db.jobs import JobWorker

        mock_factory = MagicMock()
        worker = JobWorker(mock_factory)

        assert worker.worker_id.startswith("worker-")
        assert len(worker.worker_id) > 8

    def test_job_worker_stop(self):
        """Test stopping the worker."""
        from retire.db.jobs import JobWorker

        mock_factory = MagicMock()
        worker = JobWorker(mock_factory)
        worker._running = True

        worker.stop()

        assert worker._running is False


# PASSKEY/WEBAUTHN TESTS

class TestPasskeyEnums:
    """Tests for WebAuthn enums."""

    def test_attestation_conveyance_preference(self):
        """Test attestation preference values."""
        from retire.auth.passkeys import AttestationConveyancePreference

        assert AttestationConveyancePreference.NONE.value == "none"
        assert AttestationConveyancePreference.DIRECT.value == "direct"

    def test_user_verification_requirement(self):
        """Test user verification values."""
        from retire.auth.passkeys import UserVerificationRequirement

        assert UserVerificationRequirement.REQUIRED.value == "required"
        assert UserVerificationRequirement.PREFERRED.value == "preferred"
        assert UserVerificationRequirement.DISCOURAGED.value == "discouraged"

    def test_authenticator_attachment(self):
        """Test authenticator attachment values."""
        from retire.auth.passkeys import AuthenticatorAttachment

        assert AuthenticatorAttachment.PLATFORM.value == "platform"
        assert AuthenticatorAttachment.CROSS_PLATFORM.value == "cross-platform"


class TestPasskeyModels:
    """Tests for passkey Pydantic models."""

    def test_registration_options_request(self):
        """Test RegistrationOptionsRequest model."""
        from retire.auth.passkeys import RegistrationOptionsRequest

        request = RegistrationOptionsRequest(
            user_id="user-123",
            user_email="test@example.com",
            user_display_name="Test User",
        )

        assert request.user_id == "user-123"
        assert request.user_email == "test@example.com"
        assert request.require_resident_key is True  # Default

    def test_passkey_info_model(self):
        """Test PasskeyInfo model."""
        from retire.auth.passkeys import PasskeyInfo

        now = datetime.now(timezone.utc)
        info = PasskeyInfo(
            id="pk-123",
            name="My Passkey",
            device_type="platform",
            created_at=now,
            last_used_at=now,
            backup_eligible=True,
            backed_up=False,
        )

        assert info.id == "pk-123"
        assert info.backup_eligible is True
        assert info.backed_up is False


class TestWebAuthnService:
    """Tests for WebAuthnService."""

    def test_webauthn_service_creation(self):
        """Test WebAuthnService instantiation."""
        from retire.auth.passkeys import WebAuthnService

        mock_db = MagicMock()
        service = WebAuthnService(
            db=mock_db,
            rp_id="example.com",
            rp_name="Example App",
            rp_origin="https://example.com",
        )

        assert service.rp_id == "example.com"
        assert service.rp_name == "Example App"
        assert service.challenge_timeout_seconds == 300

    def test_supported_algorithms(self):
        """Test supported WebAuthn algorithms."""
        from retire.auth.passkeys import WebAuthnService

        mock_db = MagicMock()
        service = WebAuthnService(
            db=mock_db,
            rp_id="example.com",
            rp_name="Example",
            rp_origin="https://example.com",
        )

        # ES256, RS256, EdDSA
        assert -7 in service.supported_algorithms  # ES256
        assert -257 in service.supported_algorithms  # RS256
        assert -8 in service.supported_algorithms  # EdDSA

    def test_b64url_decode(self):
        """Test base64url decoding helper."""
        from retire.auth.passkeys import WebAuthnService

        mock_db = MagicMock()
        service = WebAuthnService(
            db=mock_db,
            rp_id="example.com",
            rp_name="Example",
            rp_origin="https://example.com",
        )

        # Test decoding with and without padding
        result = service._b64url_decode("aGVsbG8")  # "hello" without padding
        assert result == b"hello"

    def test_extract_sign_count(self):
        """Test sign count extraction from authenticator data."""
        from retire.auth.passkeys import WebAuthnService

        mock_db = MagicMock()
        service = WebAuthnService(
            db=mock_db,
            rp_id="example.com",
            rp_name="Example",
            rp_origin="https://example.com",
        )

        # Create fake authenticator data with sign count at bytes 33-36
        # Sign count = 42 (big-endian)
        auth_data = b'\x00' * 33 + b'\x00\x00\x00\x2a' + b'\x00' * 10

        sign_count = service._extract_sign_count(auth_data)
        assert sign_count == 42

    def test_extract_sign_count_short_data(self):
        """Test sign count with short authenticator data."""
        from retire.auth.passkeys import WebAuthnService

        mock_db = MagicMock()
        service = WebAuthnService(
            db=mock_db,
            rp_id="example.com",
            rp_name="Example",
            rp_origin="https://example.com",
        )

        # Too short - should return 0
        auth_data = b'\x00' * 10
        sign_count = service._extract_sign_count(auth_data)
        assert sign_count == 0


# FACTORY FUNCTION TESTS

class TestFactoryFunctions:
    """Tests for module factory functions."""

    def test_create_transaction_manager(self):
        """Test transaction manager factory."""
        from retire.db.transactions import create_transaction_manager, TransactionManager

        mock_factory = MagicMock()
        manager = create_transaction_manager(mock_factory)

        assert isinstance(manager, TransactionManager)

    def test_create_audit_logger(self):
        """Test audit logger factory."""
        from retire.db.audit import create_audit_logger, AuditLogger

        mock_db = MagicMock()
        logger = create_audit_logger(mock_db)

        assert isinstance(logger, AuditLogger)

    def test_create_job_queue(self):
        """Test job queue factory."""
        from retire.db.jobs import create_job_queue, JobQueue

        mock_db = MagicMock()
        queue = create_job_queue(mock_db)

        assert isinstance(queue, JobQueue)

    def test_create_job_worker(self):
        """Test job worker factory."""
        from retire.db.jobs import create_job_worker, JobWorker

        mock_factory = MagicMock()
        worker = create_job_worker(mock_factory, worker_id="test")

        assert isinstance(worker, JobWorker)
        assert worker.worker_id == "test"

    def test_create_webauthn_service(self):
        """Test WebAuthn service factory."""
        from retire.auth.passkeys import create_webauthn_service, WebAuthnService

        mock_db = MagicMock()
        service = create_webauthn_service(
            mock_db,
            rp_id="example.com",
            rp_name="Example",
            rp_origin="https://example.com",
        )

        assert isinstance(service, WebAuthnService)
