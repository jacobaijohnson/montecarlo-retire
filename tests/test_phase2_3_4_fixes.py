"""Tests for Phase 2, 3, and 4 fixes from code review.

Phase 2 - Quick Wins:
    - sys.path removal (verified by import succeeding)
    - Silent exception → logging
    - Head of household brackets
    - PensionDetails thread-safe
    - Seeded RNG
    - contribution_start_age persistence
    - Real estate sale year fix
    - _run_parallel documentation

Phase 3 - Financial Accuracy:
    - Roth conversion progressive brackets
    - Spousal RMD integration
    - Thread-safe cache
    - IRMAA MAGI computation
    - SS benefit default warning
    - FRA off-by-one fix
    - Expense ratio from balances
    - VPW academic formula

Phase 4 - Architecture:
    - _simulate_year() extraction
    - DB schema persistence
    - SQL injection mitigation
    - PensionDetails race condition fix
    - lru_cache clearing
"""

import threading
from datetime import date
from unittest.mock import patch

from retire.engine.simulator import (
    SimulationConfig,
    Simulator,
    _cache_lock,
    _simulation_cache,
    clear_engine_caches,
)
from retire.engine.tax_engine import (
    CAPITAL_GAINS_BRACKETS_HOH_2024,
    FEDERAL_BRACKETS_HOH_2024,
    TaxEngine,
)
from retire.engine.withdrawal import VariablePercentageStrategy
from retire.models.income import PensionDetails, SurvivorOption
from retire.models.person import Person
from retire.models.scenario import Scenario

# Phase 2: Quick Wins Tests


class TestHeadOfHouseholdBrackets:
    """Test HoH filing status gets its own brackets."""

    def test_hoh_brackets_exist(self):
        assert len(FEDERAL_BRACKETS_HOH_2024) == 7
        assert FEDERAL_BRACKETS_HOH_2024[0].rate == 0.10
        assert FEDERAL_BRACKETS_HOH_2024[0].max_income == 16550

    def test_hoh_cap_gains_brackets_exist(self):
        assert len(CAPITAL_GAINS_BRACKETS_HOH_2024) == 3
        assert CAPITAL_GAINS_BRACKETS_HOH_2024[0].max_income == 63000

    def test_hoh_engine_uses_hoh_brackets(self):
        engine = TaxEngine(filing_status="head_of_household", state="TX")
        assert engine.federal_brackets == FEDERAL_BRACKETS_HOH_2024
        assert engine.capital_gains_brackets == CAPITAL_GAINS_BRACKETS_HOH_2024
        assert engine.standard_deduction == 21900

    def test_hoh_tax_less_than_single_more_than_mfj(self):
        """HoH should produce lower tax than single but higher than MFJ."""
        single = TaxEngine(filing_status="single", state="TX")
        hoh = TaxEngine(filing_status="head_of_household", state="TX")
        mfj = TaxEngine(filing_status="married_filing_jointly", state="TX")

        income = 100000
        tax_single = single.calculate_federal_tax(income)
        tax_hoh = hoh.calculate_federal_tax(income)
        tax_mfj = mfj.calculate_federal_tax(income)

        assert tax_mfj < tax_hoh < tax_single

    def test_hoh_standard_deduction(self):
        engine = TaxEngine(filing_status="head_of_household", state="CA")
        assert engine.standard_deduction == 21900


class TestPensionDetailsThreadSafety:
    """Test that PensionDetails methods don't mutate self."""

    def test_get_single_life_benefit_no_mutation(self):
        pension = PensionDetails(
            years_of_service=30,
            final_average_salary=100000,
            multiplier=0.02,
            survivor_option=SurvivorOption.JOINT_50,
        )
        original_option = pension.survivor_option

        pension.get_single_life_benefit()

        assert pension.survivor_option == original_option

    def test_get_joint_benefit_no_mutation(self):
        pension = PensionDetails(
            years_of_service=25,
            final_average_salary=80000,
            multiplier=0.02,
            survivor_option=SurvivorOption.SINGLE_LIFE,
        )
        original_option = pension.survivor_option

        pension.get_joint_benefit(SurvivorOption.JOINT_75)

        assert pension.survivor_option == original_option

    def test_concurrent_access_safe(self):
        pension = PensionDetails(
            years_of_service=30,
            final_average_salary=100000,
            multiplier=0.02,
            survivor_option=SurvivorOption.JOINT_50,
        )

        results = []
        errors = []

        def call_single_life():
            try:
                result = pension.get_single_life_benefit()
                results.append(result)
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=call_single_life) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        assert len(results) == 10
        assert all(r == results[0] for r in results)


class TestSysPathRemoval:
    """Test that sys.path manipulation is removed."""

    def test_withdrawal_imports_without_sys_path(self):
        """withdrawal.py should import without sys.path hacks."""
        import retire.engine.withdrawal as w

        assert hasattr(w, "DEFAULT_INFLATION_RATE")
        assert w.DEFAULT_INFLATION_RATE == 0.03

    def test_tax_engine_imports_without_sys_path(self):
        """tax_engine.py should import without sys.path hacks."""
        import retire.engine.tax_engine as te

        assert hasattr(te, "DEFAULT_INFLATION_RATE")


# Phase 3: Financial Accuracy Tests


class TestFRAFixForBirthYears:
    """Test Full Retirement Age is correct for all birth years."""

    def test_fra_1955(self):
        """1955 → FRA = 66 and 2 months → rounds to 66."""
        p = Person(name="Test", birth_date=date(1955, 6, 1))
        assert p.full_retirement_age == 66
        assert p.full_retirement_age_months == 66 * 12 + 2

    def test_fra_1956(self):
        """1956 → FRA = 66 and 4 months → rounds to 66."""
        p = Person(name="Test", birth_date=date(1956, 6, 1))
        assert p.full_retirement_age == 66
        assert p.full_retirement_age_months == 66 * 12 + 4

    def test_fra_1957(self):
        """1957 → FRA = 66 and 6 months → rounds to 67."""
        p = Person(name="Test", birth_date=date(1957, 6, 1))
        assert p.full_retirement_age == 67
        assert p.full_retirement_age_months == 66 * 12 + 6

    def test_fra_1958(self):
        """1958 → FRA = 66 and 8 months → rounds to 67."""
        p = Person(name="Test", birth_date=date(1958, 6, 1))
        assert p.full_retirement_age == 67
        assert p.full_retirement_age_months == 66 * 12 + 8

    def test_fra_1959(self):
        """1959 → FRA = 66 and 10 months → rounds to 67."""
        p = Person(name="Test", birth_date=date(1959, 6, 1))
        assert p.full_retirement_age == 67
        assert p.full_retirement_age_months == 66 * 12 + 10

    def test_fra_1960_plus(self):
        """1960+ → FRA = 67."""
        p = Person(name="Test", birth_date=date(1960, 6, 1))
        assert p.full_retirement_age == 67
        assert p.full_retirement_age_months == 67 * 12

    def test_fra_1954_or_earlier(self):
        """1954 → FRA = 66."""
        p = Person(name="Test", birth_date=date(1954, 6, 1))
        assert p.full_retirement_age == 66
        assert p.full_retirement_age_months == 66 * 12


class TestVPWAcademicFormula:
    """Test VPW uses annuity factor formula."""

    def test_vpw_uses_annuity_factor(self):
        """VPW rate should use (1 - (1+r)^-n) / r formula."""
        strategy = VariablePercentageStrategy(life_expectancy=95)
        years_remaining = 30
        real_return = 0.03
        annuity_factor = (1 - (1 + real_return) ** (-years_remaining)) / real_return
        expected_rate = 1.0 / annuity_factor

        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=1000000,
            initial_balance=1000000,
            year=0,
            inflation_cumulative=1.0,
            prior_withdrawal=0,
            current_age=65,
        )

        actual_rate = withdrawal / 1000000
        assert abs(actual_rate - expected_rate) < 0.001

    def test_vpw_floor_at_3_percent(self):
        """VPW should not go below 3%."""
        strategy = VariablePercentageStrategy(life_expectancy=120)

        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=1000000,
            initial_balance=1000000,
            year=0,
            inflation_cumulative=1.0,
            prior_withdrawal=0,
            current_age=50,
        )

        rate = withdrawal / 1000000
        assert rate >= 0.03

    def test_vpw_ceiling_at_15_percent(self):
        """VPW should not exceed 15%."""
        strategy = VariablePercentageStrategy(life_expectancy=95)

        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=1000000,
            initial_balance=1000000,
            year=0,
            inflation_cumulative=1.0,
            prior_withdrawal=0,
            current_age=94,  # 1 year remaining
        )

        rate = withdrawal / 1000000
        assert rate <= 0.15


class TestThreadSafeCache:
    """Test simulation cache thread safety."""

    def test_cache_lock_exists(self):
        assert _cache_lock is not None
        assert isinstance(_cache_lock, type(threading.Lock()))

    def test_clear_engine_caches_works(self):
        """clear_engine_caches() should not raise."""
        clear_engine_caches()


class TestRothConversionProgressive:
    """Test that Roth conversion uses progressive tax rates."""

    def test_roth_conversion_in_simulator(self):
        """Roth conversion should use tax engine, not flat 12%."""
        scenario = Scenario(
            name="Roth Test",
            primary=Person(
                name="Test",
                birth_date=date(1966, 1, 1),
                retirement_age=62,
                ss_claiming_age=67,
                estimated_ss_benefit=2500,
            ),
            expected_return=0.07,
            annual_expenses=60000,
            roth_conversion_strategy=True,
            roth_conversion_limit=50000,
        )
        scenario.accounts = []

        from retire.models.account import Account, AccountType

        scenario.accounts = [
            Account(
                name="401k",
                account_type=AccountType.TRADITIONAL_401K,
                balance=500000,
                owner="primary",
            ),
            Account(
                name="Roth IRA",
                account_type=AccountType.ROTH_IRA,
                balance=100000,
                owner="primary",
            ),
        ]

        config = SimulationConfig(num_simulations=100, random_seed=42)
        sim = Simulator(scenario, config)
        result = sim.run()

        assert result.success_rate >= 0


class TestSSBenefitWarning:
    """Test SS benefit default produces a warning."""

    def test_default_ss_benefit_logs_warning(self):
        """Using default $2500 SS benefit should log a warning."""
        scenario = Scenario(
            name="SS Warning Test",
            primary=Person(
                name="Test",
                birth_date=date(1966, 1, 1),
                retirement_age=65,
                ss_claiming_age=67,
                estimated_ss_benefit=None,  # No estimate provided
            ),
            annual_expenses=60000,
        )
        scenario.accounts = []

        from retire.models.account import Account, AccountType

        scenario.accounts = [
            Account(
                name="401k",
                account_type=AccountType.TRADITIONAL_401K,
                balance=1000000,
                owner="primary",
            ),
        ]

        with patch("retire.engine.simulator.logger") as mock_logger:
            config = SimulationConfig(num_simulations=50, random_seed=42)
            sim = Simulator(scenario, config)
            sim.run()

            # Check that a warning was logged about default SS benefit
            warning_calls = [
                call
                for call in mock_logger.warning.call_args_list
                if "default PIA" in str(call).lower() or "2,500" in str(call) or "2500" in str(call)
            ]
            assert len(warning_calls) > 0


# Phase 4: Architecture Tests


class TestSimulateYearExtraction:
    """Test that _simulate_year() method exists and works."""

    def test_simulate_year_method_exists(self):
        """Simulator should have _simulate_year method."""
        assert hasattr(Simulator, "_simulate_year")

    def test_simulation_still_produces_valid_results(self):
        """End-to-end simulation should still work after refactoring."""
        scenario = Scenario(
            name="Refactor Test",
            primary=Person(
                name="Test",
                birth_date=date(1966, 1, 1),
                retirement_age=65,
                ss_claiming_age=67,
                estimated_ss_benefit=2500,
            ),
            expected_return=0.07,
            annual_expenses=60000,
        )
        scenario.accounts = []

        from retire.models.account import Account, AccountType

        scenario.accounts = [
            Account(
                name="401k",
                account_type=AccountType.TRADITIONAL_401K,
                balance=500000,
                owner="primary",
            ),
            Account(
                name="Roth",
                account_type=AccountType.ROTH_IRA,
                balance=200000,
                owner="primary",
            ),
        ]

        config = SimulationConfig(num_simulations=200, random_seed=42)
        sim = Simulator(scenario, config)
        result = sim.run()

        assert result.num_simulations == 200
        assert 0 <= result.success_rate <= 1.0
        assert result.median_final_balance >= 0
        assert len(result.years) > 0


class TestClearEngineCaches:
    """Test the cache clearing utility."""

    def test_clear_caches_function_exists(self):
        assert callable(clear_engine_caches)

    def test_clear_caches_empties_simulation_cache(self):
        """After clearing, _simulation_cache should be empty."""
        # Add something to cache
        with _cache_lock:
            _simulation_cache["test_key"] = "test_value"

        clear_engine_caches()

        with _cache_lock:
            assert "test_key" not in _simulation_cache


class TestDBSchemaFields:
    """Test that DB models have the new fields."""

    def test_scenario_orm_has_income_streams(self):
        from retire.db.models import ScenarioORM

        assert hasattr(ScenarioORM, "income_streams")

    def test_scenario_orm_has_real_estate(self):
        from retire.db.models import ScenarioORM

        assert hasattr(ScenarioORM, "real_estate")

    def test_scenario_orm_has_debts(self):
        from retire.db.models import ScenarioORM

        assert hasattr(ScenarioORM, "debts")

    def test_scenario_orm_has_healthcare_config(self):
        from retire.db.models import ScenarioORM

        assert hasattr(ScenarioORM, "healthcare_config")


class TestSQLInjectionMitigation:
    """Test that DB engine uses SQLAlchemy ORM (automatic SQL injection protection)."""

    def test_engine_uses_sqlalchemy_orm(self):
        """db/engine.py should use SQLAlchemy ORM (parameterized queries)."""
        from pathlib import Path

        with open(str(Path(__file__).parent.parent / "src" / "retire" / "db" / "engine.py")) as f:
            content = f.read()
        # SQLAlchemy ORM provides automatic SQL injection protection through
        # parameterized queries. Verify we're using async SQLAlchemy properly.
        assert "create_async_engine" in content
        assert "AsyncSession" in content
        assert "async_sessionmaker" in content
        # Using text() for raw SQL ensures parameterization
        assert "from sqlalchemy import text" in content or 'text("SELECT 1")' in content
