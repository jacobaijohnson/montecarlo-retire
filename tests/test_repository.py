"""Tests for database repository layer."""

import os
from datetime import date
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker

from retire.db.models import Base, ScenarioORM, AccountORM
from retire.db.repository import ScenarioRepository, SimulationResultRepository
from retire.models.scenario import Scenario, ReturnModel, WithdrawalStrategy
from retire.models.account import Account, AccountType
from retire.models.person import Person
from retire.models.simulation import SimulationResult


def get_test_database_url() -> str:
    """Get database URL for testing.

    Uses RETIRE_DATABASE_URL if set (for PostgreSQL integration tests),
    otherwise falls back to SQLite (which will fail for PostgreSQL-specific features).
    """
    db_url = os.environ.get("RETIRE_DATABASE_URL")
    if db_url:
        return db_url
    # Fallback to SQLite - note: JSONB and other PG features won't work
    return "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def async_engine():
    """Create an async database engine for testing.

    Uses PostgreSQL if RETIRE_DATABASE_URL is set, otherwise SQLite.
    """
    db_url = get_test_database_url()
    is_postgres = "postgresql" in db_url

    engine = create_async_engine(
        db_url,
        echo=False,
    )

    if is_postgres:
        # For PostgreSQL, create tables but don't drop (migrations handle schema)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    else:
        # For SQLite, create fresh tables
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    yield engine

    if is_postgres:
        # Clean up test data but keep tables
        async with engine.begin() as conn:
            for table in reversed(Base.metadata.sorted_tables):
                await conn.execute(table.delete())

    await engine.dispose()


@pytest_asyncio.fixture
async def async_session(async_engine) -> AsyncGenerator[AsyncSession, None]:
    """Create an async session for testing."""
    async_session_maker = async_sessionmaker(
        async_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    async with async_session_maker() as session:
        yield session
        await session.rollback()


@pytest.fixture
def sample_person() -> Person:
    """Create a sample person for testing."""
    return Person(
        name="John Doe",
        birth_date=date(1980, 1, 1),
        retirement_age=65,
        life_expectancy=95,
        ss_claiming_age=67,
        estimated_ss_benefit=2500,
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
        estimated_ss_benefit=2000,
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
            employer_match_limit=10000,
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
        roth_conversion_strategy=False,
        roth_conversion_limit=50000,
    )


@pytest.fixture
def sample_scenario_with_spouse(
    sample_person: Person, sample_spouse: Person, sample_accounts: list[Account]
) -> Scenario:
    """Create a scenario with a spouse."""
    return Scenario(
        name="Married Scenario",
        description="A married couple scenario",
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
        roth_conversion_strategy=True,
        roth_conversion_limit=75000,
    )


@pytest.fixture
def sample_simulation_result() -> SimulationResult:
    """Create a sample simulation result."""
    return SimulationResult(
        scenario_id="test-scenario-id",
        scenario_name="Test Scenario",
        num_simulations=1000,
        simulation_years=30,
        success_rate=0.92,
        median_years_lasted=30,
        median_final_balance=1500000,
        mean_final_balance=1800000,
        percentile_5_balance=500000,
        percentile_10_balance=700000,
        percentile_25_balance=1000000,
        percentile_75_balance=2000000,
        percentile_90_balance=2500000,
        percentile_95_balance=3000000,
        median_legacy=1200000,
        mean_legacy=1400000,
        years=[1, 2, 3, 4, 5],
        balance_p5=[800000, 850000, 900000, 950000, 1000000],
        balance_p10=[850000, 900000, 950000, 1000000, 1050000],
        balance_p25=[900000, 950000, 1000000, 1050000, 1100000],
        balance_p50=[1000000, 1050000, 1100000, 1150000, 1200000],
        balance_p75=[1100000, 1150000, 1200000, 1250000, 1300000],
        balance_p90=[1200000, 1250000, 1300000, 1350000, 1400000],
        balance_p95=[1300000, 1350000, 1400000, 1450000, 1500000],
        withdrawal_p25=[70000, 72000, 74000, 76000, 78000],
        withdrawal_p50=[80000, 82000, 84000, 86000, 88000],
        withdrawal_p75=[90000, 92000, 94000, 96000, 98000],
        average_withdrawal=82000,
        average_effective_tax_rate=0.18,
    )


class TestScenarioRepository:
    """Tests for ScenarioRepository."""

    @pytest.mark.asyncio
    async def test_get_all_returns_empty_list_initially(self, async_session: AsyncSession):
        """Test that get_all returns an empty list when no scenarios exist."""
        repo = ScenarioRepository(async_session)
        scenarios = await repo.get_all()
        assert scenarios == []
        assert isinstance(scenarios, list)

    @pytest.mark.asyncio
    async def test_create_returns_scenario_with_id(
        self, async_session: AsyncSession, sample_scenario: Scenario
    ):
        """Test that create() creates and returns a scenario with an ID."""
        repo = ScenarioRepository(async_session)
        created = await repo.create(sample_scenario)

        assert created is not None
        assert created.id is not None
        assert created.name == sample_scenario.name
        assert created.description == sample_scenario.description
        assert len(created.accounts) == len(sample_scenario.accounts)

    @pytest.mark.asyncio
    async def test_create_preserves_scenario_fields(
        self, async_session: AsyncSession, sample_scenario: Scenario
    ):
        """Test that create() preserves all scenario fields correctly."""
        repo = ScenarioRepository(async_session)
        created = await repo.create(sample_scenario)

        assert created.return_model == sample_scenario.return_model.value
        assert created.expected_return == sample_scenario.expected_return
        assert created.return_std_dev == sample_scenario.return_std_dev
        assert created.inflation_rate == sample_scenario.inflation_rate
        assert created.withdrawal_strategy == sample_scenario.withdrawal_strategy.value
        assert created.withdrawal_rate == sample_scenario.withdrawal_rate
        assert created.annual_expenses == sample_scenario.annual_expenses
        assert created.filing_status == sample_scenario.filing_status
        assert created.include_state_tax == sample_scenario.include_state_tax
        assert created.roth_conversion_strategy == sample_scenario.roth_conversion_strategy
        assert created.roth_conversion_limit == sample_scenario.roth_conversion_limit

    @pytest.mark.asyncio
    async def test_create_with_spouse(
        self, async_session: AsyncSession, sample_scenario_with_spouse: Scenario
    ):
        """Test that create() correctly handles scenarios with a spouse."""
        repo = ScenarioRepository(async_session)
        created = await repo.create(sample_scenario_with_spouse)

        assert created.spouse_person is not None
        assert created.spouse_person["name"] == sample_scenario_with_spouse.spouse.name

    @pytest.mark.asyncio
    async def test_get_by_id_returns_created_scenario(
        self, async_session: AsyncSession, sample_scenario: Scenario
    ):
        """Test that get_by_id returns the created scenario."""
        repo = ScenarioRepository(async_session)
        created = await repo.create(sample_scenario)
        await async_session.commit()

        fetched = await repo.get_by_id(created.id)

        assert fetched is not None
        assert fetched.id == created.id
        assert fetched.name == created.name
        assert len(fetched.accounts) == len(created.accounts)

    @pytest.mark.asyncio
    async def test_get_by_id_returns_none_for_invalid_id(
        self, async_session: AsyncSession
    ):
        """Test that get_by_id returns None for a non-existent ID."""
        repo = ScenarioRepository(async_session)
        fetched = await repo.get_by_id("non-existent-id-12345")

        assert fetched is None

    @pytest.mark.asyncio
    async def test_get_all_returns_all_scenarios(
        self, async_session: AsyncSession, sample_scenario: Scenario
    ):
        """Test that get_all returns all created scenarios."""
        repo = ScenarioRepository(async_session)

        scenario1 = sample_scenario
        scenario2 = sample_scenario.model_copy(update={"name": "Scenario 2"})
        scenario3 = sample_scenario.model_copy(update={"name": "Scenario 3"})

        await repo.create(scenario1)
        await repo.create(scenario2)
        await repo.create(scenario3)
        await async_session.commit()

        all_scenarios = await repo.get_all()

        assert len(all_scenarios) == 3
        names = [s.name for s in all_scenarios]
        assert "Test Scenario" in names
        assert "Scenario 2" in names
        assert "Scenario 3" in names

    @pytest.mark.asyncio
    async def test_update_updates_scenario_fields(
        self, async_session: AsyncSession, sample_scenario: Scenario
    ):
        """Test that update() updates scenario fields correctly."""
        repo = ScenarioRepository(async_session)
        created = await repo.create(sample_scenario)
        await async_session.commit()

        updated_scenario = sample_scenario.model_copy(
            update={
                "name": "Updated Scenario",
                "description": "Updated description",
                "expected_return": 0.08,
                "withdrawal_rate": 0.035,
                "annual_expenses": 90000,
            }
        )

        updated = await repo.update(created.id, updated_scenario)
        await async_session.commit()

        assert updated is not None
        assert updated.name == "Updated Scenario"
        assert updated.description == "Updated description"
        assert updated.expected_return == 0.08
        assert updated.withdrawal_rate == 0.035
        assert updated.annual_expenses == 90000

    @pytest.mark.asyncio
    async def test_update_updates_accounts(
        self, async_session: AsyncSession, sample_scenario: Scenario
    ):
        """Test that update() replaces accounts correctly."""
        repo = ScenarioRepository(async_session)
        created = await repo.create(sample_scenario)
        await async_session.commit()

        new_accounts = [
            Account(
                name="New 401k",
                account_type=AccountType.TRADITIONAL_401K,
                owner="primary",
                balance=750000,
            ),
        ]
        updated_scenario = sample_scenario.model_copy(update={"accounts": new_accounts})

        updated = await repo.update(created.id, updated_scenario)
        await async_session.commit()

        fetched = await repo.get_by_id(created.id)

        assert fetched is not None
        assert len(fetched.accounts) == 1
        assert fetched.accounts[0].name == "New 401k"
        assert fetched.accounts[0].balance == 750000

    @pytest.mark.asyncio
    async def test_update_returns_none_for_invalid_id(
        self, async_session: AsyncSession, sample_scenario: Scenario
    ):
        """Test that update() returns None for a non-existent ID."""
        repo = ScenarioRepository(async_session)
        result = await repo.update("non-existent-id-12345", sample_scenario)

        assert result is None

    @pytest.mark.asyncio
    async def test_delete_removes_scenario(
        self, async_session: AsyncSession, sample_scenario: Scenario
    ):
        """Test that delete() removes the scenario."""
        repo = ScenarioRepository(async_session)
        created = await repo.create(sample_scenario)
        await async_session.commit()

        deleted = await repo.delete(created.id)
        await async_session.commit()

        assert deleted is True
        fetched = await repo.get_by_id(created.id)
        assert fetched is None

    @pytest.mark.asyncio
    async def test_delete_removes_associated_accounts(
        self, async_session: AsyncSession, sample_scenario: Scenario
    ):
        """Test that delete() also removes associated accounts (cascade)."""
        repo = ScenarioRepository(async_session)
        created = await repo.create(sample_scenario)
        scenario_id = created.id
        await async_session.commit()

        await repo.delete(scenario_id)
        await async_session.commit()

        from sqlalchemy import select

        result = await async_session.execute(
            select(AccountORM).where(AccountORM.scenario_id == scenario_id)
        )
        accounts = result.scalars().all()
        assert len(accounts) == 0

    @pytest.mark.asyncio
    async def test_delete_returns_false_for_invalid_id(
        self, async_session: AsyncSession
    ):
        """Test that delete() returns False for a non-existent ID."""
        repo = ScenarioRepository(async_session)
        result = await repo.delete("non-existent-id-12345")

        assert result is False

    @pytest.mark.asyncio
    async def test_clone_creates_copy_with_new_name(
        self, async_session: AsyncSession, sample_scenario: Scenario
    ):
        """Test that clone() creates a copy of the scenario with a new name."""
        repo = ScenarioRepository(async_session)
        created = await repo.create(sample_scenario)
        await async_session.commit()

        cloned = await repo.clone(created.id, "Cloned Scenario")
        await async_session.commit()

        assert cloned is not None
        assert cloned.id != created.id
        assert cloned.name == "Cloned Scenario"
        assert cloned.description == created.description
        assert cloned.expected_return == created.expected_return
        assert len(cloned.accounts) == len(created.accounts)

    @pytest.mark.asyncio
    async def test_clone_creates_independent_copy(
        self, async_session: AsyncSession, sample_scenario: Scenario
    ):
        """Test that clone() creates an independent copy (modifying one doesn't affect the other)."""
        repo = ScenarioRepository(async_session)
        created = await repo.create(sample_scenario)
        await async_session.commit()

        cloned = await repo.clone(created.id, "Cloned Scenario")
        await async_session.commit()

        updated_scenario = sample_scenario.model_copy(
            update={"name": "Updated Original", "expected_return": 0.10}
        )
        await repo.update(created.id, updated_scenario)
        await async_session.commit()

        original = await repo.get_by_id(created.id)
        clone_fetched = await repo.get_by_id(cloned.id)

        assert original.name == "Updated Original"
        assert original.expected_return == 0.10
        assert clone_fetched.name == "Cloned Scenario"
        assert clone_fetched.expected_return == sample_scenario.expected_return

    @pytest.mark.asyncio
    async def test_clone_returns_none_for_invalid_id(
        self, async_session: AsyncSession
    ):
        """Test that clone() returns None for a non-existent ID."""
        repo = ScenarioRepository(async_session)
        result = await repo.clone("non-existent-id-12345", "New Name")

        assert result is None

    @pytest.mark.asyncio
    async def test_orm_to_pydantic_converts_correctly(
        self, async_session: AsyncSession, sample_scenario: Scenario
    ):
        """Test that orm_to_pydantic() converts ORM model to Pydantic correctly."""
        repo = ScenarioRepository(async_session)
        created = await repo.create(sample_scenario)
        await async_session.commit()

        pydantic_scenario = repo.orm_to_pydantic(created)

        assert isinstance(pydantic_scenario, Scenario)
        assert pydantic_scenario.id == created.id
        assert pydantic_scenario.name == created.name
        assert pydantic_scenario.description == created.description
        assert pydantic_scenario.primary.name == sample_scenario.primary.name
        assert pydantic_scenario.primary.birth_date == sample_scenario.primary.birth_date
        assert pydantic_scenario.return_model == ReturnModel(created.return_model)
        assert pydantic_scenario.withdrawal_strategy == WithdrawalStrategy(
            created.withdrawal_strategy
        )
        assert len(pydantic_scenario.accounts) == len(sample_scenario.accounts)

    @pytest.mark.asyncio
    async def test_orm_to_pydantic_converts_accounts_correctly(
        self, async_session: AsyncSession, sample_scenario: Scenario
    ):
        """Test that orm_to_pydantic() converts accounts correctly."""
        repo = ScenarioRepository(async_session)
        created = await repo.create(sample_scenario)
        await async_session.commit()

        pydantic_scenario = repo.orm_to_pydantic(created)

        for i, account in enumerate(pydantic_scenario.accounts):
            assert isinstance(account, Account)
            assert account.account_type == sample_scenario.accounts[i].account_type
            assert account.balance == sample_scenario.accounts[i].balance
            assert account.owner == sample_scenario.accounts[i].owner

    @pytest.mark.asyncio
    async def test_orm_to_pydantic_with_spouse(
        self, async_session: AsyncSession, sample_scenario_with_spouse: Scenario
    ):
        """Test that orm_to_pydantic() handles spouse correctly."""
        repo = ScenarioRepository(async_session)
        created = await repo.create(sample_scenario_with_spouse)
        await async_session.commit()

        pydantic_scenario = repo.orm_to_pydantic(created)

        assert pydantic_scenario.spouse is not None
        assert pydantic_scenario.spouse.name == sample_scenario_with_spouse.spouse.name
        assert pydantic_scenario.spouse.birth_date == sample_scenario_with_spouse.spouse.birth_date

    @pytest.mark.asyncio
    async def test_orm_to_pydantic_without_spouse(
        self, async_session: AsyncSession, sample_scenario: Scenario
    ):
        """Test that orm_to_pydantic() handles scenarios without spouse."""
        repo = ScenarioRepository(async_session)
        created = await repo.create(sample_scenario)
        await async_session.commit()

        pydantic_scenario = repo.orm_to_pydantic(created)

        assert pydantic_scenario.spouse is None


class TestSimulationResultRepository:
    """Tests for SimulationResultRepository."""

    @pytest_asyncio.fixture
    async def scenario_in_db(
        self, async_session: AsyncSession, sample_scenario: Scenario
    ) -> ScenarioORM:
        """Create a scenario in the database for simulation result tests."""
        repo = ScenarioRepository(async_session)
        scenario = await repo.create(sample_scenario)
        await async_session.commit()
        return scenario

    @pytest.mark.asyncio
    async def test_save_stores_result(
        self,
        async_session: AsyncSession,
        scenario_in_db: ScenarioORM,
        sample_simulation_result: SimulationResult,
    ):
        """Test that save() stores the simulation result."""
        repo = SimulationResultRepository(async_session)
        saved = await repo.save(scenario_in_db.id, sample_simulation_result)
        await async_session.commit()

        assert saved is not None
        assert saved.id is not None
        assert saved.scenario_id == scenario_in_db.id
        assert saved.num_simulations == sample_simulation_result.num_simulations
        assert saved.success_rate == sample_simulation_result.success_rate

    @pytest.mark.asyncio
    async def test_save_preserves_all_fields(
        self,
        async_session: AsyncSession,
        scenario_in_db: ScenarioORM,
        sample_simulation_result: SimulationResult,
    ):
        """Test that save() preserves all simulation result fields."""
        repo = SimulationResultRepository(async_session)
        saved = await repo.save(scenario_in_db.id, sample_simulation_result)
        await async_session.commit()

        assert saved.median_final_balance == sample_simulation_result.median_final_balance
        assert saved.mean_final_balance == sample_simulation_result.mean_final_balance
        assert saved.percentile_5_balance == sample_simulation_result.percentile_5_balance
        assert saved.percentile_95_balance == sample_simulation_result.percentile_95_balance

    @pytest.mark.asyncio
    async def test_save_stores_detailed_results(
        self,
        async_session: AsyncSession,
        scenario_in_db: ScenarioORM,
        sample_simulation_result: SimulationResult,
    ):
        """Test that save() stores detailed results as JSON."""
        repo = SimulationResultRepository(async_session)
        saved = await repo.save(scenario_in_db.id, sample_simulation_result)
        await async_session.commit()

        assert saved.detailed_results is not None
        assert saved.detailed_results["years"] == sample_simulation_result.years
        assert saved.detailed_results["balance_p50"] == sample_simulation_result.balance_p50
        assert saved.detailed_results["average_withdrawal"] == sample_simulation_result.average_withdrawal

    @pytest.mark.asyncio
    async def test_get_latest_returns_most_recent(
        self,
        async_session: AsyncSession,
        scenario_in_db: ScenarioORM,
        sample_simulation_result: SimulationResult,
    ):
        """Test that get_latest() returns the most recent simulation result."""
        repo = SimulationResultRepository(async_session)

        result1 = sample_simulation_result.model_copy(update={"success_rate": 0.85})
        result2 = sample_simulation_result.model_copy(update={"success_rate": 0.90})
        result3 = sample_simulation_result.model_copy(update={"success_rate": 0.95})

        await repo.save(scenario_in_db.id, result1)
        await async_session.commit()
        await repo.save(scenario_in_db.id, result2)
        await async_session.commit()
        await repo.save(scenario_in_db.id, result3)
        await async_session.commit()

        latest = await repo.get_latest(scenario_in_db.id)

        assert latest is not None
        assert latest.success_rate == 0.95

    @pytest.mark.asyncio
    async def test_get_latest_returns_none_for_no_results(
        self, async_session: AsyncSession, scenario_in_db: ScenarioORM
    ):
        """Test that get_latest() returns None when no results exist."""
        repo = SimulationResultRepository(async_session)
        latest = await repo.get_latest(scenario_in_db.id)

        assert latest is None

    @pytest.mark.asyncio
    async def test_get_latest_returns_none_for_invalid_scenario(
        self, async_session: AsyncSession
    ):
        """Test that get_latest() returns None for a non-existent scenario."""
        repo = SimulationResultRepository(async_session)
        latest = await repo.get_latest("non-existent-scenario-id")

        assert latest is None

    @pytest.mark.asyncio
    async def test_get_all_for_scenario_returns_all_results(
        self,
        async_session: AsyncSession,
        scenario_in_db: ScenarioORM,
        sample_simulation_result: SimulationResult,
    ):
        """Test that get_all_for_scenario() returns all results for a scenario."""
        repo = SimulationResultRepository(async_session)

        result1 = sample_simulation_result.model_copy(update={"success_rate": 0.85})
        result2 = sample_simulation_result.model_copy(update={"success_rate": 0.90})
        result3 = sample_simulation_result.model_copy(update={"success_rate": 0.95})

        await repo.save(scenario_in_db.id, result1)
        await repo.save(scenario_in_db.id, result2)
        await repo.save(scenario_in_db.id, result3)
        await async_session.commit()

        all_results = await repo.get_all_for_scenario(scenario_in_db.id)

        assert len(all_results) == 3
        success_rates = [r.success_rate for r in all_results]
        assert 0.85 in success_rates
        assert 0.90 in success_rates
        assert 0.95 in success_rates

    @pytest.mark.asyncio
    async def test_get_all_for_scenario_returns_empty_for_no_results(
        self, async_session: AsyncSession, scenario_in_db: ScenarioORM
    ):
        """Test that get_all_for_scenario() returns empty list when no results exist."""
        repo = SimulationResultRepository(async_session)
        all_results = await repo.get_all_for_scenario(scenario_in_db.id)

        assert all_results == []
        assert isinstance(all_results, list)

    @pytest.mark.asyncio
    async def test_get_all_for_scenario_returns_empty_for_invalid_scenario(
        self, async_session: AsyncSession
    ):
        """Test that get_all_for_scenario() returns empty list for non-existent scenario."""
        repo = SimulationResultRepository(async_session)
        all_results = await repo.get_all_for_scenario("non-existent-scenario-id")

        assert all_results == []

    @pytest.mark.asyncio
    async def test_get_all_for_scenario_ordered_by_run_date(
        self,
        async_session: AsyncSession,
        scenario_in_db: ScenarioORM,
        sample_simulation_result: SimulationResult,
    ):
        """Test that get_all_for_scenario() returns results ordered by run_at descending."""
        repo = SimulationResultRepository(async_session)

        result1 = sample_simulation_result.model_copy(update={"num_simulations": 100})
        result2 = sample_simulation_result.model_copy(update={"num_simulations": 200})
        result3 = sample_simulation_result.model_copy(update={"num_simulations": 300})

        await repo.save(scenario_in_db.id, result1)
        await async_session.commit()
        await repo.save(scenario_in_db.id, result2)
        await async_session.commit()
        await repo.save(scenario_in_db.id, result3)
        await async_session.commit()

        all_results = await repo.get_all_for_scenario(scenario_in_db.id)

        assert all_results[0].num_simulations == 300
        assert all_results[1].num_simulations == 200
        assert all_results[2].num_simulations == 100

    @pytest.mark.asyncio
    async def test_results_deleted_when_scenario_deleted(
        self,
        async_session: AsyncSession,
        scenario_in_db: ScenarioORM,
        sample_simulation_result: SimulationResult,
    ):
        """Test that simulation results are deleted when scenario is deleted (cascade)."""
        result_repo = SimulationResultRepository(async_session)
        scenario_repo = ScenarioRepository(async_session)

        await result_repo.save(scenario_in_db.id, sample_simulation_result)
        await async_session.commit()

        scenario_id = scenario_in_db.id
        await scenario_repo.delete(scenario_id)
        await async_session.commit()

        all_results = await result_repo.get_all_for_scenario(scenario_id)
        assert len(all_results) == 0
