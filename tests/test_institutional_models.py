"""Tests for engine/institutional_models.py.

Covers: HumanCapitalModel (BlackRock), UtilityOptimizer (Vanguard),
ConsumptionSmoothingModel, FactorModel, TaxAlphaTracker, InstitutionalModel.

Refs: Backend review §Coverage gaps; Plan Phase 8.2a
"""

from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from retire.domain.institutional_models import (
    HumanCapitalModel,
    HumanCapitalParams,
    UtilityOptimizer,
    UtilityParams,
    ConsumptionSmoothingModel,
    ConsumptionSmoothingParams,
    FactorModel,
    TaxAlphaTracker,
    InstitutionalModel,
)


# ---------------------------------------------------------------------------
# HumanCapitalModel (BlackRock)
# ---------------------------------------------------------------------------

class TestHumanCapitalModel:
    def _params(
        self,
        current_age: int = 35,
        retirement_age: int = 65,
        annual_income: float = 100_000,
    ) -> HumanCapitalParams:
        return HumanCapitalParams(
            current_age=current_age,
            retirement_age=retirement_age,
            annual_income=annual_income,
        )

    def test_human_capital_positive_for_working_age(self) -> None:
        model = HumanCapitalModel(self._params())
        hc = model.calculate_human_capital()
        assert hc > 0

    def test_human_capital_zero_at_retirement(self) -> None:
        params = self._params(current_age=65, retirement_age=65)
        model = HumanCapitalModel(params)
        hc = model.calculate_human_capital()
        assert hc == 0.0

    def test_human_capital_decreases_as_age_approaches_retirement(self) -> None:
        params = self._params()
        model = HumanCapitalModel(params)
        hc_35 = model.calculate_human_capital(age=35)
        hc_45 = model.calculate_human_capital(age=45)
        hc_55 = model.calculate_human_capital(age=55)
        assert hc_35 > hc_45 > hc_55

    def test_higher_income_means_higher_human_capital(self) -> None:
        m1 = HumanCapitalModel(self._params(annual_income=50_000))
        m2 = HumanCapitalModel(self._params(annual_income=150_000))
        assert m2.calculate_human_capital() > m1.calculate_human_capital()

    def test_human_capital_volatility_positive_for_working_age(self) -> None:
        model = HumanCapitalModel(self._params())
        vol = model.calculate_human_capital_volatility()
        assert vol > 0

    def test_human_capital_volatility_zero_at_retirement(self) -> None:
        params = self._params(current_age=65, retirement_age=65)
        model = HumanCapitalModel(params)
        vol = model.calculate_human_capital_volatility()
        assert vol == 0.0

    def test_optimal_equity_allocation_within_bounds(self) -> None:
        model = HumanCapitalModel(self._params())
        alloc = model.optimal_equity_allocation(financial_capital=100_000)
        assert 0.0 <= alloc <= 1.0

    def test_young_worker_gets_higher_equity_than_near_retiree(self) -> None:
        young = HumanCapitalModel(self._params(current_age=30, retirement_age=65))
        near = HumanCapitalModel(self._params(current_age=60, retirement_age=65))
        alloc_young = young.optimal_equity_allocation(100_000)
        alloc_near = near.optimal_equity_allocation(100_000)
        # Young worker with high HC can hold more equity
        assert alloc_young >= alloc_near

    def test_wealth_decomposition_sums_correctly(self) -> None:
        model = HumanCapitalModel(self._params())
        fc = 200_000.0
        decomp = model.get_wealth_decomposition(fc)
        assert decomp["total_wealth"] == pytest.approx(
            decomp["human_capital"] + decomp["financial_capital"], rel=1e-9
        )
        assert decomp["hc_percentage"] + decomp["fc_percentage"] == pytest.approx(100.0, rel=1e-6)

    @given(fc=st.floats(min_value=1_000, max_value=5_000_000, allow_nan=False))
    @settings(max_examples=30)
    def test_equity_allocation_always_in_range(self, fc: float) -> None:
        model = HumanCapitalModel(self._params())
        alloc = model.optimal_equity_allocation(fc)
        assert 0.0 <= alloc <= 1.0


# ---------------------------------------------------------------------------
# UtilityOptimizer (Vanguard)
# ---------------------------------------------------------------------------

class TestUtilityOptimizer:
    def _params(self, risk_aversion: float = 3.0) -> UtilityParams:
        return UtilityParams(risk_aversion=risk_aversion, reference_spending=50_000)

    def test_crra_utility_negative_for_low_consumption(self) -> None:
        opt = UtilityOptimizer(self._params())
        # Zero consumption → very negative utility
        assert opt.crra_utility(0.01) < 0

    def test_crra_utility_increases_with_consumption(self) -> None:
        opt = UtilityOptimizer(self._params())
        u1 = opt.crra_utility(10_000)
        u2 = opt.crra_utility(50_000)
        u3 = opt.crra_utility(100_000)
        assert u1 < u2 < u3

    def test_log_utility_when_gamma_is_one(self) -> None:
        opt = UtilityOptimizer(UtilityParams(risk_aversion=1.0, reference_spending=50_000))
        import math
        assert opt.crra_utility(math.e) == pytest.approx(1.0, rel=1e-3)

    def test_prospect_theory_loss_worse_than_equivalent_gain(self) -> None:
        opt = UtilityOptimizer(self._params())
        gain = opt.prospect_theory_utility(60_000, 50_000)  # +$10k
        loss = opt.prospect_theory_utility(40_000, 50_000)  # -$10k
        # Loss hurts more (loss aversion)
        assert abs(loss) > gain

    def test_expected_utility_finite(self) -> None:
        opt = UtilityOptimizer(self._params())
        outcomes = np.random.default_rng(0).normal(50_000, 10_000, 1000)
        eu = opt.calculate_expected_utility(outcomes, 50_000)
        assert np.isfinite(eu)

    def test_certainty_equivalent_less_than_mean(self) -> None:
        """Risk-averse agent's certainty equivalent < mean spending."""
        opt = UtilityOptimizer(self._params(risk_aversion=5.0))
        outcomes = np.random.default_rng(1).normal(50_000, 15_000, 500)
        ce = opt.certainty_equivalent(outcomes, 50_000)
        if ce > 0:
            assert ce < np.mean(outcomes)


# ---------------------------------------------------------------------------
# ConsumptionSmoothingModel
# ---------------------------------------------------------------------------

class TestConsumptionSmoothingModel:
    def _params(self) -> ConsumptionSmoothingParams:
        return ConsumptionSmoothingParams(
            target_annual_spending=60_000,
            inflation_rate=0.03,
            time_horizon=20,
        )

    def test_volatility_zero_for_constant_spending(self) -> None:
        model = ConsumptionSmoothingModel(self._params())
        spending = np.ones(20) * 60_000
        vol = model.calculate_consumption_volatility(spending)
        assert vol == pytest.approx(0.0, abs=1e-6)

    def test_volatility_positive_for_variable_spending(self) -> None:
        model = ConsumptionSmoothingModel(self._params())
        rng = np.random.default_rng(42)
        spending = rng.normal(60_000, 5_000, 20)
        vol = model.calculate_consumption_volatility(spending)
        assert vol > 0

    def test_consumption_score_dict_has_required_keys(self) -> None:
        model = ConsumptionSmoothingModel(self._params())
        rng = np.random.default_rng(0)
        spending_paths = np.clip(rng.normal(60_000, 5_000, (100, 20)), 10_000, None)
        score = model.calculate_consumption_score(spending_paths)
        for key in ("smoothing_score", "spending_volatility", "floor_violation_rate"):
            assert key in score

    def test_smoothing_score_between_0_and_100(self) -> None:
        model = ConsumptionSmoothingModel(self._params())
        rng = np.random.default_rng(5)
        paths = np.clip(rng.normal(60_000, 2_000, (50, 20)), 10_000, None)
        score = model.calculate_consumption_score(paths)
        assert 0 <= score["smoothing_score"] <= 100

    def test_optimal_withdrawal_within_portfolio(self) -> None:
        model = ConsumptionSmoothingModel(self._params())
        portfolio = 1_000_000
        withdrawal = model.optimal_withdrawal_for_smoothing(portfolio, 20, 60_000)
        assert 0 < withdrawal <= portfolio


# ---------------------------------------------------------------------------
# FactorModel
# ---------------------------------------------------------------------------

class TestFactorModel:
    def test_decompose_portfolio_returns_exposures(self) -> None:
        fm = FactorModel()
        allocation = {"us_equity": 0.6, "us_bond": 0.4}
        exposures = fm.decompose_portfolio(allocation)
        assert len(exposures) > 0

    def test_exposures_sorted_by_contribution_descending(self) -> None:
        fm = FactorModel()
        allocation = {"us_equity": 0.5, "intl_equity": 0.3, "us_bond": 0.2}
        exposures = fm.decompose_portfolio(allocation)
        contributions = [e.contribution for e in exposures]
        assert contributions == sorted(contributions, reverse=True)

    def test_contributions_sum_to_one(self) -> None:
        fm = FactorModel()
        allocation = {"us_equity": 0.7, "us_bond": 0.3}
        exposures = fm.decompose_portfolio(allocation)
        total = sum(e.contribution for e in exposures)
        assert total == pytest.approx(1.0, rel=1e-6)

    def test_factor_concentration_between_0_and_1(self) -> None:
        fm = FactorModel()
        allocation = {"us_equity": 1.0}
        exposures = fm.decompose_portfolio(allocation)
        conc = fm.calculate_factor_concentration(exposures)
        assert 0.0 <= conc <= 1.0

    def test_diverse_portfolio_lower_concentration(self) -> None:
        fm = FactorModel()
        concentrated = fm.decompose_portfolio({"us_equity": 1.0})
        diversified = fm.decompose_portfolio({
            "us_equity": 0.3, "intl_equity": 0.2, "us_bond": 0.2,
            "tips": 0.1, "reit": 0.1, "commodities": 0.1,
        })
        c1 = fm.calculate_factor_concentration(concentrated)
        c2 = fm.calculate_factor_concentration(diversified)
        assert c1 > c2

    def test_suggest_diversification_returns_list(self) -> None:
        fm = FactorModel()
        allocation = {"us_equity": 1.0}
        exposures = fm.decompose_portfolio(allocation)
        suggestions = fm.suggest_diversification(exposures)
        assert isinstance(suggestions, list)


# ---------------------------------------------------------------------------
# TaxAlphaTracker
# ---------------------------------------------------------------------------

class TestTaxAlphaTracker:
    def test_asset_location_value_positive(self) -> None:
        tracker = TaxAlphaTracker()
        result = tracker.record_asset_location_value(500_000, tax_rate=0.24)
        assert result.cumulative_value > 0

    def test_tax_loss_harvest_records_savings(self) -> None:
        tracker = TaxAlphaTracker()
        result = tracker.record_tax_loss_harvest(losses_harvested=20_000, tax_rate=0.22)
        assert result.cumulative_value == pytest.approx(4_400, rel=1e-3)

    def test_roth_conversion_value_positive_when_future_rate_higher(self) -> None:
        tracker = TaxAlphaTracker()
        result = tracker.record_roth_conversion_value(
            converted_amount=50_000, current_rate=0.12, future_rate=0.22, years_to_withdrawal=20
        )
        assert result.cumulative_value > 0

    def test_get_total_tax_alpha_sums_all_strategies(self) -> None:
        tracker = TaxAlphaTracker()
        tracker.record_asset_location_value(200_000, 0.22)
        tracker.record_tax_loss_harvest(10_000, 0.22)
        summary = tracker.get_total_tax_alpha()
        assert summary["total_value"] > 0
        assert "by_strategy" in summary


# ---------------------------------------------------------------------------
# InstitutionalModel
# ---------------------------------------------------------------------------

class TestInstitutionalModel:
    def test_comprehensive_analysis_returns_dict(self) -> None:
        model = InstitutionalModel(
            current_age=40,
            retirement_age=65,
            annual_income=120_000,
            target_spending=70_000,
        )
        allocation = {"us_equity": 0.6, "us_bond": 0.3, "reit": 0.1}
        result = model.get_comprehensive_analysis(500_000, allocation)
        assert "human_capital" in result
        assert "factor_analysis" in result
        assert "salary_multiplier" in result

    def test_salary_multiplier_on_track_for_well_saved(self) -> None:
        model = InstitutionalModel(
            current_age=40,
            retirement_age=65,
            annual_income=100_000,
            target_spending=60_000,
        )
        # At 40, Fidelity target is 3x salary = $300k; have $400k → on track
        result = model.get_comprehensive_analysis(400_000, {"us_equity": 1.0})
        assert result["salary_multiplier"]["on_track"] is True

    def test_salary_multiplier_off_track_for_under_saved(self) -> None:
        model = InstitutionalModel(
            current_age=40,
            retirement_age=65,
            annual_income=100_000,
            target_spending=60_000,
        )
        # At 40, Fidelity target is 3x = $300k; have $50k → off track
        result = model.get_comprehensive_analysis(50_000, {"us_equity": 1.0})
        assert result["salary_multiplier"]["on_track"] is False

    def test_recommended_equity_allocation_is_valid(self) -> None:
        model = InstitutionalModel(35, 65, 80_000, 50_000)
        result = model.get_comprehensive_analysis(200_000, {"us_equity": 0.7, "us_bond": 0.3})
        equity = result["recommended_equity_allocation"]
        assert 0.0 <= equity <= 1.0
