"""Shared pytest fixtures for retirement planning tests."""

import os
from collections.abc import AsyncGenerator
from datetime import date
from typing import Optional

import pytest
import pytest_asyncio
import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from retire.models.person import Person, EarningsRecord
from retire.models.account import Account, AccountType
from retire.models.scenario import (
    Scenario,
    WithdrawalStrategy,
    ReturnModel,
    GlidePathPhilosophy,
    RiskToleranceLevel,
    AnnuityStrategy,
)
from retire.domain.tax_engine import TaxEngine
from retire.domain.simulator import Simulator, SimulationConfig
from retire.domain.rmd import RMDCalculator
from retire.domain.social_security import SocialSecurityCalculator


def get_test_database_url() -> str:
    """Get database URL for testing.

    Uses RETIRE_DATABASE_URL if set (for PostgreSQL integration tests),
    otherwise falls back to SQLite.
    """
    db_url = os.environ.get("RETIRE_DATABASE_URL")
    if db_url:
        return db_url
    return "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def async_engine():
    """Create an async database engine for testing.

    Uses PostgreSQL if RETIRE_DATABASE_URL is set, otherwise SQLite.
    """
    from retire.adapters.outbound.postgres.models import Base

    db_url = get_test_database_url()
    is_postgres = "postgresql" in db_url

    engine = create_async_engine(
        db_url,
        echo=False,
    )

    if is_postgres:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    else:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    yield engine

    if is_postgres:
        async with engine.begin() as conn:
            for table in reversed(Base.metadata.sorted_tables):
                await conn.execute(table.delete())

    await engine.dispose()


@pytest.fixture
def sample_person() -> Person:
    """Create a sample person for testing."""
    return Person(
        name="John Doe",
        birth_date=date(1980, 1, 1),
        retirement_age=65,
        life_expectancy=95,
        ss_claiming_age=67,
        estimated_ss_benefit=2500,  # Monthly at FRA
        state_of_residence="CA",
    )


@pytest.fixture
def sample_spouse() -> Person:
    """Create a sample spouse for testing."""
    return Person(
        name="Jane Doe",
        birth_date=date(1982, 6, 15),
        retirement_age=65,
        life_expectancy=95,
        ss_claiming_age=67,
        estimated_ss_benefit=2000,  # Monthly at FRA
        state_of_residence="CA",
    )


@pytest.fixture
def sample_accounts() -> list[Account]:
    """Create sample retirement accounts."""
    return [
        Account(
            name="Primary 401k",
            account_type=AccountType.TRADITIONAL_401K,
            owner="primary",
            balance=500000,
            annual_contribution=22500,
            employer_match_percent=0.05,
            employer_match_limit=0.06,
        ),
        Account(
            name="Primary Roth IRA",
            account_type=AccountType.ROTH_IRA,
            owner="primary",
            balance=100000,
            annual_contribution=7000,
        ),
        Account(
            name="Taxable Brokerage",
            account_type=AccountType.TAXABLE_BROKERAGE,
            owner="primary",
            balance=200000,
            cost_basis=150000,
            annual_contribution=10000,
        ),
    ]


@pytest.fixture
def sample_scenario(sample_person: Person, sample_accounts: list[Account]) -> Scenario:
    """Create a complete sample scenario."""
    return Scenario(
        name="Test Scenario",
        description="A test retirement scenario",
        primary=sample_person,
        spouse=None,
        accounts=sample_accounts,
        return_model=ReturnModel.MONTE_CARLO,
        expected_return=0.07,
        return_std_dev=0.15,
        inflation_rate=0.03,
        withdrawal_strategy=WithdrawalStrategy.FIXED_PERCENTAGE,
        withdrawal_rate=0.04,
        annual_expenses=80000,
        filing_status="single",
        include_state_tax=True,
    )


@pytest.fixture
def married_scenario(
    sample_person: Person,
    sample_spouse: Person,
    sample_accounts: list[Account],
) -> Scenario:
    """Create a married couple scenario."""
    return Scenario(
        name="Married Couple Scenario",
        description="A married couple retirement scenario",
        primary=sample_person,
        spouse=sample_spouse,
        accounts=sample_accounts,
        return_model=ReturnModel.MONTE_CARLO,
        expected_return=0.07,
        return_std_dev=0.15,
        inflation_rate=0.03,
        withdrawal_strategy=WithdrawalStrategy.FIXED_PERCENTAGE,
        withdrawal_rate=0.04,
        annual_expenses=100000,
        filing_status="married_filing_jointly",
        include_state_tax=True,
    )


@pytest.fixture
def tax_engine_single() -> TaxEngine:
    """Create a tax engine for single filer."""
    return TaxEngine(
        filing_status="single",
        state="CA",
        inflation_rate=0.03,
    )


@pytest.fixture
def tax_engine_mfj() -> TaxEngine:
    """Create a tax engine for married filing jointly."""
    return TaxEngine(
        filing_status="married_filing_jointly",
        state="CA",
        inflation_rate=0.03,
    )


@pytest.fixture
def rmd_calculator() -> RMDCalculator:
    """Create an RMD calculator."""
    return RMDCalculator(birth_year=1960)


@pytest.fixture
def ss_calculator() -> SocialSecurityCalculator:
    """Create a Social Security calculator."""
    return SocialSecurityCalculator(
        birth_year=1960,
        life_expectancy=95,
        discount_rate=0.03,
    )


@pytest.fixture
def sample_earnings_history() -> list[EarningsRecord]:
    """Create a sample earnings history for SS calculations."""
    # 35 years of earnings from age 25 to 60
    return [EarningsRecord(year=1990 + i, earnings=50000 + i * 2000) for i in range(35)]


@pytest.fixture
def simulator_config() -> SimulationConfig:
    """Create a basic simulation config."""
    return SimulationConfig(
        num_simulations=100,  # Lower for faster tests
        random_seed=42,
        progress_callback=None,
    )


@pytest.fixture
def fixed_returns() -> np.ndarray:
    """Create fixed returns for deterministic testing."""
    # 30 years of 7% returns
    return np.full((100, 30), 0.07)


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    """
    Reset the in-memory rate limiter singleton between tests.

    The rate limiter is a global singleton whose state accumulates across
    test functions (all sharing the same "unknown" client IP). Without a
    reset, tests that hit rate-limited endpoints fail with 429 after just
    a few requests within the 60-second window.
    """
    import retire.adapters.inbound.http.rate_limit as rl

    rl._rate_limiter = None
    yield
    rl._rate_limiter = None


# Helper functions for tests


def assert_approx_equal(
    actual: float,
    expected: float,
    rel_tolerance: float = 0.01,
    abs_tolerance: float = 0.01,
):
    """
    Assert that two values are approximately equal.

    Uses both relative and absolute tolerance to handle:
    - Large values: relative tolerance is more meaningful
    - Near-zero values: absolute tolerance prevents division issues

    Args:
        actual: The computed value
        expected: The expected value
        rel_tolerance: Relative tolerance (default 1%)
        abs_tolerance: Absolute tolerance (default 0.01)
    """
    diff = abs(actual - expected)
    # Use the larger of relative and absolute tolerance
    threshold = max(abs(expected * rel_tolerance), abs_tolerance)
    assert diff < threshold, (
        f"Expected {expected}, got {actual} (diff: {diff}, threshold: {threshold})"
    )


def create_person_with_age(current_age: int, **kwargs) -> Person:
    """Create a person with a specific current age."""
    birth_year = date.today().year - current_age
    birth_date = date(birth_year, 1, 1)

    retirement_age = kwargs.get("retirement_age", 65)
    life_expectancy = kwargs.get("life_expectancy", 95)
    ss_claiming_age = kwargs.get("ss_claiming_age", 67)

    # Ensure life_expectancy is at least current_age + 2 and within Person model range (70-120)
    life_expectancy = max(life_expectancy, current_age + 2, 70)
    # Ensure ss_claiming_age is within valid range (62-70)
    ss_claiming_age = min(max(ss_claiming_age, 62), 70)

    defaults = {
        "name": "Test Person",
        "retirement_age": retirement_age,
        "life_expectancy": life_expectancy,
        "ss_claiming_age": ss_claiming_age,
        "state_of_residence": "CA",
    }
    defaults.update(kwargs)
    # Override life_expectancy and ss_claiming_age with our adjusted values
    defaults["life_expectancy"] = life_expectancy
    defaults["ss_claiming_age"] = ss_claiming_age

    return Person(birth_date=birth_date, **defaults)


# ── Auth fixtures for API tests ──────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _local_auth_mode(monkeypatch):
    """Force LOCAL auth mode for all tests so API endpoints don't require tokens.

    In LOCAL mode, require_auth() returns a mock local user without checking
    for a Bearer token. This allows TestClient-based tests to hit protected
    endpoints without generating JWTs.
    """
    from retire.config import settings, AuthMode
    monkeypatch.setattr(settings, "auth_mode", AuthMode.LOCAL)


@pytest.fixture(autouse=True)
def _disable_rate_limit(monkeypatch):
    """Disable rate limiting for all tests."""
    from retire.config import settings
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
