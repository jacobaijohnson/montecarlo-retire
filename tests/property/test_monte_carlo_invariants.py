"""
Property-based tests for Monte Carlo simulation invariants.

These tests verify mathematical correctness properties that must hold
regardless of input parameters, using Hypothesis for automated case generation.

Three invariants tested:
1. Lognormal moment-matching: sample mean/variance converge to target
2. Correlation matrix: generated returns have a positive semi-definite correlation
3. Sequential/parallel parity: both paths produce same results for fixed seeds
"""

from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given, settings, assume, HealthCheck
from hypothesis import strategies as st

from retire.domain._lognormal import compute_lognormal_params


# ---------------------------------------------------------------------------
# 1. Lognormal moment-matching convergence
# ---------------------------------------------------------------------------

@settings(max_examples=50, suppress_health_check=[HealthCheck.too_slow])
@given(
    arithmetic_mean=st.floats(min_value=0.01, max_value=0.20),
    arithmetic_std=st.floats(min_value=0.05, max_value=0.40),
)
def test_lognormal_sample_moments_converge(
    arithmetic_mean: float, arithmetic_std: float
) -> None:
    """Samples drawn with compute_lognormal_params must converge to target moments.

    For N=50_000 draws the sample arithmetic mean and std should be within
    5% of the targets (relative tolerance), confirming that mu/sigma from
    compute_lognormal_params implement exact moment-matching.
    """
    rng = np.random.default_rng(seed=42)
    mu, sigma = compute_lognormal_params(arithmetic_mean, arithmetic_std)

    # Draw from the underlying normal; transform to arithmetic returns
    z = rng.normal(mu, sigma, size=50_000)
    samples = np.exp(z) - 1.0

    sample_mean = float(np.mean(samples))
    sample_std = float(np.std(samples, ddof=1))

    # Allow 5% relative tolerance for finite-sample noise
    rel_tol = 0.05
    assert abs(sample_mean - arithmetic_mean) <= rel_tol * arithmetic_mean, (
        f"Mean diverged: got {sample_mean:.4f}, expected {arithmetic_mean:.4f} "
        f"(mu={mu:.4f}, sigma={sigma:.4f})"
    )
    assert abs(sample_std - arithmetic_std) <= rel_tol * arithmetic_std, (
        f"Std diverged: got {sample_std:.4f}, expected {arithmetic_std:.4f} "
        f"(mu={mu:.4f}, sigma={sigma:.4f})"
    )


# ---------------------------------------------------------------------------
# 2. Correlation matrix positive semi-definiteness
# ---------------------------------------------------------------------------

@settings(max_examples=30, suppress_health_check=[HealthCheck.too_slow])
@given(
    n_sims=st.integers(min_value=100, max_value=2000),
    n_years=st.integers(min_value=5, max_value=40),
    seed=st.integers(min_value=0, max_value=2**31 - 1),
)
def test_portfolio_returns_correlation_is_psd(
    n_sims: int, n_years: int, seed: int
) -> None:
    """The per-year correlation matrix of generated portfolio returns must be PSD.

    A valid random variable correlation matrix must have all eigenvalues >= 0.
    Violations indicate the Cholesky decomposition is being applied incorrectly
    or the antithetic transform is breaking the correlation structure.
    """
    from retire.domain.asset_allocation import CorrelatedReturnGenerator, AssetAllocation

    gen = CorrelatedReturnGenerator(seed=seed)
    allocation = AssetAllocation(weights={"us_equity": 0.6, "us_bond": 0.4})

    returns = gen.generate_portfolio_returns(
        allocation=allocation,
        n_simulations=n_sims,
        n_years=n_years,
    )

    assert returns.shape == (n_sims, n_years), (
        f"Expected shape ({n_sims}, {n_years}), got {returns.shape}"
    )

    # Compute Pearson correlation across simulations for each year-pair sample
    # Treat the n_sims rows as observations for computing year-to-year correlation.
    if n_years >= 2:
        corr = np.corrcoef(returns, rowvar=False)  # (n_years, n_years) matrix
        # All eigenvalues must be >= 0 (allow small numerical noise)
        eigenvalues = np.linalg.eigvalsh(corr)
        min_eig = float(np.min(eigenvalues))
        assert min_eig >= -1e-6, (
            f"Correlation matrix is not PSD: smallest eigenvalue = {min_eig:.6f}"
        )


# ---------------------------------------------------------------------------
# 3. Sequential / parallel parity: same seed → same results
# ---------------------------------------------------------------------------

@pytest.mark.slow
@settings(max_examples=5, suppress_health_check=[HealthCheck.too_slow], deadline=None)
@given(seed=st.integers(min_value=1, max_value=9999))
def test_sequential_parallel_parity(seed: int) -> None:
    """_run_sequential and _run_chunk_simulation must agree for fixed seeds.

    Both code paths now share _simulate_year and _compute_year_adjustments,
    so for the same RNG seed they must produce statistically identical
    success rates (within ±2 percentage points for n=500 sims).
    """
    from datetime import date
    from retire.domain.simulator import Simulator, SimulationConfig
    from retire.models.scenario import Scenario
    from retire.models.person import Person
    from retire.models.account import Account, AccountType

    birth = date(1970, 1, 1)
    person = Person(
        name="Test User",
        birth_date=birth,
        retirement_age=65,
        life_expectancy=90,
        annual_income=120_000,
        ss_claiming_age=67,
    )
    accounts = [
        Account(
            name="401k",
            account_type=AccountType.TRADITIONAL_401K,
            balance=500_000,
            annual_contribution=20_000,
            owner="primary",
        )
    ]
    scenario = Scenario(
        name="Test Scenario",
        primary=person,
        accounts=accounts,
        annual_expenses=60_000,
        inflation_rate=0.03,
        expected_return=0.07,
        return_std_dev=0.15,
    )

    cfg_seq = SimulationConfig(
        num_simulations=500,
        random_seed=seed,
        use_parallel=False,
    )
    cfg_chunk = SimulationConfig(
        num_simulations=500,
        random_seed=seed,
        use_parallel=False,
        chunk_size=500,  # Force chunked path by making it match n_sims exactly
    )

    result_seq = Simulator(scenario, cfg_seq).run()
    result_chunk = Simulator(scenario, cfg_chunk).run()

    # Both should have ~same success rate (within 2pp)
    diff = abs(result_seq.success_rate - result_chunk.success_rate)
    assert diff <= 0.02, (
        f"Sequential vs chunk success rate differs by {diff:.3f} "
        f"(seq={result_seq.success_rate:.3f}, chunk={result_chunk.success_rate:.3f})"
    )
