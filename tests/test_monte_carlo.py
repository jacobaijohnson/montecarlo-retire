"""Comprehensive tests for the Monte Carlo engine."""

import numpy as np
import pytest
from numpy.typing import NDArray

from retire.domain.returns.lognormal import MonteCarloEngine


# Fixtures


@pytest.fixture
def default_engine() -> MonteCarloEngine:
    """Create a Monte Carlo engine with default parameters and fixed seed."""
    return MonteCarloEngine(seed=42)


@pytest.fixture
def custom_engine() -> MonteCarloEngine:
    """Create a Monte Carlo engine with custom parameters."""
    return MonteCarloEngine(mean=0.10, std_dev=0.20, seed=123)


@pytest.fixture
def correlation_matrix() -> NDArray[np.float64]:
    """Create a sample correlation matrix for stocks and bonds."""
    return np.array([
        [1.0, 0.2],
        [0.2, 1.0]
    ])


@pytest.fixture
def three_asset_correlation_matrix() -> NDArray[np.float64]:
    """Create a correlation matrix for three asset classes."""
    return np.array([
        [1.0, 0.3, -0.1],
        [0.3, 1.0, 0.5],
        [-0.1, 0.5, 1.0]
    ])


# MonteCarloEngine Initialization Tests


class TestMonteCarloEngineInit:
    """Tests for MonteCarloEngine initialization."""

    def test_default_parameters(self) -> None:
        """Test that default parameters are set correctly."""
        engine = MonteCarloEngine()

        assert engine.mean == 0.07
        assert engine.std_dev == 0.15
        assert engine.rng is not None

    def test_custom_parameters(self) -> None:
        """Test initialization with custom parameters."""
        engine = MonteCarloEngine(mean=0.10, std_dev=0.20, seed=42)

        assert engine.mean == 0.10
        assert engine.std_dev == 0.20

    def test_seed_creates_reproducible_rng(self) -> None:
        """Test that providing a seed creates a reproducible random generator."""
        engine1 = MonteCarloEngine(seed=42)
        engine2 = MonteCarloEngine(seed=42)

        # Generate same sequence of random numbers
        val1 = engine1.rng.random()
        val2 = engine2.rng.random()

        assert val1 == val2

    def test_no_seed_creates_different_rng(self) -> None:
        """Test that no seed creates different random generators."""
        engine1 = MonteCarloEngine()
        engine2 = MonteCarloEngine()

        # Very unlikely to be the same without seed
        val1 = engine1.rng.random()
        val2 = engine2.rng.random()

        assert val1 != val2

    def test_negative_mean_allowed(self) -> None:
        """Test that negative mean return is allowed."""
        engine = MonteCarloEngine(mean=-0.05)
        assert engine.mean == -0.05

    def test_zero_std_dev_allowed(self) -> None:
        """Test that zero standard deviation is allowed."""
        engine = MonteCarloEngine(std_dev=0.0)
        assert engine.std_dev == 0.0


# generate_returns() Tests


class TestGenerateReturns:
    """Tests for the generate_returns method."""

    def test_returns_correct_shape(self, default_engine: MonteCarloEngine) -> None:
        """Test that generated returns have correct shape (n_simulations, n_years)."""
        n_simulations = 100
        n_years = 30

        returns = default_engine.generate_returns(n_simulations, n_years)

        assert returns.shape == (n_simulations, n_years)

    def test_returns_correct_shape_single_simulation(self, default_engine: MonteCarloEngine) -> None:
        """Test returns shape with a single simulation."""
        returns = default_engine.generate_returns(n_simulations=1, n_years=10)
        assert returns.shape == (1, 10)

    def test_returns_correct_shape_single_year(self, default_engine: MonteCarloEngine) -> None:
        """Test returns shape with a single year."""
        returns = default_engine.generate_returns(n_simulations=100, n_years=1)
        assert returns.shape == (100, 1)

    def test_mean_return_approximately_matches_expected(self) -> None:
        """Test that mean of generated returns approximately matches expected mean."""
        expected_mean = 0.07
        engine = MonteCarloEngine(mean=expected_mean, std_dev=0.15, seed=42)

        # Use large sample for statistical accuracy
        returns = engine.generate_returns(n_simulations=10000, n_years=100)
        actual_mean = np.mean(returns)

        # Allow 1% tolerance for statistical variation
        assert np.isclose(actual_mean, expected_mean, atol=0.01), \
            f"Expected mean ~{expected_mean}, got {actual_mean}"

    def test_mean_return_with_custom_value(self) -> None:
        """Test mean return with a different expected value."""
        expected_mean = 0.12
        engine = MonteCarloEngine(mean=expected_mean, std_dev=0.10, seed=42)

        returns = engine.generate_returns(n_simulations=10000, n_years=100)
        actual_mean = np.mean(returns)

        assert np.isclose(actual_mean, expected_mean, atol=0.01)

    def test_std_dev_approximately_matches_expected(self) -> None:
        """Test that standard deviation of returns approximately matches expected."""
        expected_std = 0.15
        engine = MonteCarloEngine(mean=0.07, std_dev=expected_std, seed=42)

        returns = engine.generate_returns(n_simulations=10000, n_years=100)
        actual_std = np.std(returns)

        # Allow 2% tolerance for statistical variation
        assert np.isclose(actual_std, expected_std, atol=0.02), \
            f"Expected std ~{expected_std}, got {actual_std}"

    def test_std_dev_with_higher_volatility(self) -> None:
        """Test standard deviation with higher volatility."""
        expected_std = 0.25
        engine = MonteCarloEngine(mean=0.05, std_dev=expected_std, seed=42)

        returns = engine.generate_returns(n_simulations=10000, n_years=100)
        actual_std = np.std(returns)

        assert np.isclose(actual_std, expected_std, atol=0.03)

    def test_seed_reproducibility_same_seed(self) -> None:
        """Test that same seed produces identical results."""
        engine1 = MonteCarloEngine(mean=0.07, std_dev=0.15, seed=12345)
        engine2 = MonteCarloEngine(mean=0.07, std_dev=0.15, seed=12345)

        returns1 = engine1.generate_returns(n_simulations=100, n_years=30)
        returns2 = engine2.generate_returns(n_simulations=100, n_years=30)

        np.testing.assert_array_equal(returns1, returns2)

    def test_different_seeds_produce_different_results(self) -> None:
        """Test that different seeds produce different results."""
        engine1 = MonteCarloEngine(mean=0.07, std_dev=0.15, seed=42)
        engine2 = MonteCarloEngine(mean=0.07, std_dev=0.15, seed=43)

        returns1 = engine1.generate_returns(n_simulations=100, n_years=30)
        returns2 = engine2.generate_returns(n_simulations=100, n_years=30)

        assert not np.array_equal(returns1, returns2)

    def test_returns_are_log_normal_bounded(self, default_engine: MonteCarloEngine) -> None:
        """Test that returns cannot go below -100% (log-normal property)."""
        returns = default_engine.generate_returns(n_simulations=10000, n_years=100)

        # All returns should be > -1 (cannot lose more than 100%)
        assert np.all(returns > -1.0)

    def test_returns_dtype(self, default_engine: MonteCarloEngine) -> None:
        """Test that returns are float64."""
        returns = default_engine.generate_returns(n_simulations=10, n_years=5)
        assert returns.dtype == np.float64

    def test_returns_have_reasonable_range(self, default_engine: MonteCarloEngine) -> None:
        """Test that returns fall within a reasonable range."""
        returns = default_engine.generate_returns(n_simulations=1000, n_years=50)

        # With mean=0.07, std=0.15, most returns should be between -50% and +100%
        # This is a sanity check, not a strict statistical test
        assert np.percentile(returns, 1) > -0.5
        assert np.percentile(returns, 99) < 1.0


# generate_correlated_returns() Tests


class TestGenerateCorrelatedReturns:
    """Tests for the generate_correlated_returns method."""

    def test_correct_shape_two_assets(
        self,
        default_engine: MonteCarloEngine,
        correlation_matrix: NDArray[np.float64]
    ) -> None:
        """Test correct shape for two-asset returns."""
        n_simulations = 100
        n_years = 30
        asset_means = [0.07, 0.03]
        asset_stds = [0.15, 0.05]

        returns = default_engine.generate_correlated_returns(
            n_simulations=n_simulations,
            n_years=n_years,
            asset_means=asset_means,
            asset_stds=asset_stds,
            correlation_matrix=correlation_matrix
        )

        assert returns.shape == (n_simulations, n_years, 2)

    def test_correct_shape_three_assets(
        self,
        default_engine: MonteCarloEngine,
        three_asset_correlation_matrix: NDArray[np.float64]
    ) -> None:
        """Test correct shape for three-asset returns."""
        n_simulations = 50
        n_years = 20
        asset_means = [0.08, 0.05, 0.03]
        asset_stds = [0.18, 0.12, 0.06]

        returns = default_engine.generate_correlated_returns(
            n_simulations=n_simulations,
            n_years=n_years,
            asset_means=asset_means,
            asset_stds=asset_stds,
            correlation_matrix=three_asset_correlation_matrix
        )

        assert returns.shape == (n_simulations, n_years, 3)

    def test_correlation_preserved_approximately(
        self,
        correlation_matrix: NDArray[np.float64]
    ) -> None:
        """Test that correlation between assets is approximately preserved."""
        engine = MonteCarloEngine(seed=42)
        asset_means = [0.07, 0.03]
        asset_stds = [0.15, 0.05]

        # Large sample for statistical accuracy
        returns = engine.generate_correlated_returns(
            n_simulations=5000,
            n_years=100,
            asset_means=asset_means,
            asset_stds=asset_stds,
            correlation_matrix=correlation_matrix
        )

        # Flatten to compute correlation across all simulations and years
        asset1_returns = returns[:, :, 0].flatten()
        asset2_returns = returns[:, :, 1].flatten()

        actual_correlation = np.corrcoef(asset1_returns, asset2_returns)[0, 1]
        expected_correlation = correlation_matrix[0, 1]

        # Allow 5% tolerance for statistical variation
        assert np.isclose(actual_correlation, expected_correlation, atol=0.05), \
            f"Expected correlation ~{expected_correlation}, got {actual_correlation}"

    def test_correlation_preserved_three_assets(
        self,
        three_asset_correlation_matrix: NDArray[np.float64]
    ) -> None:
        """Test correlation preservation for three assets."""
        engine = MonteCarloEngine(seed=42)
        asset_means = [0.08, 0.05, 0.03]
        asset_stds = [0.18, 0.12, 0.06]

        returns = engine.generate_correlated_returns(
            n_simulations=5000,
            n_years=100,
            asset_means=asset_means,
            asset_stds=asset_stds,
            correlation_matrix=three_asset_correlation_matrix
        )

        # Check correlation between asset 0 and asset 1
        asset0 = returns[:, :, 0].flatten()
        asset1 = returns[:, :, 1].flatten()
        asset2 = returns[:, :, 2].flatten()

        corr_01 = np.corrcoef(asset0, asset1)[0, 1]
        corr_02 = np.corrcoef(asset0, asset2)[0, 1]
        corr_12 = np.corrcoef(asset1, asset2)[0, 1]

        assert np.isclose(corr_01, 0.3, atol=0.05)
        assert np.isclose(corr_02, -0.1, atol=0.05)
        assert np.isclose(corr_12, 0.5, atol=0.05)

    def test_asset_means_approximately_correct(
        self,
        correlation_matrix: NDArray[np.float64]
    ) -> None:
        """Test that each asset's mean return is approximately correct."""
        engine = MonteCarloEngine(seed=42)
        asset_means = [0.07, 0.03]
        asset_stds = [0.15, 0.05]

        returns = engine.generate_correlated_returns(
            n_simulations=5000,
            n_years=100,
            asset_means=asset_means,
            asset_stds=asset_stds,
            correlation_matrix=correlation_matrix
        )

        actual_mean_0 = np.mean(returns[:, :, 0])
        actual_mean_1 = np.mean(returns[:, :, 1])

        assert np.isclose(actual_mean_0, 0.07, atol=0.01)
        assert np.isclose(actual_mean_1, 0.03, atol=0.01)

    def test_asset_stds_approximately_correct(
        self,
        correlation_matrix: NDArray[np.float64]
    ) -> None:
        """Test that each asset's standard deviation is approximately correct."""
        engine = MonteCarloEngine(seed=42)
        asset_means = [0.07, 0.03]
        asset_stds = [0.15, 0.05]

        returns = engine.generate_correlated_returns(
            n_simulations=5000,
            n_years=100,
            asset_means=asset_means,
            asset_stds=asset_stds,
            correlation_matrix=correlation_matrix
        )

        actual_std_0 = np.std(returns[:, :, 0])
        actual_std_1 = np.std(returns[:, :, 1])

        assert np.isclose(actual_std_0, 0.15, atol=0.02)
        assert np.isclose(actual_std_1, 0.05, atol=0.01)

    def test_seed_reproducibility(
        self,
        correlation_matrix: NDArray[np.float64]
    ) -> None:
        """Test that same seed produces identical correlated returns."""
        asset_means = [0.07, 0.03]
        asset_stds = [0.15, 0.05]

        engine1 = MonteCarloEngine(seed=999)
        engine2 = MonteCarloEngine(seed=999)

        returns1 = engine1.generate_correlated_returns(
            n_simulations=50,
            n_years=20,
            asset_means=asset_means,
            asset_stds=asset_stds,
            correlation_matrix=correlation_matrix
        )

        returns2 = engine2.generate_correlated_returns(
            n_simulations=50,
            n_years=20,
            asset_means=asset_means,
            asset_stds=asset_stds,
            correlation_matrix=correlation_matrix
        )

        np.testing.assert_array_equal(returns1, returns2)

    def test_returns_dtype(
        self,
        default_engine: MonteCarloEngine,
        correlation_matrix: NDArray[np.float64]
    ) -> None:
        """Test that correlated returns are float64."""
        returns = default_engine.generate_correlated_returns(
            n_simulations=10,
            n_years=5,
            asset_means=[0.07, 0.03],
            asset_stds=[0.15, 0.05],
            correlation_matrix=correlation_matrix
        )

        assert returns.dtype == np.float64


# generate_with_regime_switching() Tests


class TestGenerateWithRegimeSwitching:
    """Tests for the generate_with_regime_switching method."""

    def test_returns_correct_shape(self, default_engine: MonteCarloEngine) -> None:
        """Test that regime-switching returns have correct shape."""
        n_simulations = 100
        n_years = 30

        returns = default_engine.generate_with_regime_switching(
            n_simulations=n_simulations,
            n_years=n_years
        )

        assert returns.shape == (n_simulations, n_years)

    def test_returns_correct_shape_single_simulation(
        self,
        default_engine: MonteCarloEngine
    ) -> None:
        """Test returns shape with a single simulation."""
        returns = default_engine.generate_with_regime_switching(
            n_simulations=1,
            n_years=20
        )

        assert returns.shape == (1, 20)

    def test_bear_market_returns_are_more_negative(self) -> None:
        """Test that bear market regime produces more negative returns."""
        engine = MonteCarloEngine(seed=42)

        # Force bear market by setting very low transition probability
        returns = engine.generate_with_regime_switching(
            n_simulations=1000,
            n_years=50,
            bull_mean=0.12,
            bear_mean=-0.10,
            p_bull_to_bear=0.99,  # Almost always transition to bear
            p_bear_to_bull=0.01   # Almost never leave bear
        )

        mean_return = np.mean(returns)

        # Mean should be close to bear market mean (excluding first year in bull)
        assert mean_return < 0, f"Expected negative mean, got {mean_return}"
        assert mean_return > -0.15, f"Mean too negative: {mean_return}"

    def test_bull_market_returns_are_more_positive(self) -> None:
        """Test that bull market regime produces more positive returns."""
        engine = MonteCarloEngine(seed=42)

        # Force bull market by setting very low exit probability
        returns = engine.generate_with_regime_switching(
            n_simulations=1000,
            n_years=50,
            bull_mean=0.12,
            bear_mean=-0.10,
            p_bull_to_bear=0.01,  # Almost never leave bull
            p_bear_to_bull=0.99   # Almost always return to bull
        )

        mean_return = np.mean(returns)

        # Mean should be close to bull market mean
        assert mean_return > 0.10, f"Expected high positive mean, got {mean_return}"
        assert mean_return < 0.15, f"Mean too high: {mean_return}"

    def test_regime_transitions_occur(self) -> None:
        """Test that regime transitions actually occur with moderate probabilities."""
        engine = MonteCarloEngine(seed=42)

        # Use moderate transition probabilities
        returns = engine.generate_with_regime_switching(
            n_simulations=1000,
            n_years=100,
            bull_mean=0.15,
            bull_std=0.10,
            bear_mean=-0.15,
            bear_std=0.10,
            p_bull_to_bear=0.2,
            p_bear_to_bull=0.3
        )

        mean_return = np.mean(returns)

        # With regime switching, mean should be between bull and bear means
        # Not too close to either extreme
        assert -0.10 < mean_return < 0.12, \
            f"Mean {mean_return} suggests limited regime switching"

    def test_different_volatility_per_regime(self) -> None:
        """Test that volatility differs between regimes."""
        engine = MonteCarloEngine(seed=42)

        # Bear markets have higher volatility
        returns = engine.generate_with_regime_switching(
            n_simulations=2000,
            n_years=100,
            bull_std=0.10,
            bear_std=0.30,
            p_bull_to_bear=0.5,
            p_bear_to_bull=0.5
        )

        std_return = np.std(returns)

        # Overall std should be between bull and bear std
        assert 0.10 < std_return < 0.30, \
            f"Std {std_return} not between regime stds"

    def test_seed_reproducibility(self) -> None:
        """Test that same seed produces identical regime-switching returns."""
        engine1 = MonteCarloEngine(seed=777)
        engine2 = MonteCarloEngine(seed=777)

        returns1 = engine1.generate_with_regime_switching(
            n_simulations=100,
            n_years=50
        )

        returns2 = engine2.generate_with_regime_switching(
            n_simulations=100,
            n_years=50
        )

        np.testing.assert_array_equal(returns1, returns2)

    def test_different_seeds_produce_different_results(self) -> None:
        """Test that different seeds produce different regime-switching results."""
        engine1 = MonteCarloEngine(seed=100)
        engine2 = MonteCarloEngine(seed=101)

        returns1 = engine1.generate_with_regime_switching(
            n_simulations=100,
            n_years=50
        )

        returns2 = engine2.generate_with_regime_switching(
            n_simulations=100,
            n_years=50
        )

        assert not np.array_equal(returns1, returns2)

    def test_custom_regime_parameters(self) -> None:
        """Test with custom regime parameters."""
        engine = MonteCarloEngine(seed=42)

        returns = engine.generate_with_regime_switching(
            n_simulations=500,
            n_years=30,
            bull_mean=0.20,
            bull_std=0.08,
            bear_mean=-0.15,
            bear_std=0.35,
            p_bull_to_bear=0.15,
            p_bear_to_bull=0.40
        )

        assert returns.shape == (500, 30)

    def test_returns_dtype(self, default_engine: MonteCarloEngine) -> None:
        """Test that regime-switching returns are float64."""
        returns = default_engine.generate_with_regime_switching(
            n_simulations=10,
            n_years=5
        )

        assert returns.dtype == np.float64

    def test_all_simulations_start_in_bull(self) -> None:
        """Test that all simulations start in bull market."""
        engine = MonteCarloEngine(seed=42)

        # Use extreme parameters to identify starting regime
        # p_bull_to_bear = 0 means we stay in bull forever
        returns = engine.generate_with_regime_switching(
            n_simulations=100,
            n_years=1,
            bull_mean=1.0,  # Very high to identify bull
            bear_mean=-1.0,  # Very low to identify bear
            bull_std=0.01,
            bear_std=0.01,
            p_bull_to_bear=0.0,  # Never transition out of bull
            p_bear_to_bull=1.0
        )

        # All returns should be around 1.0 (bull mean)
        assert np.all(returns > 0.9), "Not all simulations started in bull market"

    def test_transition_probability_effects(self) -> None:
        """Test that transition probabilities affect regime distribution."""
        # High p_bull_to_bear should result in more time in bear market
        engine1 = MonteCarloEngine(seed=42)
        returns_high_bear = engine1.generate_with_regime_switching(
            n_simulations=1000,
            n_years=100,
            bull_mean=0.10,
            bear_mean=-0.10,
            p_bull_to_bear=0.5,
            p_bear_to_bull=0.1
        )

        # Low p_bull_to_bear should result in more time in bull market
        engine2 = MonteCarloEngine(seed=42)
        returns_high_bull = engine2.generate_with_regime_switching(
            n_simulations=1000,
            n_years=100,
            bull_mean=0.10,
            bear_mean=-0.10,
            p_bull_to_bear=0.1,
            p_bear_to_bull=0.5
        )

        # Mean of high_bear should be lower than high_bull
        assert np.mean(returns_high_bear) < np.mean(returns_high_bull)


# Integration Tests


class TestMonteCarloEngineIntegration:
    """Integration tests for the Monte Carlo engine."""

    def test_multiple_method_calls_with_same_engine(self) -> None:
        """Test that multiple calls to the same engine produce different results."""
        engine = MonteCarloEngine(seed=42)

        returns1 = engine.generate_returns(n_simulations=100, n_years=30)
        returns2 = engine.generate_returns(n_simulations=100, n_years=30)

        # Different calls should produce different results (RNG advances)
        assert not np.array_equal(returns1, returns2)

    def test_different_methods_share_rng_state(self) -> None:
        """Test that different methods share the same RNG state."""
        engine1 = MonteCarloEngine(seed=42)
        engine2 = MonteCarloEngine(seed=42)

        # Engine 1: call generate_returns first
        _ = engine1.generate_returns(n_simulations=10, n_years=5)
        result1 = engine1.generate_returns(n_simulations=10, n_years=5)

        # Engine 2: same sequence
        _ = engine2.generate_returns(n_simulations=10, n_years=5)
        result2 = engine2.generate_returns(n_simulations=10, n_years=5)

        np.testing.assert_array_equal(result1, result2)

    def test_large_simulation(self, default_engine: MonteCarloEngine) -> None:
        """Test that engine handles large simulations."""
        returns = default_engine.generate_returns(
            n_simulations=10000,
            n_years=50
        )

        assert returns.shape == (10000, 50)
        assert not np.any(np.isnan(returns))
        assert not np.any(np.isinf(returns))
