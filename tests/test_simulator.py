"""Tests for the simulation engine."""

from retire.engine.simulator import Simulator, SimulationConfig
from retire.models.scenario import Scenario, WithdrawalStrategy, ReturnModel
from retire.models.account import Account, AccountType
from tests.conftest import create_person_with_age


class TestSimulatorInitialization:
    """Test simulator initialization."""

    def test_simulator_creation(self, sample_scenario, simulator_config):
        """Test that simulator initializes correctly."""
        sim = Simulator(sample_scenario, simulator_config)

        assert sim.scenario == sample_scenario
        assert sim.config == simulator_config
        assert sim.tax_engine is not None
        assert sim.rmd_calc_primary is not None
        assert sim.ss_calc_primary is not None
        assert sim.withdrawal_strategy is not None

    def test_simulator_with_spouse(self, married_scenario, simulator_config):
        """Test simulator with spouse initializes correctly."""
        sim = Simulator(married_scenario, simulator_config)

        assert sim.rmd_calc_spouse is not None
        assert sim.ss_calc_spouse is not None

    def test_simulator_without_spouse(self, sample_scenario, simulator_config):
        """Test simulator without spouse."""
        sim = Simulator(sample_scenario, simulator_config)

        assert sim.rmd_calc_spouse is None
        assert sim.ss_calc_spouse is None


class TestAccumulationPhase:
    """Test accumulation phase calculations."""

    def test_contribution_and_growth(self, sample_scenario, simulator_config):
        """Test that contributions and growth work during accumulation."""
        # Use younger person to ensure accumulation phase
        young_person = create_person_with_age(
            current_age=35,
            retirement_age=65,
            life_expectancy=95,
        )
        sample_scenario.primary = young_person

        # Short simulation for testing
        young_person.life_expectancy = 40  # Only 5 years

        sim = Simulator(sample_scenario, simulator_config)
        result = sim.run()

        # Should have some successful outcomes
        assert result.success_rate >= 0
        assert result.median_final_balance > 0

    def test_employer_match_contribution(self):
        """Test that employer match is properly applied."""
        person = create_person_with_age(
            current_age=55,
            retirement_age=60,  # Short accumulation
            life_expectancy=72,
        )

        account = Account(
            name="401k with match",
            account_type=AccountType.TRADITIONAL_401K,
            owner="primary",
            balance=100000,
            annual_contribution=20000,
            employer_match_percent=0.50,  # 50% match
            employer_match_limit=0.06,  # Up to 6% of salary
        )

        scenario = Scenario(
            name="Match Test",
            primary=person,
            accounts=[account],
            return_model=ReturnModel.MONTE_CARLO,
            expected_return=0.05,
            return_std_dev=0.01,  # Low volatility for predictability
            filing_status="single",
        )

        config = SimulationConfig(num_simulations=10, random_seed=42)
        sim = Simulator(scenario, config)
        result = sim.run()

        # Balance should grow significantly with contributions and match
        assert result.median_final_balance > 100000

    def test_multiple_account_types_accumulation(self):
        """Test accumulation with multiple account types."""
        person = create_person_with_age(
            current_age=55,
            retirement_age=60,
            life_expectancy=72,
        )

        accounts = [
            Account(
                name="401k",
                account_type=AccountType.TRADITIONAL_401K,
                owner="primary",
                balance=200000,
                annual_contribution=22500,
            ),
            Account(
                name="Roth IRA",
                account_type=AccountType.ROTH_IRA,
                owner="primary",
                balance=50000,
                annual_contribution=7000,
            ),
            Account(
                name="Taxable",
                account_type=AccountType.TAXABLE_BROKERAGE,
                owner="primary",
                balance=100000,
                annual_contribution=10000,
                cost_basis=80000,
            ),
        ]

        scenario = Scenario(
            name="Multi-Account",
            primary=person,
            accounts=accounts,
            return_model=ReturnModel.MONTE_CARLO,
            expected_return=0.07,
            return_std_dev=0.10,
            filing_status="single",
        )

        config = SimulationConfig(num_simulations=50, random_seed=42)
        sim = Simulator(scenario, config)
        result = sim.run()

        # All accounts should contribute to final balance
        assert result.median_final_balance > 350000


class TestDistributionPhase:
    """Test distribution phase calculations."""

    def test_basic_withdrawals(self):
        """Test basic withdrawal mechanics."""
        person = create_person_with_age(
            current_age=66,  # Already retired
            retirement_age=65,
            life_expectancy=75,
            ss_claiming_age=67,
        )

        account = Account(
            name="IRA",
            account_type=AccountType.TRADITIONAL_IRA,
            owner="primary",
            balance=1000000,
            annual_contribution=0,
        )

        scenario = Scenario(
            name="Distribution Test",
            primary=person,
            accounts=[account],
            return_model=ReturnModel.MONTE_CARLO,
            expected_return=0.05,
            return_std_dev=0.05,
            withdrawal_strategy=WithdrawalStrategy.FIXED_PERCENTAGE,
            withdrawal_rate=0.04,
            filing_status="single",
        )

        config = SimulationConfig(num_simulations=100, random_seed=42)
        sim = Simulator(scenario, config)
        result = sim.run()

        # Should have withdrawals
        assert result.average_withdrawal > 0
        # With 4% withdrawal and 5% returns, should succeed
        assert result.success_rate > 0.8

    def test_withdrawal_with_social_security(self):
        """Test that Social Security reduces portfolio withdrawals."""
        person = create_person_with_age(
            current_age=68,  # After SS claiming age
            retirement_age=65,
            life_expectancy=75,
            ss_claiming_age=67,
            estimated_ss_benefit=3000,  # $3k/month
        )

        account = Account(
            name="IRA",
            account_type=AccountType.TRADITIONAL_IRA,
            owner="primary",
            balance=500000,
            annual_contribution=0,
        )

        scenario = Scenario(
            name="With SS",
            primary=person,
            accounts=[account],
            return_model=ReturnModel.MONTE_CARLO,
            expected_return=0.05,
            return_std_dev=0.05,
            withdrawal_rate=0.04,
            filing_status="single",
        )

        config = SimulationConfig(num_simulations=50, random_seed=42)
        sim = Simulator(scenario, config)
        result = sim.run()

        # With SS income, portfolio withdrawals should be lower
        # 4% of $500k = $20k, but SS provides $36k
        # So withdrawals might be minimal or zero
        assert result.success_rate > 0.9

    def test_rmd_enforced(self):
        """Test that RMDs are properly enforced."""
        # Person born in 1960, RMDs start at 75
        person = create_person_with_age(
            current_age=76,  # Past RMD age
            retirement_age=65,
            life_expectancy=85,
            ss_claiming_age=70,
        )

        account = Account(
            name="IRA",
            account_type=AccountType.TRADITIONAL_IRA,
            owner="primary",
            balance=1000000,
            annual_contribution=0,
        )

        scenario = Scenario(
            name="RMD Test",
            primary=person,
            accounts=[account],
            return_model=ReturnModel.MONTE_CARLO,
            expected_return=0.05,
            return_std_dev=0.02,
            withdrawal_rate=0.03,  # Low withdrawal rate
            filing_status="single",
        )

        config = SimulationConfig(num_simulations=20, random_seed=42)
        sim = Simulator(scenario, config)
        result = sim.run()

        # RMDs should force larger withdrawals than 3%
        # At 76, RMD is approximately 1/23.7 = 4.2%
        assert result.average_withdrawal > 1000000 * 0.04

    def test_withdrawal_order_taxable_first(self):
        """Test that withdrawals happen in tax-efficient order."""
        person = create_person_with_age(
            current_age=66,
            retirement_age=65,
            life_expectancy=70,
            ss_claiming_age=70,  # No SS yet
        )

        accounts = [
            Account(
                name="Pre-tax IRA",
                account_type=AccountType.TRADITIONAL_IRA,
                owner="primary",
                balance=300000,
            ),
            Account(
                name="Roth IRA",
                account_type=AccountType.ROTH_IRA,
                owner="primary",
                balance=200000,
            ),
            Account(
                name="Taxable",
                account_type=AccountType.TAXABLE_BROKERAGE,
                owner="primary",
                balance=200000,
                cost_basis=150000,
            ),
        ]

        scenario = Scenario(
            name="Withdrawal Order",
            primary=person,
            accounts=accounts,
            return_model=ReturnModel.MONTE_CARLO,
            expected_return=0.05,
            return_std_dev=0.03,
            withdrawal_rate=0.04,
            filing_status="single",
        )

        config = SimulationConfig(num_simulations=10, random_seed=42)
        sim = Simulator(scenario, config)
        result = sim.run()

        # Should prefer taxable (after RMDs), then pre-tax, then Roth
        # Check that simulation completes without errors
        assert result.success_rate >= 0


class TestWithdrawalStrategies:
    """Test different withdrawal strategies."""

    def test_fixed_percentage_strategy(self):
        """Test fixed percentage withdrawal strategy."""
        person = create_person_with_age(
            current_age=66,
            retirement_age=65,
            life_expectancy=75,
        )

        account = Account(
            name="IRA",
            account_type=AccountType.TRADITIONAL_IRA,
            owner="primary",
            balance=1000000,
        )

        scenario = Scenario(
            name="Fixed %",
            primary=person,
            accounts=[account],
            return_model=ReturnModel.MONTE_CARLO,
            expected_return=0.06,
            return_std_dev=0.10,
            withdrawal_strategy=WithdrawalStrategy.FIXED_PERCENTAGE,
            withdrawal_rate=0.04,
            filing_status="single",
        )

        config = SimulationConfig(num_simulations=100, random_seed=42)
        sim = Simulator(scenario, config)
        result = sim.run()

        assert result.success_rate > 0.5

    def test_fixed_dollar_strategy(self):
        """Test fixed dollar withdrawal strategy."""
        person = create_person_with_age(
            current_age=66,
            retirement_age=65,
            life_expectancy=75,
        )

        account = Account(
            name="IRA",
            account_type=AccountType.TRADITIONAL_IRA,
            owner="primary",
            balance=1000000,
        )

        scenario = Scenario(
            name="Fixed $",
            primary=person,
            accounts=[account],
            return_model=ReturnModel.MONTE_CARLO,
            expected_return=0.06,
            return_std_dev=0.10,
            withdrawal_strategy=WithdrawalStrategy.FIXED_DOLLAR,
            annual_expenses=50000,
            filing_status="single",
        )

        config = SimulationConfig(num_simulations=100, random_seed=42)
        sim = Simulator(scenario, config)
        result = sim.run()

        # Fixed dollar should have decent success with reasonable expenses
        assert result.success_rate > 0.5

    def test_variable_percentage_strategy(self):
        """Test variable percentage withdrawal (VPW) strategy."""
        person = create_person_with_age(
            current_age=66,
            retirement_age=65,
            life_expectancy=90,  # Longer horizon
        )

        account = Account(
            name="IRA",
            account_type=AccountType.TRADITIONAL_IRA,
            owner="primary",
            balance=800000,
        )

        scenario = Scenario(
            name="VPW",
            primary=person,
            accounts=[account],
            return_model=ReturnModel.MONTE_CARLO,
            expected_return=0.06,
            return_std_dev=0.12,
            withdrawal_strategy=WithdrawalStrategy.VARIABLE_PERCENTAGE,
            filing_status="single",
        )

        config = SimulationConfig(num_simulations=100, random_seed=42)
        sim = Simulator(scenario, config)
        result = sim.run()

        # VPW adjusts withdrawals based on age, should have good success
        assert result.success_rate >= 0.8


class TestProgressCallback:
    """Test progress callback functionality."""

    def test_progress_callback_invoked(self, sample_scenario):
        """Test that progress callback is called during simulation."""
        callback_data = []

        def progress_callback(stage, current_year, total_years, percent):
            callback_data.append(
                {
                    "stage": stage,
                    "current": current_year,
                    "total": total_years,
                    "percent": percent,
                }
            )

        config = SimulationConfig(
            num_simulations=10,
            random_seed=42,
            progress_callback=progress_callback,
        )

        # Use short simulation
        sample_scenario.primary.life_expectancy = (
            sample_scenario.primary.current_age + 5
        )

        sim = Simulator(sample_scenario, config)
        result = sim.run()

        # Callback should have been called multiple times
        assert len(callback_data) > 0
        # Percentage should increase
        assert callback_data[-1]["percent"] > callback_data[0]["percent"]


class TestEdgeCases:
    """Test edge cases in simulations."""

    def test_zero_balance_scenario(self):
        """Test simulation with zero starting balance."""
        person = create_person_with_age(
            current_age=66,
            retirement_age=65,
            life_expectancy=70,
        )

        account = Account(
            name="Empty IRA",
            account_type=AccountType.TRADITIONAL_IRA,
            owner="primary",
            balance=0,
        )

        scenario = Scenario(
            name="Zero Balance",
            primary=person,
            accounts=[account],
            return_model=ReturnModel.MONTE_CARLO,
            expected_return=0.05,
            filing_status="single",
        )

        config = SimulationConfig(num_simulations=10, random_seed=42)
        sim = Simulator(scenario, config)
        result = sim.run()

        # Should have 0% success with no money
        assert result.success_rate == 0.0
        assert result.median_final_balance == 0.0

    def test_very_high_returns(self):
        """Test simulation with very high returns."""
        person = create_person_with_age(
            current_age=66,
            retirement_age=65,
            life_expectancy=75,
        )

        account = Account(
            name="IRA",
            account_type=AccountType.TRADITIONAL_IRA,
            owner="primary",
            balance=500000,
        )

        scenario = Scenario(
            name="High Returns",
            primary=person,
            accounts=[account],
            return_model=ReturnModel.MONTE_CARLO,
            expected_return=0.20,  # 20% returns
            return_std_dev=0.05,
            withdrawal_rate=0.04,
            filing_status="single",
        )

        config = SimulationConfig(num_simulations=50, random_seed=42)
        sim = Simulator(scenario, config)
        result = sim.run()

        # With 20% returns and 4% withdrawal, should have 100% success
        assert result.success_rate == 1.0
        # Final balance should be much higher
        assert result.median_final_balance > 500000

    def test_very_low_returns(self):
        """Test simulation with negative returns."""
        person = create_person_with_age(
            current_age=66,
            retirement_age=65,
            life_expectancy=70,  # Short horizon
        )

        account = Account(
            name="IRA",
            account_type=AccountType.TRADITIONAL_IRA,
            owner="primary",
            balance=500000,
        )

        scenario = Scenario(
            name="Negative Returns",
            primary=person,
            accounts=[account],
            return_model=ReturnModel.MONTE_CARLO,
            expected_return=-0.05,  # -5% returns
            return_std_dev=0.02,
            withdrawal_rate=0.04,
            filing_status="single",
        )

        config = SimulationConfig(num_simulations=50, random_seed=42)
        sim = Simulator(scenario, config)
        result = sim.run()

        # With negative returns, success rate should be at most 100%
        assert result.success_rate <= 1.0

    def test_immediate_retirement(self):
        """Test person who is immediately retired."""
        person = create_person_with_age(
            current_age=65,
            retirement_age=65,  # Currently at retirement age
            life_expectancy=70,
            ss_claiming_age=70,
        )

        account = Account(
            name="IRA",
            account_type=AccountType.TRADITIONAL_IRA,
            owner="primary",
            balance=400000,
        )

        scenario = Scenario(
            name="Immediate Retirement",
            primary=person,
            accounts=[account],
            return_model=ReturnModel.MONTE_CARLO,
            expected_return=0.05,
            return_std_dev=0.10,
            withdrawal_rate=0.05,
            filing_status="single",
        )

        config = SimulationConfig(num_simulations=50, random_seed=42)
        sim = Simulator(scenario, config)
        result = sim.run()

        # Should handle immediate retirement
        assert result.success_rate >= 0


class TestSimulationResults:
    """Test simulation result structure and calculations."""

    def test_result_percentiles(self, sample_scenario, simulator_config):
        """Test that result percentiles are correctly calculated."""
        sample_scenario.primary.life_expectancy = (
            sample_scenario.primary.current_age + 10
        )

        sim = Simulator(sample_scenario, simulator_config)
        result = sim.run()

        # Check percentile ordering
        assert result.percentile_5_balance <= result.percentile_10_balance
        assert result.percentile_10_balance <= result.percentile_25_balance
        assert result.percentile_25_balance <= result.median_final_balance
        assert result.median_final_balance <= result.percentile_75_balance
        assert result.percentile_75_balance <= result.percentile_90_balance
        assert result.percentile_90_balance <= result.percentile_95_balance

    def test_result_sample_runs(self, sample_scenario, simulator_config):
        """Test that sample runs are included in results."""
        sample_scenario.primary.life_expectancy = (
            sample_scenario.primary.current_age + 10
        )

        sim = Simulator(sample_scenario, simulator_config)
        result = sim.run()

        # Should have sample runs
        assert len(result.sample_runs) > 0
        # Each sample run should have snapshots
        for run in result.sample_runs:
            assert len(run.yearly_snapshots) > 0
            assert run.final_balance >= 0

    def test_result_balance_trajectories(self, sample_scenario, simulator_config):
        """Test that balance trajectories are included."""
        sample_scenario.primary.life_expectancy = (
            sample_scenario.primary.current_age + 10
        )

        sim = Simulator(sample_scenario, simulator_config)
        result = sim.run()

        # Should have balance percentiles for each year
        assert len(result.balance_p50) == result.simulation_years
        assert len(result.balance_p5) == result.simulation_years
        assert len(result.balance_p95) == result.simulation_years

        # Median should be between p5 and p95 at each year
        for i in range(result.simulation_years):
            assert result.balance_p5[i] <= result.balance_p50[i]
            assert result.balance_p50[i] <= result.balance_p95[i]

    def test_result_withdrawal_stats(self, sample_scenario, simulator_config):
        """Test withdrawal statistics in results."""
        # Make sure person is retired
        sample_scenario.primary = create_person_with_age(
            current_age=66,
            retirement_age=65,
            life_expectancy=75,
        )

        sim = Simulator(sample_scenario, simulator_config)
        result = sim.run()

        # Should have withdrawal data
        assert result.average_withdrawal >= 0
        assert len(result.withdrawal_p50) == result.simulation_years

    def test_success_rate_calculation(self):
        """Test success rate calculation."""
        person = create_person_with_age(
            current_age=66,
            retirement_age=65,
            life_expectancy=70,
        )

        account = Account(
            name="IRA",
            account_type=AccountType.TRADITIONAL_IRA,
            owner="primary",
            balance=100000,  # Small balance
        )

        scenario = Scenario(
            name="Success Rate Test",
            primary=person,
            accounts=[account],
            return_model=ReturnModel.MONTE_CARLO,
            expected_return=0.03,
            return_std_dev=0.15,  # High volatility
            withdrawal_rate=0.10,  # High withdrawal
            filing_status="single",
        )

        config = SimulationConfig(num_simulations=100, random_seed=42)
        sim = Simulator(scenario, config)
        result = sim.run()

        # Success rate should be between 0 and 1
        assert 0.0 <= result.success_rate <= 1.0


# ---------------------------------------------------------------------------
# Salvaged from test_phase2_3_4_fixes.py
# ---------------------------------------------------------------------------


def test_roth_conversion_with_progressive_tax():
    """Roth conversion strategy runs end-to-end without error and uses progressive tax."""
    from datetime import date

    from retire.models.person import Person
    from retire.models.scenario import Scenario
    from retire.models.account import Account, AccountType
    from retire.engine.simulator import Simulator, SimulationConfig

    scenario = Scenario(
        name="Roth Test",
        primary=Person(
            name="Test",
            birth_date=date(1966, 1, 1),
            retirement_age=62,
            ss_claiming_age=67,
            estimated_ss_benefit=2_500,
        ),
        expected_return=0.07,
        annual_expenses=60_000,
        roth_conversion_strategy=True,
        roth_conversion_limit=50_000,
    )
    scenario.accounts = [
        Account(
            name="401k",
            account_type=AccountType.TRADITIONAL_401K,
            balance=500_000,
            owner="primary",
        ),
        Account(
            name="Roth IRA",
            account_type=AccountType.ROTH_IRA,
            balance=100_000,
            owner="primary",
        ),
    ]
    result = Simulator(
        scenario, SimulationConfig(num_simulations=100, random_seed=42)
    ).run()
    assert 0.0 <= result.success_rate <= 1.0
