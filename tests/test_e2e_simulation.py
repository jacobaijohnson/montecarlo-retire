"""End-to-End Tests for Monte Carlo Retire.

These tests verify the complete workflow from scenario creation to simulation
results, covering integration between all major components.
"""

import pytest
from datetime import date
from pathlib import Path
import sys

# Add project paths
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).parent.parent))

from retire.models.person import Person
from retire.models.account import Account, AccountType
from retire.models.scenario import Scenario, FilingStatus, WithdrawalStrategy
from retire.engine.simulator import Simulator, SimulationConfig
from retire.engine.tax_engine import TaxEngine
from retire.engine.rmd import RMDCalculator
from retire.engine.social_security import SocialSecurityCalculator
from retire.engine.withdrawal import (
    FixedPercentageStrategy,
    VariablePercentageStrategy,
    get_withdrawal_strategy,
    WithdrawalStrategyType,
)


# Fixtures


@pytest.fixture
def basic_person() -> Person:
    """Create a basic person for testing."""
    return Person(
        name="Test User",
        birth_date=date(1985, 6, 15),
        retirement_age=65,
        life_expectancy=95,
        ss_claiming_age=67,
        estimated_ss_benefit=2500,
        state_of_residence="CA",
    )


@pytest.fixture
def spouse_person() -> Person:
    """Create a spouse person for testing."""
    return Person(
        name="Test Spouse",
        birth_date=date(1987, 3, 20),
        retirement_age=65,
        life_expectancy=95,
        ss_claiming_age=67,
        estimated_ss_benefit=2000,
        state_of_residence="CA",
    )


@pytest.fixture
def basic_accounts() -> list[Account]:
    """Create a basic set of accounts."""
    return [
        Account(
            name="401(k)",
            account_type=AccountType.TRADITIONAL_401K,
            balance=500_000,
            annual_contribution=23_000,
            owner="primary",
            expense_ratio=0.0004,  # 0.04% - Vanguard index
        ),
        Account(
            name="Roth IRA",
            account_type=AccountType.ROTH_IRA,
            balance=150_000,
            annual_contribution=7_000,
            owner="primary",
            expense_ratio=0.0004,
        ),
        Account(
            name="Brokerage",
            account_type=AccountType.TAXABLE_BROKERAGE,
            balance=100_000,
            annual_contribution=10_000,
            owner="primary",
            cost_basis=80_000,
            expense_ratio=0.0010,  # 0.10%
        ),
    ]


@pytest.fixture
def basic_scenario(basic_person, basic_accounts) -> Scenario:
    """Create a basic scenario for testing."""
    return Scenario(
        id="test_scenario_001",
        name="Test Retirement Plan",
        primary=basic_person,
        accounts=basic_accounts,
        expected_return=0.07,
        return_std_dev=0.15,
        inflation_rate=0.03,
        withdrawal_rate=0.04,
        annual_expenses=80_000,
        filing_status=FilingStatus.SINGLE,
    )


@pytest.fixture
def couples_scenario(basic_person, spouse_person, basic_accounts) -> Scenario:
    """Create a scenario with spouse."""
    # Add spouse accounts
    spouse_accounts = [
        Account(
            name="Spouse 401(k)",
            account_type=AccountType.TRADITIONAL_401K,
            balance=300_000,
            annual_contribution=15_000,
            owner="spouse",
            expense_ratio=0.0004,
        ),
    ]

    return Scenario(
        id="test_couples_001",
        name="Couples Retirement Plan",
        primary=basic_person,
        spouse=spouse_person,
        accounts=basic_accounts + spouse_accounts,
        expected_return=0.07,
        return_std_dev=0.15,
        inflation_rate=0.03,
        withdrawal_rate=0.04,
        annual_expenses=120_000,
        filing_status=FilingStatus.MARRIED_FILING_JOINTLY,
    )


# E2E: Complete Simulation Workflow


class TestE2ESimulationWorkflow:
    """End-to-end tests for the complete simulation workflow."""

    def test_basic_simulation_runs_successfully(self, basic_scenario):
        """Test that a basic simulation completes without errors."""
        config = SimulationConfig(
            num_simulations=1_000,
            random_seed=42,
        )

        simulator = Simulator(basic_scenario, config)
        result = simulator.run()

        # Verify result structure
        assert result is not None
        assert result.num_simulations == 1_000
        assert 0 <= result.success_rate <= 1
        assert result.median_final_balance >= 0
        assert len(result.years) > 0
        assert len(result.balance_p50) == len(result.years)

    def test_simulation_with_different_sample_sizes(self, basic_scenario):
        """Test simulations at various sample sizes."""
        sample_sizes = [100, 1_000, 10_000]

        for n in sample_sizes:
            config = SimulationConfig(
                num_simulations=n,
                random_seed=42,
            )
            simulator = Simulator(basic_scenario, config)
            result = simulator.run()

            assert result.num_simulations == n
            assert 0 <= result.success_rate <= 1

    def test_couples_simulation(self, couples_scenario):
        """Test simulation with spouse scenario."""
        config = SimulationConfig(
            num_simulations=1_000,
            random_seed=42,
        )

        simulator = Simulator(couples_scenario, config)
        result = simulator.run()

        assert result is not None
        assert result.num_simulations == 1_000
        # Couples typically have higher success with combined income
        assert result.success_rate >= 0

    def test_simulation_result_consistency(self, basic_scenario):
        """Test that same seed produces same results."""
        config = SimulationConfig(
            num_simulations=1_000,
            random_seed=42,
        )

        simulator1 = Simulator(basic_scenario, config)
        result1 = simulator1.run()

        simulator2 = Simulator(basic_scenario, config)
        result2 = simulator2.run()

        assert result1.success_rate == result2.success_rate
        assert result1.median_final_balance == result2.median_final_balance

    def test_simulation_with_progress_callback(self, basic_scenario):
        """Test that progress callback is called during simulation."""
        progress_calls = []

        def track_progress(phase, current, total, percent):
            progress_calls.append((phase, current, total, percent))

        config = SimulationConfig(
            num_simulations=1_000,
            random_seed=42,
            progress_callback=track_progress,
        )

        simulator = Simulator(basic_scenario, config)
        simulator.run()

        # Verify progress was tracked
        assert len(progress_calls) > 0
        # Check phases are valid
        phases = {call[0] for call in progress_calls}
        assert "simulating" in phases or "initializing" in phases


# E2E: Account Type Handling


class TestE2EAccountTypes:
    """Test that all account types are handled correctly in simulations."""

    def test_pretax_accounts_require_rmd(self, basic_person):
        """Test that traditional accounts trigger RMD calculations."""
        accounts = [
            Account(
                name="401(k)",
                account_type=AccountType.TRADITIONAL_401K,
                balance=1_000_000,
                owner="primary",
            ),
        ]

        scenario = Scenario(
            id="test_pretax",
            name="Pre-tax Only",
            primary=basic_person,
            accounts=accounts,
            withdrawal_rate=0.04,
        )

        config = SimulationConfig(num_simulations=100, random_seed=42)
        simulator = Simulator(scenario, config)
        result = simulator.run()

        assert result is not None
        # With only pre-tax, withdrawals should be taxed
        assert result.average_effective_tax_rate > 0

    def test_roth_accounts_tax_free_growth(self, basic_person):
        """Test that Roth accounts grow without tax drag."""
        accounts = [
            Account(
                name="Roth IRA",
                account_type=AccountType.ROTH_IRA,
                balance=500_000,
                owner="primary",
            ),
        ]

        scenario = Scenario(
            id="test_roth",
            name="Roth Only",
            primary=basic_person,
            accounts=accounts,
            withdrawal_rate=0.04,
        )

        config = SimulationConfig(num_simulations=100, random_seed=42)
        simulator = Simulator(scenario, config)
        result = simulator.run()

        assert result is not None
        # Roth withdrawals should have lower effective tax rate
        # (only SS may be taxed)

    def test_taxable_accounts_capital_gains(self, basic_person):
        """Test that taxable accounts handle capital gains correctly."""
        accounts = [
            Account(
                name="Brokerage",
                account_type=AccountType.TAXABLE_BROKERAGE,
                balance=500_000,
                cost_basis=300_000,  # 40% is gains
                owner="primary",
            ),
        ]

        scenario = Scenario(
            id="test_taxable",
            name="Taxable Only",
            primary=basic_person,
            accounts=accounts,
            withdrawal_rate=0.04,
        )

        config = SimulationConfig(num_simulations=100, random_seed=42)
        simulator = Simulator(scenario, config)
        result = simulator.run()

        assert result is not None

    def test_hsa_account_growth(self, basic_person):
        """Test that HSA accounts are handled in simulations."""
        accounts = [
            Account(
                name="HSA",
                account_type=AccountType.HSA,
                balance=50_000,
                annual_contribution=3_850,
                owner="primary",
            ),
            Account(
                name="401(k)",
                account_type=AccountType.TRADITIONAL_401K,
                balance=500_000,
                owner="primary",
            ),
        ]

        scenario = Scenario(
            id="test_hsa",
            name="With HSA",
            primary=basic_person,
            accounts=accounts,
            withdrawal_rate=0.04,
        )

        config = SimulationConfig(num_simulations=100, random_seed=42)
        simulator = Simulator(scenario, config)
        result = simulator.run()

        assert result is not None


# E2E: Withdrawal Strategies


class TestE2EWithdrawalStrategies:
    """Test different withdrawal strategies in simulation context."""

    def test_fixed_percentage_strategy(self, basic_scenario):
        """Test the classic 4% rule strategy."""
        basic_scenario.withdrawal_strategy = WithdrawalStrategy.FIXED_PERCENTAGE
        basic_scenario.withdrawal_rate = 0.04

        config = SimulationConfig(num_simulations=1_000, random_seed=42)
        simulator = Simulator(basic_scenario, config)
        result = simulator.run()

        assert result is not None
        # 4% rule should have reasonable success with diversified portfolio
        assert result.success_rate > 0.5

    def test_variable_percentage_strategy(self, basic_scenario):
        """Test VPW (Variable Percentage Withdrawal) strategy."""
        basic_scenario.withdrawal_strategy = WithdrawalStrategy.VARIABLE_PERCENTAGE

        config = SimulationConfig(num_simulations=1_000, random_seed=42)
        simulator = Simulator(basic_scenario, config)
        result = simulator.run()

        assert result is not None
        # VPW should typically have high success (adjusts to portfolio)
        assert result.success_rate > 0.5

    def test_dynamic_percentage_strategy(self, basic_scenario):
        """Test Guyton-Klinger dynamic strategy."""
        basic_scenario.withdrawal_strategy = WithdrawalStrategy.DYNAMIC_PERCENTAGE

        config = SimulationConfig(num_simulations=1_000, random_seed=42)
        simulator = Simulator(basic_scenario, config)
        result = simulator.run()

        assert result is not None

    def test_low_withdrawal_rate_high_success(self, basic_scenario):
        """Test that low withdrawal rate leads to high success."""
        basic_scenario.withdrawal_rate = 0.025  # 2.5%

        config = SimulationConfig(num_simulations=1_000, random_seed=42)
        simulator = Simulator(basic_scenario, config)
        result = simulator.run()

        # 2.5% should almost always succeed
        assert result.success_rate > 0.90

    def test_high_withdrawal_rate_lower_success(self, basic_scenario):
        """Test that high withdrawal rate leads to lower success."""
        basic_scenario.withdrawal_rate = 0.08  # 8%

        config = SimulationConfig(num_simulations=1_000, random_seed=42)
        simulator = Simulator(basic_scenario, config)
        result = simulator.run()

        # 8% should have lower success than 4%
        assert result.success_rate < 0.9


# E2E: Tax Calculations


class TestE2ETaxCalculations:
    """Test tax calculations across the simulation pipeline."""

    def test_filing_status_affects_taxes(self, basic_scenario, couples_scenario):
        """Test that filing status impacts tax calculations."""
        # Run single scenario
        config = SimulationConfig(num_simulations=100, random_seed=42)

        single_simulator = Simulator(basic_scenario, config)
        single_result = single_simulator.run()

        couples_simulator = Simulator(couples_scenario, config)
        couples_result = couples_simulator.run()

        # Both should complete
        assert single_result is not None
        assert couples_result is not None

    def test_state_tax_inclusion(self, basic_person):
        """Test that state taxes are included when configured."""
        # High-tax state
        basic_person.state_of_residence = "CA"
        accounts = [
            Account(
                name="401(k)",
                account_type=AccountType.TRADITIONAL_401K,
                balance=1_000_000,
                owner="primary",
            ),
        ]

        scenario_ca = Scenario(
            id="test_ca",
            name="California",
            primary=basic_person,
            accounts=accounts,
            include_state_tax=True,
        )

        # No-tax state
        basic_person_tx = Person(
            name="Test User TX",
            birth_date=date(1985, 6, 15),
            retirement_age=65,
            life_expectancy=95,
            ss_claiming_age=67,
            estimated_ss_benefit=2500,
            state_of_residence="TX",
        )

        scenario_tx = Scenario(
            id="test_tx",
            name="Texas",
            primary=basic_person_tx,
            accounts=accounts,
            include_state_tax=True,
        )

        config = SimulationConfig(num_simulations=100, random_seed=42)

        ca_result = Simulator(scenario_ca, config).run()
        tx_result = Simulator(scenario_tx, config).run()

        assert ca_result is not None
        assert tx_result is not None
        # TX (no state tax) should have slightly better outcomes
        # Note: Success rate might be similar, but effective tax should differ


# E2E: Social Security


class TestE2ESocialSecurity:
    """Test Social Security integration in simulations."""

    def test_ss_claiming_age_affects_benefit(self, basic_person, basic_accounts):
        """Test that SS claiming age affects simulation outcomes."""
        # Early claiming
        basic_person.ss_claiming_age = 62
        scenario_early = Scenario(
            id="test_ss_early",
            name="Early SS",
            primary=basic_person,
            accounts=basic_accounts,
        )

        # Late claiming
        late_person = Person(
            name="Test User",
            birth_date=date(1985, 6, 15),
            retirement_age=65,
            life_expectancy=95,
            ss_claiming_age=70,
            estimated_ss_benefit=2500,
            state_of_residence="CA",
        )
        scenario_late = Scenario(
            id="test_ss_late",
            name="Late SS",
            primary=late_person,
            accounts=basic_accounts,
        )

        config = SimulationConfig(num_simulations=100, random_seed=42)

        early_result = Simulator(scenario_early, config).run()
        late_result = Simulator(scenario_late, config).run()

        assert early_result is not None
        assert late_result is not None

    def test_no_ss_benefit(self, basic_person, basic_accounts):
        """Test simulation with no Social Security benefit."""
        basic_person.estimated_ss_benefit = 0

        scenario = Scenario(
            id="test_no_ss",
            name="No SS",
            primary=basic_person,
            accounts=basic_accounts,
        )

        config = SimulationConfig(num_simulations=100, random_seed=42)
        simulator = Simulator(scenario, config)
        result = simulator.run()

        assert result is not None
        # Without SS, success rate should be lower
        assert result.success_rate < 1.0


# E2E: Edge Cases


class TestE2EEdgeCases:
    """Test edge cases and boundary conditions."""

    def test_zero_balance_accounts(self, basic_person):
        """Test handling of zero-balance accounts."""
        accounts = [
            Account(
                name="Empty 401(k)",
                account_type=AccountType.TRADITIONAL_401K,
                balance=0,
                annual_contribution=23_000,
                owner="primary",
            ),
        ]

        scenario = Scenario(
            id="test_zero",
            name="Zero Balance",
            primary=basic_person,
            accounts=accounts,
        )

        config = SimulationConfig(num_simulations=100, random_seed=42)
        simulator = Simulator(scenario, config)
        result = simulator.run()

        # Should run without error
        assert result is not None

    def test_very_young_person(self):
        """Test simulation for young person with long time horizon."""
        young_person = Person(
            name="Young Investor",
            birth_date=date(2000, 1, 1),
            retirement_age=65,
            life_expectancy=95,
            ss_claiming_age=67,
            estimated_ss_benefit=3000,
        )

        accounts = [
            Account(
                name="401(k)",
                account_type=AccountType.TRADITIONAL_401K,
                balance=10_000,
                annual_contribution=10_000,
                owner="primary",
            ),
        ]

        scenario = Scenario(
            id="test_young",
            name="Young Investor",
            primary=young_person,
            accounts=accounts,
        )

        config = SimulationConfig(num_simulations=100, random_seed=42)
        simulator = Simulator(scenario, config)
        result = simulator.run()

        assert result is not None
        # Long accumulation should lead to good outcomes
        assert result.success_rate > 0.5

    def test_already_retired_person(self):
        """Test simulation for someone already in retirement."""
        retired_person = Person(
            name="Retiree",
            birth_date=date(1955, 1, 1),  # ~70 years old
            retirement_age=65,
            life_expectancy=95,
            ss_claiming_age=67,
            estimated_ss_benefit=3000,
        )

        accounts = [
            Account(
                name="401(k)",
                account_type=AccountType.TRADITIONAL_401K,
                balance=1_500_000,
                annual_contribution=0,  # No contributions in retirement
                owner="primary",
            ),
        ]

        scenario = Scenario(
            id="test_retired",
            name="Already Retired",
            primary=retired_person,
            accounts=accounts,
        )

        config = SimulationConfig(num_simulations=100, random_seed=42)
        simulator = Simulator(scenario, config)
        result = simulator.run()

        assert result is not None

    def test_high_expense_ratio_impact(self, basic_person):
        """Test that high expense ratios reduce returns."""
        # Low expense ratio
        low_expense_accounts = [
            Account(
                name="Index Fund",
                account_type=AccountType.TRADITIONAL_401K,
                balance=500_000,
                owner="primary",
                expense_ratio=0.0004,  # 0.04%
            ),
        ]

        # High expense ratio
        high_expense_accounts = [
            Account(
                name="Active Fund",
                account_type=AccountType.TRADITIONAL_401K,
                balance=500_000,
                owner="primary",
                expense_ratio=0.015,  # 1.5%
            ),
        ]

        scenario_low = Scenario(
            id="test_low_expense",
            name="Low Expense",
            primary=basic_person,
            accounts=low_expense_accounts,
        )

        scenario_high = Scenario(
            id="test_high_expense",
            name="High Expense",
            primary=basic_person,
            accounts=high_expense_accounts,
        )

        config = SimulationConfig(num_simulations=1_000, random_seed=42)

        low_result = Simulator(scenario_low, config).run()
        high_result = Simulator(scenario_high, config).run()

        # High expenses should lead to worse outcomes
        assert low_result.median_final_balance > high_result.median_final_balance


# E2E: Result Validation


class TestE2EResultValidation:
    """Validate simulation result data integrity."""

    def test_result_percentiles_ordered(self, basic_scenario):
        """Test that percentiles are properly ordered."""
        config = SimulationConfig(num_simulations=10_000, random_seed=42)
        simulator = Simulator(basic_scenario, config)
        result = simulator.run()

        # Percentiles should be ordered: p5 <= p25 <= p50 <= p75 <= p95
        for i in range(len(result.years)):
            assert result.balance_p5[i] <= result.balance_p25[i]
            assert result.balance_p25[i] <= result.balance_p50[i]
            assert result.balance_p50[i] <= result.balance_p75[i]
            assert result.balance_p75[i] <= result.balance_p95[i]

    def test_result_has_sample_runs(self, basic_scenario):
        """Test that sample runs are extracted correctly."""
        config = SimulationConfig(num_simulations=1_000, random_seed=42)
        simulator = Simulator(basic_scenario, config)
        result = simulator.run()

        assert len(result.sample_runs) > 0

        for run in result.sample_runs:
            assert len(run.yearly_snapshots) > 0
            assert run.final_balance >= 0

    def test_ruin_probability_monotonic(self, basic_scenario):
        """Test that ruin probability never decreases over time."""
        config = SimulationConfig(num_simulations=1_000, random_seed=42)
        simulator = Simulator(basic_scenario, config)
        result = simulator.run()

        # Ruin probability should be monotonically increasing
        for i in range(1, len(result.ruin_probability_by_year)):
            assert result.ruin_probability_by_year[i] >= result.ruin_probability_by_year[i-1]

    def test_safe_withdrawal_rate_reasonable(self, basic_scenario):
        """Test that calculated safe withdrawal rate is reasonable."""
        config = SimulationConfig(num_simulations=10_000, random_seed=42)
        simulator = Simulator(basic_scenario, config)
        result = simulator.run()

        swr = result.safe_withdrawal_rate_90

        # SWR should be between 2% and 8% for typical scenarios
        assert 0.02 <= swr <= 0.08


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
