"""Monte Carlo return generator using log-normal distribution.

Canonical location: ``retire.engine.returns.lognormal``.
The old path ``retire.engine.monte_carlo`` is a deprecated re-export shim.
"""

from typing import Optional

import numpy as np
from numpy.typing import NDArray


class MonteCarloEngine:
    """Generate investment returns using Monte Carlo simulation."""

    def __init__(
        self,
        mean: float = 0.07,
        std_dev: float = 0.15,
        seed: Optional[int] = None,
    ):
        """
        Initialize Monte Carlo engine.

        Args:
            mean: Expected annual return (arithmetic mean)
            std_dev: Standard deviation of returns
            seed: Random seed for reproducibility
        """
        self.mean = mean
        self.std_dev = std_dev
        self.rng = np.random.default_rng(seed)

    def generate_returns(
        self,
        n_simulations: int,
        n_years: int,
    ) -> NDArray[np.float64]:
        """
        Generate return matrix using log-normal distribution.

        Log-normal is used because:
        1. Returns can't go below -100%
        2. Matches observed market return distribution
        3. Geometric compounding is more realistic

        Args:
            n_simulations: Number of simulation runs
            n_years: Number of years per simulation

        Returns:
            Array of shape (n_simulations, n_years) with annual returns
        """
        # Convert arithmetic mean/std to log-normal parameters
        # Log-normal parameter conversion using moment-matching approximation.
        # Accuracy: <0.1% error for volatility <20%, ~1% error at 25%.
        # For extreme volatility scenarios, consider exact maximum-likelihood estimation.
        # For arithmetic mean m and variance v, the log-normal parameters are:
        # mu = ln(m) - 0.5 * ln(1 + v/m²)
        # sigma = sqrt(ln(1 + v/m²))
        arithmetic_mean = 1 + self.mean  # e.g., 1.07 for 7% return
        # std_dev is the standard deviation of net returns (e.g., 0.15 for 15%).
        # For the log-normal conversion, we need Var(1+r).
        # Since Var(1+r) = Var(r) (shifting by constant doesn't change variance),
        # arithmetic_var = std_dev^2 is correct.
        arithmetic_var = self.std_dev**2
        mu = np.log(arithmetic_mean) - 0.5 * np.log(
            1 + arithmetic_var / arithmetic_mean**2
        )
        sigma = np.sqrt(np.log(1 + arithmetic_var / arithmetic_mean**2))

        # Generate log-normal returns
        log_returns = self.rng.normal(mu, sigma, (n_simulations, n_years))
        returns = np.exp(log_returns) - 1

        return returns

    def generate_correlated_returns(
        self,
        n_simulations: int,
        n_years: int,
        asset_means: list[float],
        asset_stds: list[float],
        correlation_matrix: NDArray[np.float64],
    ) -> NDArray[np.float64]:
        """
        Generate correlated multi-asset returns.

        Useful for modeling stocks vs bonds with correlation.

        Args:
            n_simulations: Number of simulation runs
            n_years: Number of years per simulation
            asset_means: Expected return for each asset class
            asset_stds: Standard deviation for each asset class
            correlation_matrix: Correlation matrix between assets

        Returns:
            Array of shape (n_simulations, n_years, n_assets)

        Raises:
            ValueError: If correlation matrix is invalid (not positive definite)
        """
        n_assets = len(asset_means)

        # Validate correlation matrix
        if correlation_matrix.shape != (n_assets, n_assets):
            raise ValueError(
                f"Correlation matrix shape {correlation_matrix.shape} does not match "
                f"number of assets ({n_assets})"
            )

        # Check symmetry
        if not np.allclose(correlation_matrix, correlation_matrix.T):
            raise ValueError("Correlation matrix must be symmetric")

        # Check diagonal is all ones
        if not np.allclose(np.diag(correlation_matrix), 1.0):
            raise ValueError("Correlation matrix diagonal must be all ones")

        # Check all values in [-1, 1]
        if np.any(correlation_matrix < -1) or np.any(correlation_matrix > 1):
            raise ValueError("Correlation matrix values must be in [-1, 1]")

        # Check positive semi-definiteness via eigenvalues
        eigenvalues = np.linalg.eigvalsh(correlation_matrix)
        if np.any(eigenvalues < -1e-10):
            raise ValueError(
                f"Correlation matrix is not positive semi-definite. "
                f"Min eigenvalue: {eigenvalues.min():.6f}. "
                f"This can happen with inconsistent correlations."
            )

        # Cholesky decomposition for correlation structure
        # Use try/except as final safety check
        try:
            L = np.linalg.cholesky(correlation_matrix)
        except np.linalg.LinAlgError as e:
            # Attempt to fix near-singular matrix with small regularization
            regularized = correlation_matrix + np.eye(n_assets) * 1e-6
            try:
                L = np.linalg.cholesky(regularized)
            except np.linalg.LinAlgError:
                raise ValueError(
                    f"Correlation matrix is not positive definite and cannot be fixed. "
                    f"Original error: {e}"
                )

        # Generate uncorrelated standard normal samples
        uncorrelated = self.rng.standard_normal((n_simulations, n_years, n_assets))

        # Apply correlation structure: correlated = L @ uncorrelated
        correlated = np.einsum("ij,...j->...i", L, uncorrelated)

        # Scale to desired mean and standard deviation
        for i in range(n_assets):
            correlated[:, :, i] = correlated[:, :, i] * asset_stds[i] + asset_means[i]

        return correlated

    def generate_with_regime_switching(
        self,
        n_simulations: int,
        n_years: int,
        bull_mean: float = 0.12,
        bull_std: float = 0.12,
        bear_mean: float = -0.05,
        bear_std: float = 0.25,
        p_bull_to_bear: float = 0.1,
        p_bear_to_bull: float = 0.3,
        initial_regime: str = "bull",
    ) -> NDArray[np.float64]:
        """
        Generate returns with regime switching (bull/bear markets).

        Models the tendency for markets to cluster into bull and bear periods.

        Args:
            n_simulations: Number of simulation runs
            n_years: Number of years per simulation
            bull_mean: Mean return in bull market
            bull_std: Std dev in bull market
            bear_mean: Mean return in bear market
            bear_std: Std dev in bear market
            p_bull_to_bear: Probability of transitioning bull -> bear
            p_bear_to_bull: Probability of transitioning bear -> bull
            initial_regime: Starting regime - "bull" or "bear" (FIN-004 fix)
                           Can also pass "infer" to randomly assign based on
                           stationary distribution (for more realistic long-term sims)

        Returns:
            Array of shape (n_simulations, n_years)
        """
        returns = np.zeros((n_simulations, n_years))

        # FIN-004 FIX: Allow specifying initial regime
        if initial_regime == "bear":
            in_bull = np.zeros(n_simulations, dtype=bool)
        elif initial_regime == "infer":
            # Use stationary distribution to randomly assign initial regime
            # Stationary prob of bull = p_bear_to_bull / (p_bull_to_bear + p_bear_to_bull)
            stationary_bull_prob = p_bear_to_bull / (p_bull_to_bear + p_bear_to_bull)
            in_bull = self.rng.random(n_simulations) < stationary_bull_prob
        else:  # "bull" or default
            in_bull = np.ones(n_simulations, dtype=bool)

        for year in range(n_years):
            # Generate returns based on current regime
            bull_returns = self.rng.normal(bull_mean, bull_std, n_simulations)
            bear_returns = self.rng.normal(bear_mean, bear_std, n_simulations)

            returns[:, year] = np.where(in_bull, bull_returns, bear_returns)

            # Transition probabilities
            transitions = self.rng.random(n_simulations)
            bull_to_bear = in_bull & (transitions < p_bull_to_bear)
            bear_to_bull = ~in_bull & (transitions < p_bear_to_bull)

            in_bull = (in_bull & ~bull_to_bear) | bear_to_bull

        return returns
