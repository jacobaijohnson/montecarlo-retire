"""Time-series dynamics models for the simulation engine.

Canonical home for stochastic-volatility, GARCH/FHS, and AR(1) inflation
models extracted from enhanced_monte_carlo.py and stochastic_inflation.py
during Phase 4.3c of the engine-consolidation refactor.

Old import paths are shimmed with deprecation re-exports:
  - retire.engine.enhanced_monte_carlo.{HestonParams, HestonStochasticVolatility}
  - retire.engine.enhanced_monte_carlo.{GARCHParams, FilteredHistoricalSimulation}
  - retire.engine.stochastic_inflation.{StochasticInflationModel, ...}

These shims will be removed in Phase 4.3d.
"""

from retire.engine.dynamics.heston import (  # noqa: F401
    HestonParams,
    HestonStochasticVolatility,
)
from retire.engine.dynamics.garch import (  # noqa: F401
    GARCHParams,
    FilteredHistoricalSimulation,
)
from retire.engine.dynamics.ar1_inflation import (  # noqa: F401
    HISTORICAL_MEAN_INFLATION,
    HISTORICAL_STD_INFLATION,
    HISTORICAL_MIN_INFLATION,
    HISTORICAL_MAX_INFLATION,
    INFLATION_AUTOCORRELATION,
    StochasticInflationModel,
    adjust_brackets_for_stochastic_inflation,
)

__all__ = [
    # Heston stochastic volatility
    "HestonParams",
    "HestonStochasticVolatility",
    # GARCH / Filtered Historical Simulation
    "GARCHParams",
    "FilteredHistoricalSimulation",
    # AR(1) stochastic inflation
    "HISTORICAL_MEAN_INFLATION",
    "HISTORICAL_STD_INFLATION",
    "HISTORICAL_MIN_INFLATION",
    "HISTORICAL_MAX_INFLATION",
    "INFLATION_AUTOCORRELATION",
    "StochasticInflationModel",
    "adjust_brackets_for_stochastic_inflation",
]
