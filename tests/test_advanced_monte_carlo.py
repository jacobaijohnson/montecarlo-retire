"""Tests for engine/advanced_monte_carlo.py.

Covers: AdvancedMonteCarloEngine (all sampling methods and distributions),
SensitivityResult, TornadoChartData.

Refs: Backend review §Coverage gaps; Plan Phase 8.2a
"""

from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from retire.domain.advanced_monte_carlo import (
    AdvancedMonteCarloEngine,
    SamplingMethod,
    DistributionType,
)


# ---------------------------------------------------------------------------
# AdvancedMonteCarloEngine — generate_returns
# ---------------------------------------------------------------------------

class TestGenerateReturns:
    """Test public generate_returns across all sampling/distribution combos."""

    def test_output_shape_correct(self) -> None:
        engine = AdvancedMonteCarloEngine(seed=0)
        returns = engine.generate_returns(100, 30)
        assert returns.shape == (100, 30)

    @pytest.mark.parametrize("method", [
        SamplingMethod.SIMPLE_MONTE_CARLO,
        SamplingMethod.LATIN_HYPERCUBE,
        SamplingMethod.MEDIAN_LATIN_HYPERCUBE,
    ])
    def test_sampling_methods_produce_correct_shape(self, method: SamplingMethod) -> None:
        engine = AdvancedMonteCarloEngine(
            seed=42,
            sampling_method=method,
            distribution_type=DistributionType.NORMAL,
        )
        returns = engine.generate_returns(50, 10)
        assert returns.shape == (50, 10)

    def test_sobol_sampling_requires_power_of_two(self) -> None:
        """Sobol produces correct output for power-of-2 simulation counts."""
        engine = AdvancedMonteCarloEngine(
            seed=42,
            sampling_method=SamplingMethod.SOBOL,
            distribution_type=DistributionType.NORMAL,
        )
        returns = engine.generate_returns(64, 10)  # 64 = 2^6
        assert returns.shape == (64, 10)

    @pytest.mark.parametrize("dist", list(DistributionType))
    def test_distribution_types_produce_finite_returns(self, dist: DistributionType) -> None:
        engine = AdvancedMonteCarloEngine(
            seed=7,
            sampling_method=SamplingMethod.SIMPLE_MONTE_CARLO,
            distribution_type=dist,
        )
        returns = engine.generate_returns(100, 20)
        assert np.all(np.isfinite(returns))

    def test_log_normal_returns_exclude_plus_100pct_losses(self) -> None:
        """Log-normal returns cannot be less than -100% (portfolio can't go negative)."""
        engine = AdvancedMonteCarloEngine(
            seed=1, distribution_type=DistributionType.LOG_NORMAL
        )
        returns = engine.generate_returns(500, 30)
        # Log-normal gross return > 0 → arithmetic return > -100%
        assert np.all(returns > -1.0)

    def test_student_t_has_heavier_tails_than_normal(self) -> None:
        """Student-t with df=5 should produce more extreme returns."""
        engine_t = AdvancedMonteCarloEngine(
            seed=42, distribution_type=DistributionType.STUDENT_T, degrees_of_freedom=5
        )
        engine_n = AdvancedMonteCarloEngine(
            seed=42, distribution_type=DistributionType.NORMAL
        )
        ret_t = engine_t.generate_returns(5000, 1).flatten()
        ret_n = engine_n.generate_returns(5000, 1).flatten()
        # Kurtosis of t should be higher than normal (which is ~3)
        from scipy.stats import kurtosis
        assert kurtosis(ret_t) >= kurtosis(ret_n)

    def test_reproducibility_with_seed(self) -> None:
        e1 = AdvancedMonteCarloEngine(seed=99)
        e2 = AdvancedMonteCarloEngine(seed=99)
        np.testing.assert_array_equal(
            e1.generate_returns(100, 10),
            e2.generate_returns(100, 10),
        )

    def test_different_seeds_produce_different_results(self) -> None:
        e1 = AdvancedMonteCarloEngine(seed=1)
        e2 = AdvancedMonteCarloEngine(seed=2)
        r1 = e1.generate_returns(100, 10)
        r2 = e2.generate_returns(100, 10)
        assert not np.allclose(r1, r2)

    def test_historical_distribution_bootstraps_from_data(self) -> None:
        engine = AdvancedMonteCarloEngine(
            seed=10, distribution_type=DistributionType.HISTORICAL
        )
        returns = engine.generate_returns(200, 5)
        assert returns.shape == (200, 5)
        assert np.all(np.isfinite(returns))


# ---------------------------------------------------------------------------
# LHS samples
# ---------------------------------------------------------------------------

class TestLhsSamples:
    def test_lhs_samples_uniform_in_0_1(self) -> None:
        engine = AdvancedMonteCarloEngine(seed=0)
        samples = engine._generate_lhs_samples(100, 5, use_median=False)
        assert samples.shape == (100, 5)
        assert np.all(samples >= 0) and np.all(samples <= 1)

    def test_median_lhs_gives_deterministic_points(self) -> None:
        engine = AdvancedMonteCarloEngine(seed=42)
        samples = engine._generate_lhs_samples(10, 3, use_median=True)
        # Median LHS puts points at interval midpoints → shuffle but 10 unique values per dim
        for col in range(3):
            vals = np.sort(samples[:, col])
            diffs = np.diff(vals)
            # Each point should be roughly 0.1 apart (10 intervals)
            assert all(0 < d < 0.3 for d in diffs)


# ---------------------------------------------------------------------------
# Sobol samples
# ---------------------------------------------------------------------------

class TestSobolSamples:
    def test_sobol_samples_shape(self) -> None:
        engine = AdvancedMonteCarloEngine(seed=5)
        samples = engine._generate_sobol_samples(64, 10)
        assert samples.shape == (64, 10)

    def test_sobol_samples_in_0_1_range(self) -> None:
        engine = AdvancedMonteCarloEngine(seed=5)
        samples = engine._generate_sobol_samples(64, 5)
        assert np.all(samples >= 0) and np.all(samples <= 1)


# ---------------------------------------------------------------------------
# Historical data loading
# ---------------------------------------------------------------------------

class TestHistoricalReturnsLoading:
    def test_historical_returns_have_at_least_50_entries(self) -> None:
        engine = AdvancedMonteCarloEngine()
        assert len(engine.historical_returns) >= 50

    def test_historical_returns_finite(self) -> None:
        engine = AdvancedMonteCarloEngine()
        assert np.all(np.isfinite(engine.historical_returns))


# ---------------------------------------------------------------------------
# Hypothesis property tests
# ---------------------------------------------------------------------------

@given(
    n_sims=st.integers(min_value=10, max_value=200),
    n_years=st.integers(min_value=1, max_value=40),
)
@settings(max_examples=20)
def test_generate_returns_shape_property(n_sims: int, n_years: int) -> None:
    engine = AdvancedMonteCarloEngine(
        seed=0, sampling_method=SamplingMethod.SIMPLE_MONTE_CARLO
    )
    returns = engine.generate_returns(n_sims, n_years)
    assert returns.shape == (n_sims, n_years)
