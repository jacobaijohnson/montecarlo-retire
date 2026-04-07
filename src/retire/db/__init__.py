"""
Database Package

PostgreSQL-only database layer with enterprise features:
- Async SQLAlchemy ORM
- Transaction isolation (SERIALIZABLE, REPEATABLE READ)
- Compliance audit logging
- Background job queue
"""

from retire.db.engine import (
    engine,
    async_session,
    get_db,
    init_db,
    drop_db,
    check_db_connection,
    get_db_info,
    get_transaction_manager,
    IsolationLevel,
)
from retire.db.models import (
    Base,
    UserORM,
    APIKeyORM,
    RefreshTokenORM,
    ScenarioORM,
    AccountORM,
    SimulationResultORM,
    SimulationJobORM,
    SimulationJobStatus,
)
from retire.db.repository import ScenarioRepository, SimulationResultRepository
from retire.db.transactions import TransactionManager, LedgerTransaction
from retire.db.audit import AuditLogger, AuditAction, AuditSeverity, AuditLogORM
from retire.db.jobs import JobQueue, JobWorker, JobStatus, JobPriority, JobORM

__all__ = [
    # Engine
    "engine",
    "async_session",
    "get_db",
    "init_db",
    "drop_db",
    "check_db_connection",
    "get_db_info",
    # Transaction Management
    "get_transaction_manager",
    "IsolationLevel",
    "TransactionManager",
    "LedgerTransaction",
    # Models
    "Base",
    "UserORM",
    "APIKeyORM",
    "RefreshTokenORM",
    "ScenarioORM",
    "AccountORM",
    "SimulationResultORM",
    "AuditLogORM",
    "JobORM",
    # Repositories
    "ScenarioRepository",
    "SimulationResultRepository",
    # Audit Logging
    "AuditLogger",
    "AuditAction",
    "AuditSeverity",
    # Job Queue
    "JobQueue",
    "JobWorker",
    "JobStatus",
    "JobPriority",
]
