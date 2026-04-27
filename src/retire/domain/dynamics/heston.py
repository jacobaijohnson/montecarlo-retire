"""Heston Stochastic Volatility model.

Extracted from retire.domain.enhanced_monte_carlo during Phase 4.3c.
Old import path is shimmed in enhanced_monte_carlo.py and will be
removed in Phase 4.3d.

Reference: Heston (1993) "A Closed-Form Solution for Options with
Stochastic Volatility"
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
from numpy.typing import NDArray
from scipy import stats


@dataclass
class HestonParams:
    """Parameters for Heston Stochastic Volatility model."""

    mu: float = 0.07   # Drift (expected return)
    v0: float = 0.04   # Initial variance (σ² = 0.04 → σ = 0.20)
    kappa: float = 2.0  # Mean reversion speed
    theta: float = 0.04  # Long-run variance
    xi: float = 0.3    # Vol of vol (volatility of variance)
    rho: float = -0.7  # Correlation (negative = leverage effect)


class HestonStochasticVolatility:
    """
    Heston Stochastic Volatility model.

    Models volatility as a mean-reverting stochastic process correlated with
    the underlying price. This captures:

    1. Mean-Reverting Volatility: Volatility tends toward long-run level θ
    2. Leverage Effect: Price and volatility are correlated (ρ < 0 for equities)
       When prices fall, volatility rises (panic/fear)
    3. Vol of Vol: Volatility itself is volatile (captured by ξ)
    4. Dynamic Skew: Return distribution changes over time

    Model dynamics (under real-world measure P):
    dS/S = μdt + √v dW₁
    dv = κ(θ - v)dt + ξ√v dW₂
    Corr(dW₁, dW₂) = ρ

    Feller condition: 2κθ > ξ² ensures variance stays positive

    Reference: Heston (1993) "A Closed-Form Solution for Options with
    Stochastic Volatility"
    """

    def __init__(
        self,
        params: Optional[HestonParams] = None,
        seed: Optional[int] = None,
    ):
        self.params = params or HestonParams()
        self.rng = np.random.default_rng(seed)
        self._check_feller()

    def _check_feller(self) -> None:
        """Check if Feller condition is satisfied (variance stays positive)."""
        p = self.params
        feller = 2 * p.kappa * p.theta
        if feller <= p.xi**2:
            warnings.warn(
                f"Feller condition violated: 2κθ = {feller:.4f} <= ξ² = {p.xi**2:.4f}. "
                "Variance may become negative. Consider reducing xi or increasing kappa*theta."
            )

    def generate_paths(
        self,
        n_paths: int,
        n_steps: int,
        dt: float = 1.0,
        S0: float = 1.0,
        scheme: str = "euler",
    ) -> Tuple[NDArray[np.float64], NDArray[np.float64]]:
        """
        Generate price and variance paths.

        Args:
            n_paths: Number of simulation paths
            n_steps: Number of time steps
            dt: Time step size
            S0: Initial price
            scheme: Discretization scheme ("euler", "milstein", or "qe")

        Returns:
            Tuple of (price_paths, variance_paths)
        """
        if scheme == "milstein":
            return self._milstein_scheme(n_paths, n_steps, dt, S0)
        elif scheme == "qe":
            return self._qe_scheme(n_paths, n_steps, dt, S0)
        else:
            return self._euler_scheme(n_paths, n_steps, dt, S0)

    def _euler_scheme(
        self,
        n_paths: int,
        n_steps: int,
        dt: float,
        S0: float,
    ) -> Tuple[NDArray[np.float64], NDArray[np.float64]]:
        """
        Euler-Maruyama discretization scheme.

        Simple but may produce negative variance. Uses full truncation
        (max(v, 0)) to handle this.
        """
        p = self.params

        S = np.zeros((n_paths, n_steps))
        v = np.zeros((n_paths, n_steps))

        S[:, 0] = S0
        v[:, 0] = p.v0

        sqrt_dt = np.sqrt(dt)

        for t in range(1, n_steps):
            Z1 = self.rng.standard_normal(n_paths)
            Z2 = self.rng.standard_normal(n_paths)

            W1 = Z1
            W2 = p.rho * Z1 + np.sqrt(1 - p.rho**2) * Z2

            v_curr = np.maximum(v[:, t - 1], 0)
            sqrt_v = np.sqrt(v_curr)

            S[:, t] = S[:, t - 1] * np.exp(
                (p.mu - 0.5 * v_curr) * dt + sqrt_v * sqrt_dt * W1
            )

            v[:, t] = (
                v[:, t - 1]
                + p.kappa * (p.theta - v_curr) * dt
                + p.xi * sqrt_v * sqrt_dt * W2
            )
            v[:, t] = np.maximum(v[:, t], 0)

        return S, v

    def _milstein_scheme(
        self,
        n_paths: int,
        n_steps: int,
        dt: float,
        S0: float,
    ) -> Tuple[NDArray[np.float64], NDArray[np.float64]]:
        """
        Milstein discretization with improved variance process accuracy.

        Adds the Milstein correction term for better convergence.
        """
        p = self.params

        S = np.zeros((n_paths, n_steps))
        v = np.zeros((n_paths, n_steps))

        S[:, 0] = S0
        v[:, 0] = p.v0

        sqrt_dt = np.sqrt(dt)

        for t in range(1, n_steps):
            Z1 = self.rng.standard_normal(n_paths)
            Z2 = self.rng.standard_normal(n_paths)

            W1 = Z1
            W2 = p.rho * Z1 + np.sqrt(1 - p.rho**2) * Z2

            v_curr = np.maximum(v[:, t - 1], 0)
            sqrt_v = np.sqrt(v_curr)

            S[:, t] = S[:, t - 1] * np.exp(
                (p.mu - 0.5 * v_curr) * dt + sqrt_v * sqrt_dt * W1
            )

            # Milstein correction: 0.25 * ξ² * (W₂² - dt)
            v[:, t] = (
                v[:, t - 1]
                + p.kappa * (p.theta - v_curr) * dt
                + p.xi * sqrt_v * sqrt_dt * W2
                + 0.25 * p.xi**2 * (W2**2 * dt - dt)
            )
            v[:, t] = np.maximum(v[:, t], 0)

        return S, v

    def _qe_scheme(
        self,
        n_paths: int,
        n_steps: int,
        dt: float,
        S0: float,
    ) -> Tuple[NDArray[np.float64], NDArray[np.float64]]:
        """
        Quadratic-Exponential (QE) scheme by Andersen (2008).

        Highly accurate scheme that properly handles near-zero variance.
        Uses different approximations depending on variance level.
        """
        p = self.params

        S = np.zeros((n_paths, n_steps))
        v = np.zeros((n_paths, n_steps))

        S[:, 0] = S0
        v[:, 0] = p.v0

        exp_kappa_dt = np.exp(-p.kappa * dt)
        c1 = (p.xi**2 * exp_kappa_dt * (1 - exp_kappa_dt)) / p.kappa
        c2 = p.theta * (p.xi**2 / (2 * p.kappa)) * (1 - exp_kappa_dt) ** 2

        psi_c = 1.5

        for t in range(1, n_steps):
            v_curr = np.maximum(v[:, t - 1], 1e-10)

            m = p.theta + (v_curr - p.theta) * exp_kappa_dt
            s2 = c1 * v_curr + c2
            psi = s2 / (m**2 + 1e-10)

            U_v = self.rng.random(n_paths)

            v_next = np.zeros(n_paths)

            high_mask = psi <= psi_c
            if np.any(high_mask):
                b2 = 2 / psi[high_mask] - 1 + np.sqrt(2 / psi[high_mask]) * np.sqrt(
                    2 / psi[high_mask] - 1
                )
                b2 = np.maximum(b2, 0)
                b = np.sqrt(b2)
                a = m[high_mask] / (1 + b2)

                Zv = stats.norm.ppf(np.clip(U_v[high_mask], 1e-10, 1 - 1e-10))
                v_next[high_mask] = a * (b + Zv) ** 2

            low_mask = ~high_mask
            if np.any(low_mask):
                p_exp = (psi[low_mask] - 1) / (psi[low_mask] + 1)
                p_exp = np.clip(p_exp, 0, 1)
                beta = (1 - p_exp) / (m[low_mask] + 1e-10)

                v_next[low_mask] = np.where(
                    U_v[low_mask] <= p_exp,
                    0.0,
                    np.log((1 - p_exp) / (1 - U_v[low_mask] + 1e-10)) / (beta + 1e-10),
                )

            v[:, t] = np.maximum(v_next, 0)

            v_avg = 0.5 * (v_curr + v[:, t])
            Z1 = self.rng.standard_normal(n_paths)

            S[:, t] = S[:, t - 1] * np.exp(
                (p.mu - 0.5 * v_avg) * dt
                + np.sqrt(v_avg * dt)
                * (
                    p.rho
                    * (
                        v[:, t]
                        - v_curr
                        - p.kappa * (p.theta - v_curr) * dt
                    )
                    / (p.xi * np.sqrt(v_curr + 1e-10) + 1e-10)
                    + np.sqrt(1 - p.rho**2) * Z1
                )
            )

        return S, v

    def generate_returns(
        self,
        n_paths: int,
        n_steps: int,
        dt: float = 1.0,
        scheme: str = "euler",
    ) -> Tuple[NDArray[np.float64], NDArray[np.float64]]:
        """
        Generate return paths with associated volatility.

        Returns:
            Tuple of (returns, volatility) where volatility = sqrt(variance)
        """
        S, v = self.generate_paths(n_paths, n_steps, dt, S0=1.0, scheme=scheme)

        S_with_initial = np.column_stack([np.ones(n_paths), S])
        returns = S_with_initial[:, 1:] / S_with_initial[:, :-1] - 1
        volatility = np.sqrt(v)

        return returns, volatility

    def price_european_option_mc(
        self,
        S0: float,
        K: float,
        T: float,
        r: float,
        option_type: str = "call",
        n_paths: int = 100000,
        n_steps: int = 100,
    ) -> Tuple[float, float]:
        """
        Price European option using Monte Carlo simulation.

        Returns:
            Tuple of (price, standard_error)
        """
        params_rn = HestonParams(
            mu=r,
            v0=self.params.v0,
            kappa=self.params.kappa,
            theta=self.params.theta,
            xi=self.params.xi,
            rho=self.params.rho,
        )

        model_rn = HestonStochasticVolatility(params_rn, seed=self.rng.integers(0, 2**31))
        dt = T / n_steps
        S, _ = model_rn.generate_paths(n_paths, n_steps, dt, S0, scheme="euler")
        S_T = S[:, -1]

        if option_type == "call":
            payoffs = np.maximum(S_T - K, 0)
        else:
            payoffs = np.maximum(K - S_T, 0)

        price = np.exp(-r * T) * np.mean(payoffs)
        se = np.exp(-r * T) * np.std(payoffs) / np.sqrt(n_paths)

        return price, se

    def implied_volatility_surface(
        self,
        S0: float,
        r: float,
        maturities: List[float],
        moneyness_range: Tuple[float, float] = (0.8, 1.2),
        n_strikes: int = 11,
        n_paths: int = 50000,
    ) -> Dict[str, NDArray[np.float64]]:
        """
        Generate implied volatility surface.

        Returns:
            Dict with 'maturities', 'moneyness', 'ivs' (2D array)
        """
        moneyness = np.linspace(moneyness_range[0], moneyness_range[1], n_strikes)
        ivs = np.zeros((len(maturities), n_strikes))

        for i, T in enumerate(maturities):
            strikes = S0 * moneyness
            n_steps = max(10, int(T * 100))

            for j, K in enumerate(strikes):
                price, _ = self.price_european_option_mc(S0, K, T, r, "call", n_paths, n_steps)
                iv = self._implied_vol_bisection(S0, K, T, r, price)
                ivs[i, j] = iv

        return {
            "maturities": np.array(maturities),
            "moneyness": moneyness,
            "ivs": ivs,
        }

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
    ) -> HestonParams:
        """
        Calibrate Heston parameters to historical returns using moment matching.
        """
        returns = np.asarray(historical_returns).flatten()
        n = len(returns)

        window = min(20, n // 5)
        rolling_var = np.array(
            [np.var(returns[max(0, i - window) : i + 1]) for i in range(n)]
        )

        mean_var = np.mean(rolling_var)
        var_var = np.var(rolling_var)

        theta = mean_var
        v0 = rolling_var[-1] if len(rolling_var) > 0 else mean_var

        if len(rolling_var) > 1:
            autocorr = np.corrcoef(rolling_var[:-1], rolling_var[1:])[0, 1]
            kappa = -np.log(max(0.01, autocorr)) / dt
            kappa = np.clip(kappa, 0.5, 10.0)
        else:
            kappa = 2.0

        xi = np.sqrt(var_var) * 2 / np.sqrt(mean_var + 1e-8)
        xi = np.clip(xi, 0.1, 1.0)

        if len(rolling_var) > 1:
            var_changes = np.diff(rolling_var)
            rho = np.corrcoef(returns[1 : len(var_changes) + 1], var_changes)[0, 1]
            rho = np.clip(rho, -0.95, 0.0)
        else:
            rho = -0.7

        theta = theta / dt
        v0 = v0 / dt

        return HestonParams(
            mu=np.mean(returns) / dt,
            v0=v0,
            kappa=kappa,
            theta=theta,
            xi=xi,
            rho=rho,
        )

    def get_model_stats(self, T: float = 1.0, n_samples: int = 50000) -> Dict[str, float]:
        """Get distribution statistics from the model."""
        returns, vol = self.generate_returns(n_samples, 1, dt=T)
        returns = returns.flatten()
        vol = vol.flatten()

        return {
            "mean_return": np.mean(returns),
            "std_return": np.std(returns),
            "skewness": stats.skew(returns),
            "kurtosis": stats.kurtosis(returns),
            "mean_volatility": np.mean(vol),
            "std_volatility": np.std(vol),
            "vol_of_vol": np.std(vol) / np.mean(vol),
            "return_vol_correlation": np.corrcoef(returns, vol)[0, 1],
        }
