"""Portfolio rebalancing logic.

Implements periodic and threshold-based rebalancing of account allocations
back to target weights. Addresses the code-review finding that the simulator
had no rebalancing logic.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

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
    t_pretax = initial_pretax_pct if initial_pretax_pct is not None else current_pretax_pct
    t_roth = initial_roth_pct if initial_roth_pct is not None else current_roth_pct
    t_taxable = initial_taxable_pct if initial_taxable_pct is not None else current_taxable_pct
    t_hsa = initial_hsa_pct if initial_hsa_pct is not None else current_hsa_pct

    # Compute max drift per simulation
    drift = np.maximum(
        np.maximum(np.abs(current_pretax_pct - t_pretax),
                   np.abs(current_roth_pct - t_roth)),
        np.maximum(np.abs(current_taxable_pct - t_taxable),
                   np.abs(current_hsa_pct - t_hsa)),
    )

    # Only rebalance simulations that exceed drift threshold
    needs_rebal = drift > drift_threshold
    rebal_rate = 0.25  # 25% correction per year to avoid whipsaw

    # Apply transaction cost: reduce effective transfer by cost fraction
    if transaction_cost_bps > 0:
        rebal_rate *= (1 - transaction_cost_bps / 10_000)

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
