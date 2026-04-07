"""
Audit Logging Infrastructure

Provides compliance-grade audit logging for financial operations:
- Application-level audit logging with structured events
- pgaudit extension configuration for PostgreSQL-level auditing
- SOC2/PCI-DSS compliant audit trail

PostgreSQL pgaudit extension provides:
- Session-level auditing (all statements by a user)
- Object-level auditing (specific tables/schemas)
- Role-based audit filtering

This module provides application-level auditing that complements pgaudit.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Optional, Any

from sqlalchemy import Column, String, DateTime, Integer, Text, Index, text, JSON
from sqlalchemy.ext.asyncio import AsyncSession

# Use generic JSON type for cross-database compatibility (PostgreSQL + SQLite)
# On PostgreSQL, SQLAlchemy's JSON type still supports indexing and querying.
# For JSONB-specific features, use: from sqlalchemy.dialects.postgresql import JSONB

from retire.db.models import Base

logger = logging.getLogger(__name__)


class AuditAction(str, Enum):
    """Audit action types for financial compliance."""
    # Authentication events
    LOGIN = "login"
    LOGOUT = "logout"
    LOGIN_FAILED = "login_failed"
    PASSWORD_CHANGE = "password_change"
    MFA_ENABLED = "mfa_enabled"
    MFA_DISABLED = "mfa_disabled"
    PASSKEY_REGISTERED = "passkey_registered"
    PASSKEY_REMOVED = "passkey_removed"
    API_KEY_CREATED = "api_key_created"
    API_KEY_REVOKED = "api_key_revoked"

    # User management
    USER_CREATED = "user_created"
    USER_UPDATED = "user_updated"
    USER_DELETED = "user_deleted"
    USER_LOCKED = "user_locked"
    USER_UNLOCKED = "user_unlocked"
    ROLE_CHANGED = "role_changed"

    # Data access
    DATA_READ = "data_read"
    DATA_EXPORT = "data_export"
    REPORT_GENERATED = "report_generated"

    # Financial operations
    SCENARIO_CREATED = "scenario_created"
    SCENARIO_UPDATED = "scenario_updated"
    SCENARIO_DELETED = "scenario_deleted"
    ACCOUNT_CREATED = "account_created"
    ACCOUNT_UPDATED = "account_updated"
    ACCOUNT_DELETED = "account_deleted"
    SIMULATION_RUN = "simulation_run"

    # Ledger operations (critical - always logged)
    LEDGER_ENTRY = "ledger_entry"
    BALANCE_ADJUSTMENT = "balance_adjustment"
    TRANSFER = "transfer"

    # Administrative
    CONFIG_CHANGED = "config_changed"
    PERMISSION_CHANGED = "permission_changed"
    SYSTEM_BACKUP = "system_backup"
    SYSTEM_RESTORE = "system_restore"


class AuditSeverity(str, Enum):
    """Audit event severity levels."""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class AuditLogORM(Base):
    """Database model for audit log entries."""

    __tablename__ = "audit_logs"

    id: str = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))

    # When
    timestamp: datetime = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True
    )

    # Who
    user_id: Optional[str] = Column(String(36), nullable=True, index=True)
    user_email: Optional[str] = Column(String(255), nullable=True)
    ip_address: Optional[str] = Column(String(45), nullable=True)  # IPv6 max length
    user_agent: Optional[str] = Column(String(500), nullable=True)

    # What
    action: str = Column(String(50), nullable=False, index=True)
    severity: str = Column(String(20), default="info", nullable=False)
    resource_type: Optional[str] = Column(String(50), nullable=True)  # e.g., 'scenario', 'user'
    resource_id: Optional[str] = Column(String(36), nullable=True)

    # Details (use JSONB for better query performance and indexing)
    description: str = Column(Text, nullable=False)
    details: dict = Column(JSON, nullable=True)  # Additional context (cross-DB compatible)

    # Request context
    request_id: Optional[str] = Column(String(36), nullable=True, index=True)
    session_id: Optional[str] = Column(String(36), nullable=True)

    # Compliance fields
    data_classification: Optional[str] = Column(String(20), nullable=True)  # public, internal, confidential, restricted
    retention_days: int = Column(Integer, default=2555)  # 7 years default (2555 days)

    # Indexes for common queries
    __table_args__ = (
        Index('ix_audit_user_action', 'user_id', 'action'),
        Index('ix_audit_resource', 'resource_type', 'resource_id'),
        Index('ix_audit_timestamp_action', 'timestamp', 'action'),
    )


class AuditLogger:
    """
    Application-level audit logger for compliance.

    Provides structured logging that complements pgaudit for:
    - Business-level events (not just SQL)
    - Rich context capture
    - Compliance reporting
    """

    def __init__(self, db: AsyncSession):
        self.db = db
        self._request_context: dict = {}

    def set_request_context(
        self,
        request_id: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> None:
        """Set context from the current request for all subsequent logs."""
        self._request_context = {
            'request_id': request_id,
            'ip_address': ip_address,
            'user_agent': user_agent,
            'session_id': session_id,
        }

    async def log(
        self,
        action: AuditAction,
        description: str,
        *,
        user_id: Optional[str] = None,
        user_email: Optional[str] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        severity: AuditSeverity = AuditSeverity.INFO,
        details: Optional[dict] = None,
        data_classification: Optional[str] = None,
    ) -> AuditLogORM:
        """
        Log an audit event.

        Args:
            action: The type of action being audited
            description: Human-readable description of the event
            user_id: ID of the user performing the action
            user_email: Email of the user (for display)
            resource_type: Type of resource affected (e.g., 'scenario')
            resource_id: ID of the affected resource
            severity: Event severity level
            details: Additional structured details
            data_classification: Data sensitivity level

        Returns:
            The created audit log entry
        """
        audit_entry = AuditLogORM(
            action=action.value,
            description=description,
            user_id=user_id,
            user_email=user_email,
            resource_type=resource_type,
            resource_id=resource_id,
            severity=severity.value,
            details=details,
            data_classification=data_classification,
            **self._request_context,
        )

        self.db.add(audit_entry)
        await self.db.flush()

        # Also log to standard logger for immediate visibility
        log_level = {
            AuditSeverity.INFO: logging.INFO,
            AuditSeverity.WARNING: logging.WARNING,
            AuditSeverity.ERROR: logging.ERROR,
            AuditSeverity.CRITICAL: logging.CRITICAL,
        }.get(severity, logging.INFO)

        logger.log(
            log_level,
            f"AUDIT [{action.value}] {description}",
            extra={
                'audit_id': audit_entry.id,
                'user_id': user_id,
                'resource_type': resource_type,
                'resource_id': resource_id,
            }
        )

        return audit_entry

    # Convenience methods for common audit events

    async def log_login(
        self,
        user_id: str,
        user_email: str,
        success: bool = True,
        reason: Optional[str] = None,
    ) -> AuditLogORM:
        """Log a login attempt."""
        if success:
            return await self.log(
                action=AuditAction.LOGIN,
                description=f"User {user_email} logged in successfully",
                user_id=user_id,
                user_email=user_email,
                severity=AuditSeverity.INFO,
            )
        else:
            return await self.log(
                action=AuditAction.LOGIN_FAILED,
                description=f"Failed login attempt for {user_email}: {reason or 'invalid credentials'}",
                user_email=user_email,
                severity=AuditSeverity.WARNING,
                details={'reason': reason},
            )

    async def log_logout(self, user_id: str, user_email: str) -> AuditLogORM:
        """Log a user logout."""
        return await self.log(
            action=AuditAction.LOGOUT,
            description=f"User {user_email} logged out",
            user_id=user_id,
            user_email=user_email,
        )

    async def log_user_created(
        self,
        admin_id: str,
        admin_email: str,
        new_user_id: str,
        new_user_email: str,
        role: str,
    ) -> AuditLogORM:
        """Log user creation."""
        return await self.log(
            action=AuditAction.USER_CREATED,
            description=f"User {new_user_email} created with role {role}",
            user_id=admin_id,
            user_email=admin_email,
            resource_type='user',
            resource_id=new_user_id,
            details={'new_user_email': new_user_email, 'role': role},
        )

    async def log_financial_operation(
        self,
        action: AuditAction,
        user_id: str,
        user_email: str,
        resource_type: str,
        resource_id: str,
        description: str,
        amount: Optional[float] = None,
        **kwargs,
    ) -> AuditLogORM:
        """Log a financial operation (always CRITICAL severity)."""
        details = {'amount': amount, **kwargs} if amount else kwargs

        return await self.log(
            action=action,
            description=description,
            user_id=user_id,
            user_email=user_email,
            resource_type=resource_type,
            resource_id=resource_id,
            severity=AuditSeverity.CRITICAL,
            details=details,
            data_classification='confidential',
        )


class PgAuditConfig:
    """
    Configuration helper for PostgreSQL pgaudit extension.

    pgaudit must be installed as a PostgreSQL extension:
    CREATE EXTENSION IF NOT EXISTS pgaudit;

    Configuration is done via postgresql.conf or ALTER SYSTEM.
    """

    # SQL to enable pgaudit for session-level auditing
    ENABLE_SESSION_AUDIT = """
    -- Enable pgaudit extension
    CREATE EXTENSION IF NOT EXISTS pgaudit;

    -- Configure session audit logging
    ALTER SYSTEM SET pgaudit.log = 'ddl, role, write';
    ALTER SYSTEM SET pgaudit.log_catalog = off;
    ALTER SYSTEM SET pgaudit.log_client = on;
    ALTER SYSTEM SET pgaudit.log_level = 'log';
    ALTER SYSTEM SET pgaudit.log_relation = on;
    ALTER SYSTEM SET pgaudit.log_statement_once = off;
    SELECT pg_reload_conf();
    """

    # SQL to enable object-level auditing on sensitive tables
    ENABLE_OBJECT_AUDIT_SQL = """
    -- Create audit role
    CREATE ROLE auditor NOLOGIN;

    -- Grant auditor role SELECT on sensitive tables
    -- This enables pgaudit to log all access to these tables
    GRANT SELECT ON users TO auditor;
    GRANT SELECT ON api_keys TO auditor;
    GRANT SELECT ON refresh_tokens TO auditor;
    GRANT SELECT ON scenarios TO auditor;
    GRANT SELECT ON accounts TO auditor;
    GRANT SELECT ON audit_logs TO auditor;

    -- Enable object auditing for the auditor role
    ALTER SYSTEM SET pgaudit.role = 'auditor';
    SELECT pg_reload_conf();
    """

    @staticmethod
    async def check_pgaudit_enabled(db: AsyncSession) -> bool:
        """Check if pgaudit extension is installed."""
        result = await db.execute(text(
            "SELECT EXISTS(SELECT 1 FROM pg_extension WHERE extname = 'pgaudit')"
        ))
        row = result.scalar()
        return bool(row)

    @staticmethod
    async def get_current_settings(db: AsyncSession) -> dict:
        """Get current pgaudit settings."""
        result = await db.execute(text("""
            SELECT name, setting
            FROM pg_settings
            WHERE name LIKE 'pgaudit.%'
        """))
        rows = result.fetchall()
        return {row[0]: row[1] for row in rows}


# Factory function
def create_audit_logger(db: AsyncSession) -> AuditLogger:
    """Create an audit logger instance."""
    return AuditLogger(db)
