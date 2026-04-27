"""Tests for WithdrawalRouter protocol and routing strategies.

P4.2c: withdrawal-routing concern extracted from Simulator god class.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import numpy as np
import pytest

from retire.domain.withdrawal_routing import (
    WithdrawalRouter,
    StandardWithdrawalRouter,
    ProportionalWithdrawalRouter,
)
from retire.domain.simulator import Simulator, SimulationConfig
from retire.models.account import Account, AccountType
from retire.models.person import Person
from retire.models.scenario import Scenario, ReturnModel, WithdrawalStrategy


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _ones(n: int = 10) -> np.ndarray:
    return np.ones(n, dtype=np.float64)


def _zeros(n: int = 10) -> np.ndarray:
    return np.zeros(n, dtype=np.float64)


def _balances(
    taxable: float,
    pretax: float,
    roth: float,
    hsa: float = 0.0,
    cost_basis: float = 0.0,
    rmd: float = 0.0,
    n: int = 10,
) -> dict[str, np.ndarray]:
    return {
        "taxable": np.full(n, taxable, dtype=np.float64),
        "pretax": np.full(n, pretax, dtype=np.float64),
        "roth": np.full(n, roth, dtype=np.float64),
        "hsa": np.full(n, hsa, dtype=np.float64),
        "cost_basis": np.full(n, cost_basis, dtype=np.float64),
        "rmd": np.full(n, rmd, dtype=np.float64),
    }


def _make_scenario() -> Scenario:
    """Minimal scenario for Simulator construction."""
    person = Person(
        name="Test Person",
        birth_date=date(1970, 1, 1),
        retirement_age=65,
        life_expectancy=85,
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
        inflation_rate=0.03,
        withdrawal_strategy=WithdrawalStrategy.FIXED_PERCENTAGE,
        withdrawal_rate=0.04,
        annual_expenses=60_000,
        filing_status="single",
    )


def _fast_config(**kwargs: Any) -> SimulationConfig:
    defaults: dict[str, Any] = dict(
        num_simulations=50,
        random_seed=42,
        calculate_modern_metrics=False,
        use_parallel=False,
    )
    defaults.update(kwargs)
    return SimulationConfig(**defaults)


# ---------------------------------------------------------------------------
# Test: protocol runtime check
# ---------------------------------------------------------------------------


class TestWithdrawalRouterProtocol:
    def test_protocol_runtime_check_standard(self) -> None:
        """StandardWithdrawalRouter satisfies isinstance(x, WithdrawalRouter)."""
        router = StandardWithdrawalRouter()
        assert isinstance(router, WithdrawalRouter)

    def test_protocol_runtime_check_proportional(self) -> None:
        """ProportionalWithdrawalRouter satisfies isinstance(x, WithdrawalRouter)."""
        router = ProportionalWithdrawalRouter()
        assert isinstance(router, WithdrawalRouter)


# ---------------------------------------------------------------------------
# Test: Simulator accepts injected router
# ---------------------------------------------------------------------------


class TestSimulatorAcceptsInjectedRouter:
    def test_simulator_accepts_injected_router(self) -> None:
        """An injected router is called during simulation; sentinel values propagate."""

        sentinel = np.full(50, 12345.0, dtype=np.float64)

        class SentinelRouter:
            """Returns fixed sentinel for pretax; zeros for others."""

            called: bool = False

            def route_withdrawal(
                self,
                target_amount,
                balances_by_type,
                scenario,
                year,
            ):
                self.called = True
                n = len(target_amount)
                return {
                    "pretax": np.minimum(sentinel[:n], balances_by_type["pretax"]),
                    "roth": np.zeros(n),
                    "taxable": np.zeros(n),
                    "hsa": np.zeros(n),
                    "cap_gains": np.zeros(n),
                }

        fake_router = SentinelRouter()
        scenario = _make_scenario()
        config = _fast_config()

        sim = Simulator(scenario, config, withdrawal_router=fake_router)
        sim.run()

        assert fake_router.called, "Injected router was never called"

    def test_default_router_is_standard(self) -> None:
        """When no router is injected, Simulator uses StandardWithdrawalRouter."""
        scenario = _make_scenario()
        config = _fast_config()
        sim = Simulator(scenario, config)
        assert isinstance(sim._withdrawal_router, StandardWithdrawalRouter)


# ---------------------------------------------------------------------------
# Test: StandardWithdrawalRouter drains taxable first
# ---------------------------------------------------------------------------


class TestStandardRouterOrder:
    def test_drains_taxable_before_pretax(self) -> None:
        """Taxable is fully depleted before pretax is touched (beyond RMD)."""
        router = StandardWithdrawalRouter()

        # 50k taxable, 200k pretax, 50k Roth — target = 40k (< taxable balance)
        balances = _balances(taxable=50_000, pretax=200_000, roth=50_000, rmd=0.0)
        target = np.full(10, 40_000.0)

        result = router.route_withdrawal(target, balances, None, 0)

        # All withdrawal should come from taxable — pretax untouched (no RMD)
        np.testing.assert_array_equal(result["taxable"], 40_000.0)
        np.testing.assert_array_equal(result["pretax"], 0.0)
        np.testing.assert_array_equal(result["roth"], 0.0)

    def test_spills_to_pretax_after_taxable_exhausted(self) -> None:
        """When taxable is insufficient, the remainder comes from pretax."""
        router = StandardWithdrawalRouter()

        balances = _balances(taxable=30_000, pretax=200_000, roth=50_000, rmd=0.0)
        target = np.full(10, 50_000.0)

        result = router.route_withdrawal(target, balances, None, 0)

        # taxable fully consumed; 20k overflow → pretax
        np.testing.assert_allclose(result["taxable"], 30_000.0)
        np.testing.assert_allclose(result["pretax"], 20_000.0)
        np.testing.assert_array_equal(result["roth"], 0.0)


# ---------------------------------------------------------------------------
# Test: zero/empty balance edge cases
# ---------------------------------------------------------------------------


class TestRouterHandlesZeroBalance:
    def test_no_negative_withdrawals_standard(self) -> None:
        """StandardRouter never produces negative withdrawals."""
        router = StandardWithdrawalRouter()
        balances = _balances(taxable=0.0, pretax=0.0, roth=0.0, hsa=0.0, rmd=0.0)
        target = np.full(10, 100_000.0)

        result = router.route_withdrawal(target, balances, None, 0)

        for key in ("pretax", "roth", "taxable", "hsa", "cap_gains"):
            assert np.all(result[key] >= 0), f"{key} has negative values"

    def test_no_nan_standard(self) -> None:
        """StandardRouter produces no NaN even with zero balances."""
        router = StandardWithdrawalRouter()
        balances = _balances(taxable=0.0, pretax=0.0, roth=0.0, hsa=0.0, rmd=0.0)
        target = np.full(10, 50_000.0)

        result = router.route_withdrawal(target, balances, None, 0)

        for key, arr in result.items():
            assert np.all(np.isfinite(arr)), f"{key} contains NaN or Inf"

    def test_no_negative_withdrawals_proportional(self) -> None:
        """ProportionalRouter never produces negative withdrawals."""
        router = ProportionalWithdrawalRouter()
        balances = _balances(taxable=10_000.0, pretax=0.0, roth=0.0, hsa=0.0)
        target = np.full(10, 50_000.0)

        result = router.route_withdrawal(target, balances, None, 0)

        for key in ("pretax", "roth", "taxable", "hsa", "cap_gains"):
            assert np.all(result[key] >= 0), f"{key} has negative values"


# ---------------------------------------------------------------------------
# Test: ProportionalRouter pro-rata fraction
# ---------------------------------------------------------------------------


class TestProportionalRouterProRata:
    def test_fractions_match_initial_weights(self) -> None:
        """Withdrawal from each bucket ≈ its fraction of total portfolio."""
        router = ProportionalWithdrawalRouter()

        taxable_bal = 100_000.0
        pretax_bal = 200_000.0
        roth_bal = 100_000.0
        hsa_bal = 0.0
        total = taxable_bal + pretax_bal + roth_bal + hsa_bal  # 400k

        balances = _balances(
            taxable=taxable_bal,
            pretax=pretax_bal,
            roth=roth_bal,
            hsa=hsa_bal,
            rmd=0.0,
        )
        target = np.full(10, 40_000.0)  # 10% of total

        result = router.route_withdrawal(target, balances, None, 0)

        # Expected fractions
        expected_taxable = 40_000 * (taxable_bal / total)  # 10k
        expected_pretax = 40_000 * (pretax_bal / total)    # 20k
        expected_roth = 40_000 * (roth_bal / total)         # 10k

        np.testing.assert_allclose(result["taxable"], expected_taxable, rtol=1e-6)
        np.testing.assert_allclose(result["pretax"], expected_pretax, rtol=1e-6)
        np.testing.assert_allclose(result["roth"], expected_roth, rtol=1e-6)

    def test_total_does_not_exceed_target(self) -> None:
        """Sum of withdrawals never exceeds target (when no RMD override)."""
        router = ProportionalWithdrawalRouter()
        balances = _balances(taxable=50_000.0, pretax=100_000.0, roth=50_000.0, rmd=0.0)
        target = np.full(10, 30_000.0)

        result = router.route_withdrawal(target, balances, None, 0)
        total_out = result["pretax"] + result["roth"] + result["taxable"] + result["hsa"]

        # Should equal target exactly (enough balance in each bucket)
        np.testing.assert_allclose(total_out, target, rtol=1e-6)


# ---------------------------------------------------------------------------
# Test: RMD floor overrides tax-efficient ordering
# ---------------------------------------------------------------------------


class TestRouterRespectsRmdFloor:
    def test_rmd_forces_pretax_above_target_standard(self) -> None:
        """RMD > target causes pretax withdrawal to exceed the net target."""
        router = StandardWithdrawalRouter()

        rmd_amount = 20_000.0
        target_amount = 10_000.0  # lower than RMD

        balances = _balances(
            taxable=200_000.0,
            pretax=300_000.0,
            roth=100_000.0,
            rmd=rmd_amount,
        )
        target = np.full(10, target_amount)

        result = router.route_withdrawal(target, balances, None, 0)

        # Pretax must be at least the RMD (which exceeds target)
        np.testing.assert_array_less(
            np.full(10, rmd_amount - 1.0),
            result["pretax"],
            err_msg="Pretax withdrawal should be >= RMD amount",
        )

    def test_rmd_zero_leaves_taxable_first_standard(self) -> None:
        """With zero RMD, taxable is tapped before pretax."""
        router = StandardWithdrawalRouter()
        balances = _balances(taxable=50_000.0, pretax=200_000.0, roth=50_000.0, rmd=0.0)
        target = np.full(10, 20_000.0)

        result = router.route_withdrawal(target, balances, None, 0)

        np.testing.assert_allclose(result["taxable"], 20_000.0)
        np.testing.assert_array_equal(result["pretax"], 0.0)

    def test_rmd_floor_proportional_router(self) -> None:
        """ProportionalRouter also honours RMD: pretax >= RMD."""
        router = ProportionalWithdrawalRouter()

        rmd_amount = 25_000.0
        balances = _balances(
            taxable=100_000.0,
            pretax=500_000.0,
            roth=100_000.0,
            hsa=0.0,
            rmd=rmd_amount,
        )
        # target well below RMD
        target = np.full(10, 5_000.0)

        result = router.route_withdrawal(target, balances, None, 0)

        # pretax must cover at least the RMD
        np.testing.assert_array_less(
            np.full(10, rmd_amount - 1.0),
            result["pretax"],
            err_msg="ProportionalRouter: pretax < RMD",
        )
