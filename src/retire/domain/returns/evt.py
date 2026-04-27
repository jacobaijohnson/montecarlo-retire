"""Extreme Value Theory / Generalized Pareto Distribution return modeller.

Canonical location: ``retire.domain.returns.evt``.
The old path ``retire.domain.enhanced_monte_carlo.ExtremeValueTheory``
is a deprecated re-export shim.

Reference: Embrechts, Klüppelberg, Mikosch (1997) "Modelling Extremal Events".
"""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import numpy as np
from numpy.typing import NDArray
from scipy import stats
from scipy.optimize import minimize
import warnings


# GEN3-5: EXTREME VALUE THEORY / GENERALIZED PARETO DISTRIBUTION


@dataclass
class EVTParams:
    """Parameters for Extreme Value Theory / GPD model."""

    threshold_quantile: float = 0.95  # Threshold as quantile (e.g., 95th percentile)
    xi: float = 0.1  # Shape parameter (>0 = heavy tail, =0 = exponential, <0 = bounded)
    beta: float = 0.02  # Scale parameter
    threshold: Optional[float] = None  # Absolute threshold (computed from data if None)


class ExtremeValueTheory:
    """
    Extreme Value Theory (EVT) with Generalized Pareto Distribution (GPD).

    EVT provides the mathematical framework for modeling the tail of distributions
    - the region beyond typical experience where Black Swan events live. The key
    insight is the Pickands-Balkema-de Haan theorem:

    For a sufficiently high threshold u, the distribution of exceedances (X - u | X > u)
    converges to a Generalized Pareto Distribution (GPD).

    GPD has CDF: G(x) = 1 - (1 + ξx/β)^(-1/ξ) for ξ ≠ 0
                      = 1 - exp(-x/β) for ξ = 0

    The shape parameter ξ determines tail behavior:
    - ξ > 0: Heavy tail (Pareto-like) - unlimited extreme values possible
    - ξ = 0: Exponential tail - light tails
    - ξ < 0: Bounded tail - finite maximum

    For financial returns, ξ is typically 0.1-0.4, indicating heavy tails that
    can produce returns far more extreme than normal distribution predicts.

    Benefits for retirement planning:
    1. Model "Black Swans" - events beyond historical experience
    2. More realistic VaR and Expected Shortfall estimates
    3. Stress testing with theoretically-grounded extreme scenarios
    4. Quantify probability of catastrophic drawdowns

    Reference: Embrechts, Klüppelberg, Mikosch (1997) "Modelling Extremal Events"
    """

    def __init__(
        self,
        historical_returns: Optional[NDArray[np.float64]] = None,
        params: Optional[EVTParams] = None,
        seed: Optional[int] = None,
    ):
        """
        Initialize EVT/GPD model.

        Args:
            historical_returns: Array of historical returns for fitting
            params: Pre-specified parameters (will be estimated if None and data provided)
            seed: Random seed
        """
        self.params = params or EVTParams()
        self.rng = np.random.default_rng(seed)
        self.historical_returns = None
        self.fitted = False

        # Separate parameters for left (losses) and right (gains) tails
        self.left_params: Optional[EVTParams] = None
        self.right_params: Optional[EVTParams] = None

        if historical_returns is not None:
            self.fit(historical_returns)

    def fit(
        self,
        returns: NDArray[np.float64],
        fit_both_tails: bool = True,
    ) -> Dict[str, Any]:
        """
        Fit GPD to historical returns using Peaks Over Threshold (POT) method.

        Args:
            returns: Historical returns array
            fit_both_tails: If True, fit both left (loss) and right (gain) tails

        Returns:
            Dictionary with fit statistics
        """
        self.historical_returns = np.asarray(returns).flatten()

        fit_results = {}

        # Fit left tail (losses) - more important for risk
        losses = -self.historical_returns  # Convert to positive losses
        self.left_params = self._fit_tail(losses, "left")
        fit_results["left_tail"] = {
            "xi": self.left_params.xi,
            "beta": self.left_params.beta,
            "threshold": self.left_params.threshold,
            "n_exceedances": np.sum(losses > self.left_params.threshold),
        }

        if fit_both_tails:
            # Fit right tail (gains)
            gains = self.historical_returns
            self.right_params = self._fit_tail(gains, "right")
            fit_results["right_tail"] = {
                "xi": self.right_params.xi,
                "beta": self.right_params.beta,
                "threshold": self.right_params.threshold,
                "n_exceedances": np.sum(gains > self.right_params.threshold),
            }

        self.fitted = True
        return fit_results

    def _fit_tail(
        self,
        data: NDArray[np.float64],
        tail_name: str,
    ) -> EVTParams:
        """
        Fit GPD to one tail using Maximum Likelihood Estimation.

        Args:
            data: Data array (positive values, representing either losses or gains)
            tail_name: Name for logging purposes

        Returns:
            Fitted EVTParams
        """
        # Determine threshold
        threshold = np.percentile(data, self.params.threshold_quantile * 100)

        # Get exceedances
        exceedances = data[data > threshold] - threshold
        n_exceed = len(exceedances)

        if n_exceed < 10:
            warnings.warn(
                f"Only {n_exceed} exceedances for {tail_name} tail. "
                "Consider lowering threshold_quantile."
            )

        # Maximum Likelihood Estimation for GPD
        # Using the method of moments as initial guess, then optimize
        mean_excess = np.mean(exceedances)
        var_excess = np.var(exceedances)

        # Method of moments estimates
        if var_excess > 0:
            xi_init = 0.5 * (mean_excess**2 / var_excess - 1)
            beta_init = 0.5 * mean_excess * (mean_excess**2 / var_excess + 1)
        else:
            xi_init = 0.1
            beta_init = mean_excess

        # Constrain initial values
        xi_init = np.clip(xi_init, -0.5, 0.5)
        beta_init = max(beta_init, 0.001)

        # MLE optimization
        def neg_log_likelihood(params):
            xi, log_beta = params
            beta = np.exp(log_beta)

            if beta <= 0:
                return 1e10

            if abs(xi) < 1e-10:
                # Exponential case
                ll = -n_exceed * np.log(beta) - np.sum(exceedances) / beta
            else:
                # GPD case
                z = 1 + xi * exceedances / beta
                if np.any(z <= 0):
                    return 1e10
                ll = -n_exceed * np.log(beta) - (1 + 1 / xi) * np.sum(np.log(z))

            return -ll  # Negative for minimization

        # Optimize
        try:
            result = minimize(
                neg_log_likelihood,
                [xi_init, np.log(beta_init)],
                method="Nelder-Mead",
                options={"maxiter": 1000},
            )

            if result.success:
                xi = result.x[0]
                beta = np.exp(result.x[1])
            else:
                xi = xi_init
                beta = beta_init
        except Exception:
            xi = xi_init
            beta = beta_init

        return EVTParams(
            threshold_quantile=self.params.threshold_quantile,
            xi=xi,
            beta=beta,
            threshold=threshold,
        )

    def generate_extreme_losses(
        self,
        n_samples: int,
        conditional: bool = True,
    ) -> NDArray[np.float64]:
        """
        Generate extreme loss samples from the fitted GPD.

        Args:
            n_samples: Number of samples to generate
            conditional: If True, samples are conditional on exceeding threshold

        Returns:
            Array of loss magnitudes (positive values)
        """
        if self.left_params is None:
            raise ValueError("Must fit model first or provide left_params")

        params = self.left_params
        u = self.rng.random(n_samples)

        if abs(params.xi) < 1e-10:
            # Exponential case
            exceedances = -params.beta * np.log(1 - u)
        else:
            # GPD case: inverse CDF
            exceedances = params.beta / params.xi * ((1 - u) ** (-params.xi) - 1)

        if conditional:
            return exceedances + params.threshold
        else:
            return exceedances

    def generate_tail_returns(
        self,
        n_samples: int,
        tail: str = "left",
    ) -> NDArray[np.float64]:
        """
        Generate returns from the tail distribution.

        Args:
            n_samples: Number of samples
            tail: "left" (losses) or "right" (gains)

        Returns:
            Array of returns
        """
        if tail == "left":
            if self.left_params is None:
                raise ValueError("Left tail not fitted")
            losses = self.generate_extreme_losses(n_samples, conditional=True)
            return -losses  # Convert back to negative returns
        else:
            if self.right_params is None:
                raise ValueError("Right tail not fitted")
            params = self.right_params
            u = self.rng.random(n_samples)

            if abs(params.xi) < 1e-10:
                exceedances = -params.beta * np.log(1 - u)
            else:
                exceedances = params.beta / params.xi * ((1 - u) ** (-params.xi) - 1)

            return exceedances + params.threshold

    def generate_returns_with_evt_tails(
        self,
        n_simulations: int,
        n_steps: int,
        body_mean: float = 0.07,
        body_std: float = 0.15,
    ) -> NDArray[np.float64]:
        """
        Generate returns using EVT for tails and normal for the body.

        This creates a distribution that matches historical data in the center
        but uses EVT-calibrated heavy tails for extremes.

        Args:
            n_simulations: Number of simulation paths
            n_steps: Number of time steps per path
            body_mean: Mean for the body of the distribution
            body_std: Std for the body of the distribution

        Returns:
            Returns array, shape (n_simulations, n_steps)
        """
        if not self.fitted:
            raise ValueError("Must fit model to historical data first")

        returns = np.zeros((n_simulations, n_steps))

        # Determine thresholds in return space
        left_thresh = -self.left_params.threshold if self.left_params else -np.inf
        right_thresh = self.right_params.threshold if self.right_params else np.inf

        # Probability of being in each region
        p_left = 1 - self.params.threshold_quantile
        p_right = 1 - self.params.threshold_quantile if self.right_params else 0

        for t in range(n_steps):
            # Determine which region each simulation falls into
            u = self.rng.random(n_simulations)

            # Left tail (extreme losses)
            left_mask = u < p_left
            n_left = np.sum(left_mask)
            if n_left > 0 and self.left_params:
                returns[left_mask, t] = -self.generate_extreme_losses(
                    n_left, conditional=True
                )

            # Right tail (extreme gains)
            right_mask = (u >= p_left) & (u < p_left + p_right)
            n_right = np.sum(right_mask)
            if n_right > 0 and self.right_params:
                returns[right_mask, t] = self.generate_tail_returns(n_right, "right")

            # Body (normal distribution, truncated)
            body_mask = u >= (p_left + p_right)
            n_body = np.sum(body_mask)
            if n_body > 0:
                # Generate from truncated normal
                body_returns = self.rng.normal(body_mean, body_std, n_body)
                # Truncate to body region
                body_returns = np.clip(body_returns, left_thresh, right_thresh)
                returns[body_mask, t] = body_returns

        return returns

    def compute_var_es(
        self,
        confidence_levels: List[float] = [0.95, 0.99, 0.999],
        horizon: int = 1,
    ) -> Dict[str, Dict[str, float]]:
        """
        Compute Value-at-Risk and Expected Shortfall using EVT.

        EVT provides more accurate tail risk measures than empirical or
        normal-based methods, especially at high confidence levels.

        Args:
            confidence_levels: List of confidence levels (e.g., 0.99 = 99% VaR)
            horizon: Risk horizon (scaling factor)

        Returns:
            Dict with VaR and ES for each confidence level
        """
        if self.left_params is None:
            raise ValueError("Must fit left tail first")

        params = self.left_params
        n_total = (
            len(self.historical_returns)
            if self.historical_returns is not None
            else 1000
        )

        # Probability of exceeding threshold
        p_exceed = 1 - self.params.threshold_quantile

        results = {}

        for cl in confidence_levels:
            alpha = 1 - cl  # Tail probability

            # EVT-based VaR formula
            if alpha < p_exceed:
                # Beyond threshold - use GPD
                if abs(params.xi) < 1e-10:
                    # Exponential case
                    var = params.threshold + params.beta * np.log(p_exceed / alpha)
                else:
                    # GPD case
                    var = params.threshold + (params.beta / params.xi) * (
                        (p_exceed / alpha) ** params.xi - 1
                    )
            else:
                # Below threshold - use empirical
                var = -np.percentile(self.historical_returns, alpha * 100)

            # EVT-based Expected Shortfall
            if params.xi < 1:  # ES only exists for xi < 1
                if abs(params.xi) < 1e-10:
                    es = var + params.beta
                else:
                    es = var / (1 - params.xi) + (
                        params.beta - params.xi * params.threshold
                    ) / (1 - params.xi)
            else:
                # Infinite ES for xi >= 1, use MC approximation
                extreme_losses = self.generate_extreme_losses(10000, conditional=True)
                es = np.mean(extreme_losses[extreme_losses > var])

            # Scale by horizon (sqrt for normal, but keep heavier for fat tails)
            horizon_scale = np.sqrt(horizon) * (1 + params.xi * 0.1)

            results[f"{cl:.1%}"] = {
                "VaR": var * horizon_scale,
                "ES": es * horizon_scale,
            }

        return results

    def probability_of_extreme_loss(
        self,
        loss_level: float,
    ) -> float:
        """
        Compute probability of exceeding a given loss level.

        Args:
            loss_level: Loss magnitude (positive value)

        Returns:
            Probability of loss exceeding this level
        """
        if self.left_params is None:
            raise ValueError("Must fit left tail first")

        params = self.left_params

        if loss_level <= params.threshold:
            # Below threshold - use empirical
            if self.historical_returns is not None:
                return np.mean(-self.historical_returns > loss_level)
            else:
                return 1 - stats.norm.cdf(loss_level)

        # Above threshold - use GPD
        p_exceed_thresh = 1 - self.params.threshold_quantile
        exceedance = loss_level - params.threshold

        if abs(params.xi) < 1e-10:
            p_cond = np.exp(-exceedance / params.beta)
        else:
            p_cond = (1 + params.xi * exceedance / params.beta) ** (-1 / params.xi)

        return p_exceed_thresh * p_cond

    def return_level(
        self,
        return_period: float,
    ) -> float:
        """
        Compute return level for a given return period.

        The T-year return level is the loss magnitude expected to be exceeded
        once every T years on average.

        Args:
            return_period: Return period in same units as data frequency
                          (e.g., 100 for "100-year event")

        Returns:
            Return level (loss magnitude)
        """
        if self.left_params is None:
            raise ValueError("Must fit left tail first")

        params = self.left_params

        # Probability of exceedance
        p = 1 / return_period

        # Probability of exceeding threshold
        p_exceed_thresh = 1 - self.params.threshold_quantile

        if p > p_exceed_thresh:
            # Return period too short for EVT - use empirical
            return -np.percentile(self.historical_returns, (1 - p) * 100)

        # EVT return level formula
        if abs(params.xi) < 1e-10:
            return_level = params.threshold + params.beta * np.log(p_exceed_thresh / p)
        else:
            return_level = params.threshold + (params.beta / params.xi) * (
                (p_exceed_thresh / p) ** params.xi - 1
            )

        return return_level

    def stress_test_scenarios(
        self,
        return_periods: List[float] = [10, 25, 50, 100, 500],
    ) -> Dict[str, float]:
        """
        Generate stress test scenarios based on return periods.

        Args:
            return_periods: List of return periods (e.g., [10, 100] for
                           10-year and 100-year events)

        Returns:
            Dict mapping return period to expected loss
        """
        return {f"{int(rp)}-year": -self.return_level(rp) for rp in return_periods}

    def tail_index_diagnostics(self) -> Dict[str, Any]:
        """Get diagnostic information about the tail fit."""
        if self.left_params is None:
            raise ValueError("Must fit model first")

        params = self.left_params

        # Interpretation of xi
        if params.xi > 0.3:
            tail_type = "Very heavy tail (Pareto-like)"
        elif params.xi > 0.1:
            tail_type = "Heavy tail (typical for equity markets)"
        elif params.xi > 0:
            tail_type = "Moderately heavy tail"
        elif params.xi > -0.1:
            tail_type = "Near-exponential tail"
        else:
            tail_type = "Bounded/thin tail"

        # Mean excess plot slope
        losses = (
            -self.historical_returns
            if self.historical_returns is not None
            else np.array([])
        )
        thresholds = np.percentile(losses, np.linspace(80, 99, 20))
        mean_excesses = [np.mean(losses[losses > t] - t) for t in thresholds]

        return {
            "xi": params.xi,
            "beta": params.beta,
            "threshold": params.threshold,
            "tail_interpretation": tail_type,
            "feller_check": params.xi < 0.5,  # Variance exists if xi < 0.5
            "mean_exists": params.xi < 1,  # Mean exists if xi < 1
            "mean_excess_trend": np.polyfit(thresholds, mean_excesses, 1)[0]
            if len(mean_excesses) > 1
            else 0,
        }

    def get_diagnostics(self) -> Dict[str, Any]:
        """Get comprehensive diagnostics for the EVT model."""
        if not self.fitted:
            return {"fitted": False}

        return {
            "fitted": True,
            "n_observations": len(self.historical_returns)
            if self.historical_returns is not None
            else 0,
            "left_tail": self.tail_index_diagnostics() if self.left_params else None,
            "right_tail": {
                "xi": self.right_params.xi,
                "beta": self.right_params.beta,
                "threshold": self.right_params.threshold,
            }
            if self.right_params
            else None,
            "stress_scenarios": self.stress_test_scenarios()
            if self.left_params
            else None,
        }
