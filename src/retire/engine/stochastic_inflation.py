"""Stochastic inflation modeling.

Replaces the deterministic constant-inflation assumption with a stochastic
model that generates realistic year-by-year inflation paths.  This affects
tax brackets, Social Security COLA, and expense growth.

Addresses the code-review finding that inflation was deterministic and
tax brackets were only adjusted by a fixed rate.

.. deprecated::
    Canonical location is ``retire.engine.dynamics.ar1_inflation`` (Phase 4.3c).
    This module re-exports everything for backward compatibility and will be
    removed in Phase 4.3d.
"""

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
    "HISTORICAL_MEAN_INFLATION",
    "HISTORICAL_STD_INFLATION",
    "HISTORICAL_MIN_INFLATION",
    "HISTORICAL_MAX_INFLATION",
    "INFLATION_AUTOCORRELATION",
    "StochasticInflationModel",
    "adjust_brackets_for_stochastic_inflation",
]
