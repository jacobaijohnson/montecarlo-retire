"""Tests for withdrawal strategy implementations."""

import pytest

from retire.domain.withdrawal import (
    WithdrawalStrategyType,
    FixedPercentageStrategy,
    FixedDollarStrategy,
    DynamicPercentageStrategy,
    GuardrailsStrategy,
    VariablePercentageStrategy,
    WithdrawalOptimizer,
    get_withdrawal_strategy,
)
from retire.domain.tax_engine import TaxEngine


class TestFixedPercentageStrategy:
    """Test the fixed percentage (4% rule) withdrawal strategy."""

    def test_initial_withdrawal(self):
        """Test first year withdrawal is 4% of initial balance."""
        strategy = FixedPercentageStrategy(withdrawal_rate=0.04)

        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=1000000,
            initial_balance=1000000,
            year=0,
            inflation_cumulative=1.0,
            prior_withdrawal=0,
        )

        assert withdrawal == 40000  # 4% of $1M

    def test_inflation_adjusted_withdrawal(self):
        """Test withdrawal increases with inflation."""
        strategy = FixedPercentageStrategy(withdrawal_rate=0.04)

        # Year 0
        withdrawal_y0 = strategy.calculate_withdrawal(
            portfolio_balance=1000000,
            initial_balance=1000000,
            year=0,
            inflation_cumulative=1.0,
            prior_withdrawal=0,
        )

        # Year 10 with 3% annual inflation
        inflation_10y = (1.03) ** 10  # ~1.3439
        withdrawal_y10 = strategy.calculate_withdrawal(
            portfolio_balance=1000000,
            initial_balance=1000000,
            year=10,
            inflation_cumulative=inflation_10y,
            prior_withdrawal=withdrawal_y0,
        )

        # Withdrawal should be inflated
        expected = 40000 * inflation_10y
        assert abs(withdrawal_y10 - expected) < 1

    def test_withdrawal_capped_at_balance(self):
        """Test withdrawal cannot exceed portfolio balance."""
        strategy = FixedPercentageStrategy(withdrawal_rate=0.04)

        # Portfolio depleted
        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=10000,
            initial_balance=1000000,
            year=20,
            inflation_cumulative=2.0,
            prior_withdrawal=40000,
        )

        # Should be capped at remaining balance
        assert withdrawal == 10000

    def test_different_withdrawal_rates(self):
        """Test various withdrawal rates."""
        rates_and_expected = [
            (0.03, 30000),
            (0.04, 40000),
            (0.05, 50000),
            (0.06, 60000),
        ]

        for rate, expected in rates_and_expected:
            strategy = FixedPercentageStrategy(withdrawal_rate=rate)
            withdrawal = strategy.calculate_withdrawal(
                portfolio_balance=1000000,
                initial_balance=1000000,
                year=0,
                inflation_cumulative=1.0,
                prior_withdrawal=0,
            )
            assert withdrawal == expected


class TestFixedDollarStrategy:
    """Test the fixed dollar withdrawal strategy."""

    def test_fixed_dollar_withdrawal(self):
        """Test withdrawal is the specified dollar amount."""
        strategy = FixedDollarStrategy(annual_amount=60000)

        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=1000000,
            initial_balance=1000000,
            year=0,
            inflation_cumulative=1.0,
            prior_withdrawal=0,
        )

        assert withdrawal == 60000

    def test_fixed_dollar_inflation_adjusted(self):
        """Test fixed dollar amount is adjusted for inflation."""
        strategy = FixedDollarStrategy(annual_amount=50000)

        # Year 5 with inflation
        inflation = (1.03) ** 5
        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=800000,
            initial_balance=1000000,
            year=5,
            inflation_cumulative=inflation,
            prior_withdrawal=50000,
        )

        expected = 50000 * inflation
        assert abs(withdrawal - expected) < 1

    def test_fixed_dollar_capped_at_balance(self):
        """Test fixed dollar withdrawal capped at remaining balance."""
        strategy = FixedDollarStrategy(annual_amount=100000)

        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=50000,
            initial_balance=1000000,
            year=10,
            inflation_cumulative=1.3,
            prior_withdrawal=100000,
        )

        # Should be capped at $50k balance
        assert withdrawal == 50000


class TestDynamicPercentageStrategy:
    """Test the Guyton-Klinger dynamic withdrawal strategy."""

    def test_initial_withdrawal(self):
        """Test first year uses initial rate."""
        strategy = DynamicPercentageStrategy(initial_rate=0.05)

        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=1000000,
            initial_balance=1000000,
            year=0,
            inflation_cumulative=1.0,
            prior_withdrawal=0,
        )

        assert withdrawal == 50000  # 5% of $1M

    def test_prosperity_rule_increase(self):
        """Test withdrawal increases when portfolio grows."""
        strategy = DynamicPercentageStrategy(
            initial_rate=0.05,
            floor_rate=0.04,
            ceiling_rate=0.06,
        )

        # Portfolio grew significantly, current rate below floor
        # Prior withdrawal $50k, current balance $1.5M
        # Current rate: $50k / $1.5M = 3.33% < floor (4%)
        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=1500000,
            initial_balance=1000000,
            year=1,
            inflation_cumulative=1.03,
            prior_withdrawal=50000,
        )

        # Should increase withdrawal by 10%
        expected = 50000 * 1.10
        assert abs(withdrawal - expected) < 100

    def test_capital_preservation_decrease(self):
        """Test withdrawal decreases when portfolio declines."""
        strategy = DynamicPercentageStrategy(
            initial_rate=0.05,
            floor_rate=0.04,
            ceiling_rate=0.06,
        )

        # Portfolio declined, current rate above ceiling
        # Prior withdrawal $50k, current balance $700k
        # Current rate: $50k / $700k = 7.14% > ceiling (6%)
        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=700000,
            initial_balance=1000000,
            year=1,
            inflation_cumulative=1.03,
            prior_withdrawal=50000,
        )

        # Should decrease withdrawal by 10% → $45k, but capped at ceiling_rate * balance
        # min(50000 * 0.90, 700000 * 0.06) = min(45000, 42000) = 42000
        expected = 700000 * 0.06
        assert abs(withdrawal - expected) < 100

    def test_inflation_adjustment_within_guardrails(self):
        """Test inflation adjustment when within guardrails."""
        strategy = DynamicPercentageStrategy(
            initial_rate=0.05,
            floor_rate=0.04,
            ceiling_rate=0.06,
        )

        # Portfolio maintained, rate within guardrails
        # Prior withdrawal $50k, balance $1M
        # Current rate: 5% (within 4-6%)
        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=1000000,
            initial_balance=1000000,
            year=1,
            inflation_cumulative=1.03,
            prior_withdrawal=50000,
        )

        # Should be inflation-adjusted
        expected = 50000 * 1.03
        assert abs(withdrawal - expected) < 100

    def test_ceiling_rate_cap(self):
        """Test that withdrawal is capped at ceiling rate of portfolio."""
        strategy = DynamicPercentageStrategy(ceiling_rate=0.06)

        # Even if prior withdrawal * adjustment is high,
        # should be capped at 6% of current balance
        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=500000,
            initial_balance=1000000,
            year=5,
            inflation_cumulative=1.15,
            prior_withdrawal=80000,
        )

        max_withdrawal = 500000 * 0.06
        assert withdrawal <= max_withdrawal


class TestGuardrailsStrategy:
    """Test the guardrails withdrawal strategy."""

    def test_initial_withdrawal(self):
        """Test first year withdrawal."""
        strategy = GuardrailsStrategy(initial_rate=0.05)

        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=1000000,
            initial_balance=1000000,
            year=0,
            inflation_cumulative=1.0,
            prior_withdrawal=0,
        )

        assert withdrawal == 50000

    def test_upper_guardrail_increase_spending(self):
        """Test spending increases when rate drops below upper guardrail."""
        strategy = GuardrailsStrategy(
            initial_rate=0.05,
            upper_guardrail=0.06,
            lower_guardrail=0.04,
            adjustment_to_rate=0.045,
        )

        # Portfolio grew, implied rate is low
        # Prior $50k, balance $2M, implied rate = 2.5% < lower (4%)
        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=2000000,
            initial_balance=1000000,
            year=5,
            inflation_cumulative=1.15,
            prior_withdrawal=50000,
        )

        # Should adjust to 4.5% of current balance
        expected = 2000000 * 0.045
        assert abs(withdrawal - expected) < 100

    def test_lower_guardrail_decrease_spending(self):
        """Test spending decreases when rate rises above lower guardrail."""
        strategy = GuardrailsStrategy(
            initial_rate=0.05,
            upper_guardrail=0.06,
            lower_guardrail=0.04,
            adjustment_to_rate=0.045,
        )

        # Portfolio declined, implied rate is high
        # Prior $50k, balance $700k, implied rate = 7.14% > upper (6%)
        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=700000,
            initial_balance=1000000,
            year=3,
            inflation_cumulative=1.09,
            prior_withdrawal=50000,
        )

        # Should adjust to 4.5% of current balance
        expected = 700000 * 0.045
        assert abs(withdrawal - expected) < 100

    def test_within_guardrails_inflation_adjustment(self):
        """Test inflation adjustment when within guardrails."""
        strategy = GuardrailsStrategy(
            initial_rate=0.05,
            upper_guardrail=0.06,
            lower_guardrail=0.04,
        )

        # Balanced scenario, rate within guardrails
        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=1000000,
            initial_balance=1000000,
            year=3,
            inflation_cumulative=1.09,
            prior_withdrawal=50000,
        )

        # Should be prior withdrawal + 3% inflation
        expected = 50000 * 1.03
        assert abs(withdrawal - expected) < 100

    def test_zero_balance_returns_zero(self):
        """Test that zero balance returns zero withdrawal."""
        strategy = GuardrailsStrategy()

        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=0,
            initial_balance=1000000,
            year=10,
            inflation_cumulative=1.3,
            prior_withdrawal=50000,
        )

        assert withdrawal == 0


class TestVariablePercentageStrategy:
    """Test the Variable Percentage Withdrawal (VPW) strategy."""

    def test_withdrawal_based_on_remaining_years(self):
        """Test that withdrawal rate increases as time horizon shortens."""
        strategy = VariablePercentageStrategy(life_expectancy=95)

        # Age 65, 30 years remaining
        withdrawal_65 = strategy.calculate_withdrawal(
            portfolio_balance=1000000,
            initial_balance=1000000,
            year=0,
            inflation_cumulative=1.0,
            prior_withdrawal=0,
            current_age=65,
        )

        # Age 85, 10 years remaining
        withdrawal_85 = strategy.calculate_withdrawal(
            portfolio_balance=1000000,
            initial_balance=1000000,
            year=20,
            inflation_cumulative=1.8,
            prior_withdrawal=40000,
            current_age=85,
        )

        # Age 94, 1 year remaining
        withdrawal_94 = strategy.calculate_withdrawal(
            portfolio_balance=1000000,
            initial_balance=1000000,
            year=29,
            inflation_cumulative=2.3,
            prior_withdrawal=80000,
            current_age=94,
        )

        # Withdrawal rate should increase with age
        rate_65 = withdrawal_65 / 1000000
        rate_85 = withdrawal_85 / 1000000
        rate_94 = withdrawal_94 / 1000000

        assert rate_65 < rate_85 <= rate_94

    def test_withdrawal_rate_capped_at_fifteen_percent(self):
        """Test that withdrawal rate is capped at 15%."""
        strategy = VariablePercentageStrategy(life_expectancy=95)

        # Very old age, 1 year remaining
        # Annuity factor with 1 year = 1/(0.03/0.03) = 1, rate = 1.0
        # But capped at 15%
        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=500000,
            initial_balance=1000000,
            year=29,
            inflation_cumulative=2.0,
            prior_withdrawal=50000,
            current_age=94,
        )

        # Should be capped at 15% of balance (new ceiling)
        expected = 500000 * 0.15
        assert withdrawal == expected

    def test_minimum_one_year_remaining(self):
        """Test that minimum 1 year is used even past life expectancy."""
        strategy = VariablePercentageStrategy(life_expectancy=90)

        # Age 95 (past life expectancy)
        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=300000,
            initial_balance=1000000,
            year=30,
            inflation_cumulative=2.4,
            prior_withdrawal=40000,
            current_age=95,
        )

        # Should still work, using minimum 1 year
        # With annuity formula, capped at 15% max
        assert withdrawal <= 300000 * 0.15
        assert withdrawal > 0

    def test_vpw_early_retirement(self):
        """Test VPW with long time horizon."""
        strategy = VariablePercentageStrategy(life_expectancy=95)

        # Age 50, 45 years remaining
        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=2000000,
            initial_balance=2000000,
            year=0,
            inflation_cumulative=1.0,
            prior_withdrawal=0,
            current_age=50,
        )

        # With annuity factor at 3% real return, 45 years:
        # factor = (1 - (1.03)^-45) / 0.03 ≈ 24.52
        # rate = 1/24.52 ≈ 4.08%
        # But floored at 3%, so actual rate ≈ 4.08%
        expected_rate = 1.0 / ((1 - (1.03) ** (-45)) / 0.03)
        expected = 2000000 * expected_rate
        assert abs(withdrawal - expected) < 1000


class TestWithdrawalStrategyFactory:
    """Test the withdrawal strategy factory function."""

    def test_get_fixed_percentage_strategy(self):
        """Test getting fixed percentage strategy from factory."""
        strategy = get_withdrawal_strategy(
            WithdrawalStrategyType.FIXED_PERCENTAGE,
            withdrawal_rate=0.045,
        )

        assert isinstance(strategy, FixedPercentageStrategy)
        assert strategy.withdrawal_rate == 0.045

    def test_get_fixed_dollar_strategy(self):
        """Test getting fixed dollar strategy from factory."""
        strategy = get_withdrawal_strategy(
            WithdrawalStrategyType.FIXED_DOLLAR,
            annual_amount=70000,
        )

        assert isinstance(strategy, FixedDollarStrategy)
        assert strategy.annual_amount == 70000

    def test_get_dynamic_percentage_strategy(self):
        """Test getting dynamic percentage strategy from factory."""
        strategy = get_withdrawal_strategy(
            WithdrawalStrategyType.DYNAMIC_PERCENTAGE,
            initial_rate=0.05,
            floor_rate=0.03,
        )

        assert isinstance(strategy, DynamicPercentageStrategy)
        assert strategy.initial_rate == 0.05

    def test_get_guardrails_strategy(self):
        """Test getting guardrails strategy from factory."""
        strategy = get_withdrawal_strategy(
            WithdrawalStrategyType.GUARDRAILS,
        )

        assert isinstance(strategy, GuardrailsStrategy)

    def test_get_variable_percentage_strategy(self):
        """Test getting variable percentage strategy from factory."""
        strategy = get_withdrawal_strategy(
            WithdrawalStrategyType.VARIABLE_PERCENTAGE,
            life_expectancy=100,
        )

        assert isinstance(strategy, VariablePercentageStrategy)
        assert strategy.life_expectancy == 100

    def test_invalid_strategy_type_raises_error(self):
        """Test that invalid strategy type raises ValueError."""
        with pytest.raises(ValueError):
            get_withdrawal_strategy("invalid_strategy")


class TestWithdrawalOptimizer:
    """Test the withdrawal optimizer for tax-efficient ordering."""

    def test_rmd_first(self):
        """Test that RMDs are taken first."""
        optimizer = WithdrawalOptimizer(
            pretax_balance=500000,
            roth_balance=200000,
            taxable_balance=100000,
            taxable_cost_basis=80000,
        )

        tax_engine = TaxEngine(filing_status="single", state="CA")

        result = optimizer.calculate_optimal_withdrawal(
            target_amount=30000,
            rmd_amount=20000,
            tax_engine=tax_engine,
            year_offset=0,
        )

        # RMD of $20k should be taken from pretax
        assert result["pretax"] >= 20000

    def test_taxable_after_rmd(self):
        """Test that taxable accounts are used after RMDs."""
        optimizer = WithdrawalOptimizer(
            pretax_balance=500000,
            roth_balance=200000,
            taxable_balance=100000,
            taxable_cost_basis=70000,
        )

        tax_engine = TaxEngine(filing_status="single", state="CA")

        result = optimizer.calculate_optimal_withdrawal(
            target_amount=80000,
            rmd_amount=20000,  # Small RMD
            tax_engine=tax_engine,
            year_offset=0,
        )

        # Should use taxable after RMD
        assert result["taxable"] > 0
        # Capital gains should be calculated
        assert result["capital_gains"] > 0

    def test_capital_gains_calculation(self):
        """Test capital gains calculation from taxable withdrawals."""
        optimizer = WithdrawalOptimizer(
            pretax_balance=300000,
            roth_balance=100000,
            taxable_balance=200000,
            taxable_cost_basis=120000,  # $80k in gains
        )

        tax_engine = TaxEngine(filing_status="single", state="CA")

        result = optimizer.calculate_optimal_withdrawal(
            target_amount=50000,
            rmd_amount=0,
            tax_engine=tax_engine,
            year_offset=0,
        )

        # Should withdraw from taxable
        assert result["taxable"] > 0

        # Capital gains should be proportional
        # Gains ratio: $80k / $200k = 40%
        expected_gains = result["taxable"] * 0.40
        assert abs(result["capital_gains"] - expected_gains) < 1

    def test_roth_last_resort(self):
        """Test that Roth is used as last resort."""
        optimizer = WithdrawalOptimizer(
            pretax_balance=20000,
            roth_balance=200000,
            taxable_balance=30000,
            taxable_cost_basis=25000,
        )

        tax_engine = TaxEngine(filing_status="single", state="CA")

        result = optimizer.calculate_optimal_withdrawal(
            target_amount=100000,
            rmd_amount=1000,
            tax_engine=tax_engine,
            year_offset=0,
        )

        # Should deplete pretax and taxable first
        assert result["pretax"] == 20000
        assert result["taxable"] == 30000
        # Then use Roth
        assert result["roth"] > 0

    def test_bracket_filling_optimization(self):
        """Test that optimizer fills low tax brackets from pretax."""
        optimizer = WithdrawalOptimizer(
            pretax_balance=500000,
            roth_balance=300000,
            taxable_balance=200000,
            taxable_cost_basis=150000,
        )

        tax_engine = TaxEngine(filing_status="single", state="CA")

        result = optimizer.calculate_optimal_withdrawal(
            target_amount=100000,
            rmd_amount=30000,
            tax_engine=tax_engine,
            year_offset=0,
        )

        # Should use some pretax to fill low brackets
        # And some taxable for favorable cap gains treatment
        assert result["pretax"] >= 30000  # At least the RMD
        assert result["taxable"] > 0

    def test_withdrawal_exceeds_all_accounts(self):
        """Test behavior when withdrawal exceeds total available."""
        optimizer = WithdrawalOptimizer(
            pretax_balance=30000,
            roth_balance=20000,
            taxable_balance=10000,
            taxable_cost_basis=8000,
        )

        tax_engine = TaxEngine(filing_status="single", state="CA")

        result = optimizer.calculate_optimal_withdrawal(
            target_amount=100000,  # More than $60k available
            rmd_amount=5000,
            tax_engine=tax_engine,
            year_offset=0,
        )

        # Should withdraw all available funds
        total_withdrawn = result["pretax"] + result["roth"] + result["taxable"]
        assert total_withdrawn <= 60000

    def test_zero_rmd_scenario(self):
        """Test withdrawal when no RMD required."""
        optimizer = WithdrawalOptimizer(
            pretax_balance=400000,
            roth_balance=200000,
            taxable_balance=100000,
            taxable_cost_basis=70000,
        )

        tax_engine = TaxEngine(filing_status="single", state="CA")

        result = optimizer.calculate_optimal_withdrawal(
            target_amount=50000,
            rmd_amount=0,  # No RMD
            tax_engine=tax_engine,
            year_offset=0,
        )

        # Should start with taxable (favorable cap gains)
        assert result["taxable"] > 0
        # Then fill brackets with pretax
        assert result["pretax"] >= 0


class TestStrategyComparison:
    """Compare different strategies under same conditions."""

    def test_strategies_produce_different_results(self):
        """Test that different strategies produce different withdrawals."""
        portfolio = 1000000
        initial = 1000000
        year = 5
        inflation = 1.15
        prior = 45000

        fixed_pct = FixedPercentageStrategy(withdrawal_rate=0.04)
        fixed_dollar = FixedDollarStrategy(annual_amount=40000)
        vpw = VariablePercentageStrategy(life_expectancy=90)

        w1 = fixed_pct.calculate_withdrawal(portfolio, initial, year, inflation, prior)
        w2 = fixed_dollar.calculate_withdrawal(
            portfolio, initial, year, inflation, prior
        )
        w3 = vpw.calculate_withdrawal(
            portfolio, initial, year, inflation, prior, current_age=70
        )

        # Should produce different withdrawal amounts
        withdrawals = [w1, w2, w3]
        assert len(set(withdrawals)) > 1

    def test_all_strategies_respect_zero_balance(self):
        """Test that all strategies return zero for zero balance."""
        strategies = [
            FixedPercentageStrategy(0.04),
            FixedDollarStrategy(50000),
            DynamicPercentageStrategy(),
            GuardrailsStrategy(),
            VariablePercentageStrategy(),
        ]

        for strategy in strategies:
            if isinstance(strategy, VariablePercentageStrategy):
                withdrawal = strategy.calculate_withdrawal(
                    0, 1000000, 10, 1.3, 40000, current_age=75
                )
            else:
                withdrawal = strategy.calculate_withdrawal(0, 1000000, 10, 1.3, 40000)

            assert withdrawal == 0, f"{strategy.__class__.__name__} failed"


class TestIRMAASurcharge:
    """Test IRMAA surcharge calculation (IA-001 fix)."""

    def test_below_first_threshold_single(self):
        """Income below $103k -> no surcharge."""
        from retire.domain.withdrawal import get_irmaa_surcharge

        assert get_irmaa_surcharge(90_000, is_married=False) == 0.0

    def test_first_tier_single(self):
        """Income $103k-$129k -> tier 1 surcharge."""
        from retire.domain.withdrawal import get_irmaa_surcharge

        surcharge = get_irmaa_surcharge(115_000, is_married=False)
        expected = (244.60 - 174.70) * 12  # $838.80/yr
        assert surcharge == pytest.approx(expected, abs=0.01)

    def test_second_tier_single(self):
        """Income $129k-$161k -> tier 2 surcharge, NOT tier 5."""
        from retire.domain.withdrawal import get_irmaa_surcharge

        surcharge = get_irmaa_surcharge(150_000, is_married=False)
        expected = (349.40 - 174.70) * 12  # $2,096.40/yr
        assert surcharge == pytest.approx(expected, abs=0.01)

    def test_third_tier_single(self):
        """Income $161k-$193k -> tier 3."""
        from retire.domain.withdrawal import get_irmaa_surcharge

        surcharge = get_irmaa_surcharge(180_000, is_married=False)
        expected = (454.20 - 174.70) * 12  # $3,354.00/yr
        assert surcharge == pytest.approx(expected, abs=0.01)

    def test_fourth_tier_single(self):
        """Income $193k-$500k -> tier 4."""
        from retire.domain.withdrawal import get_irmaa_surcharge

        surcharge = get_irmaa_surcharge(300_000, is_married=False)
        expected = (559.00 - 174.70) * 12  # $4,611.60/yr
        assert surcharge == pytest.approx(expected, abs=0.01)

    def test_highest_tier_single(self):
        """Income > $500k -> tier 5 (highest)."""
        from retire.domain.withdrawal import get_irmaa_surcharge

        surcharge = get_irmaa_surcharge(600_000, is_married=False)
        expected = (594.00 - 174.70) * 12  # $5,031.60/yr
        assert surcharge == pytest.approx(expected, abs=0.01)

    def test_mfj_below_threshold(self):
        """MFJ income below $206k -> no surcharge."""
        from retire.domain.withdrawal import get_irmaa_surcharge

        assert get_irmaa_surcharge(200_000, is_married=True) == 0.0

    def test_mfj_first_tier(self):
        """MFJ income $206k-$258k -> tier 1."""
        from retire.domain.withdrawal import get_irmaa_surcharge

        surcharge = get_irmaa_surcharge(230_000, is_married=True)
        expected = (244.60 - 174.70) * 12
        assert surcharge == pytest.approx(expected, abs=0.01)

    def test_mfj_second_tier_not_highest(self):
        """MFJ income $258k-$322k -> tier 2, NOT highest tier (IA-001 regression)."""
        from retire.domain.withdrawal import get_irmaa_surcharge

        surcharge = get_irmaa_surcharge(300_000, is_married=True)
        expected = (349.40 - 174.70) * 12  # $2,096.40/yr
        highest_tier = (594.00 - 174.70) * 12  # $5,031.60/yr
        assert surcharge == pytest.approx(expected, abs=0.01)
        assert surcharge != pytest.approx(
            highest_tier, abs=0.01
        ), "Bug IA-001: IRMAA should return tier 2, not highest tier"

    def test_tax_optimization_irmaa_matches(self):
        """Verify tax_optimization._get_irmaa_surcharge agrees with withdrawal module."""
        from retire.domain.withdrawal import get_irmaa_surcharge
        from retire.models.retirement_extras.tax_optimization import (
            _get_irmaa_surcharge,
        )

        test_incomes = [80_000, 115_000, 150_000, 180_000, 300_000, 600_000]
        for income in test_incomes:
            engine_val = get_irmaa_surcharge(income, is_married=False)
            tax_opt_val = _get_irmaa_surcharge(income, "single")
            assert (
                engine_val == pytest.approx(tax_opt_val, abs=0.01)
            ), f"Mismatch at income ${income:,.0f}: withdrawal={engine_val}, tax_opt={tax_opt_val}"


# ---------------------------------------------------------------------------
# Salvaged from test_phase2_3_4_fixes.py
# ---------------------------------------------------------------------------


class TestVPWAcademicFormula:
    """VPW uses the annuity factor formula, not a lookup table."""

    def test_vpw_uses_annuity_factor(self):
        strategy = VariablePercentageStrategy(life_expectancy=95)
        years_remaining = 30
        real_return = 0.03
        annuity_factor = (1 - (1 + real_return) ** (-years_remaining)) / real_return
        expected_rate = 1.0 / annuity_factor
        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=1_000_000,
            initial_balance=1_000_000,
            year=0,
            inflation_cumulative=1.0,
            prior_withdrawal=0,
            current_age=65,
        )
        actual_rate = withdrawal / 1_000_000
        assert abs(actual_rate - expected_rate) < 0.001

    def test_vpw_floor_at_3_percent(self):
        strategy = VariablePercentageStrategy(life_expectancy=120)
        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=1_000_000,
            initial_balance=1_000_000,
            year=0,
            inflation_cumulative=1.0,
            prior_withdrawal=0,
            current_age=50,
        )
        assert withdrawal / 1_000_000 >= 0.03

    def test_vpw_ceiling_at_15_percent(self):
        strategy = VariablePercentageStrategy(life_expectancy=95)
        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=1_000_000,
            initial_balance=1_000_000,
            year=0,
            inflation_cumulative=1.0,
            prior_withdrawal=0,
            current_age=94,
        )
        assert withdrawal / 1_000_000 <= 0.15
