"""Tests for advanced PostgreSQL features."""

from unittest.mock import MagicMock

import pytest

# TRANSACTION ISOLATION TESTS


class TestTransactionIsolation:
    """Tests for transaction isolation levels."""

    def test_isolation_level_enum(self):
        """Test IsolationLevel enum values."""
        from retire.adapters.outbound.postgres.transactions import IsolationLevel

        assert IsolationLevel.READ_COMMITTED.value == "READ COMMITTED"
        assert IsolationLevel.REPEATABLE_READ.value == "REPEATABLE READ"
        assert IsolationLevel.SERIALIZABLE.value == "SERIALIZABLE"

    def test_transaction_manager_creation(self):
        """Test TransactionManager instantiation."""
        from retire.adapters.outbound.postgres.transactions import TransactionManager

        mock_factory = MagicMock()
        manager = TransactionManager(mock_factory)

        assert manager.session_factory == mock_factory
        assert manager.max_retries == 3
        assert manager.base_delay_ms == 100


class TestLedgerTransaction:
    """Tests for double-entry ledger transactions."""

    def test_ledger_transaction_add_entry(self):
        """Test adding entries to a ledger transaction."""
        from retire.adapters.outbound.postgres.transactions import LedgerTransaction

        mock_session = MagicMock()
        tx = LedgerTransaction(mock_session)

        tx.add_entry("acc-1", 100.0, "debit", "Test debit")
        tx.add_entry("acc-2", 100.0, "credit", "Test credit")

        assert len(tx.entries) == 2
        assert tx.entries[0]["entry_type"] == "debit"
        assert tx.entries[1]["entry_type"] == "credit"

    def test_ledger_transaction_debit_credit_helpers(self):
        """Test debit() and credit() helper methods."""
        from retire.adapters.outbound.postgres.transactions import LedgerTransaction

        mock_session = MagicMock()
        tx = LedgerTransaction(mock_session)

        tx.debit("cash", 500.0, "Deposit")
        tx.credit("bank", 500.0, "Bank transfer")

        assert tx.entries[0]["amount"] == 500.0
        assert tx.entries[0]["entry_type"] == "debit"
        assert tx.entries[1]["entry_type"] == "credit"

    def test_ledger_transaction_validates_balance(self):
        """Test that validation checks debits == credits."""
        from retire.adapters.outbound.postgres.transactions import LedgerTransaction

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
        from retire.adapters.outbound.postgres.transactions import LedgerTransaction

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
        from retire.adapters.outbound.postgres.audit import AuditAction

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
        from retire.adapters.outbound.postgres.audit import AuditSeverity

        assert AuditSeverity.INFO.value == "info"
        assert AuditSeverity.WARNING.value == "warning"
        assert AuditSeverity.ERROR.value == "error"
        assert AuditSeverity.CRITICAL.value == "critical"


class TestAuditLogORM:
    """Tests for the AuditLogORM model."""

    def test_audit_log_has_retention_field(self):
        """Test that audit log model has retention_days column defined."""
        from retire.adapters.outbound.postgres.audit import AuditLogORM

        # Check that the model has the retention_days column
        assert hasattr(AuditLogORM, "retention_days")
        # The column default is 2555 (7 years)
        assert AuditLogORM.retention_days.default.arg == 2555


class TestAuditLogger:
    """Tests for the AuditLogger service."""

    def test_audit_logger_set_request_context(self):
        """Test setting request context."""
        from retire.adapters.outbound.postgres.audit import AuditLogger

        mock_db = MagicMock()
        logger = AuditLogger(mock_db)

        logger.set_request_context(
            request_id="req-123",
            ip_address="192.168.1.1",
            user_agent="TestBrowser",
            session_id="sess-456",
        )

        assert logger._request_context["request_id"] == "req-123"
        assert logger._request_context["ip_address"] == "192.168.1.1"


class TestPgAuditConfig:
    """Tests for pgaudit configuration helper."""

    def test_pgaudit_sql_templates_defined(self):
        """Test that SQL templates are defined."""
        from retire.adapters.outbound.postgres.audit import PgAuditConfig

        assert "CREATE EXTENSION" in PgAuditConfig.ENABLE_SESSION_AUDIT
        assert "pgaudit.log" in PgAuditConfig.ENABLE_SESSION_AUDIT
        assert "auditor" in PgAuditConfig.ENABLE_OBJECT_AUDIT_SQL


# JOB QUEUE TESTS


class TestJobStatus:
    """Tests for job status enum."""

    def test_job_status_values(self):
        """Test all job status values."""
        from retire.adapters.outbound.postgres.jobs import JobStatus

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
        from retire.adapters.outbound.postgres.jobs import JobPriority

        # Lower number = higher priority
        assert JobPriority.CRITICAL.value < JobPriority.HIGH.value
        assert JobPriority.HIGH.value < JobPriority.NORMAL.value
        assert JobPriority.NORMAL.value < JobPriority.LOW.value
        assert JobPriority.LOW.value < JobPriority.BACKGROUND.value


class TestRetirementJobTypes:
    """Tests for pre-defined job types."""

    def test_job_types_defined(self):
        """Test that standard job types are defined."""
        from retire.adapters.outbound.postgres.jobs import RetirementJobTypes

        assert RetirementJobTypes.MONTE_CARLO_SIMULATION == "monte_carlo_simulation"
        assert RetirementJobTypes.REPORT_GENERATION == "report_generation"
        assert RetirementJobTypes.DATA_EXPORT == "data_export"
        assert RetirementJobTypes.RMD_CALCULATION == "rmd_calculation"


class TestJobWorker:
    """Tests for the JobWorker class."""

    def test_job_worker_register_decorator(self):
        """Test handler registration decorator."""
        from retire.adapters.outbound.postgres.jobs import JobWorker

        mock_factory = MagicMock()
        worker = JobWorker(mock_factory, worker_id="test-worker")

        @worker.register("test_job")
        async def test_handler(job):
            return {"result": "ok"}

        assert "test_job" in worker.handlers
        assert worker.handlers["test_job"] == test_handler

    def test_job_worker_generates_id(self):
        """Test that worker generates ID if not provided."""
        from retire.adapters.outbound.postgres.jobs import JobWorker

        mock_factory = MagicMock()
        worker = JobWorker(mock_factory)

        assert worker.worker_id.startswith("worker-")
        assert len(worker.worker_id) > 8

    def test_job_worker_stop(self):
        """Test stopping the worker."""
        from retire.adapters.outbound.postgres.jobs import JobWorker

        mock_factory = MagicMock()
        worker = JobWorker(mock_factory)
        worker._running = True

        worker.stop()

        assert worker._running is False


# FACTORY FUNCTION TESTS


class TestFactoryFunctions:
    """Tests for module factory functions."""

    def test_create_transaction_manager(self):
        """Test transaction manager factory."""
        from retire.adapters.outbound.postgres.transactions import TransactionManager, create_transaction_manager

        mock_factory = MagicMock()
        manager = create_transaction_manager(mock_factory)

        assert isinstance(manager, TransactionManager)

    def test_create_audit_logger(self):
        """Test audit logger factory."""
        from retire.adapters.outbound.postgres.audit import AuditLogger, create_audit_logger

        mock_db = MagicMock()
        logger = create_audit_logger(mock_db)

        assert isinstance(logger, AuditLogger)

    def test_create_job_queue(self):
        """Test job queue factory."""
        from retire.adapters.outbound.postgres.jobs import JobQueue, create_job_queue

        mock_db = MagicMock()
        queue = create_job_queue(mock_db)

        assert isinstance(queue, JobQueue)

    def test_create_job_worker(self):
        """Test job worker factory."""
        from retire.adapters.outbound.postgres.jobs import JobWorker, create_job_worker

        mock_factory = MagicMock()
        worker = create_job_worker(mock_factory, worker_id="test")

        assert isinstance(worker, JobWorker)
        assert worker.worker_id == "test"
