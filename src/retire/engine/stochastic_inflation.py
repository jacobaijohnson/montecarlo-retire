"""Stochastic inflation modeling.

Replaces the deterministic constant-inflation assumption with a stochastic
model that generates realistic year-by-year inflation paths.  This affects
tax brackets, Social Security COLA, and expense growth.

Addresses the code-review finding that inflation was deterministic and
tax brackets were only adjusted by a fixed rate.
"""

from __future__ import annotations

from typing import Optional

import numpy as np
from numpy.typing import NDArray


# Historical US CPI inflation parameters (1926-2023)
HISTORICAL_MEAN_INFLATION = 0.03
HISTORICAL_STD_INFLATION = 0.035
HISTORICAL_MIN_INFLATION = -0.03  # Floor (deflation cap)
# Historical maximum annual CPI-U: 14.8% (1947), 13.3% (1979).
# Using 15% as conservative upper bound.
# Source: BLS CPI historical data (bls.gov/cpi)
HISTORICAL_MAX_INFLATION = 0.15   # Ceiling (hyperinflation cap)

# AR(1) autocorrelation coefficient for inflation persistence
# Inflation tends to be "sticky" — this year's rate predicts next year's
INFLATION_AUTOCORRELATION = 0.65


class StochasticInflationModel:
    """Generate realistic inflation paths using an AR(1) process.

    Inflation is modeled as:
        π(t) = (1-ρ)·μ + ρ·π(t-1) + σ·ε(t)

    where:
        μ = long-run mean inflation
        ρ = autocorrelation (persistence)
        σ = innovation standard deviation
        ε = standard normal shock
    """

    def __init__(
        self,
        mean: float = HISTORICAL_MEAN_INFLATION,
        std: float = HISTORICAL_STD_INFLATION,
        autocorrelation: float = INFLATION_AUTOCORRELATION,
        floor: float = HISTORICAL_MIN_INFLATION,
        ceiling: float = HISTORICAL_MAX_INFLATION,
        seed: Optional[int] = None,
    ) -> None:
        self.mean = mean
        self.std = std
        self.rho = autocorrelation
        self.floor = floor
        self.ceiling = ceiling
        self.rng = np.random.default_rng(seed)

        if not (0 < autocorrelation < 1):
            raise ValueError(
                f"AR(1) autocorrelation must be between 0 and 1, got {autocorrelation}. "
                f"Typical range: 0.4-0.8 for inflation persistence."
            )
        # Innovation std is adjusted for the AR(1) process
        self._innovation_std = std * np.sqrt(1 - autocorrelation ** 2)

    def generate(
        self,
        n_simulations: int,
        n_years: int,
        initial_inflation: Optional[float] = None,
    ) -> NDArray:
        """Generate stochastic inflation paths.

        Args:
            n_simulations: Number of Monte Carlo paths
            n_years: Number of years to simulate
            initial_inflation: Starting inflation rate (defaults to mean)

        Returns:
            (n_simulations, n_years) array of annual inflation rates.
        """
        if initial_inflation is None:
            initial_inflation = self.mean

        inflation = np.zeros((n_simulations, n_years))
        inflation[:, 0] = initial_inflation

        shocks = self.rng.standard_normal((n_simulations, n_years))

        for t in range(1, n_years):
            inflation[:, t] = (
                (1 - self.rho) * self.mean
                + self.rho * inflation[:, t - 1]
                + self._innovation_std * shocks[:, t]
            )

        # Clip to [floor, ceiling]
        inflation = np.clip(inflation, self.floor, self.ceiling)

        return inflation

    def generate_cumulative(
        self,
        n_simulations: int,
        n_years: int,
        initial_inflation: Optional[float] = None,
    ) -> NDArray:
        """Generate cumulative inflation factors (1-based, like a price index).

        Returns:
            (n_simulations, n_years) array where value at [i, t] represents
            the cumulative price level relative to year 0.
        """
        annual_rates = self.generate(n_simulations, n_years, initial_inflation)
        cumulative = np.cumprod(1 + annual_rates, axis=1)
        # Guard against overflow in very long horizons
        if np.any(np.isinf(cumulative)):
            import warnings
            warnings.warn("Inflation cumulative product overflow. Capping at 1e15.")
            cumulative = np.minimum(cumulative, 1e15)
        return cumulative


def adjust_brackets_for_stochastic_inflation(
    bracket_amounts: list[float],
    inflation_path: NDArray,
    year_idx: int,
) -> list[float]:
    """Adjust tax bracket thresholds using stochastic inflation.

    Instead of deterministic ``amount * (1 + r)^t``, uses the actual
    cumulative inflation from a stochastic path.

    Args:
        bracket_amounts: Base-year bracket thresholds
        inflation_path: 1-D cumulative inflation factors for a *single*
            simulation path, as returned by ``generate_cumulative`` for one
            row (shape ``(n_years,)``).  Callers that hold a 2-D array
            ``(n_sims, n_years)`` must pass a single row:
            ``inflation_path[sim_idx]``.
        year_idx: Which year's factor to use

    Returns:
        Inflation-adjusted bracket amounts.
    """
    if year_idx <= 0:
        return bracket_amounts
    # Ensure we received a 1-D path; if 2-D was passed by mistake, raise early.
    path_1d = np.asarray(inflation_path)
    if path_1d.ndim != 1:
        raise ValueError(
            f"inflation_path must be 1-D (shape (n_years,)); got shape {path_1d.shape}. "
            "Pass a single simulation row, e.g. inflation_cumulative[sim_idx]."
        )
    # inflation_path is 1-based cumulative, so year_idx-1 gives the factor
    factor = float(path_1d[min(year_idx - 1, len(path_1d) - 1)])
    return [amount * factor for amount in bracket_amounts]
