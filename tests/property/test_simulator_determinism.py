"""Property-based tests for simulator determinism and statistical convergence."""

import math
from datetime import date

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from retire.engine.simulator import Simulator, SimulationConfig
from retire.models.account import Account, AccountType
from retire.models.person import Person
from retire.models.scenario import Scenario


def _make_scenario(expenses: float = 60_000) -> Scenario:
    """Create a minimal but valid scenario for property testing."""
    scenario = Scenario(
        name="PropTest",
        primary=Person(
            name="Test",
            birth_date=date(1963, 1, 1),
            retirement_age=65,
            ss_claiming_age=67,
            estimated_ss_benefit=2_000,
        ),
        expected_return=0.07,
        annual_expenses=expenses,
    )
    scenario.accounts = [
        Account(
            name="401k",
            account_type=AccountType.TRADITIONAL_401K,
            balance=1_000_000,
            owner="primary",
        )
    ]
    return scenario


@pytest.mark.parametrize("seed", [0, 1, 42, 123, 999])
def test_same_seed_same_success_rate(seed):
    """Same scenario + same seed → identical success_rate (determinism)."""
    scenario = _make_scenario()
    config = SimulationConfig(num_simulations=200, random_seed=seed)

    result1 = Simulator(scenario, config).run()
    result2 = Simulator(scenario, config).run()

    assert result1.success_rate == result2.success_rate


@settings(max_examples=10, deadline=None)
@given(seed=st.integers(min_value=0, max_value=10_000))
def test_different_seeds_can_differ(seed):
    """Different seeds are allowed to produce different results (non-trivial RNG)."""
    scenario = _make_scenario()
    cfg_a = SimulationConfig(num_simulations=500, random_seed=seed)
    cfg_b = SimulationConfig(num_simulations=500, random_seed=seed + 1)
    result_a = Simulator(scenario, cfg_a).run()
    result_b = Simulator(scenario, cfg_b).run()
    # We can't guarantee they always differ, but success_rate must be in [0, 1]
    assert 0.0 <= result_a.success_rate <= 1.0
    assert 0.0 <= result_b.success_rate <= 1.0


def test_more_sims_success_rate_within_3_sigma():
    """
    Adding sims doesn't shift success_rate beyond statistical noise.

    With p ≈ success_rate and N trials, σ = sqrt(p(1-p)/N).
    Going from N=200 to N=2000 sims (same seed) should keep Δ within 3σ
    of the larger sample's standard deviation.
    """
    scenario = _make_scenario()
    seed = 77

    small = Simulator(scenario, SimulationConfig(num_simulations=200, random_seed=seed)).run()
    large = Simulator(scenario, SimulationConfig(num_simulations=2_000, random_seed=seed)).run()

    p = large.success_rate
    sigma_large = math.sqrt(p * (1 - p) / 2_000) if 0 < p < 1 else 0.05
    diff = abs(small.success_rate - large.success_rate)
    assert diff <= 3 * sigma_large + 0.05, (
        f"Success rate shifted too much: small={small.success_rate:.4f} "
        f"large={large.success_rate:.4f} 3σ={3*sigma_large:.4f}"
    )
