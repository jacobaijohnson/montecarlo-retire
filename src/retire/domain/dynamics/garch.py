"""GARCH / Filtered Historical Simulation (FHS) dynamics.

Extracted from retire.domain.enhanced_monte_carlo during Phase 4.3c.
Old import path is shimmed in enhanced_monte_carlo.py and will be
removed in Phase 4.3d.

Reference: Barone-Adesi, Giannopoulos, Vosper (1999) "VaR without
correlations for portfolios of derivative securities"
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from numpy.typing import NDArray
from scipy import stats


@dataclass
class GARCHParams:
    """Parameters for GARCH(1,1) or GJR-GARCH(1,1) model."""

    omega: float = 0.00001  # Constant term
    alpha: float = 0.05  # ARCH term (shock impact)
    beta: float = 0.90  # GARCH term (persistence)
    gamma: float = 0.04  # Leverage term for GJR-GARCH (asymmetric response)
    use_gjr: bool = True  # Use GJR-GARCH (captures leverage effect)


class FilteredHistoricalSimulation:
    """
    Filtered Historical Simulation (FHS) for market risk.

    FHS combines the non-parametric advantages of bootstrapping with the
    parametric power of GARCH volatility modeling. This addresses the key
    limitations of raw historical bootstrap:

    1. "Ghost Effect": Raw bootstrap assumes past is perfect predictor of future.
       When volatile periods drop out of the window, risk estimates collapse.

    2. I.I.D. Violation: Raw returns are serially correlated through volatility.
       Bootstrapping raw returns violates the i.i.d. assumption.

    FHS Process:
    1. Fit GARCH model to historical returns → estimate conditional volatility σ_t
    2. Standardize: z_t = r_t / σ_t → these are approximately i.i.d.
    3. Bootstrap from standardized residuals z_t
    4. Scale by forecasted volatility: r_future = σ_forecast * z_bootstrap

    This captures the empirical distribution shape (skewness, kurtosis) while
    respecting current market conditions (volatility state).

    Reference: Barone-Adesi, Giannopoulos, Vosper (1999) "VaR without correlations
    for portfolios of derivative securities"
    """

    def __init__(
        self,
        historical_returns: NDArray[np.float64],
        params: Optional[GARCHParams] = None,
        seed: Optional[int] = None,
    ):
        self.historical_returns = np.asarray(historical_returns).flatten()
        self.params = params
        self.rng = np.random.default_rng(seed)
        self._fit_garch()

    def _fit_garch(self) -> None:
        """Fit GARCH model to historical returns."""
        returns = self.historical_returns

        if self.params is None:
            self.params = self._estimate_garch_params(returns)

        self.conditional_volatility = self._compute_conditional_volatility(returns)
        self.standardized_residuals = returns / np.maximum(
            self.conditional_volatility, 1e-8
        )
        self.last_volatility = self.conditional_volatility[-1]
        self.last_return = returns[-1]

    def _estimate_garch_params(self, returns: NDArray[np.float64]) -> GARCHParams:
        """
        Estimate GARCH parameters using simplified optimization.

        For production use, consider using the `arch` library for more
        sophisticated estimation.
        """
        variance = np.var(returns)

        initial_omega = variance * 0.05
        initial_alpha = 0.05
        initial_beta = 0.90
        initial_gamma = 0.04

        def neg_log_likelihood(params: list) -> float:
            omega, alpha, beta, gamma = params

            if omega <= 0 or alpha < 0 or beta < 0 or gamma < 0:
                return 1e10
            if alpha + beta + 0.5 * gamma >= 1:
                return 1e10

            try:
                vol = self._compute_conditional_volatility(
                    returns, GARCHParams(omega, alpha, beta, gamma, True)
                )
                ll = -0.5 * np.sum(np.log(2 * np.pi * vol**2) + (returns**2) / (vol**2))
                return -ll
            except Exception:
                return 1e10

        from scipy.optimize import minimize

        result = minimize(
            neg_log_likelihood,
            [initial_omega, initial_alpha, initial_beta, initial_gamma],
            method="Nelder-Mead",
            options={"maxiter": 1000},
        )

        if result.success:
            omega, alpha, beta, gamma = result.x
            return GARCHParams(
                omega=max(1e-8, omega),
                alpha=max(0, alpha),
                beta=max(0, beta),
                gamma=max(0, gamma),
                use_gjr=True,
            )
        return GARCHParams()

    def _compute_conditional_volatility(
        self,
        returns: NDArray[np.float64],
        params: Optional[GARCHParams] = None,
    ) -> NDArray[np.float64]:
        """
        Compute conditional volatility using GJR-GARCH(1,1).

        σ²_t = ω + α*ε²_{t-1} + γ*ε²_{t-1}*I_{t-1} + β*σ²_{t-1}

        where I_{t-1} = 1 if ε_{t-1} < 0 (leverage effect).
        """
        if params is None:
            params = self.params

        n = len(returns)
        variance = np.zeros(n)

        long_run_var = params.omega / (
            1 - params.alpha - params.beta - 0.5 * params.gamma
        )
        long_run_var = max(long_run_var, np.var(returns))
        variance[0] = long_run_var

        for t in range(1, n):
            shock_squared = returns[t - 1] ** 2
            leverage = 1.0 if returns[t - 1] < 0 else 0.0

            if params.use_gjr:
                variance[t] = (
                    params.omega
                    + params.alpha * shock_squared
                    + params.gamma * shock_squared * leverage
                    + params.beta * variance[t - 1]
                )
            else:
                variance[t] = (
                    params.omega
                    + params.alpha * shock_squared
                    + params.beta * variance[t - 1]
                )

            variance[t] = max(variance[t], 1e-10)

        return np.sqrt(variance)

    def forecast_volatility(self, n_steps: int = 1) -> NDArray[np.float64]:
        """Forecast future volatility using GARCH model."""
        forecasts = np.zeros(n_steps)

        current_var = self.last_volatility**2
        last_shock = self.last_return**2
        leverage = 1.0 if self.last_return < 0 else 0.0

        for t in range(n_steps):
            if t == 0:
                next_var = (
                    self.params.omega
                    + self.params.alpha * last_shock
                    + self.params.gamma * last_shock * leverage
                    + self.params.beta * current_var
                )
            else:
                persistence = (
                    self.params.alpha + self.params.beta + 0.5 * self.params.gamma
                )
                next_var = self.params.omega + persistence * forecasts[t - 1] ** 2

            forecasts[t] = np.sqrt(max(next_var, 1e-10))
            current_var = next_var

        return forecasts

    def generate_returns(
        self,
        n_simulations: int,
        n_steps: int,
        use_block_bootstrap: bool = False,
        block_size: int = 5,
    ) -> NDArray[np.float64]:
        """
        Generate simulated returns using Filtered Historical Simulation.

        Returns:
            Array of simulated returns, shape (n_simulations, n_steps)
        """
        simulated_returns = np.zeros((n_simulations, n_steps))
        vol_forecast = self.forecast_volatility(n_steps)

        if use_block_bootstrap:
            bootstrapped_z = self._block_bootstrap(n_simulations, n_steps, block_size)
        else:
            indices = self.rng.integers(
                0, len(self.standardized_residuals), (n_simulations, n_steps)
            )
            bootstrapped_z = self.standardized_residuals[indices]

        for t in range(n_steps):
            simulated_returns[:, t] = vol_forecast[t] * bootstrapped_z[:, t]

        return simulated_returns

    def _block_bootstrap(
        self,
        n_simulations: int,
        n_steps: int,
        block_size: int,
    ) -> NDArray[np.float64]:
        """Block bootstrap to preserve some temporal dependence."""
        n_residuals = len(self.standardized_residuals)
        result = np.zeros((n_simulations, n_steps))

        for sim in range(n_simulations):
            idx = 0
            while idx < n_steps:
                start = self.rng.integers(0, n_residuals - block_size + 1)
                block_end = min(idx + block_size, n_steps)
                actual_block_size = block_end - idx
                result[sim, idx:block_end] = self.standardized_residuals[
                    start : start + actual_block_size
                ]
                idx = block_end

        return result

    def generate_returns_with_path_volatility(
        self,
        n_simulations: int,
        n_steps: int,
    ) -> Tuple[NDArray[np.float64], NDArray[np.float64]]:
        """
        Generate returns with path-dependent volatility.

        Returns:
            Tuple of (returns, volatility_paths)
        """
        returns = np.zeros((n_simulations, n_steps))
        volatility = np.zeros((n_simulations, n_steps))

        current_vol = np.full(n_simulations, self.last_volatility)
        last_shock = np.full(n_simulations, self.last_return)

        for t in range(n_steps):
            indices = self.rng.integers(
                0, len(self.standardized_residuals), n_simulations
            )
            z = self.standardized_residuals[indices]

            shock_sq = last_shock**2
            leverage = (last_shock < 0).astype(float)

            new_var = (
                self.params.omega
                + self.params.alpha * shock_sq
                + self.params.gamma * shock_sq * leverage
                + self.params.beta * current_vol**2
            )
            current_vol = np.sqrt(np.maximum(new_var, 1e-10))

            returns[:, t] = current_vol * z
            volatility[:, t] = current_vol
            last_shock = returns[:, t]

        return returns, volatility

    def compute_var_es(
        self,
        n_simulations: int = 10000,
        horizon: int = 1,
        confidence_levels: List[float] = [0.95, 0.99],
    ) -> Dict[str, Dict[str, float]]:
        """Compute Value-at-Risk and Expected Shortfall using FHS."""
        returns = self.generate_returns(n_simulations, horizon)

        if horizon > 1:
            cumulative_returns = np.sum(returns, axis=1)
        else:
            cumulative_returns = returns.flatten()

        results = {}
        for cl in confidence_levels:
            alpha = 1 - cl
            var = -np.percentile(cumulative_returns, alpha * 100)
            losses = -cumulative_returns
            es = np.mean(losses[losses >= var])
            results[f"{cl:.0%}"] = {"VaR": var, "ES": es}

        return results

    def get_diagnostics(self) -> Dict[str, Any]:
        """Get diagnostic information about the FHS model."""
        residuals = self.standardized_residuals

        return {
            "n_observations": len(self.historical_returns),
            "garch_params": {
                "omega": self.params.omega,
                "alpha": self.params.alpha,
                "beta": self.params.beta,
                "gamma": self.params.gamma,
                "persistence": self.params.alpha
                + self.params.beta
                + 0.5 * self.params.gamma,
            },
            "residuals": {
                "mean": np.mean(residuals),
                "std": np.std(residuals),
                "skewness": stats.skew(residuals),
                "kurtosis": stats.kurtosis(residuals),
            },
            "current_volatility": self.last_volatility,
            "annualized_volatility": self.last_volatility * np.sqrt(252),
        }
