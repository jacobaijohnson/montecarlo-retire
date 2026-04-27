"""
Database Package

PostgreSQL-only database layer with enterprise features:
- Async SQLAlchemy ORM
- Transaction isolation (SERIALIZABLE, REPEATABLE READ)
- Compliance audit logging
- Background job queue
"""

from retire.adapters.outbound.postgres.audit import AuditAction, AuditLogger, AuditLogORM, AuditSeverity
from retire.adapters.outbound.postgres.engine import (
    IsolationLevel,
    async_session,
    check_db_connection,
    drop_db,
    engine,
    get_db,
    get_db_info,
    get_transaction_manager,
    init_db,
)
from retire.adapters.outbound.postgres.jobs import JobORM, JobPriority, JobQueue, JobStatus, JobWorker
from retire.adapters.outbound.postgres.models import (
    AccountORM,
    Base,
    RefreshTokenORM,
    ScenarioORM,
    SimulationJobORM,
    SimulationJobStatus,
    SimulationResultORM,
    UserORM,
)
from retire.adapters.outbound.postgres.repository import ScenarioRepository, SimulationResultRepository
from retire.adapters.outbound.postgres.transactions import LedgerTransaction, TransactionManager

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
