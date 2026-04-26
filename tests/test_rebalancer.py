"""Tests for Rebalancer protocol and TargetWeightRebalancer + GlidePathRebalancer.

P4.2d: rebalancing concern extracted from Simulator god class.
"""

from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock

import numpy as np
import pytest

from retire.engine.rebalancing import (
    GlidePathRebalancer,
    Rebalancer,
    RebalanceConfig,
    RebalanceFrequency,
    TargetWeightRebalancer,
)
from retire.engine.simulator import Simulator, SimulationConfig
from retire.models.account import Account, AccountType
from retire.models.person import Person
from retire.models.scenario import Scenario, ReturnModel


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

N = 10  # number of simulations for tests


def _arr(value: float, n: int = N) -> np.ndarray:
    return np.full(n, value, dtype=np.float64)


def _balances(
    pretax: float, roth: float, taxable: float, hsa: float, n: int = N
) -> dict[str, np.ndarray]:
    return {
        "pretax": _arr(pretax, n),
        "roth": _arr(roth, n),
        "taxable": _arr(taxable, n),
        "hsa": _arr(hsa, n),
    }


def _make_scenario() -> Scenario:
    person = Person(
        name="Test",
        birth_date=date(1960, 1, 1),
        retirement_age=65,
        life_expectancy=90,
        ss_claiming_age=67,
        estimated_ss_benefit=2_000,
        state_of_residence="TX",
    )
    account = Account(
        name="IRA",
        account_type=AccountType.TRADITIONAL_IRA,
        owner="primary",
        balance=500_000,
    )
    return Scenario(
        name="Test",
        primary=person,
        accounts=[account],
        return_model=ReturnModel.MONTE_CARLO,
        expected_return=0.07,
        return_std_dev=0.15,
        withdrawal_rate=0.04,
    )


# ---------------------------------------------------------------------------
# Protocol satisfaction
# ---------------------------------------------------------------------------


class TestProtocolSatisfaction:
    def test_target_weight_satisfies_protocol(self):
        r = TargetWeightRebalancer(0.5, 0.3, 0.2, 0.0)
        assert isinstance(r, Rebalancer)

    def test_glide_path_satisfies_protocol(self):
        r = GlidePathRebalancer(retirement_age=65)
        assert isinstance(r, Rebalancer)

    def test_custom_impl_satisfies_protocol(self):
        class MyRebalancer:
            def rebalance(self, balances_by_type, scenario, year):
                return balances_by_type

        assert isinstance(MyRebalancer(), Rebalancer)

    def test_return_has_required_keys(self):
        r = TargetWeightRebalancer(0.5, 0.3, 0.2, 0.0)
        result = r.rebalance(_balances(500, 300, 200, 0), scenario=None, year=0)
        assert set(result.keys()) == {"pretax", "roth", "taxable", "hsa"}


# ---------------------------------------------------------------------------
# Dependency injection
# ---------------------------------------------------------------------------


class TestDependencyInjection:
    def test_default_rebalancer_constructed(self):
        """Simulator builds TargetWeightRebalancer when none injected."""
        scenario = _make_scenario()
        config = SimulationConfig(num_simulations=10, random_seed=1)
        sim = Simulator(scenario=scenario, config=config)
        assert isinstance(sim._rebalancer, Rebalancer)
        assert isinstance(sim._rebalancer, TargetWeightRebalancer)

    def test_custom_rebalancer_injected(self):
        """Simulator stores injected rebalancer without wrapping."""

        class PassthroughRebalancer:
            def rebalance(self, balances_by_type, scenario, year):
                return balances_by_type

        r = PassthroughRebalancer()
        scenario = _make_scenario()
        config = SimulationConfig(num_simulations=10, random_seed=1)
        sim = Simulator(scenario=scenario, config=config, rebalancer=r)
        assert sim._rebalancer is r


# ---------------------------------------------------------------------------
# TargetWeightRebalancer — drift correction
# ---------------------------------------------------------------------------


class TestTargetWeightRebalancer:
    def test_no_change_when_at_target(self):
        """Portfolio already at target — rebalancing should leave totals unchanged."""
        r = TargetWeightRebalancer(0.5, 0.3, 0.2, 0.0)
        bal = _balances(500, 300, 200, 0)
        result = r.rebalance(bal, scenario=None, year=0)
        total_in = bal["pretax"] + bal["roth"] + bal["taxable"] + bal["hsa"]
        total_out = (
            result["pretax"] + result["roth"] + result["taxable"] + result["hsa"]
        )
        np.testing.assert_allclose(total_out, total_in, rtol=1e-9)

    def test_total_preserved_after_drift(self):
        """Rebalancing must not create or destroy money."""
        r = TargetWeightRebalancer(0.6, 0.2, 0.2, 0.0)
        # Drift: pretax has grown to 80%
        bal = _balances(800, 100, 100, 0)
        result = r.rebalance(bal, scenario=None, year=0)
        total_in = bal["pretax"] + bal["roth"] + bal["taxable"] + bal["hsa"]
        total_out = (
            result["pretax"] + result["roth"] + result["taxable"] + result["hsa"]
        )
        np.testing.assert_allclose(total_out, total_in, rtol=1e-6)

    def test_drift_threshold_skips_small_drift(self):
        """If drift < threshold, balances should be unchanged."""
        config = RebalanceConfig(drift_threshold=0.10)
        r = TargetWeightRebalancer(0.5, 0.3, 0.2, 0.0, config=config)
        # Tiny drift: pretax at 51% vs target 50%
        bal = _balances(510, 300, 190, 0)
        result = r.rebalance(bal, scenario=None, year=0)
        # For sims within threshold, no change (rebalance_vectorized passes through)
        np.testing.assert_allclose(result["pretax"], bal["pretax"], rtol=1e-9)

    def test_pretax_moves_toward_target_on_large_drift(self):
        """Large drift → pretax should move toward target (25% correction rate)."""
        target_pretax_pct = 0.50
        r = TargetWeightRebalancer(target_pretax_pct, 0.30, 0.20, 0.0)
        # pretax at 80%, far above target
        bal = _balances(800, 100, 100, 0)
        result = r.rebalance(bal, scenario=None, year=0)
        current_pretax_pct = bal["pretax"] / (
            bal["pretax"] + bal["roth"] + bal["taxable"] + bal["hsa"]
        )
        new_pretax_pct = result["pretax"] / (
            result["pretax"] + result["roth"] + result["taxable"] + result["hsa"]
        )
        # pretax fraction should be closer to target than before
        assert abs(float(new_pretax_pct[0]) - target_pretax_pct) < abs(
            float(current_pretax_pct[0]) - target_pretax_pct
        )

    def test_zero_target_is_noop(self):
        """All-zero target percents → no rebalancing."""
        r = TargetWeightRebalancer(0.0, 0.0, 0.0, 0.0)
        bal = _balances(800, 100, 100, 0)
        result = r.rebalance(bal, scenario=None, year=0)
        assert result is bal  # exact same object returned

    def test_never_frequency_skips(self):
        config = RebalanceConfig(frequency=RebalanceFrequency.NEVER)
        r = TargetWeightRebalancer(0.5, 0.3, 0.2, 0.0, config=config)
        bal = _balances(800, 100, 100, 0)
        result = r.rebalance(bal, scenario=None, year=0)
        assert result is bal


# ---------------------------------------------------------------------------
# GlidePathRebalancer — allocation shift with age
# ---------------------------------------------------------------------------


class TestGlidePathRebalancer:
    def test_total_preserved(self):
        r = GlidePathRebalancer(retirement_age=65)
        bal = _balances(500, 300, 200, 50)
        result = r.rebalance(bal, scenario=None, year=0)
        total_in = bal["pretax"] + bal["roth"] + bal["taxable"] + bal["hsa"]
        total_out = (
            result["pretax"] + result["roth"] + result["taxable"] + result["hsa"]
        )
        np.testing.assert_allclose(total_out, total_in, rtol=1e-6)

    def test_equity_decreases_with_age(self):
        """Older retiree should have less equity than younger one."""
        bal = _balances(700, 200, 100, 0)
        r_young = GlidePathRebalancer(retirement_age=65)
        r_old = GlidePathRebalancer(retirement_age=65)
        res_young = r_young.rebalance(bal, scenario=None, year=0)  # age 65
        res_old = r_old.rebalance(bal, scenario=None, year=15)  # age 80
        equity_young = res_young["pretax"] + res_young["roth"] + res_young["taxable"]
        equity_old = res_old["pretax"] + res_old["roth"] + res_old["taxable"]
        assert float(equity_young[0]) > float(equity_old[0])

    def test_equity_fraction_within_bounds(self):
        """Equity fraction must stay within [0.20, 0.90] regardless of age."""
        for year in [0, 10, 30, 50]:
            bal = _balances(600, 300, 100, 0)
            r = GlidePathRebalancer(retirement_age=65)
            result = r.rebalance(bal, scenario=None, year=year)
            total = (
                result["pretax"] + result["roth"] + result["taxable"] + result["hsa"]
            )
            equity = result["pretax"] + result["roth"] + result["taxable"]
            equity_pct = float(equity[0]) / float(total[0])
            assert 0.20 <= equity_pct <= 0.90, f"year={year}: equity_pct={equity_pct}"

    def test_uses_scenario_retirement_age(self):
        """GlidePathRebalancer reads retirement_age from scenario if provided."""
        scenario = MagicMock()
        scenario.primary.retirement_age = 60
        bal = _balances(700, 200, 100, 0)
        r = GlidePathRebalancer(retirement_age=65)  # default will be overridden
        # At year=20 with retirement_age=60 → age 80 (should be conservative)
        result = r.rebalance(bal, scenario=scenario, year=20)
        total = result["pretax"] + result["roth"] + result["taxable"] + result["hsa"]
        equity = result["pretax"] + result["roth"] + result["taxable"]
        equity_pct = float(equity[0]) / float(total[0])
        # 110 - 80 = 30% equity, clamped to 20%
        assert equity_pct == pytest.approx(0.30, rel=0.05)

    def test_never_frequency_skips(self):
        config = RebalanceConfig(frequency=RebalanceFrequency.NEVER)
        r = GlidePathRebalancer(retirement_age=65, config=config)
        bal = _balances(700, 200, 100, 0)
        result = r.rebalance(bal, scenario=None, year=0)
        assert result is bal
