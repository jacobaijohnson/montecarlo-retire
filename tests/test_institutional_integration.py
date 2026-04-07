"""
Integration tests for institutional financial models.

Tests the integration of Vanguard, BlackRock, and Fidelity models
into the retirement simulator and UI tools.
"""

from datetime import date
import pytest
import numpy as np

from retire.models.person import Person
from retire.models.account import Account, AccountType
from retire.models.scenario import (
    Scenario,
    WithdrawalStrategy,
    ReturnModel,
    GlidePathPhilosophy,
    RiskToleranceLevel,
    AnnuityStrategy,
)
from retire.engine.simulator import Simulator, SimulationConfig
from retire.engine.glide_paths import (
    GlidePathCalculator,
    GlidePathParams,
    GlidePathPhilosophy as GlidePathPhilosophyEngine,
    BLACKROCK_TO_PARAMS,
    VANGUARD_THROUGH_PARAMS,
    FIDELITY_EXTENDED_THROUGH_PARAMS,
    RISING_EQUITY_PARAMS,
    select_glide_path,
)
from retire.engine.risk_metrics import (
    calculate_var,
    calculate_cape_adjusted_withdrawal_rate,
    calculate_downside_metrics,
    run_all_stress_tests,
    CAPE_HISTORICAL_DATA,
)
from retire.engine.benchmarks import (
    calculate_salary_multiplier,
    calculate_readiness_score,
    get_benchmark_comparison,
)
from retire.engine.annuity_integration import (
    LifetimeIncomeCalculator,
    analyze_income_floor,
    analyze_lifepath_paycheck_impact,
    should_consider_annuity,
)
from retire.engine.institutional_models import (
    HumanCapitalModel,
    UtilityOptimizer,
    ConsumptionSmoothingModel,
    FactorModel,
    InstitutionalModel,
)


# FIXTURES

@pytest.fixture
def institutional_scenario():
    """Create a scenario with institutional features enabled."""
    person = Person(
        name="Institutional Test",
        birth_date=date(1970, 1, 1),
        retirement_age=65,
        life_expectancy=95,
        ss_claiming_age=67,
        estimated_ss_benefit=3000,
        state_of_residence="CA",
    )

    accounts = [
        Account(
            name="401k",
            account_type=AccountType.TRADITIONAL_401K,
            owner="primary",
            balance=1_000_000,
            annual_contribution=20000,
        ),
        Account(
            name="Roth IRA",
            account_type=AccountType.ROTH_IRA,
            owner="primary",
            balance=200_000,
        ),
    ]

    return Scenario(
        name="Institutional Test Scenario",
        primary=person,
        accounts=accounts,
        annual_expenses=80000,
        withdrawal_rate=0.04,
        use_institutional_glide_path=True,
        glide_path_philosophy=GlidePathPhilosophy.THROUGH,
        risk_tolerance=RiskToleranceLevel.MODERATE,
        use_cape_adjustment=True,
        current_cape_ratio=28.0,  # Elevated
        calculate_risk_metrics=True,
        run_stress_tests=True,
        annuity_strategy=AnnuityStrategy.INCOME_FLOOR,
        essential_expenses_ratio=0.60,
    )


@pytest.fixture
def basic_scenario():
    """Create a basic scenario without institutional features."""
    person = Person(
        name="Basic Test",
        birth_date=date(1975, 1, 1),
        retirement_age=65,
        life_expectancy=95,
        ss_claiming_age=67,
        estimated_ss_benefit=2500,
        state_of_residence="TX",
    )

    accounts = [
        Account(
            name="401k",
            account_type=AccountType.TRADITIONAL_401K,
            owner="primary",
            balance=500_000,
        ),
    ]

    return Scenario(
        name="Basic Test Scenario",
        primary=person,
        accounts=accounts,
        annual_expenses=60000,
        withdrawal_rate=0.04,
    )


# GLIDE PATH TESTS

class TestGlidePaths:
    """Test glide path calculations and integration."""

    def test_blackrock_to_glide_path(self):
        """Test BlackRock 'To' glide path reaches target at retirement."""
        calc = GlidePathCalculator(BLACKROCK_TO_PARAMS)

        # At age 25 (start), should be ~99% equity
        alloc_25 = calc.get_allocation(25)
        assert alloc_25.total_equity >= 0.95

        # At retirement (65), should be ~40% equity (landing point)
        alloc_65 = calc.get_allocation(65)
        assert abs(alloc_65.total_equity - 0.40) < 0.05

        # After retirement, should remain static
        alloc_75 = calc.get_allocation(75)
        assert abs(alloc_75.total_equity - 0.40) < 0.05

    def test_vanguard_through_glide_path(self):
        """Test Vanguard 'Through' glide path continues past retirement."""
        calc = GlidePathCalculator(VANGUARD_THROUGH_PARAMS)

        # At retirement (65), should be ~50% equity
        alloc_65 = calc.get_allocation(65)
        assert abs(alloc_65.total_equity - 0.50) < 0.05

        # At landing age (72), should be ~30% equity
        alloc_72 = calc.get_allocation(72)
        assert abs(alloc_72.total_equity - 0.30) < 0.05

    def test_fidelity_extended_through_glide_path(self):
        """Test Fidelity 'Extended Through' glide path."""
        calc = GlidePathCalculator(FIDELITY_EXTENDED_THROUGH_PARAMS)

        # At retirement, should be ~52% equity (higher than peers)
        alloc_65 = calc.get_allocation(65)
        assert alloc_65.total_equity > 0.50

        # Should include commodities
        assert FIDELITY_EXTENDED_THROUGH_PARAMS.include_commodities
        assert alloc_65.commodities > 0

    def test_rising_equity_glide_path(self):
        """Test Rising Equity glide path increases equity after retirement."""
        calc = GlidePathCalculator(RISING_EQUITY_PARAMS)

        # At retirement, should be at floor (~30%)
        alloc_65 = calc.get_allocation(65)
        assert alloc_65.total_equity < 0.35

        # After 15 years, should rise toward target (~60%)
        alloc_80 = calc.get_allocation(80)
        assert alloc_80.total_equity > alloc_65.total_equity

    def test_glide_path_selection(self):
        """Test glide path selection helper."""
        # Conservative should map to BlackRock To
        calc = select_glide_path("conservative", 65)
        assert calc is not None

        # Moderate should map to Vanguard Through
        calc = select_glide_path("moderate", 65)
        assert calc is not None

        # Custom retirement age
        calc = select_glide_path("moderate", 60)
        alloc = calc.get_allocation(60)
        assert alloc.phase in ["accumulation", "transition"]


# RISK METRICS TESTS

class TestRiskMetrics:
    """Test risk metric calculations."""

    def test_var_calculation(self):
        """Test Value at Risk calculation."""
        # Create sample outcomes
        np.random.seed(42)
        outcomes = np.random.normal(1_000_000, 200_000, 1000)

        result = calculate_var(outcomes, 0.95, 1_000_000)

        assert result.confidence_level == 0.95
        assert result.var_amount < 1_000_000  # VaR is below mean
        assert result.cvar_amount < result.var_amount  # CVaR is below VaR
        assert result.n_observations == 1000

    def test_cape_adjustment_elevated(self):
        """Test CAPE adjustment when market is expensive."""
        result = calculate_cape_adjusted_withdrawal_rate(
            base_rate=0.04,
            current_cape=32.0,  # Very expensive
        )

        assert result.adjusted_withdrawal_rate < 0.04
        assert "elevated" in result.adjustment_reason.lower() or "expensive" in result.adjustment_reason.lower()

    def test_cape_adjustment_cheap(self):
        """Test CAPE adjustment when market is cheap."""
        result = calculate_cape_adjusted_withdrawal_rate(
            base_rate=0.04,
            current_cape=12.0,  # Cheap
        )

        assert result.adjusted_withdrawal_rate > 0.04
        assert "attractive" in result.adjustment_reason.lower() or "cheap" in result.adjustment_reason.lower()

    def test_downside_metrics(self):
        """Test downside risk metrics calculation."""
        # Create sample returns with some negative values
        np.random.seed(42)
        returns = np.random.normal(0.07, 0.15, 120)  # 10 years monthly

        result = calculate_downside_metrics(returns)

        assert result.downside_deviation > 0
        assert result.max_drawdown >= 0
        assert result.max_drawdown <= 1

    def test_stress_tests(self):
        """Test stress scenario calculations."""
        results = run_all_stress_tests(
            portfolio_value=1_000_000,
            equity_allocation=0.60,
            withdrawal_rate=0.04,
        )

        # Should have results for all scenarios
        assert "great_depression" in results
        assert "great_financial_crisis" in results
        assert "stagflation_1970s" in results

        # 2008 crisis should show significant shock
        gfc = results["great_financial_crisis"]
        assert gfc["portfolio_shock"] < 0
        assert gfc["shocked_value"] < 1_000_000


# BENCHMARKS TESTS

class TestBenchmarks:
    """Test retirement benchmark calculations."""

    def test_salary_multiplier_on_track(self):
        """Test salary multiplier for someone on track."""
        result = calculate_salary_multiplier(
            current_age=45,
            current_savings=600_000,
            annual_salary=150_000,  # 4x salary saved
        )

        assert result.current_multiplier == 4.0
        assert result.on_track
        assert result.status in ["ahead", "on_track"]

    def test_salary_multiplier_behind(self):
        """Test salary multiplier for someone behind."""
        result = calculate_salary_multiplier(
            current_age=45,
            current_savings=150_000,
            annual_salary=150_000,  # Only 1x salary saved
        )

        assert result.current_multiplier == 1.0
        assert not result.on_track
        assert result.status in ["slightly_behind", "significantly_behind"]
        assert result.catch_up_savings_rate is not None

    def test_readiness_score(self):
        """Test comprehensive readiness score."""
        result = calculate_readiness_score(
            current_age=55,
            retirement_age=65,
            current_savings=1_000_000,
            annual_income=150_000,
            annual_spending=100_000,
            expected_social_security=30_000,
            has_pension=False,
            has_healthcare_plan=True,
            total_debt=50_000,
            has_will=True,
            has_beneficiaries=True,
            emergency_fund_months=6,
        )

        assert 0 <= result.score <= 100
        assert result.level is not None
        assert len(result.top_priorities) > 0

    def test_benchmark_comparison(self):
        """Test multi-benchmark comparison."""
        comparison = get_benchmark_comparison(
            current_age=40,
            current_savings=450_000,
            annual_income=150_000,  # 3x salary saved
        )

        assert "fidelity" in comparison
        assert "vanguard" in comparison
        assert "conservative" in comparison

        # Check structure
        fidelity = comparison["fidelity"]
        assert "target_multiplier" in fidelity
        assert "your_multiplier" in fidelity
        assert "status" in fidelity


# ANNUITY INTEGRATION TESTS

class TestAnnuityIntegration:
    """Test annuity and income floor calculations."""

    def test_payout_rate_calculation(self):
        """Test annuity payout rate calculation."""
        calc = LifetimeIncomeCalculator()

        # Age 65, no riders
        rate_65 = calc.calculate_payout_rate(65)
        assert 0.05 < rate_65 < 0.08

        # Age 70 should have higher payout
        rate_70 = calc.calculate_payout_rate(70)
        assert rate_70 > rate_65

        # Inflation adjustment reduces payout
        rate_65_cola = calc.calculate_payout_rate(65, inflation_adjusted=True)
        assert rate_65_cola < rate_65

    def test_income_floor_analysis(self):
        """Test income floor strategy analysis."""
        result = analyze_income_floor(
            essential_expenses=50_000,
            discretionary_expenses=30_000,
            social_security=30_000,
            pension=10_000,
            existing_annuity_income=0,
            portfolio_value=1_000_000,
            current_age=65,
        )

        assert result.total_floor_income == 40_000
        assert result.floor_coverage_ratio == 0.80  # 40k / 50k
        assert not result.essential_covered
        assert result.floor_gap == 10_000

    def test_income_floor_covered(self):
        """Test when income floor is fully covered."""
        result = analyze_income_floor(
            essential_expenses=40_000,
            discretionary_expenses=40_000,
            social_security=35_000,
            pension=10_000,
            existing_annuity_income=0,
            portfolio_value=1_000_000,
            current_age=65,
        )

        assert result.essential_covered
        assert result.floor_gap == 0
        assert result.recommended_equity_allocation >= 0.50

    def test_lifepath_paycheck_impact(self):
        """Test LifePath Paycheck impact analysis."""
        result = analyze_lifepath_paycheck_impact(
            portfolio_value=1_000_000,
            annual_spending=80_000,
            current_age=60,
            retirement_age=65,
            success_rate_without_floor=0.85,
            worst_case_without_floor=200_000,
            target_floor_percentage=0.30,
        )

        assert result.spending_increase_pct > 0
        assert result.annuity_premium > 0
        assert result.annuity_income > 0
        assert result.recommendation is not None

    def test_annuity_decision_helper(self):
        """Test annuity decision helper."""
        result = should_consider_annuity(
            current_age=62,
            portfolio_value=800_000,
            annual_spending=60_000,
            social_security=25_000,
            health_status="average",
            risk_tolerance="low",
            legacy_goal=False,
        )

        assert result["recommendation"] in ["strongly_consider", "consider", "probably_not"]
        assert "reasons_for" in result
        assert "reasons_against" in result


# INSTITUTIONAL MODELS TESTS

class TestInstitutionalModels:
    """Test institutional financial models."""

    def test_human_capital_npv(self):
        """Test human capital NPV calculation."""
        from retire.engine.institutional_models import HumanCapitalParams

        params = HumanCapitalParams(
            current_age=35,
            retirement_age=65,
            annual_income=150_000,
            income_growth_rate=0.03,
            discount_rate=0.03,
        )
        model = HumanCapitalModel(params)

        hc = model.calculate_human_capital()

        # Should be roughly 30 years * $150k = ~$4.5M undiscounted
        # With discounting, should be lower
        assert hc > 2_000_000
        assert hc < 6_000_000

    def test_utility_optimizer(self):
        """Test CRRA utility optimization."""
        from retire.engine.institutional_models import UtilityParams

        params = UtilityParams(
            risk_aversion=3.0,
            reference_spending=100_000,
        )
        optimizer = UtilityOptimizer(params)

        # Test utility calculation
        outcomes = np.array([80_000.0, 100_000.0, 120_000.0])
        target = 100_000.0
        utility = optimizer.calculate_expected_utility(outcomes, target)
        assert utility != 0  # Should produce some utility value

        # Test certainty equivalent
        ce = optimizer.certainty_equivalent(outcomes, target)

        # CE should be less than expected value due to risk aversion
        expected_value = np.mean(outcomes)
        assert ce < expected_value

    def test_consumption_smoothing(self):
        """Test consumption smoothing model."""
        from retire.engine.institutional_models import ConsumptionSmoothingParams

        params = ConsumptionSmoothingParams(
            target_annual_spending=80_000,
            inflation_rate=0.03,
            time_horizon=30,
        )
        model = ConsumptionSmoothingModel(params)

        result = model.optimal_withdrawal_for_smoothing(
            portfolio_balance=1_000_000,
            years_remaining=30,
            recent_spending=80_000,
        )

        assert result > 0
        assert result < 200_000  # Shouldn't recommend withdrawing too much


# SIMULATOR INTEGRATION TESTS

class TestSimulatorIntegration:
    """Test institutional model integration with simulator."""

    def test_simulator_with_glide_path(self, institutional_scenario):
        """Test simulator runs with institutional glide path."""
        config = SimulationConfig(
            num_simulations=50,
            random_seed=42,
        )

        sim = Simulator(institutional_scenario, config)
        result = sim.run()

        # Should complete and have glide path info
        assert result.success_rate >= 0
        assert result.glide_path_philosophy in ["through", "to", "extended_through", "rising_equity", ""]

    def test_simulator_with_risk_metrics(self, institutional_scenario):
        """Test simulator calculates institutional risk metrics."""
        config = SimulationConfig(
            num_simulations=100,
            random_seed=42,
        )

        sim = Simulator(institutional_scenario, config)
        result = sim.run()

        # Should have VaR/CVaR metrics
        assert result.var_95_amount >= 0
        assert result.cvar_95_amount >= 0

        # Should have risk grade
        assert result.risk_grade in ["A", "B", "C", "D", "F", ""]
        assert 0 <= result.risk_score <= 100

    def test_simulator_with_cape_adjustment(self, institutional_scenario):
        """Test simulator uses CAPE-adjusted withdrawal rate."""
        config = SimulationConfig(
            num_simulations=50,
            random_seed=42,
        )

        sim = Simulator(institutional_scenario, config)
        result = sim.run()

        # Should have CAPE adjustment info
        if result.cape_adjusted_withdrawal_rate:
            # With CAPE of 28, rate should be reduced
            assert result.cape_adjusted_withdrawal_rate <= 0.04
            assert len(result.cape_adjustment_reason) > 0

    def test_simulator_basic_still_works(self, basic_scenario):
        """Test simulator still works without institutional features."""
        config = SimulationConfig(
            num_simulations=50,
            random_seed=42,
        )

        sim = Simulator(basic_scenario, config)
        result = sim.run()

        # Should complete normally
        assert result.success_rate >= 0
        assert result.num_simulations == 50


# SCENARIO MODEL TESTS

class TestScenarioModel:
    """Test scenario model with institutional fields."""

    def test_institutional_fields_exist(self):
        """Test that institutional fields are present in Scenario model."""
        person = Person(
            name="Test",
            birth_date=date(1970, 1, 1),
            retirement_age=65,
            life_expectancy=95,
            ss_claiming_age=67,
        )

        scenario = Scenario(
            name="Test",
            primary=person,
            accounts=[],
            glide_path_philosophy=GlidePathPhilosophy.THROUGH,
            risk_tolerance=RiskToleranceLevel.MODERATE,
            use_institutional_glide_path=True,
            use_cape_adjustment=True,
            current_cape_ratio=25.0,
            annuity_strategy=AnnuityStrategy.INCOME_FLOOR,
            essential_expenses_ratio=0.60,
            target_floor_coverage=0.30,
            include_human_capital=True,
            calculate_risk_metrics=True,
            run_stress_tests=True,
        )

        assert scenario.glide_path_philosophy == GlidePathPhilosophy.THROUGH
        assert scenario.use_institutional_glide_path is True
        assert scenario.current_cape_ratio == 25.0
        assert scenario.annuity_strategy == AnnuityStrategy.INCOME_FLOOR

    def test_institutional_fields_defaults(self):
        """Test default values for institutional fields."""
        person = Person(
            name="Test",
            birth_date=date(1970, 1, 1),
            retirement_age=65,
            life_expectancy=95,
            ss_claiming_age=67,
        )

        scenario = Scenario(
            name="Test",
            primary=person,
            accounts=[],
        )

        # Check defaults
        assert scenario.glide_path_philosophy == GlidePathPhilosophy.STATIC
        assert scenario.risk_tolerance == RiskToleranceLevel.MODERATE
        assert scenario.use_institutional_glide_path is False
        assert scenario.use_cape_adjustment is False
        assert scenario.annuity_strategy == AnnuityStrategy.NONE
        assert scenario.calculate_risk_metrics is True
        assert scenario.run_stress_tests is False
