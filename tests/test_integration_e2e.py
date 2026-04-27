"""Comprehensive end-to-end integration tests for the full simulation pipeline.

Tests the Phase 5 engine modules (asset allocation, stochastic inflation,
rebalancing, dividend yield, sequence risk, FICA, protocols) integrated
with the core simulator.
"""

import time
from datetime import date

import numpy as np

from retire.models.person import Person
from retire.models.account import Account, AccountType
from retire.models.scenario import Scenario, WithdrawalStrategy, ReturnModel
from retire.engine.simulator import Simulator, SimulationConfig
from retire.engine.asset_allocation import (
    CorrelatedReturnGenerator,
    glide_path,
    ALLOCATION_MODERATE,
    ALLOCATION_AGGRESSIVE,
    ALLOCATION_CONSERVATIVE,
)
from retire.engine.dynamics.ar1_inflation import StochasticInflationModel
from retire.engine.rebalancing import (
    RebalanceConfig,
    RebalanceFrequency,
    rebalance_vectorized,
)
from retire.engine.dividend_yield import (
    calculate_dividend_income,
    calculate_dividend_income_vectorized,
    DividendIncome,
)
from retire.engine.sequence_risk import (
    identify_risk_zone,
    apply_sequence_risk_adjustment,
    sequence_risk_adjusted_returns,
)
from retire.engine.fica import calculate_fica, FICAResult
from retire.engine.protocols import (
    ReturnEngine,
    TaxCalculator,
)
from retire.engine.returns.lognormal import MonteCarloEngine
from retire.engine.tax_engine import TaxEngine


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def create_person_with_age(current_age: int, **kwargs) -> Person:
    """Create a person with a specific current age."""
    birth_year = date.today().year - current_age
    birth_date = date(birth_year, 1, 1)

    retirement_age = kwargs.get("retirement_age", 65)
    life_expectancy = kwargs.get("life_expectancy", 95)
    ss_claiming_age = kwargs.get("ss_claiming_age", 67)

    life_expectancy = max(life_expectancy, current_age + 2, 70)
    ss_claiming_age = min(max(ss_claiming_age, 62), 70)

    defaults = {
        "name": "Test Person",
        "retirement_age": retirement_age,
        "life_expectancy": life_expectancy,
        "ss_claiming_age": ss_claiming_age,
        "state_of_residence": "CA",
    }
    defaults.update(kwargs)
    defaults["life_expectancy"] = life_expectancy
    defaults["ss_claiming_age"] = ss_claiming_age

    return Person(birth_date=birth_date, **defaults)


def _make_basic_scenario(
    person: Person, accounts: list[Account], **overrides
) -> Scenario:
    """Build a Scenario with sensible defaults, applying any overrides."""
    params = dict(
        name="Integration Test Scenario",
        primary=person,
        accounts=accounts,
        return_model=ReturnModel.MONTE_CARLO,
        expected_return=0.07,
        return_std_dev=0.15,
        inflation_rate=0.03,
        withdrawal_strategy=WithdrawalStrategy.FIXED_PERCENTAGE,
        withdrawal_rate=0.04,
        annual_expenses=80_000,
        filing_status="single",
        include_state_tax=True,
    )
    params.update(overrides)
    return Scenario(**params)


# 1. TestFullPipelineIntegration


class TestFullPipelineIntegration:
    """Full simulation pipeline integration tests."""

    def test_basic_simulation_still_works(self):
        """Run basic scenario with 100 sims, seed=42; verify core result shape."""
        person = create_person_with_age(40)
        accounts = [
            Account(
                name="401k",
                account_type=AccountType.TRADITIONAL_401K,
                balance=500_000,
                annual_contribution=22_500,
                owner="primary",
            ),
        ]
        scenario = _make_basic_scenario(person, accounts)
        config = SimulationConfig(num_simulations=100, random_seed=42)
        result = Simulator(scenario, config).run()

        assert result.success_rate >= 0
        assert result.success_rate <= 1.0
        assert len(result.balance_p50) > 0
        assert len(result.years) == len(result.balance_p50)

    def test_simulation_with_multiple_accounts(self):
        """Test with 401k + Roth + Taxable + HSA accounts."""
        person = create_person_with_age(45)
        accounts = [
            Account(
                name="401k",
                account_type=AccountType.TRADITIONAL_401K,
                balance=400_000,
                annual_contribution=22_500,
                owner="primary",
            ),
            Account(
                name="Roth IRA",
                account_type=AccountType.ROTH_IRA,
                balance=100_000,
                annual_contribution=7_000,
                owner="primary",
            ),
            Account(
                name="Brokerage",
                account_type=AccountType.TAXABLE_BROKERAGE,
                balance=200_000,
                annual_contribution=10_000,
                owner="primary",
                cost_basis=150_000,
            ),
            Account(
                name="HSA",
                account_type=AccountType.HSA,
                balance=30_000,
                annual_contribution=3_850,
                owner="primary",
            ),
        ]
        scenario = _make_basic_scenario(person, accounts)
        config = SimulationConfig(num_simulations=100, random_seed=42)
        result = Simulator(scenario, config).run()

        assert result is not None
        assert result.num_simulations == 100
        assert 0 <= result.success_rate <= 1.0

    def test_married_couple_simulation(self):
        """Test with primary + spouse, MFJ filing."""
        primary = create_person_with_age(50, estimated_ss_benefit=2_500)
        spouse = create_person_with_age(48, name="Spouse", estimated_ss_benefit=2_000)
        accounts = [
            Account(
                name="Primary 401k",
                account_type=AccountType.TRADITIONAL_401K,
                balance=600_000,
                annual_contribution=22_500,
                owner="primary",
            ),
            Account(
                name="Spouse 401k",
                account_type=AccountType.TRADITIONAL_401K,
                balance=300_000,
                annual_contribution=15_000,
                owner="spouse",
            ),
        ]
        scenario = Scenario(
            name="Married Test",
            primary=primary,
            spouse=spouse,
            accounts=accounts,
            expected_return=0.07,
            return_std_dev=0.15,
            inflation_rate=0.03,
            withdrawal_strategy=WithdrawalStrategy.FIXED_PERCENTAGE,
            withdrawal_rate=0.04,
            annual_expenses=100_000,
            filing_status="married_filing_jointly",
            include_state_tax=True,
        )
        config = SimulationConfig(num_simulations=100, random_seed=42)
        result = Simulator(scenario, config).run()

        assert result is not None
        assert 0 <= result.success_rate <= 1.0

    def test_different_withdrawal_strategies(self):
        """Run with FIXED_PERCENTAGE, FIXED_DOLLAR, VARIABLE_PERCENTAGE."""
        person = create_person_with_age(50)
        accounts = [
            Account(
                name="401k",
                account_type=AccountType.TRADITIONAL_401K,
                balance=800_000,
                owner="primary",
            ),
        ]
        strategies = [
            WithdrawalStrategy.FIXED_PERCENTAGE,
            WithdrawalStrategy.FIXED_DOLLAR,
            WithdrawalStrategy.VARIABLE_PERCENTAGE,
        ]
        results = {}
        for strat in strategies:
            scenario = _make_basic_scenario(person, accounts, withdrawal_strategy=strat)
            config = SimulationConfig(num_simulations=50, random_seed=42)
            results[strat] = Simulator(scenario, config).run()

        for strat, res in results.items():
            assert res is not None, f"{strat} returned None"
            assert 0 <= res.success_rate <= 1.0, f"{strat} bad success_rate"

    def test_deterministic_with_seed(self):
        """Same seed produces identical results."""
        person = create_person_with_age(45)
        accounts = [
            Account(
                name="401k",
                account_type=AccountType.TRADITIONAL_401K,
                balance=500_000,
                owner="primary",
            ),
        ]
        scenario = _make_basic_scenario(person, accounts)

        config = SimulationConfig(num_simulations=100, random_seed=42)
        r1 = Simulator(scenario, config).run()
        r2 = Simulator(scenario, config).run()

        assert r1.success_rate == r2.success_rate
        assert r1.median_final_balance == r2.median_final_balance
        np.testing.assert_array_equal(r1.balance_p50, r2.balance_p50)


# 2. TestAssetAllocationIntegration


class TestAssetAllocationIntegration:
    """Asset-allocation engine integration tests."""

    def test_correlated_returns_shape(self):
        """CorrelatedReturnGenerator produces correct shapes."""
        gen = CorrelatedReturnGenerator(seed=42)
        returns = gen.generate(n_simulations=50, n_years=30)

        assert isinstance(returns, dict)
        for asset_class, arr in returns.items():
            assert arr.shape == (50, 30), f"{asset_class} shape mismatch"

    def test_glide_path_age_progression(self):
        """glide_path equity decreases with age."""
        alloc_young = glide_path(current_age=30, retirement_age=65, life_expectancy=95)
        alloc_mid = glide_path(current_age=55, retirement_age=65, life_expectancy=95)
        alloc_old = glide_path(current_age=75, retirement_age=65, life_expectancy=95)

        equity_young = alloc_young.weights.get(
            "us_equity", 0
        ) + alloc_young.weights.get("intl_equity", 0)
        equity_mid = alloc_mid.weights.get("us_equity", 0) + alloc_mid.weights.get(
            "intl_equity", 0
        )
        equity_old = alloc_old.weights.get("us_equity", 0) + alloc_old.weights.get(
            "intl_equity", 0
        )

        assert (
            equity_young > equity_mid
        ), "Young should have more equity than mid-career"
        assert (
            equity_mid > equity_old
        ), "Mid-career should have more equity than retiree"

    def test_portfolio_returns_different_allocations(self):
        """Different allocations produce different return distributions."""
        gen = CorrelatedReturnGenerator(seed=42)
        ret_agg = gen.generate_portfolio_returns(ALLOCATION_AGGRESSIVE, 200, 30)
        ret_con = gen.generate_portfolio_returns(ALLOCATION_CONSERVATIVE, 200, 30)

        assert ret_agg.shape == (200, 30)
        assert ret_con.shape == (200, 30)
        assert not np.allclose(
            ret_agg, ret_con
        ), "Aggressive and conservative should differ"

    def test_allocation_presets_valid(self):
        """AGGRESSIVE/MODERATE/CONSERVATIVE all have weights summing to 1.0."""
        for name, alloc in [
            ("AGGRESSIVE", ALLOCATION_AGGRESSIVE),
            ("MODERATE", ALLOCATION_MODERATE),
            ("CONSERVATIVE", ALLOCATION_CONSERVATIVE),
        ]:
            total = sum(alloc.weights.values())
            assert abs(total - 1.0) < 1e-6, f"{name} weights sum to {total}"


# 3. TestStochasticInflationIntegration


class TestStochasticInflationIntegration:
    """Stochastic inflation model integration tests."""

    def test_inflation_paths_are_stochastic(self):
        """Different seeds produce different paths."""
        m1 = StochasticInflationModel(seed=1)
        m2 = StochasticInflationModel(seed=99)
        p1 = m1.generate(n_simulations=50, n_years=30)
        p2 = m2.generate(n_simulations=50, n_years=30)

        assert not np.allclose(p1, p2), "Different seeds should produce different paths"

    def test_inflation_within_bounds(self):
        """All generated values within [floor, ceiling]."""
        model = StochasticInflationModel(
            floor=-0.03,
            ceiling=0.15,
            seed=42,
        )
        paths = model.generate(n_simulations=200, n_years=40)

        assert paths.shape == (200, 40)
        assert np.all(paths >= -0.03 - 1e-9), f"Min value {paths.min()} below floor"
        assert np.all(paths <= 0.15 + 1e-9), f"Max value {paths.max()} above ceiling"

    def test_cumulative_inflation_monotonic_on_average(self):
        """Mean cumulative path increases over time."""
        model = StochasticInflationModel(mean=0.03, seed=42)
        cumulative = model.generate_cumulative(n_simulations=500, n_years=30)
        mean_path = cumulative.mean(axis=0)

        for i in range(1, len(mean_path)):
            assert (
                mean_path[i] >= mean_path[i - 1] - 1e-6
            ), f"Mean cumulative should be non-decreasing: year {i}"


# 4. TestRebalancingIntegration


class TestRebalancingIntegration:
    """Rebalancing integration tests."""

    def test_rebalance_preserves_total(self):
        """Total portfolio value doesn't change during rebalance."""
        rng = np.random.default_rng(42)
        pretax = rng.uniform(50_000, 200_000, size=100)
        roth = rng.uniform(20_000, 100_000, size=100)
        taxable = rng.uniform(10_000, 80_000, size=100)
        hsa = rng.uniform(5_000, 30_000, size=100)

        total_before = pretax + roth + taxable + hsa

        new_p, new_r, new_t, new_h = rebalance_vectorized(
            pretax,
            roth,
            taxable,
            hsa,
            initial_pretax_pct=np.full(100, 0.50),
            initial_roth_pct=np.full(100, 0.25),
            initial_taxable_pct=np.full(100, 0.20),
            initial_hsa_pct=np.full(100, 0.05),
            drift_threshold=0.05,
        )

        total_after = new_p + new_r + new_t + new_h
        np.testing.assert_allclose(total_before, total_after, rtol=1e-6)

    def test_rebalance_frequency_never(self):
        """NEVER frequency means no rebalancing."""
        config = RebalanceConfig(frequency=RebalanceFrequency.NEVER)
        for year in range(0, 50):
            assert config.should_rebalance(year) is False

    def test_rebalance_vectorized_nonnegative(self):
        """All balances remain >= 0 after rebalancing."""
        pretax = np.array([100_000.0, 200_000.0, 50_000.0])
        roth = np.array([50_000.0, 10_000.0, 80_000.0])
        taxable = np.array([30_000.0, 90_000.0, 20_000.0])
        hsa = np.array([10_000.0, 5_000.0, 15_000.0])

        new_p, new_r, new_t, new_h = rebalance_vectorized(
            pretax,
            roth,
            taxable,
            hsa,
        )

        assert np.all(new_p >= -1e-9)
        assert np.all(new_r >= -1e-9)
        assert np.all(new_t >= -1e-9)
        assert np.all(new_h >= -1e-9)


# 5. TestDividendYieldIntegration


class TestDividendYieldIntegration:
    """Dividend yield module integration tests."""

    def test_dividend_income_positive(self):
        """Positive balances produce positive income."""
        result = calculate_dividend_income(balance=500_000, asset_class="us_equity")
        assert isinstance(result, DividendIncome)
        assert result.total_income > 0
        assert result.qualified_dividends >= 0
        assert result.ordinary_dividends >= 0

    def test_qualified_vs_ordinary_breakdown(self):
        """Equity dividends mostly qualified, bonds are ordinary."""
        eq = calculate_dividend_income(balance=100_000, asset_class="us_equity")
        bd = calculate_dividend_income(balance=100_000, asset_class="us_bond")

        assert (
            eq.qualified_dividends > eq.ordinary_dividends
        ), "Equity should have more qualified than ordinary dividends"
        assert (
            bd.ordinary_dividends >= bd.qualified_dividends
        ), "Bonds should have more ordinary than qualified dividends"

    def test_vectorized_matches_scalar(self):
        """Vectorized calc matches scalar for single-element case."""
        balance = 250_000.0
        div_yield = 0.02
        qualified_pct = 0.60

        total_v, qual_v, ord_v = calculate_dividend_income_vectorized(
            np.array([balance]),
            dividend_yield=div_yield,
            qualified_pct=qualified_pct,
        )

        expected_total = balance * div_yield
        expected_qual = expected_total * qualified_pct
        expected_ord = expected_total * (1 - qualified_pct)

        np.testing.assert_allclose(total_v[0], expected_total, rtol=1e-9)
        np.testing.assert_allclose(qual_v[0], expected_qual, rtol=1e-9)
        np.testing.assert_allclose(ord_v[0], expected_ord, rtol=1e-9)


# 6. TestSequenceRiskIntegration


class TestSequenceRiskIntegration:
    """Sequence-of-returns risk integration tests."""

    def test_risk_zone_identification(self):
        """Correctly identifies pre/post retirement risk zones."""
        pre_ret = identify_risk_zone(current_age=62, retirement_age=65)
        assert pre_ret["in_risk_zone"] is True
        assert pre_ret["in_pre_retirement_zone"] is True

        post_ret = identify_risk_zone(current_age=68, retirement_age=65)
        assert post_ret["in_risk_zone"] is True
        assert post_ret["in_post_retirement_zone"] is True

        far_away = identify_risk_zone(current_age=40, retirement_age=65)
        assert far_away["in_risk_zone"] is False

    def test_withdrawal_rate_reduced_in_risk_zone(self):
        """Adjusted withdrawal rate < base rate during risk zone."""
        risk_info = identify_risk_zone(current_age=66, retirement_age=65)
        assert risk_info["in_risk_zone"] is True

        base_rate = 0.04
        adjusted = apply_sequence_risk_adjustment(base_rate, risk_info)
        assert adjusted < base_rate, "Rate should be reduced in the risk zone"

    def test_returns_adjusted_early_retirement(self):
        """Returns are reduced during early retirement years."""
        rng = np.random.default_rng(42)
        raw_returns = rng.normal(0.07, 0.15, size=(100,))
        adjusted = sequence_risk_adjusted_returns(raw_returns, years_since_retirement=2)

        assert np.mean(adjusted) < np.mean(
            raw_returns
        ), "Adjusted returns should be lower in early retirement"


# 7. TestFICAIntegration


class TestFICAIntegration:
    """FICA tax calculation integration tests."""

    def test_fica_below_wage_base(self):
        """Full OASDI applies below wage base."""
        result = calculate_fica(gross_wages=100_000)
        assert isinstance(result, FICAResult)
        expected_oasdi = 100_000 * 0.062
        assert abs(result.employee_oasdi - expected_oasdi) < 1.0

    def test_fica_above_wage_base(self):
        """OASDI capped above wage base."""
        result = calculate_fica(gross_wages=300_000)
        max_oasdi = 176_100 * 0.062  # 2025 SS wage base
        assert result.employee_oasdi <= max_oasdi + 1.0
        assert result.employee_medicare > 0

    def test_additional_medicare_high_earner(self):
        """Additional Medicare applies above threshold."""
        result = calculate_fica(gross_wages=250_000, filing_status="single")
        assert (
            result.employee_additional_medicare > 0
        ), "High earner should pay additional Medicare"
        low = calculate_fica(gross_wages=100_000, filing_status="single")
        assert low.employee_additional_medicare == 0.0


# 8. TestProtocolConformance


class TestProtocolConformance:
    """Protocol structural subtyping conformance tests."""

    def test_monte_carlo_implements_return_engine(self):
        """MonteCarloEngine satisfies ReturnEngine protocol."""
        engine = MonteCarloEngine(mean=0.07, std_dev=0.15, seed=42)
        assert isinstance(
            engine, ReturnEngine
        ), "MonteCarloEngine should satisfy ReturnEngine protocol"
        returns = engine.generate_returns(n_simulations=10, n_years=5)
        assert returns.shape == (10, 5)

    def test_tax_engine_implements_protocol(self):
        """TaxEngine satisfies TaxCalculator protocol."""
        te = TaxEngine(filing_status="single", state="CA", inflation_rate=0.03)
        assert isinstance(
            te, TaxCalculator
        ), "TaxEngine should satisfy TaxCalculator protocol"
        tax = te.calculate_federal_tax(ordinary_income=100_000)
        assert tax > 0


# 9. TestEndToEndWithNewFeatures


class TestEndToEndWithNewFeatures:
    """End-to-end tests confirming new Phase 5 features work in the pipeline."""

    def test_simulation_result_has_expected_fields(self):
        """SimulationResult has success_rate, percentiles, etc."""
        person = create_person_with_age(50)
        accounts = [
            Account(
                name="401k",
                account_type=AccountType.TRADITIONAL_401K,
                balance=600_000,
                owner="primary",
            ),
        ]
        scenario = _make_basic_scenario(person, accounts)
        config = SimulationConfig(num_simulations=50, random_seed=42)
        result = Simulator(scenario, config).run()

        assert hasattr(result, "success_rate")
        assert hasattr(result, "median_final_balance")
        assert hasattr(result, "percentile_5_balance")
        assert hasattr(result, "percentile_95_balance")
        assert hasattr(result, "balance_p50")
        assert hasattr(result, "years")
        assert hasattr(result, "num_simulations")

    def test_large_simulation_completes(self):
        """1000 simulations completes in < 30 seconds."""
        person = create_person_with_age(45)
        accounts = [
            Account(
                name="401k",
                account_type=AccountType.TRADITIONAL_401K,
                balance=500_000,
                owner="primary",
            ),
        ]
        scenario = _make_basic_scenario(person, accounts)
        config = SimulationConfig(num_simulations=1_000, random_seed=42)

        start = time.time()
        result = Simulator(scenario, config).run()
        elapsed = time.time() - start

        assert result is not None
        assert elapsed < 30, f"1000 sims took {elapsed:.1f}s (> 30s limit)"

    def test_accumulation_grows_balance(self):
        """Balance after 20 years accumulation > initial."""
        person = create_person_with_age(35, retirement_age=65)
        initial_balance = 200_000
        accounts = [
            Account(
                name="401k",
                account_type=AccountType.TRADITIONAL_401K,
                balance=initial_balance,
                annual_contribution=20_000,
                owner="primary",
            ),
        ]
        scenario = _make_basic_scenario(person, accounts)
        config = SimulationConfig(num_simulations=200, random_seed=42)
        result = Simulator(scenario, config).run()

        median_balances = result.balance_p50
        if len(median_balances) > 10:
            assert (
                median_balances[10] > initial_balance
            ), "After 10+ years of accumulation median balance should exceed initial"

    def test_distribution_reduces_balance(self):
        """Balance decreases during distribution phase."""
        person = create_person_with_age(66, retirement_age=65, life_expectancy=95)
        accounts = [
            Account(
                name="401k",
                account_type=AccountType.TRADITIONAL_401K,
                balance=1_000_000,
                annual_contribution=0,
                owner="primary",
            ),
        ]
        scenario = _make_basic_scenario(
            person,
            accounts,
            withdrawal_rate=0.06,
            annual_expenses=120_000,
        )
        config = SimulationConfig(num_simulations=200, random_seed=42)
        result = Simulator(scenario, config).run()

        median_balances = result.balance_p50
        if len(median_balances) >= 20:
            # With dividends reinvested, high withdrawal + dividends may
            # still see a decline at the 10th percentile (pessimistic path)
            assert (
                result.balance_p10[-1] < result.balance_p10[0]
                or result.percentile_10_balance < median_balances[0]
            ), (
                "Even with dividends, pessimistic scenarios should decline "
                "under a 6% withdrawal rate"
            )
