"""SQLAlchemy ORM models."""

import enum
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Column,
    String,
    Float,
    Integer,
    DateTime,
    JSON,
    ForeignKey,
    Boolean,
    Text,
    Index,
)
from sqlalchemy.orm import relationship, DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all ORM models."""

    pass


# SIMULATION JOB MODELS


class SimulationJobStatus(str, enum.Enum):
    """Status values for simulation jobs persisted in the database."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    INTERRUPTED = "interrupted"


class SimulationJobORM(Base):
    """Persistent storage for background simulation jobs.

    Mirrors the in-memory SimulationJob dataclass so that job state survives
    server restarts.  Active progress tracking still happens in-memory for
    performance; the database captures durable state transitions.
    """

    __tablename__ = "simulation_jobs"

    __table_args__ = (
        Index("ix_simulation_jobs_scenario", "scenario_id"),
        Index("ix_simulation_jobs_status", "status"),
        Index("ix_simulation_jobs_created", "created_at"),
    )

    id: str = Column(String(128), primary_key=True)
    scenario_id: str = Column(String(128), nullable=False)
    num_simulations: int = Column(Integer, nullable=False, default=0)

    status: str = Column(
        String(20),
        default=SimulationJobStatus.PENDING.value,
        nullable=False,
    )
    progress_pct: float = Column(Float, default=0.0)
    progress_phase: str = Column(String(50), default="initializing")
    progress_message: str = Column(String(255), default="")

    result: Optional[dict] = Column(JSON, nullable=True)
    error: Optional[str] = Column(Text, nullable=True)

    start_time: Optional[datetime] = Column(DateTime(timezone=True), nullable=True)
    end_time: Optional[datetime] = Column(DateTime(timezone=True), nullable=True)
    created_at: datetime = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: datetime = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


# AUTHENTICATION MODELS


class UserORM(Base):
    """Database model for users."""

    __tablename__ = "users"
    # ix_users_created_at: general pagination index.
    # uq_users_owner_role (Postgres only): partial unique index so only one row
    # may have role='owner'. SQLite does not support filtered indexes via
    # SQLAlchemy's postgresql_where, so for SQLite test mode the application
    # enforces uniqueness in seed.py / setup_create_admin.
    # TODO(P2.3+P1.2): promote to an Alembic migration once P1.2 lands.
    __table_args__ = (
        Index("ix_users_created_at", "created_at"),
        Index(
            "uq_users_owner_role",
            "role",
            unique=True,
            postgresql_where="role = 'owner'",
        ),
    )

    id: str = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email: str = Column(String(255), unique=True, nullable=False, index=True)
    display_name: str = Column(String(255), nullable=True)
    hashed_password: Optional[str] = Column(
        String(255), nullable=True
    )  # None for OAuth users

    # Role and status
    role: str = Column(String(20), default="user", nullable=False)  # user, admin, owner
    provider: str = Column(
        String(20), default="local", nullable=False
    )  # local, better_auth
    provider_id: Optional[str] = Column(
        String(255), nullable=True
    )  # External provider user ID

    is_active: bool = Column(Boolean, default=True, nullable=False)
    is_verified: bool = Column(Boolean, default=False, nullable=False)

    # Security
    login_attempts: int = Column(Integer, default=0)
    locked_until: Optional[datetime] = Column(DateTime(timezone=True), nullable=True)

    # Timestamps
    created_at: datetime = Column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: datetime = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
    last_login: Optional[datetime] = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    scenarios = relationship(
        "ScenarioORM", back_populates="owner", cascade="all, delete-orphan"
    )
    refresh_tokens = relationship(
        "RefreshTokenORM", back_populates="user", cascade="all, delete-orphan"
    )


class RefreshTokenORM(Base):
    """Database model for refresh tokens (for token revocation).

    The ``jti`` column mirrors the JWT's ``jti`` claim and enables
    token rotation: on each successful refresh the old jti is marked
    with ``revoked_at`` and a brand-new refresh token (new jti) is issued.
    Replay detection: if a jti arrives that is already revoked → assume
    theft and revoke *all* tokens for that user.
    """

    __tablename__ = "refresh_tokens"

    id: str = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: str = Column(String(36), ForeignKey("users.id"), nullable=False)

    token_hash: str = Column(
        String(64), unique=True, nullable=False, index=True
    )  # SHA256 hash
    jti: str = Column(
        String(36),
        unique=True,
        nullable=False,
        index=True,
        default=lambda: str(uuid.uuid4()),
    )  # mirrors JWT jti claim
    created_at: datetime = Column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    expires_at: datetime = Column(DateTime(timezone=True), nullable=False)
    revoked: bool = Column(Boolean, default=False, nullable=False)
    revoked_at: Optional[datetime] = Column(
        DateTime(timezone=True), nullable=True
    )  # set on rotation/revocation

    # Relationships
    user = relationship("UserORM", back_populates="refresh_tokens")


# SCENARIO MODELS


class ScenarioORM(Base):
    """Database model for scenarios."""

    __tablename__ = "scenarios"
    # Add indexes for frequently queried columns
    __table_args__ = (
        Index("ix_scenarios_updated_at", "updated_at"),
        Index("ix_scenarios_owner_updated", "owner_id", "updated_at"),
    )

    id: str = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))

    # Owner (nullable for backward compatibility, will be required in new scenarios)
    owner_id: Optional[str] = Column(
        String(36), ForeignKey("users.id"), nullable=True, index=True
    )

    name: str = Column(String(255), nullable=False)
    description: str = Column(Text, default="")
    created_at: datetime = Column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: datetime = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Store complex nested data as JSON
    primary_person: dict = Column(JSON, nullable=False)
    spouse_person: Optional[dict] = Column(JSON, nullable=True)

    # Simulation parameters
    return_model: str = Column(String(50), default="monte_carlo")
    expected_return: float = Column(Float, default=0.07)
    return_std_dev: float = Column(Float, default=0.15)
    inflation_rate: float = Column(Float, default=0.03)

    # Withdrawal configuration
    withdrawal_strategy: str = Column(String(50), default="fixed_percentage")
    withdrawal_rate: float = Column(Float, default=0.04)
    annual_expenses: float = Column(Float, default=80000)

    # Target income goals
    target_monthly_income: Optional[float] = Column(Float, nullable=True, default=None)
    target_annual_income: Optional[float] = Column(Float, nullable=True, default=None)

    # Tax settings
    filing_status: str = Column(String(50), default="married_filing_jointly")
    include_state_tax: bool = Column(Boolean, default=True)
    roth_conversion_strategy: bool = Column(Boolean, default=False)
    roth_conversion_limit: float = Column(Float, default=50000)
    roth_conversion_start_age: Optional[int] = Column(
        Integer, nullable=True, default=None
    )
    roth_conversion_end_age: Optional[int] = Column(
        Integer, nullable=True, default=None
    )

    # JSON fields for complex nested data
    income_streams = Column(JSON, nullable=True)  # list of IncomeStream dicts
    real_estate = Column(JSON, nullable=True)  # list of RealEstateAsset dicts
    debts = Column(JSON, nullable=True)  # list of Debt dicts
    healthcare_config = Column(JSON, nullable=True)  # HealthcareConfig dict

    # Relationships
    owner = relationship("UserORM", back_populates="scenarios")
    accounts = relationship(
        "AccountORM",
        back_populates="scenario",
        cascade="all, delete-orphan",
    )
    simulation_results = relationship(
        "SimulationResultORM",
        back_populates="scenario",
        cascade="all, delete-orphan",
    )


class AccountORM(Base):
    """Database model for accounts."""

    __tablename__ = "accounts"

    id: str = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    scenario_id: str = Column(String(36), ForeignKey("scenarios.id"), nullable=False)

    name: str = Column(String(255), nullable=False)
    account_type: str = Column(String(50), nullable=False)
    owner: str = Column(String(20), default="primary")

    balance: float = Column(Float, nullable=False)
    cost_basis: float = Column(Float, default=0.0)
    annual_contribution: float = Column(Float, default=0.0)
    contribution_start_age: Optional[int] = Column(Integer, nullable=True, default=None)
    contribution_end_age: Optional[int] = Column(Integer, nullable=True, default=None)
    employer_match_percent: float = Column(Float, default=0.0)
    employer_match_limit: float = Column(Float, default=0.0)
    expense_ratio: float = Column(Float, default=0.0)

    # Relationships
    scenario = relationship("ScenarioORM", back_populates="accounts")


class SimulationResultORM(Base):
    """Database model for simulation results."""

    __tablename__ = "simulation_results"
    # Add indexes for frequently queried columns
    __table_args__ = (
        Index("ix_simulation_results_scenario_run", "scenario_id", "run_at"),
    )

    id: str = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    scenario_id: str = Column(
        String(36), ForeignKey("scenarios.id"), nullable=False, index=True
    )
    run_at: datetime = Column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    num_simulations: int = Column(Integer, nullable=False)

    # Summary statistics
    success_rate: float = Column(Float, nullable=False)
    median_final_balance: float = Column(Float)
    mean_final_balance: float = Column(Float)
    percentile_5_balance: float = Column(Float)
    percentile_95_balance: float = Column(Float)

    # Full results as JSON (percentile bands, sample runs)
    detailed_results: dict = Column(JSON)

    # Relationships
    scenario = relationship("ScenarioORM", back_populates="simulation_results")
