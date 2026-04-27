"""Merton Jump-Diffusion return generator.

Canonical location: ``retire.domain.returns.jump_diffusion``.
The old path ``retire.domain.enhanced_monte_carlo.MertonJumpDiffusion``
is a deprecated re-export shim.

Reference: Merton (1976) "Option pricing when underlying stock returns
are discontinuous".
"""

from dataclasses import dataclass
from typing import Optional, Tuple, Dict

import numpy as np
from numpy.typing import NDArray
from scipy import stats


# GEN3-3: MERTON JUMP-DIFFUSION MODEL


@dataclass
class JumpDiffusionParams:
    """Parameters for Merton Jump-Diffusion model."""

    mu: float = 0.07  # Drift (annual return)
    sigma: float = 0.15  # Diffusion volatility
    lambda_j: float = 1.0  # Jump intensity (avg jumps per year)
    mu_j: float = -0.10  # Mean jump size (negative = crashes)
    sigma_j: float = 0.15  # Jump size volatility


class MertonJumpDiffusion:
    """
    Merton Jump-Diffusion model for crash risk.

    Extends Geometric Brownian Motion with Poisson-driven discontinuous jumps.
    This model explicitly captures:
    - Sudden price gaps (overnight moves, flash crashes)
    - Fat tails through the jump component
    - Negative skewness (crashes more frequent than booms)
    - The volatility smile/skew in options pricing

    Model dynamics:
    dS/S = (μ - λκ)dt + σdW + (e^J - 1)dN

    where:
    - μ = drift, σ = diffusion volatility
    - N(t) = Poisson process with intensity λ
    - J = N(μ_J, σ_J) = log-normal jump size
    - κ = E[e^J - 1] = expected percentage jump

    Reference: Merton (1976) "Option pricing when underlying stock returns
    are discontinuous"
    """

    def __init__(
        self,
        params: Optional[JumpDiffusionParams] = None,
        seed: Optional[int] = None,
    ):
        """
        Initialize Merton Jump-Diffusion model.

        Args:
            params: Model parameters (uses reasonable defaults if None)
            seed: Random seed for reproducibility
        """
        self.params = params or JumpDiffusionParams()
        self.rng = np.random.default_rng(seed)

        # Pre-compute the drift adjustment for risk-neutrality
        # κ = E[e^J - 1] where J ~ N(μ_J, σ_J²)
        self.kappa = np.exp(self.params.mu_j + 0.5 * self.params.sigma_j**2) - 1

    def generate_paths(
        self,
        n_paths: int,
        n_steps: int,
        dt: float = 1.0,
        S0: float = 1.0,
    ) -> NDArray[np.float64]:
        """
        Generate price paths using Jump-Diffusion.

        Args:
            n_paths: Number of simulation paths
            n_steps: Number of time steps per path
            dt: Time step size (1.0 = annual, 1/252 = daily)
            S0: Initial price

        Returns:
            Price paths, shape (n_paths, n_steps)
        """
        p = self.params

        # Adjusted drift for jump compensation
        mu_adj = p.mu - p.lambda_j * self.kappa

        # Generate diffusion component
        Z = self.rng.standard_normal((n_paths, n_steps))
        diffusion = (mu_adj - 0.5 * p.sigma**2) * dt + p.sigma * np.sqrt(dt) * Z

        # Generate jump component
        # N_t ~ Poisson(λ * dt) = number of jumps in each period
        N = self.rng.poisson(p.lambda_j * dt, (n_paths, n_steps))

        # For each jump, draw the jump size J ~ N(μ_J, σ_J²)
        # Total jump = sum of individual jump sizes
        jump_component = np.zeros((n_paths, n_steps))
        for i in range(n_paths):
            for t in range(n_steps):
                if N[i, t] > 0:
                    # Sum of N jumps
                    jumps = self.rng.normal(p.mu_j, p.sigma_j, N[i, t])
                    jump_component[i, t] = np.sum(jumps)

        # Combine: log(S_{t+1}/S_t) = diffusion + jumps
        log_returns = diffusion + jump_component

        # Convert to prices
        cum_log_returns = np.cumsum(log_returns, axis=1)
        S = S0 * np.exp(cum_log_returns)

        return S

    def generate_returns(
        self,
        n_paths: int,
        n_steps: int,
        dt: float = 1.0,
    ) -> NDArray[np.float64]:
        """
        Generate return paths using Jump-Diffusion.

        Args:
            n_paths: Number of simulation paths
            n_steps: Number of time steps
            dt: Time step size

        Returns:
            Returns array, shape (n_paths, n_steps)
        """
        S = self.generate_paths(n_paths, n_steps, dt, S0=1.0)

        # Convert to returns: r_t = S_t / S_{t-1} - 1
        S_with_initial = np.column_stack([np.ones(n_paths), S])
        returns = S_with_initial[:, 1:] / S_with_initial[:, :-1] - 1

        return returns

    def generate_returns_vectorized(
        self,
        n_paths: int,
        n_steps: int,
        dt: float = 1.0,
    ) -> Tuple[NDArray[np.float64], NDArray[np.int64]]:
        """
        Faster vectorized implementation of return generation.

        Returns:
            Tuple of (returns, jump_counts) - jump_counts shows where jumps occurred
        """
        p = self.params

        # Diffusion component
        Z = self.rng.standard_normal((n_paths, n_steps))
        mu_adj = p.mu - p.lambda_j * self.kappa
        diffusion = (mu_adj - 0.5 * p.sigma**2) * dt + p.sigma * np.sqrt(dt) * Z

        # Jump component - vectorized
        # Number of jumps in each (path, step)
        N = self.rng.poisson(p.lambda_j * dt, (n_paths, n_steps))

        # For each period with jumps, we need the compound jump
        # E[sum of N i.i.d. jumps] = N * μ_J
        # Var[sum of N i.i.d. jumps] = N * σ_J²
        # Approximate: for N > 0, draw from N(N*μ_J, sqrt(N)*σ_J)
        jump_means = N * p.mu_j
        jump_stds = np.sqrt(N) * p.sigma_j

        # Generate compound jumps (only where N > 0)
        jump_component = np.where(
            N > 0, self.rng.normal(jump_means, np.maximum(jump_stds, 1e-10)), 0.0
        )

        # Log returns
        log_returns = diffusion + jump_component

        # Simple returns
        returns = np.exp(log_returns) - 1

        return returns, N

    def price_european_option(
        self,
        S0: float,
        K: float,
        T: float,
        r: float,
        option_type: str = "call",
        n_terms: int = 20,
    ) -> float:
        """
        Price European option using Merton's semi-analytical formula.

        Uses the formula that expresses the JD price as a weighted sum of
        Black-Scholes prices, where weights are Poisson probabilities.

        Args:
            S0: Initial stock price
            K: Strike price
            T: Time to maturity (years)
            r: Risk-free rate
            option_type: "call" or "put"
            n_terms: Number of terms in the series

        Returns:
            Option price
        """
        p = self.params

        # Risk-neutral parameters
        lambda_prime = p.lambda_j * (1 + self.kappa)
        gamma = np.log(1 + self.kappa)

        price = 0.0

        for n in range(n_terms):
            # Poisson probability of n jumps
            poisson_prob = (
                np.exp(-lambda_prime * T)
                * (lambda_prime * T) ** n
                / np.math.factorial(n)
            )

            # Adjusted volatility and drift for n jumps
            sigma_n = np.sqrt(p.sigma**2 + n * p.sigma_j**2 / T)
            r_n = r - p.lambda_j * self.kappa + n * gamma / T

            # Black-Scholes price with adjusted parameters
            d1 = (np.log(S0 / K) + (r_n + 0.5 * sigma_n**2) * T) / (
                sigma_n * np.sqrt(T)
            )
            d2 = d1 - sigma_n * np.sqrt(T)

            if option_type == "call":
                bs_price = S0 * stats.norm.cdf(d1) - K * np.exp(
                    -r * T
                ) * stats.norm.cdf(d2)
            else:
                bs_price = K * np.exp(-r * T) * stats.norm.cdf(
                    -d2
                ) - S0 * stats.norm.cdf(-d1)

            price += poisson_prob * bs_price

        return price

    def implied_volatility_smile(
        self,
        S0: float,
        T: float,
        r: float,
        strike_range: Tuple[float, float] = (0.8, 1.2),
        n_strikes: int = 21,
    ) -> Tuple[NDArray[np.float64], NDArray[np.float64]]:
        """
        Compute implied volatility smile generated by the jump-diffusion model.

        Demonstrates how jumps create volatility skew/smile.

        Args:
            S0: Initial stock price
            T: Time to maturity
            r: Risk-free rate
            strike_range: (min, max) as fraction of S0
            n_strikes: Number of strike points

        Returns:
            Tuple of (moneyness array, implied vol array)
        """
        moneyness = np.linspace(strike_range[0], strike_range[1], n_strikes)
        strikes = S0 * moneyness
        ivs = []

        for K in strikes:
            # Get jump-diffusion price
            jd_price = self.price_european_option(S0, K, T, r, "call")

            # Invert to get implied vol using bisection
            iv = self._implied_vol_bisection(S0, K, T, r, jd_price)
            ivs.append(iv)

        return moneyness, np.array(ivs)

    def _implied_vol_bisection(
        self,
        S: float,
        K: float,
        T: float,
        r: float,
        target_price: float,
        tol: float = 1e-6,
        max_iter: int = 100,
    ) -> float:
        """Find implied volatility using bisection."""
        low, high = 0.01, 2.0

        for _ in range(max_iter):
            mid = (low + high) / 2

            d1 = (np.log(S / K) + (r + 0.5 * mid**2) * T) / (mid * np.sqrt(T))
            d2 = d1 - mid * np.sqrt(T)
            bs_price = S * stats.norm.cdf(d1) - K * np.exp(-r * T) * stats.norm.cdf(d2)

            if abs(bs_price - target_price) < tol:
                return mid
            elif bs_price > target_price:
                high = mid
            else:
                low = mid

        return mid

    def calibrate_to_returns(
        self,
        historical_returns: NDArray[np.float64],
        dt: float = 1 / 252,
    ) -> JumpDiffusionParams:
        """
        Calibrate jump-diffusion parameters to historical returns.

        Uses method of moments for a quick estimation.

        Args:
            historical_returns: Array of historical returns
            dt: Time step of returns

        Returns:
            Calibrated parameters
        """
        returns = np.asarray(historical_returns).flatten()

        # Sample moments
        mean_r = np.mean(returns)
        var_r = np.var(returns)
        skew_r = stats.skew(returns)
        kurt_r = stats.kurtosis(returns)

        # Initial parameter guess based on moments
        # Higher kurtosis suggests more jump activity
        excess_kurtosis = kurt_r - 3  # Excess over normal

        if excess_kurtosis > 1:
            # Significant fat tails - attribute to jumps
            lambda_j = min(2.0, 0.5 * excess_kurtosis)  # 0.5-2 jumps per year
            sigma_j = np.sqrt(var_r * 0.3)  # 30% of variance from jumps
        else:
            lambda_j = 0.5
            sigma_j = np.sqrt(var_r * 0.1)

        # Mean jump (negative skew = negative mean jump)
        mu_j = -0.05 if skew_r < 0 else 0.0

        # Diffusion volatility (remaining variance)
        sigma = np.sqrt(max(0.01, var_r - lambda_j * (sigma_j**2 + mu_j**2)))

        # Annualize
        mu = mean_r / dt
        sigma = sigma / np.sqrt(dt)
        lambda_j = lambda_j  # Already annual

        return JumpDiffusionParams(
            mu=mu,
            sigma=sigma,
            lambda_j=lambda_j,
            mu_j=mu_j,
            sigma_j=sigma_j,
        )

    def get_distribution_stats(
        self,
        T: float = 1.0,
        n_samples: int = 100000,
    ) -> Dict[str, float]:
        """
        Compute distribution statistics of returns under jump-diffusion.

        Useful for understanding the model's implied distribution.
        """
        returns = self.generate_returns(n_samples, 1, dt=T).flatten()

        return {
            "mean": np.mean(returns),
            "std": np.std(returns),
            "skewness": stats.skew(returns),
            "kurtosis": stats.kurtosis(returns),
            "min": np.min(returns),
            "max": np.max(returns),
            "5th_percentile": np.percentile(returns, 5),
            "95th_percentile": np.percentile(returns, 95),
            "prob_neg_20": np.mean(returns < -0.20),
            "prob_neg_30": np.mean(returns < -0.30),
        }
