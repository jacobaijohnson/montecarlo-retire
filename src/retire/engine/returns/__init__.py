"""Return-generation engines for Monte Carlo retirement simulation.

Public surface
--------------
- ``lognormal``:           :class:`MonteCarloEngine` — moment-matched log-normal
- ``jump_diffusion``:      :class:`MertonJumpDiffusion` — Poisson crash model (Merton 1976)
- ``regime_switching``:    :class:`EnhancedRegimeSwitching` — bull/bear/crisis Markov model
- ``evt``:                 :class:`ExtremeValueTheory` — GPD tail modelling (EVT)
- ``historical_bootstrap``:class:`HistoricalBootstrapEngine` — block-bootstrap from history
"""

from retire.engine.returns.lognormal import MonteCarloEngine
from retire.engine.returns.jump_diffusion import (
    JumpDiffusionParams,
    MertonJumpDiffusion,
)
from retire.engine.returns.regime_switching import (
    RegimeSwitchingConfig,
    EnhancedRegimeSwitching,
)
from retire.engine.returns.evt import EVTParams, ExtremeValueTheory
from retire.engine.returns.historical_bootstrap import HistoricalBootstrapEngine

__all__ = [
    # lognormal
    "MonteCarloEngine",
    # jump diffusion
    "JumpDiffusionParams",
    "MertonJumpDiffusion",
    # regime switching
    "RegimeSwitchingConfig",
    "EnhancedRegimeSwitching",
    # extreme value theory
    "EVTParams",
    "ExtremeValueTheory",
    # historical bootstrap
    "HistoricalBootstrapEngine",
]
