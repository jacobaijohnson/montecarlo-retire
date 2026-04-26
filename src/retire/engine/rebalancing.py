"""Portfolio rebalancing logic.

Implements periodic and threshold-based rebalancing of account allocations
back to target weights. Addresses the code-review finding that the simulator
had no rebalancing logic.

P4.2d: Added ``Rebalancer`` Protocol and two concrete implementations
(``TargetWeightRebalancer``, ``GlidePathRebalancer``) as injectable
components.  The existing standalone functions (``rebalance_accounts``,
``rebalance_vectorized``) are preserved unchanged so callers that import
them directly are unaffected.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional, Protocol, runtime_checkable

import numpy as np
from numpy.typing import NDArray


class RebalanceFrequency(str, Enum):
    """How often to rebalance."""

    NEVER = "never"
    ANNUAL = "annual"
    SEMI_ANNUAL = "semi_annual"
    QUARTERLY = "quarterly"
    THRESHOLD = "threshold"  # Only when drift exceeds threshold


class RebalanceConfig:
    """Configuration for portfolio rebalancing.

    Args:
        frequency: How often to rebalance
        drift_threshold: Trigger rebalance when any asset drifts more than
            this percentage from target (used with THRESHOLD frequency).
            E.g., 0.05 means rebalance when any asset is ±5% from target.
        tax_aware: If True, prefer rebalancing in tax-advantaged accounts
            to avoid triggering capital gains.
    """

    def __init__(
        self,
        frequency: RebalanceFrequency = RebalanceFrequency.ANNUAL,
        drift_threshold: float = 0.05,
        tax_aware: bool = True,
    ) -> None:
        self.frequency = frequency
        self.drift_threshold = drift_threshold
        self.tax_aware = tax_aware

    def should_rebalance(self, year: int) -> bool:
        """Determine if rebalancing should occur this year.

        Simulation steps in years, so sub-annual frequencies (quarterly,
        semi-annual) are equivalent to annual rebalancing at this granularity.

        Args:
            year: Years since simulation start (0-based).
        """
        return self.frequency != RebalanceFrequency.NEVER


def calculate_drift(
    current_weights: dict[str, float],
    target_weights: dict[str, float],
) -> float:
    """Calculate maximum absolute drift from target allocation.

    Returns:
        Maximum drift across all asset classes.
    """
    max_drift = 0.0
    all_keys = set(current_weights.keys()) | set(target_weights.keys())
    for key in all_keys:
        current = current_weights.get(key, 0.0)
        target = target_weights.get(key, 0.0)
        max_drift = max(max_drift, abs(current - target))
    return max_drift


def rebalance_accounts(
    pretax_balance: float,
    roth_balance: float,
    taxable_balance: float,
    hsa_balance: float,
    target_pretax_pct: float,
    target_roth_pct: float,
    target_taxable_pct: float,
    target_hsa_pct: float,
    config: RebalanceConfig,
) -> tuple[float, float, float, float, float]:
    """Rebalance across account types to maintain target allocation.

    Note: In practice, rebalancing happens WITHIN accounts (between funds),
    not between account types (which would be taxable events). This simplified
    model captures the effect of rebalancing on portfolio risk.

    Returns:
        Tuple of (pretax, roth, taxable, hsa, realized_gains)
        where realized_gains represents capital gains triggered by
        rebalancing in taxable accounts.
    """
    total = pretax_balance + roth_balance + taxable_balance + hsa_balance
    if total <= 0:
        return pretax_balance, roth_balance, taxable_balance, hsa_balance, 0.0

    # Current weights
    current_weights = {
        "pretax": pretax_balance / total,
        "roth": roth_balance / total,
        "taxable": taxable_balance / total,
        "hsa": hsa_balance / total,
    }
    target_weights = {
        "pretax": target_pretax_pct,
        "roth": target_roth_pct,
        "taxable": target_taxable_pct,
        "hsa": target_hsa_pct,
    }

    # Check if rebalancing is needed (threshold mode)
    if config.frequency == RebalanceFrequency.THRESHOLD:
        drift = calculate_drift(current_weights, target_weights)
        if drift < config.drift_threshold:
            return pretax_balance, roth_balance, taxable_balance, hsa_balance, 0.0

    # Rebalance to target
    new_pretax = total * target_pretax_pct
    new_roth = total * target_roth_pct
    new_taxable = total * target_taxable_pct
    new_hsa = total * target_hsa_pct

    # Estimate realized gains from taxable rebalancing
    taxable_change = new_taxable - taxable_balance
    if taxable_change < 0 and taxable_balance > 0:
        # Simplified capital gains estimate: assumes 50% of rebalancing sales are gains.
        # Actual gains depend on cost basis, holding period, and lot selection.
        realized_gains = abs(taxable_change) * 0.50
    else:
        realized_gains = 0.0

    if config.tax_aware:
        # Assumes 70% of rebalancing can be done tax-free (via new contributions,
        # tax-advantaged accounts, or tax-loss harvesting).
        realized_gains *= 0.3

    return new_pretax, new_roth, new_taxable, new_hsa, realized_gains


def rebalance_vectorized(
    pretax: NDArray,
    roth: NDArray,
    taxable: NDArray,
    hsa: NDArray,
    initial_pretax_pct: Optional[NDArray] = None,
    initial_roth_pct: Optional[NDArray] = None,
    initial_taxable_pct: Optional[NDArray] = None,
    initial_hsa_pct: Optional[NDArray] = None,
    drift_threshold: float = 0.05,
    transaction_cost_bps: float = 0.0,
) -> tuple[NDArray, NDArray, NDArray, NDArray]:
    """Vectorized rebalancing across simulations.

    Rebalances each simulation's account balances partially toward the
    target allocation (derived from initial or supplied target percentages).
    Uses 25% annual rebalancing rate to avoid whipsaw.

    Args:
        pretax, roth, taxable, hsa: Balance arrays (n_simulations,)
        initial_pretax_pct: Target pretax fraction (n_sims,) — if None,
            uses equal-weight fallback: pretax/(pretax+roth+taxable+hsa)
            computed from the initial balances provided
        initial_roth_pct: Target roth fraction
        initial_taxable_pct: Target taxable fraction
        initial_hsa_pct: Target HSA fraction
        drift_threshold: Skip rebalancing for sims with max drift below this
        transaction_cost_bps: Transaction cost in basis points (e.g. 10 = 10 bps).
            When non-zero, transfer amounts are reduced by cost / 10_000.

    Returns:
        Rebalanced (pretax, roth, taxable, hsa) arrays.
    """
    total = pretax + roth + taxable + hsa
    safe_total = np.maximum(total, 1e-10)

    current_pretax_pct = pretax / safe_total
    current_roth_pct = roth / safe_total
    current_taxable_pct = taxable / safe_total
    current_hsa_pct = hsa / safe_total

    # Use supplied target or fall back to current proportions (no-op)
    t_pretax = (
        initial_pretax_pct if initial_pretax_pct is not None else current_pretax_pct
    )
    t_roth = initial_roth_pct if initial_roth_pct is not None else current_roth_pct
    t_taxable = (
        initial_taxable_pct if initial_taxable_pct is not None else current_taxable_pct
    )
    t_hsa = initial_hsa_pct if initial_hsa_pct is not None else current_hsa_pct

    # Compute max drift per simulation
    drift = np.maximum(
        np.maximum(
            np.abs(current_pretax_pct - t_pretax), np.abs(current_roth_pct - t_roth)
        ),
        np.maximum(
            np.abs(current_taxable_pct - t_taxable), np.abs(current_hsa_pct - t_hsa)
        ),
    )

    # Only rebalance simulations that exceed drift threshold
    needs_rebal = drift > drift_threshold
    rebal_rate = 0.25  # 25% correction per year to avoid whipsaw

    # Apply transaction cost: reduce effective transfer by cost fraction
    if transaction_cost_bps > 0:
        rebal_rate *= 1 - transaction_cost_bps / 10_000

    new_pretax = np.where(
        needs_rebal,
        pretax + rebal_rate * (total * t_pretax - pretax),
        pretax,
    )
    new_roth = np.where(
        needs_rebal,
        roth + rebal_rate * (total * t_roth - roth),
        roth,
    )
    new_taxable = np.where(
        needs_rebal,
        taxable + rebal_rate * (total * t_taxable - taxable),
        taxable,
    )
    new_hsa = np.where(
        needs_rebal,
        hsa + rebal_rate * (total * t_hsa - hsa),
        hsa,
    )

    # Ensure non-negative
    new_pretax = np.maximum(new_pretax, 0)
    new_roth = np.maximum(new_roth, 0)
    new_taxable = np.maximum(new_taxable, 0)
    new_hsa = np.maximum(new_hsa, 0)

    return new_pretax, new_roth, new_taxable, new_hsa


# ---------------------------------------------------------------------------
# P4.2d: Rebalancer Protocol and concrete implementations
# ---------------------------------------------------------------------------


@runtime_checkable
class Rebalancer(Protocol):
    """Rebalances account allocations for a single simulation year.

    Implementations receive current per-simulation balances and return
    rebalanced balances.  They must **not** create or destroy money: the
    total balance across the four account types is preserved.

    Expected ``balances_by_type`` keys (all ``float64`` arrays of shape
    ``(n_sims,)``): ``"pretax"``, ``"roth"``, ``"taxable"``, ``"hsa"``.

    Return dict has the same four keys with rebalanced values.
    """

    def rebalance(
        self,
        balances_by_type: dict[str, NDArray[np.float64]],
        scenario,
        year: int,
    ) -> dict[str, NDArray[np.float64]]:
        """Rebalance one year's account balances.

        Args:
            balances_by_type: Current balances. Required keys:
                ``"pretax"``, ``"roth"``, ``"taxable"``, ``"hsa"``.
            scenario: Retirement scenario (available for strategy-specific
                inspection, e.g. glide-path philosophy).
            year: Simulation year index (0-based from retirement start).

        Returns:
            Dict with same four keys; total balance preserved per sim.
        """
        ...


class TargetWeightRebalancer:
    """Rebalances toward fixed initial-allocation target weights.

    Replicates exactly the ``rebalance_vectorized`` call previously inline
    in ``Simulator._simulate_distribution_year`` (P4.2d extraction).

    Uses a 25% annual correction rate toward the target weights so that
    portfolios that have drifted beyond ``drift_threshold`` are nudged back
    gradually rather than snapped instantly.

    Args:
        initial_pretax_pct: Target pre-tax fraction of total portfolio.
        initial_roth_pct: Target Roth fraction.
        initial_taxable_pct: Target taxable fraction.
        initial_hsa_pct: Target HSA fraction.
        config: ``RebalanceConfig`` controlling frequency and drift threshold.
            Defaults to annual rebalancing with 5% drift threshold.
    """

    def __init__(
        self,
        initial_pretax_pct: float,
        initial_roth_pct: float,
        initial_taxable_pct: float,
        initial_hsa_pct: float,
        config: Optional[RebalanceConfig] = None,
    ) -> None:
        self._pretax_pct = initial_pretax_pct
        self._roth_pct = initial_roth_pct
        self._taxable_pct = initial_taxable_pct
        self._hsa_pct = initial_hsa_pct
        self._config = config if config is not None else RebalanceConfig()

    def rebalance(
        self,
        balances_by_type: dict[str, NDArray[np.float64]],
        scenario=None,
        year: int = 0,
    ) -> dict[str, NDArray[np.float64]]:
        """Rebalance toward fixed target weights.

        Returns ``balances_by_type`` unchanged if the frequency schedule says
        to skip this year, or if no initial allocation is defined (all-zero
        target percents).
        """
        if not self._config.should_rebalance(year):
            return balances_by_type

        total_target = (
            self._pretax_pct + self._roth_pct + self._taxable_pct + self._hsa_pct
        )
        if total_target <= 0:
            return balances_by_type

        pretax = balances_by_type["pretax"]
        roth = balances_by_type["roth"]
        taxable = balances_by_type["taxable"]
        hsa = balances_by_type["hsa"]
        n_sims = len(pretax)

        new_pretax, new_roth, new_taxable, new_hsa = rebalance_vectorized(
            pretax=pretax,
            roth=roth,
            taxable=taxable,
            hsa=hsa,
            initial_pretax_pct=np.full(n_sims, self._pretax_pct),
            initial_roth_pct=np.full(n_sims, self._roth_pct),
            initial_taxable_pct=np.full(n_sims, self._taxable_pct),
            initial_hsa_pct=np.full(n_sims, self._hsa_pct),
            drift_threshold=self._config.drift_threshold,
        )
        return {
            "pretax": new_pretax,
            "roth": new_roth,
            "taxable": new_taxable,
            "hsa": new_hsa,
        }


class GlidePathRebalancer:
    """Age-based glide-path rebalancer.

    Shifts the target equity fraction as the retiree ages, using the
    ``110 – age`` rule clamped to [20%, 90%].  Equity is spread across
    pre-tax, Roth, and taxable accounts proportionally to their current
    balances; the residual goes to HSA (treated as fixed-income/cash).

    Use case
    --------
    Scenarios that want the portfolio to become more conservative over time
    rather than holding a fixed asset allocation.

    Args:
        retirement_age: Age at simulation year 0 (used to derive current age
            from the ``year`` parameter passed to ``rebalance``).
        config: ``RebalanceConfig`` controlling frequency and drift threshold.
    """

    def __init__(
        self,
        retirement_age: int = 65,
        config: Optional[RebalanceConfig] = None,
    ) -> None:
        self._retirement_age = retirement_age
        self._config = config if config is not None else RebalanceConfig()

    def rebalance(
        self,
        balances_by_type: dict[str, NDArray[np.float64]],
        scenario=None,
        year: int = 0,
    ) -> dict[str, NDArray[np.float64]]:
        """Rebalance toward an age-based equity target.

        Equity target = max(0.20, min(0.90, (110 - age) / 100)).
        """
        if not self._config.should_rebalance(year):
            return balances_by_type

        pretax = balances_by_type["pretax"]
        roth = balances_by_type["roth"]
        taxable = balances_by_type["taxable"]
        hsa = balances_by_type["hsa"]

        # Derive current age from retirement_age and year index
        retirement_age = self._retirement_age
        if scenario is not None:
            retirement_age = getattr(
                getattr(scenario, "primary", None), "retirement_age", retirement_age
            )
        age = retirement_age + year
        equity_target_pct = float(np.clip((110 - age) / 100, 0.20, 0.90))

        total = pretax + roth + taxable + hsa
        equity_current = pretax + roth + taxable

        # Scale equity bucket toward target; hsa absorbs the remainder
        safe_equity = np.maximum(equity_current, 1e-10)
        equity_target_abs = total * equity_target_pct

        # Cap so equity doesn't exceed total (safety guard)
        equity_target_abs = np.minimum(equity_target_abs, total)
        scale = equity_target_abs / safe_equity

        new_pretax = np.maximum(pretax * scale, 0.0)
        new_roth = np.maximum(roth * scale, 0.0)
        new_taxable = np.maximum(taxable * scale, 0.0)
        new_hsa = np.maximum(total - new_pretax - new_roth - new_taxable, 0.0)

        return {
            "pretax": new_pretax,
            "roth": new_roth,
            "taxable": new_taxable,
            "hsa": new_hsa,
        }
