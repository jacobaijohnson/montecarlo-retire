"""Withdrawal routing as an injectable component.

Extracted from Simulator god class as part of P4.2c decomposition.

Refs: Architecture review C2 (Simulator god class), M1 (engine not pluggable);
Plan Phase 4.2c.

Design notes
------------
* ``WithdrawalRouter`` is a ``@runtime_checkable`` Protocol so tests can use
  ``isinstance`` without importing the concrete class.
* The Protocol method signature mirrors ``TaxApplier`` conventions: a
  ``balances_by_type`` dict carries all per-bucket NDArray inputs so the
  signature remains stable as new account types are added.
* ``balances_by_type`` expected keys: ``"taxable"``, ``"pretax"``, ``"roth"``,
  ``"hsa"``, ``"cost_basis"``, ``"rmd"``.  Missing optional keys default to
  zero arrays so callers need not pre-populate them.
* Return dict keys: ``"pretax"``, ``"roth"``, ``"taxable"``, ``"hsa"``,
  ``"cap_gains"`` — all ``float64`` arrays of shape ``(n_sims,)``.

Relationship to withdrawal.py strategies
-----------------------------------------
Strategies in ``withdrawal.py`` (FixedPercentage, Guardrails, VPW …) compute
the **target withdrawal amount** from portfolio state.  This module decides
**which accounts to draw from** once the target is known — the sourcing
decision, not the sizing decision.

Entanglement note (P4.2c)
--------------------------
The routing logic is cleanly separable from the year-loop's balance-mutation
sequence.  This module extracts the *sourcing decision* (which buckets, in what
order, how much from each).  The actual balance mutation (``post_pretax =
prev_pretax - from_pretax`` etc.) remains in ``Simulator._simulate_distribution_year``
with a TODO for P4.2d if further decomposition is warranted.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

import numpy as np
from numpy.typing import NDArray


@runtime_checkable
class WithdrawalRouter(Protocol):
    """Routes a target withdrawal across accounts following a strategy.

    Implementations decide *which* accounts to draw from and *in what order*
    to fund a year's spending need.  They do **not** mutate balances; they
    return per-bucket withdrawal amounts that the caller applies.
    """

    def route_withdrawal(
        self,
        target_amount: NDArray[np.float64],
        balances_by_type: dict[str, NDArray[np.float64]],
        scenario,
        year: int,
    ) -> dict[str, NDArray[np.float64]]:
        """Determine per-account-type withdrawal amounts.

        Args:
            target_amount: Per-sim required withdrawal (shape: ``n_sims``).
                This is the net amount needed from the portfolio after
                guaranteed income (SS, annuity) has been subtracted, and
                after grossing-up for taxes.
            balances_by_type: Current account balances and auxiliary arrays.
                Standard keys (all ``float64``, shape ``(n_sims,)``):
                * ``"taxable"``   — taxable brokerage balance
                * ``"pretax"``    — traditional 401k / IRA balance
                * ``"roth"``      — Roth 401k / IRA balance
                * ``"hsa"``       — HSA balance
                * ``"cost_basis"`` — taxable cost basis (default: zeros)
                * ``"rmd"``       — Required Minimum Distribution obligation
                                    (default: zeros)
            scenario: The retirement scenario object.  Available for routing
                strategies that inspect scenario attributes (e.g., tax state,
                filing status for bracket-aware ordering).  Currently unused
                by ``StandardWithdrawalRouter``.
            year: Simulation year index.  Available for time-aware strategies.

        Returns:
            Dict with keys ``"pretax"``, ``"roth"``, ``"taxable"``, ``"hsa"``,
            ``"cap_gains"`` — all ``float64`` arrays of shape ``(n_sims,)``.

            * Withdrawals are capped at their respective account balances
              (no negative balances generated here).
            * ``cap_gains`` represents the realised capital-gains portion of
              the taxable withdrawal (used by ``TaxApplier``).
            * The sum ``pretax + roth + taxable + hsa`` equals
              ``target_amount`` where balances allow; it may exceed
              ``target_amount`` when the RMD obligation forces a mandatory
              pretax withdrawal larger than the target.
        """
        ...


class StandardWithdrawalRouter:
    """Tax-efficient default order: RMD → taxable → additional pretax → HSA → Roth.

    Replicates exactly the sourcing logic previously inline in
    ``Simulator._simulate_distribution_year`` (P4.2c extraction).

    Ordering rationale
    ------------------
    1. **RMDs** — mandatory IRS distribution from pre-tax accounts; no choice.
    2. **Taxable** — subject to long-term capital-gains rates (0/15/20%),
       typically cheaper than ordinary-income rates on pre-tax distributions.
    3. **Additional pre-tax** — fills remaining need; ordinary-income but
       depletes the bucket driving future RMD pressure.
    4. **HSA** — tax-free for qualified medical expenses; after age 65 any
       purpose qualifies penalty-free.  Preserved longer than Roth because
       medical expenses tend to rise late in retirement.
    5. **Roth** — tax-free growth; last resort to maximise compounding.

    No behaviour change relative to the original inline code is intended.
    Any divergence from the original is a bug and should be fixed in this
    class, not in Simulator.
    """

    def route_withdrawal(
        self,
        target_amount: NDArray[np.float64],
        balances_by_type: dict[str, NDArray[np.float64]],
        scenario=None,
        year: int = 0,
    ) -> dict[str, NDArray[np.float64]]:
        """Route withdrawal using tax-efficient sequential ordering.

        See class docstring for ordering details.
        """
        prev_pretax = balances_by_type["pretax"]
        prev_roth = balances_by_type["roth"]
        prev_taxable = balances_by_type["taxable"]
        prev_hsa = balances_by_type["hsa"]
        cost_basis = balances_by_type.get("cost_basis", np.zeros_like(prev_taxable))
        rmd = balances_by_type.get("rmd", np.zeros_like(prev_pretax))

        remaining = target_amount.copy()

        # 1. RMDs first (mandatory from pre-tax)
        from_pretax = np.minimum(rmd, prev_pretax)
        remaining = np.maximum(0, remaining - from_pretax)

        # 2. Taxable (favorable capital gains rates)
        from_taxable = np.minimum(remaining, prev_taxable)
        remaining = np.maximum(0, remaining - from_taxable)

        # Capital gains from taxable withdrawals
        with np.errstate(divide="ignore", invalid="ignore"):
            gains_ratio = np.where(
                prev_taxable > 0,
                np.maximum(0, prev_taxable - cost_basis) / prev_taxable,
                0,
            )
        cap_gains = from_taxable * gains_ratio

        # 3. Additional pre-tax (fill remaining need)
        additional_pretax = np.minimum(remaining, prev_pretax - from_pretax)
        from_pretax = from_pretax + additional_pretax
        remaining = np.maximum(0, remaining - additional_pretax)

        # 4. HSA (tax-free for qualified medical; penalty-free after age 65)
        from_hsa = np.minimum(remaining, prev_hsa)
        remaining = np.maximum(0, remaining - from_hsa)

        # 5. Roth (last resort — tax-free growth)
        from_roth = np.minimum(remaining, prev_roth)

        return {
            "pretax": from_pretax,
            "roth": from_roth,
            "taxable": from_taxable,
            "hsa": from_hsa,
            "cap_gains": cap_gains,
        }


class ProportionalWithdrawalRouter:
    """Pro-rata withdrawal across all accounts (alternative for tax-bracket smoothing).

    Each account is drawn down proportionally to its current share of the
    total portfolio, independent of tax treatment.  This avoids over-depleting
    any single account type and can smooth tax liability across years at the
    cost of not optimising the marginal-rate ordering.

    Use case
    --------
    Scenarios where the investor prefers predictable account-level ratios over
    year-to-year tax minimisation, or when modelling a naive "touch everything
    equally" baseline for comparison.

    RMD compliance
    --------------
    After the pro-rata split, any RMD shortfall from pretax is satisfied by
    pulling additional funds from the pretax account (still capped at the
    available pretax balance).  This ensures IRS mandatory distribution rules
    are not violated even in the proportional model.
    """

    def route_withdrawal(
        self,
        target_amount: NDArray[np.float64],
        balances_by_type: dict[str, NDArray[np.float64]],
        scenario=None,
        year: int = 0,
    ) -> dict[str, NDArray[np.float64]]:
        """Route withdrawal pro-rata across account types.

        See class docstring for behaviour details.
        """
        prev_pretax = balances_by_type["pretax"]
        prev_roth = balances_by_type["roth"]
        prev_taxable = balances_by_type["taxable"]
        prev_hsa = balances_by_type["hsa"]
        cost_basis = balances_by_type.get("cost_basis", np.zeros_like(prev_taxable))
        rmd = balances_by_type.get("rmd", np.zeros_like(prev_pretax))

        total = prev_pretax + prev_roth + prev_taxable + prev_hsa
        # Guard against zero-balance portfolios
        safe_total = np.maximum(total, 1e-10)

        # Effective target must at least cover the RMD obligation, but cannot
        # exceed the total available balance.
        effective_target = np.minimum(np.maximum(target_amount, rmd), total)

        # Pro-rata fractions based on current balances
        pretax_frac = prev_pretax / safe_total
        roth_frac = prev_roth / safe_total
        taxable_frac = prev_taxable / safe_total
        hsa_frac = prev_hsa / safe_total

        # Apply fractions, capped at each account's balance
        from_pretax = np.minimum(effective_target * pretax_frac, prev_pretax)
        from_roth = np.minimum(effective_target * roth_frac, prev_roth)
        from_taxable = np.minimum(effective_target * taxable_frac, prev_taxable)
        from_hsa = np.minimum(effective_target * hsa_frac, prev_hsa)

        # RMD compliance: if the pretax fraction is insufficient, pull the
        # shortfall from pretax (still bounded by remaining pretax balance).
        rmd_shortfall = np.maximum(0, rmd - from_pretax)
        extra_pretax = np.minimum(rmd_shortfall, prev_pretax - from_pretax)
        from_pretax = from_pretax + extra_pretax

        # Capital gains from taxable withdrawals
        with np.errstate(divide="ignore", invalid="ignore"):
            gains_ratio = np.where(
                prev_taxable > 0,
                np.maximum(0, prev_taxable - cost_basis) / prev_taxable,
                0,
            )
        cap_gains = from_taxable * gains_ratio

        return {
            "pretax": from_pretax,
            "roth": from_roth,
            "taxable": from_taxable,
            "hsa": from_hsa,
            "cap_gains": cap_gains,
        }
