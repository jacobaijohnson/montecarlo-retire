"""Sampling and variance-reduction engines for Monte Carlo simulation.

Public surface
--------------
- ``simple``:      :func:`generate_simple_samples` — baseline numpy RNG draw
- ``antithetic``:  :class:`AntitheticVariates`, :func:`generate_antithetic_returns`
- ``lhs``:         :func:`generate_lhs_samples` — Latin Hypercube Sampling
- ``sobol``:       :class:`EnhancedSobol`, :class:`BrownianBridge`
"""

from retire.engine.sampling.simple import generate_simple_samples
from retire.engine.sampling.antithetic import (
    VarianceReductionStats,
    AntitheticVariates,
    generate_antithetic_returns,
)
from retire.engine.sampling.lhs import generate_lhs_samples
from retire.engine.sampling.sobol import EnhancedSobol, BrownianBridge

__all__ = [
    # simple
    "generate_simple_samples",
    # antithetic
    "VarianceReductionStats",
    "AntitheticVariates",
    "generate_antithetic_returns",
    # lhs
    "generate_lhs_samples",
    # sobol
    "EnhancedSobol",
    "BrownianBridge",
]
