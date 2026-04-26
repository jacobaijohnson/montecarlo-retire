"""Return generation as an injectable component.

Extracted from Simulator god class as part of P4.2a decomposition.

Refs: Architecture review C2 (Simulator god class), M1 (engine not pluggable /
protocols.py decorative); Plan Phase 4.2a.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

import numpy as np
from numpy.typing import NDArray

from retire.models.scenario import Scenario


@runtime_checkable
class ReturnGenerator(Protocol):
    """Generates a (n_sims × n_years) array of annual portfolio returns."""

    def generate(
        self,
        n_sims: int,
        n_years: int,
        scenario: Scenario,
        rng: np.random.Generator,
    ) -> NDArray[np.float64]: ...


# ---------------------------------------------------------------------------
# Concrete generators
# ---------------------------------------------------------------------------


class EnhancedDynamicsReturnGenerator:
    """Wraps EnhancedMonteCarloEngine for a named advanced dynamics model.

    Covers: mixture, jump_diffusion, stochastic_vol, regime_switching,
    filtered_historical.
    """

    def __init__(
        self,
        dynamics_key: str,
        use_evt: bool = False,
        seed: int | None = None,
    ) -> None:
        from retire.engine.enhanced_monte_carlo import DynamicsModel

        _key_map = {
            "mixture": DynamicsModel.MIXTURE,
            "jump_diffusion": DynamicsModel.JUMP_DIFFUSION,
            "stochastic_vol": DynamicsModel.STOCHASTIC_VOLATILITY,
            "regime_switching": DynamicsModel.REGIME_SWITCHING,
            "filtered_historical": DynamicsModel.FILTERED_HISTORICAL,
        }
        dynamics_enum = _key_map.get(dynamics_key)
        if dynamics_enum is None:
            raise ValueError(
                f"EnhancedDynamicsReturnGenerator: unknown dynamics key {dynamics_key!r}. "
                f"Valid keys: {list(_key_map)}"
            )
        self._dynamics_enum = dynamics_enum
        self._use_evt = use_evt
        self._seed = seed

    def generate(
        self,
        n_sims: int,
        n_years: int,
        scenario: Scenario,
        rng: np.random.Generator,
    ) -> NDArray[np.float64]:
        from retire.engine.enhanced_monte_carlo import EnhancedMonteCarloEngine

        engine = EnhancedMonteCarloEngine(
            mean=scenario.expected_return,
            std=scenario.return_std_dev,
            seed=self._seed,
            dynamics=self._dynamics_enum,
            use_evt_tails=self._use_evt,
            historical_returns=None,
        )
        returns, _ = engine.generate_returns(n_sims, n_years)
        return returns


class CorrelatedPortfolioReturnGenerator:
    """Default return generator: correlated multi-asset returns via Cholesky + glide path.

    This is the path taken when dynamics_model is "none". It uses the same
    CorrelatedReturnGenerator and glide-path logic that Simulator previously
    housed directly.

    TODO(P4.3): Once engine/returns/* lands (PRs #76-79), wire this to the
    canonical correlated-returns engine instead of importing from asset_allocation.
    """

    def __init__(
        self,
        seed: int | None = None,
        glide_path_calculator=None,
        use_antithetic: bool = False,
    ) -> None:
        from retire.engine.asset_allocation import CorrelatedReturnGenerator as _CRG

        self._corr_gen = _CRG(seed=seed)
        self._glide_path_calculator = glide_path_calculator
        self._use_antithetic = use_antithetic

    def generate(
        self,
        n_sims: int,
        n_years: int,
        scenario: Scenario,
        rng: np.random.Generator,
    ) -> NDArray[np.float64]:
        from retire.engine.asset_allocation import AssetAllocation, glide_path
        from retire.engine.modern_techniques import generate_antithetic_returns

        if self._glide_path_calculator is not None:
            # Institutional glide path: derive allocation from the calculator
            current_age = scenario.primary.current_age
            allocation_result = self._glide_path_calculator.get_allocation(current_age)

            total_equity = allocation_result.total_equity
            us_eq = total_equity * 0.75
            intl_eq = total_equity * 0.25

            tips_weight = allocation_result.tips
            bond_weight = allocation_result.total_fixed_income - tips_weight
            commodities_weight = getattr(allocation_result, "commodities", 0.0) or 0.0

            weights: dict[str, float] = {
                "us_equity": round(max(0, us_eq), 4),
                "intl_equity": round(max(0, intl_eq), 4),
                "us_bond": round(max(0, bond_weight), 4),
                "tips": round(max(0, tips_weight), 4),
            }
            if commodities_weight > 0:
                weights["commodities"] = round(commodities_weight, 4)

            total = sum(weights.values())
            if total > 0 and abs(total - 1.0) > 0.01:
                weights = {k: v / total for k, v in weights.items()}

            allocation = AssetAllocation(weights=weights)
        else:
            allocation = glide_path(
                current_age=scenario.primary.current_age,
                retirement_age=scenario.primary.retirement_age,
                life_expectancy=scenario.primary.life_expectancy,
            )

        returns: NDArray[np.float64] = self._corr_gen.generate_portfolio_returns(
            allocation=allocation,
            n_simulations=n_sims,
            n_years=n_years,
        )
        if self._use_antithetic:
            returns = generate_antithetic_returns(returns, scenario.expected_return)
        return returns


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

# Maps config.dynamics_model string → concrete generator class (for enhanced models).
# The "none" case is handled separately in Simulator (requires glide-path state).
_ENHANCED_GENERATORS: dict[str, type[EnhancedDynamicsReturnGenerator]] = {
    "mixture": EnhancedDynamicsReturnGenerator,
    "jump_diffusion": EnhancedDynamicsReturnGenerator,
    "stochastic_vol": EnhancedDynamicsReturnGenerator,
    "regime_switching": EnhancedDynamicsReturnGenerator,
    "filtered_historical": EnhancedDynamicsReturnGenerator,
}

# Full registry mapping every known model_id → factory callable.
# Callers that only have a model_id string can use get_return_generator().
_RETURN_GENERATORS: dict[str, type] = {
    "none": CorrelatedPortfolioReturnGenerator,
    **_ENHANCED_GENERATORS,
}


def get_return_generator(model_id: str, **kwargs) -> ReturnGenerator:
    """Return a concrete ReturnGenerator for the given model_id.

    Args:
        model_id: One of "none", "mixture", "jump_diffusion", "stochastic_vol",
            "regime_switching", "filtered_historical".
        **kwargs: Forwarded to the generator constructor (e.g. seed, use_evt).

    Raises:
        ValueError: If model_id is not registered.
    """
    cls = _RETURN_GENERATORS.get(model_id)
    if cls is None:
        raise ValueError(
            f"Unknown return model: {model_id!r}. "
            f"Registered models: {sorted(_RETURN_GENERATORS)}"
        )
    if cls is EnhancedDynamicsReturnGenerator:
        return cls(dynamics_key=model_id, **kwargs)
    return cls(**kwargs)
