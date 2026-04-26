"""Deprecated location — use ``retire.engine.returns.lognormal`` instead.

This module is a deprecation shim retained for backward compatibility.
It will be deleted in branch ``refactor/engine-consolidation-cleanup`` (P4.3d)
once all internal callers have migrated to the new path.
"""

import warnings

from retire.engine.returns.lognormal import MonteCarloEngine  # noqa: F401

warnings.warn(
    "retire.engine.monte_carlo is deprecated; use retire.engine.returns.lognormal",
    DeprecationWarning,
    stacklevel=2,
)
