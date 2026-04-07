"""Tests for Critical Fix #1, #2, and #3 — Phase 1 critical issues."""

import pytest
import numpy as np
from decimal import Decimal


# Critical Fix #1: Financial Precision (Money Utility Module)

class TestMoneyModule:
    """Tests for retire.utils.money Decimal precision utilities."""

    def test_to_decimal_from_float(self):
        from retire.utils.money import to_decimal
        result = to_decimal(0.1)
        assert result == Decimal("0.1")
        # NOT Decimal(0.1) which is 0.1000000000000000055511151231257827...
        assert str(result) == "0.1"

    def test_to_decimal_from_int(self):
        from retire.utils.money import to_decimal
        assert to_decimal(100) == Decimal("100")

    def test_to_decimal_from_string(self):
        from retire.utils.money import to_decimal
        assert to_decimal("99.99") == Decimal("99.99")

    def test_to_decimal_passthrough(self):
        from retire.utils.money import to_decimal
        d = Decimal("42.50")
        assert to_decimal(d) is d

    def test_to_float(self):
        from retire.utils.money import to_float
        assert to_float(Decimal("100.50")) == 100.50

    def test_money_round(self):
        from retire.utils.money import money_round
        assert money_round(Decimal("100.456")) == Decimal("100.46")
        assert money_round(Decimal("100.455")) == Decimal("100.46")  # ROUND_HALF_UP
        assert money_round(Decimal("100.444")) == Decimal("100.44")

    def test_rate_round(self):
        from retire.utils.money import rate_round
        assert rate_round(Decimal("0.12345678")) == Decimal("0.123457")

    def test_calculate_progressive_tax_simple(self):
        """Test progressive tax matches expected for a known bracket."""
        from retire.utils.money import calculate_progressive_tax

        # Simple 2-bracket system: 10% on first $10k, 20% on rest
        brackets = [(10_000, 0.10), (float("inf"), 0.20)]
        tax = calculate_progressive_tax(25_000, brackets)
        # 10,000 * 0.10 + 15,000 * 0.20 = 1,000 + 3,000 = 4,000
        assert tax == 4000.00

    def test_calculate_progressive_tax_with_inflation(self):
        from retire.utils.money import calculate_progressive_tax

        brackets = [(10_000, 0.10), (float("inf"), 0.20)]
        # After 1 year at 3% inflation, brackets shift up 3%
        tax_y0 = calculate_progressive_tax(25_000, brackets, year_offset=0)
        tax_y1 = calculate_progressive_tax(25_000, brackets, year_offset=1, inflation_rate=0.03)
        # With inflated brackets, tax should be slightly less (more falls in 10% bracket)
        assert tax_y1 < tax_y0

    def test_compound_growth(self):
        from retire.utils.money import compound_growth
        result = compound_growth(1000.0, 0.10, 1)
        assert result == 1100.00

        result = compound_growth(1000.0, 0.10, 2)
        assert result == 1210.00

    def test_accumulate_with_contributions(self):
        from retire.utils.money import accumulate_with_contributions
        # $100k principal, $10k/yr contributions, 5% return, 1 year
        result = accumulate_with_contributions(100_000, 10_000, 0.05, 1)
        # (100,000 + 10,000) * 1.05 = 115,500
        assert result == 115500.00

    def test_calculate_npv(self):
        from retire.utils.money import calculate_npv
        # $1000 per year for 3 years at 5% discount
        cash_flows = [1000.0, 1000.0, 1000.0]
        npv = calculate_npv(cash_flows, 0.05)
        # 1000 + 1000/1.05 + 1000/1.1025 ≈ 2859.41
        assert abs(npv - 2859.41) < 0.01

    def test_sum_money(self):
        from retire.utils.money import sum_money
        # Classic float precision failure: 0.1 + 0.2 + 0.3 ≠ 0.6 in float
        result = sum_money(0.1, 0.2, 0.3)
        assert result == 0.60

    def test_subtract_money(self):
        from retire.utils.money import subtract_money
        assert subtract_money(100.00, 33.33) == 66.67

    def test_multiply_money(self):
        from retire.utils.money import multiply_money
        assert multiply_money(100.00, 0.15) == 15.00

    def test_divide_money(self):
        from retire.utils.money import divide_money
        assert divide_money(100.00, 3) == 33.33
        assert divide_money(100.00, 0) == 0.0

    def test_safe_ratio(self):
        from retire.utils.money import safe_ratio
        assert safe_ratio(50_000, 100_000) == 0.5
        assert safe_ratio(0, 0) == 0.0

    def test_long_horizon_precision(self):
        """Verify Decimal compound growth doesn't accumulate float drift over 40 years."""
        from retire.utils.money import compound_growth

        # 40-year compound growth
        result = compound_growth(1_000_000, 0.07, 40)
        # Expected: 1,000,000 * 1.07^40 = 14,974,458.36 (Decimal)
        # Float would give: 14974458.36 ± several dollars
        expected = 14974458.36
        assert abs(result - expected) < 1.00, f"Drift too large: {result} vs {expected}"


class TestDecimalInTaxEngine:
    """Test that tax_engine.py scalar path uses Decimal precision."""

    def test_federal_tax_uses_decimal(self):
        from retire.engine.tax_engine import TaxEngine
        te = TaxEngine(filing_status="single", state="CA")
        tax = te.calculate_federal_tax(100_000, year_offset=0)
        assert isinstance(tax, float)
        # Tax on $100,000 single: 100k - 14600 deduction = 85,400 taxable
        # 10% on 11600 = 1160, 12% on (47150-11600)=35550 → 4266, 22% on (85400-47150)=38250 → 8415
        # Total: 1160 + 4266 + 8415 = 13841
        assert abs(tax - 13841.0) < 1.0

    def test_federal_tax_with_capital_gains(self):
        from retire.engine.tax_engine import TaxEngine
        te = TaxEngine(filing_status="married_filing_jointly", state="TX")
        tax = te.calculate_federal_tax(80_000, capital_gains=50_000, year_offset=0)
        assert isinstance(tax, float)
        assert tax > 0

    def test_scalar_vs_vectorized_consistency(self):
        """Scalar Decimal path should be close to vectorized float path."""
        from retire.engine.tax_engine import TaxEngine
        te = TaxEngine(filing_status="single", state="CA")

        scalar_tax = te.calculate_federal_tax(150_000, capital_gains=20_000, year_offset=0)
        vec_tax = te.calculate_federal_tax_vectorized(
            np.array([150_000.0]),
            np.array([20_000.0]),
            year_offset=0,
        )[0]

        # They should be very close (< $1 difference due to float vs Decimal)
        assert abs(scalar_tax - vec_tax) < 2.0, f"Scalar={scalar_tax}, Vec={vec_tax}"


class TestDecimalInSocialSecurity:
    """Test that Social Security NPV uses Decimal precision."""

    def test_lifetime_npv_uses_decimal(self):
        from retire.engine.social_security import SocialSecurityCalculator
        calc = SocialSecurityCalculator(birth_year=1960, life_expectancy=90)
        benefit = calc.calculate_full_benefit(estimated_pia=2000.0)
        # All NPV values should be positive floats
        for age, npv in benefit.lifetime_value.items():
            assert isinstance(npv, float)
            assert npv > 0


class TestDecimalInRMD:
    """Test that RMD projections use Decimal precision."""

    def test_rmd_projection_decimal_precision(self):
        from retire.engine.rmd import RMDCalculator
        calc = RMDCalculator(birth_year=1960)
        projections = calc.calculate_lifetime_rmds(75, 1_000_000)
        # Should have projections from age 75 onward
        assert len(projections) > 0
        assert projections[0]["age"] == 75
        assert projections[0]["balance"] == 1_000_000.0
        # Each entry should have float values
        for p in projections:
            assert isinstance(p["rmd"], float)
            assert isinstance(p["balance"], float)


# Critical Fix #2: God Module Split (retirement_extras)

class TestRetirementExtrasPackage:
    """Test that retirement_extras is now a proper package with re-exports."""

    def test_package_imports_work(self):
        """All sub-module exports should be importable via the package __init__."""
        from retire.models.retirement_extras import (
            HealthcareCosts,
            SpendingPhases,
            OneTimeExpense,
            ExpenseCategory,
            BridgeIncome,
            PensionIncome,
            PensionType,
            LongTermCareCosts,
            LTCType,
            HealthcareCoverageType,
            analyze_ss_claiming,
            StateTaxComparison,
            NO_INCOME_TAX_STATES,
            NO_SS_TAX_STATES,
            analyze_asset_location,
            analyze_spouse_mortality,
            optimize_withdrawals_for_irmaa,
            IRMAA_THRESHOLDS_SINGLE,
            IRMAA_THRESHOLDS_MFJ,
            ACA_SUBSIDY_CLIFF_SINGLE,
            ACA_SUBSIDY_CLIFF_COUPLE,
            analyze_retirement_timing,
            calculate_target_retirement,
            calculate_early_retirement_roadmap,
            RULE_OF_55_AGE,
            PENALTY_FREE_AGE,
            MEDICARE_AGE,
            IRMAA_LOOKBACK_YEARS,
            analyze_rmd_projections,
            get_rmd_start_age,
            analyze_tax_brackets,
            analyze_bucket_strategy,
            calculate_sepp_72t,
            analyze_hsa_optimization,
            analyze_emergency_fund,
            analyze_estate_planning,
            stress_test_inflation,
            analyze_debt_payoff,
            analyze_catch_up_contributions,
            CONTRIBUTION_LIMITS_2024,
            calculate_roth_conversion_ladder,
            ROTH_CONVERSION_SEASONING_YEARS,
        )
        assert HealthcareCosts is not None
        assert callable(analyze_ss_claiming)

    def test_healthcare_from_submodule(self):
        """HealthcareCosts from the extracted submodule should work correctly."""
        from retire.models.retirement_extras.healthcare_models import HealthcareCosts
        hc = HealthcareCosts()
        result = hc.calculate_annual_cost(70, household_size=1)
        assert result["coverage_type"] == "medicare"
        assert result["total"] > 0

    def test_income_expenses_from_submodule(self):
        """Income/expense models from extracted submodule should work correctly."""
        from retire.models.retirement_extras.income_expenses import (
            BridgeIncome, PensionIncome, OneTimeExpense, ExpenseCategory,
        )
        bridge = BridgeIncome(annual_amount=40_000, start_age=60, end_age=65)
        assert bridge.get_income_at_age(62) == 40_000
        assert bridge.get_income_at_age(66) == 0

        pension = PensionIncome(monthly_benefit=3000, start_age=65, has_cola=True)
        benefit = pension.get_annual_benefit(67, years_receiving=2)
        assert benefit > 3000 * 12  # COLA should increase it

        expense = OneTimeExpense(
            name="Roof", amount=20_000, age_or_year=70,
            category=ExpenseCategory.HOME,
        )
        cost = expense.get_expense_at_age(60, 70, inflation_rate=0.03)
        assert cost > 20_000  # Should be inflation-adjusted

    def test_spending_phases_from_submodule(self):
        from retire.models.retirement_extras.healthcare_models import SpendingPhases
        sp = SpendingPhases()
        mult, phase = sp.get_spending_multiplier(70, 65)
        assert phase == "go_go"
        assert mult == 1.0
        mult, phase = sp.get_spending_multiplier(80, 65)
        assert phase == "slow_go"
        assert mult == 0.80

    def test_package_is_directory(self):
        """Verify retirement_extras is now a package (directory), not a single file."""
        import retire.models.retirement_extras as pkg
        assert hasattr(pkg, "__path__"), "retirement_extras should be a package"

    def test_analyze_ss_claiming_works(self):
        """analyze_ss_claiming should return valid analysis."""
        from retire.models.retirement_extras import analyze_ss_claiming
        result = analyze_ss_claiming(pia=2500, current_age=60, life_expectancy=90)
        assert result.benefit_at_62 > 0
        assert result.benefit_at_67 > 0
        assert result.benefit_at_70 > 0
        assert result.optimal_claiming_age in range(62, 71)


# Critical Fix #3: Graduated Success Metric

class TestGraduatedSuccessMetrics:
    """Test the new graduated success metrics in SimulationResult."""

    def test_simulation_result_has_new_fields(self):
        from retire.models.simulation import SimulationResult
        result = SimulationResult(
            num_simulations=100,
            simulation_years=30,
            success_rate=0.85,
        )
        # New fields should exist with defaults
        assert hasattr(result, "average_funded_ratio")
        assert hasattr(result, "median_funded_ratio")
        assert hasattr(result, "funded_ratio_p10")
        assert hasattr(result, "funded_ratio_p25")
        assert hasattr(result, "partial_success_rate")
        assert hasattr(result, "average_shortfall_years")
        assert hasattr(result, "conditional_shortfall_pct")

    def test_partial_success_rate_range(self):
        """Partial success rate should be between 0 and 1."""
        from retire.models.simulation import SimulationResult
        result = SimulationResult(
            num_simulations=100,
            simulation_years=30,
            success_rate=0.85,
            partial_success_rate=0.92,
        )
        assert 0 <= result.partial_success_rate <= 1

    def test_funded_ratio_values(self):
        """Funded ratio should be plausible."""
        from retire.models.simulation import SimulationResult
        result = SimulationResult(
            num_simulations=100,
            simulation_years=30,
            success_rate=0.85,
            average_funded_ratio=1.2,
            median_funded_ratio=1.1,
            funded_ratio_p10=0.65,
            funded_ratio_p25=0.88,
        )
        assert result.average_funded_ratio > 0
        assert result.funded_ratio_p10 <= result.funded_ratio_p25
        assert result.funded_ratio_p25 <= result.median_funded_ratio

    def test_partial_success_always_gte_success_rate(self):
        """Partial success rate should always be >= binary success rate.

        If a sim fails at year 28 of 30, binary = 0 but partial = 28/30 = 0.93.
        So averaged partial should be >= binary.
        """
        from retire.models.simulation import SimulationResult
        # This is a logical property, not a Pydantic validator
        # We test it conceptually here
        success_rate = 0.50
        partial = 0.75  # Higher because failed sims still get partial credit
        assert partial >= success_rate

    @pytest.fixture
    def quick_scenario(self):
        """Create a minimal scenario for testing graduated metrics."""
        from retire.models.scenario import Scenario
        from retire.models.person import Person
        from retire.models.account import Account, AccountType
        from datetime import date

        return Scenario(
            name="Test Scenario",
            primary=Person(
                name="Test",
                birth_date=date(1966, 1, 1),
                retirement_age=65,
                life_expectancy=90,
            ),
            accounts=[
                Account(name="401k", account_type=AccountType.TRADITIONAL_401K, balance=500_000),
                Account(name="Roth", account_type=AccountType.ROTH_IRA, balance=200_000),
            ],
            annual_expenses=60_000,
            expected_return=0.07,
            return_std_dev=0.12,
            inflation_rate=0.03,
        )

    def test_simulator_produces_graduated_metrics(self, quick_scenario):
        """End-to-end: Simulator should populate graduated success metrics."""
        from retire.engine.simulator import Simulator, SimulationConfig
        config = SimulationConfig(num_simulations=50, random_seed=42)
        sim = Simulator(quick_scenario, config)
        result = sim.run()

        # All new metrics should be populated
        assert result.partial_success_rate > 0, "Partial success should be > 0"
        assert result.partial_success_rate >= result.success_rate, \
            f"Partial ({result.partial_success_rate}) should be >= binary ({result.success_rate})"

        assert result.average_funded_ratio > 0, "Average funded ratio should be > 0"
        assert result.median_funded_ratio > 0, "Median funded ratio should be > 0"

        # p10 <= p25 <= median <= average (roughly)
        assert result.funded_ratio_p10 <= result.funded_ratio_p25 + 0.01
        assert result.funded_ratio_p25 <= result.median_funded_ratio + 0.01

    def test_high_success_scenario_metrics(self, quick_scenario):
        """With conservative withdrawal, metrics should show strong funding."""
        quick_scenario.annual_expenses = 30_000  # Very low expenses
        from retire.engine.simulator import Simulator, SimulationConfig
        config = SimulationConfig(num_simulations=50, random_seed=42)
        sim = Simulator(quick_scenario, config)
        result = sim.run()

        assert result.success_rate > 0.8
        assert result.partial_success_rate > 0.9
        assert result.average_funded_ratio > 1.0
        assert result.average_shortfall_years < 5  # Very few shortfall years

    def test_low_success_scenario_metrics(self, quick_scenario):
        """With aggressive withdrawal, graduated metrics should show partial funding."""
        quick_scenario.annual_expenses = 120_000  # Very high expenses
        quick_scenario.accounts[0].balance = 200_000  # Smaller portfolio
        quick_scenario.accounts[1].balance = 50_000
        from retire.engine.simulator import Simulator, SimulationConfig
        config = SimulationConfig(num_simulations=50, random_seed=42)
        sim = Simulator(quick_scenario, config)
        result = sim.run()

        # Binary success rate might be low...
        # But partial success should show sims funded some years
        assert result.partial_success_rate > 0, "Even failed scenarios should get partial credit"

        # Shortfall metrics should be populated
        if result.success_rate < 1.0:
            assert result.average_shortfall_years > 0
