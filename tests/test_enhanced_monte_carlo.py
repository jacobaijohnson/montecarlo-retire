"""Tests for engine/enhanced_monte_carlo.py.

Targets the public entry points actually used by simulator.py:
- AntitheticVariates
- ControlVariates

These cover Tier 1 variance reduction — the most used code paths.

Refs: Backend review §Coverage gaps; Plan Phase 8.2a
"""

from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from retire.domain.enhanced_monte_carlo import (
    AntitheticVariates,
    ControlVariates,
    VarianceReductionStats,
    VarianceReductionMethod,
    DistributionMixture,
)


# ---------------------------------------------------------------------------
# AntitheticVariates
# ---------------------------------------------------------------------------

class TestAntitheticVariates:
    def test_generate_pairs_shape(self) -> None:
        av = AntitheticVariates(seed=0)
        orig, anti = av.generate_pairs(100, 30)
        assert orig.shape == (100, 30)
        assert anti.shape == (100, 30)

    def test_antithetic_pairs_are_symmetric_around_mean(self) -> None:
        """For standard normals: antithetic = -z → (z + -z)/2 = 0."""
        av = AntitheticVariates(seed=42)
        orig, anti = av.generate_pairs(1000, 1, mean=0.0, std=1.0)
        pairwise_mean = (orig + anti) / 2
        np.testing.assert_allclose(pairwise_mean, 0.0, atol=1e-12)

    def test_generate_combined_doubles_sample_count(self) -> None:
        av = AntitheticVariates(seed=1)
        combined = av.generate_combined(n_simulations=200, n_years=10)
        assert combined.shape == (200, 10)

    def test_generate_combined_finite_values(self) -> None:
        av = AntitheticVariates(seed=7)
        combined = av.generate_combined(1000, 30, mean=0.07, std=0.15)
        assert np.all(np.isfinite(combined))

    def test_apply_to_returns_preserves_shape(self) -> None:
        av = AntitheticVariates(seed=3)
        base_returns = np.random.default_rng(3).normal(0.07, 0.15, (500, 30))
        orig, anti = av.apply_to_returns(base_returns, mean_return=0.07)
        assert orig.shape == anti.shape == base_returns.shape

    def test_apply_to_returns_sum_equals_twice_mean(self) -> None:
        """Antithetic: orig + anti = 2 * mean_return element-wise."""
        av = AntitheticVariates(seed=9)
        mean_return = 0.07
        base = np.array([[0.05, 0.10], [0.15, -0.05]])
        _, anti = av.apply_to_returns(base, mean_return)
        np.testing.assert_allclose(base + anti, 2 * mean_return, atol=1e-12)

    def test_compute_antithetic_estimate_reduces_variance(self) -> None:
        """Antithetic estimator should have lower variance than raw samples."""
        rng = np.random.default_rng(0)
        n = 2000
        z = rng.standard_normal(n)
        results_original = np.exp(0.07 + 0.15 * z)
        results_antithetic = np.exp(0.07 - 0.15 * z)

        estimate, stats = AntitheticVariates.compute_antithetic_estimate(
            results_original, results_antithetic
        )
        assert isinstance(stats, VarianceReductionStats)
        assert stats.reduced_variance < stats.raw_variance

    def test_variance_reduction_stats_fields(self) -> None:
        rng = np.random.default_rng(5)
        orig = rng.normal(100, 20, 500)
        anti = rng.normal(100, 20, 500)
        _, stats = AntitheticVariates.compute_antithetic_estimate(orig, anti)
        assert stats.raw_variance >= 0
        assert stats.reduced_variance >= 0
        assert stats.effective_sample_size > 0
        assert stats.method == "antithetic_variates"

    def test_reproducibility_with_seed(self) -> None:
        av1 = AntitheticVariates(seed=77)
        av2 = AntitheticVariates(seed=77)
        r1, _ = av1.generate_pairs(100, 10)
        r2, _ = av2.generate_pairs(100, 10)
        np.testing.assert_array_equal(r1, r2)

    def test_zero_variance_input_handled_gracefully(self) -> None:
        """When raw_variance is 0, efficiency_gain should default to 1."""
        orig = np.ones(100)
        anti = np.ones(100)
        _, stats = AntitheticVariates.compute_antithetic_estimate(orig, anti)
        assert stats.efficiency_gain == pytest.approx(1.0, rel=1e-6)

    @given(
        n_sims=st.integers(min_value=2, max_value=200),
        n_years=st.integers(min_value=1, max_value=30),
    )
    @settings(max_examples=20)
    def test_combined_shape_property(self, n_sims: int, n_years: int) -> None:
        # n_sims must be even for generate_combined (uses n_sims//2)
        n = n_sims if n_sims % 2 == 0 else n_sims + 1
        av = AntitheticVariates(seed=0)
        combined = av.generate_combined(n, n_years)
        assert combined.shape == (n, n_years)


# ---------------------------------------------------------------------------
# ControlVariates
# ---------------------------------------------------------------------------

class TestControlVariates:
    def test_compute_optimal_beta_is_finite(self) -> None:
        rng = np.random.default_rng(0)
        estimates = rng.normal(100, 10, 500)
        controls = estimates * 0.8 + rng.normal(0, 5, 500)
        beta = ControlVariates.compute_optimal_beta(estimates, controls)
        assert np.isfinite(beta)

    def test_apply_control_variate_returns_stats(self) -> None:
        rng = np.random.default_rng(1)
        estimates = rng.normal(50_000, 5_000, 1000)
        controls = estimates * 0.9 + rng.normal(0, 1000, 1000)
        expected_control = np.mean(controls)
        estimate, stats = ControlVariates.apply_control_variate(
            estimates, controls, expected_control
        )
        assert isinstance(stats, VarianceReductionStats)
        assert np.isfinite(estimate)

    def test_control_variate_reduces_variance_for_correlated_control(self) -> None:
        """Highly correlated control should reduce variance."""
        rng = np.random.default_rng(42)
        z = rng.standard_normal(2000)
        estimates = 50_000 + 5_000 * z  # True estimates
        controls = 50_000 + 4_500 * z + rng.normal(0, 100, 2000)  # Correlated control
        expected_control = 50_000.0

        _, stats = ControlVariates.apply_control_variate(estimates, controls, expected_control)
        # High correlation → significant variance reduction
        if stats.raw_variance > 0:
            assert stats.variance_reduction_percent > 0

    def test_zero_variance_control_uses_raw_estimate(self) -> None:
        """If control has zero variance, beta=0 and estimate is unchanged."""
        estimates = np.array([100.0, 110.0, 90.0])
        controls = np.ones(3) * 50.0  # Zero variance
        estimate, stats = ControlVariates.apply_control_variate(estimates, controls, 50.0)
        # With zero variance control, beta=0, estimate = mean(estimates)
        assert estimate == pytest.approx(np.mean(estimates), rel=1e-6)


# ---------------------------------------------------------------------------
# Enums are defined and accessible
# ---------------------------------------------------------------------------

class TestEnums:
    def test_variance_reduction_method_values(self) -> None:
        assert VarianceReductionMethod.ANTITHETIC.value == "antithetic"
        assert VarianceReductionMethod.NONE.value == "none"

    def test_distribution_mixture_values(self) -> None:
        assert DistributionMixture.PURE_NORMAL.value == "pure_normal"
        assert DistributionMixture.NORMAL_T_MIXTURE.value == "normal_t_mixture"
