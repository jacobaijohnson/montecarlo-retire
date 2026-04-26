"""Tax application as an injectable component.

Extracted from Simulator god class as part of P4.2b decomposition.

Refs: Architecture review C2, M1, R2 (tax knowledge leaks); Plan Phase 4.2b.

Design notes
------------
* ``TaxApplier`` is a ``@runtime_checkable`` Protocol so tests can use
  ``isinstance`` without importing the concrete class.
* ``StandardTaxApplier`` wraps an existing ``TaxEngine`` instance (already
  constructed and cached by Simulator) to avoid double-instantiation.
* The Protocol returns ``(federal_tax, state_tax)`` as separate arrays rather
  than a single total so that Simulator's tracking arrays (``federal_taxes``,
  ``state_taxes``) remain populated with the split, preserving output
  backward-compatibility.
* Dividend tax is NOT handled here — that calculation runs on post-balance
  values with different income components and is left in Simulator with a
  TODO(P4.2c).

P3.3 fixes applied in StandardTaxApplier
-----------------------------------------
* Additional Medicare Tax (0.9%) — applies only to wages / self-employment
  income per IRS §3101(b)(2). In the distribution phase all ordinary income
  is pre-tax account withdrawals (RMDs + voluntary) and taxable Social
  Security, none of which are wages. The surcharge incorrectly applied by
  ``TaxEngine.calculate_federal_tax_vectorized`` is subtracted back out.
* Standard deduction — ``TaxEngine.calculate_federal_tax_vectorized`` already
  applies the standard deduction, so Roth-conversion and RMD income
  computations that go through this applier automatically benefit.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

import numpy as np
from numpy.typing import NDArray


def estimate_effective_tax_rate(
    withdrawal_amount: NDArray,
    ss_income: float,
    filing_status,
) -> NDArray:
    """Rough effective-tax-rate estimate used to gross up withdrawal targets.

    This is a simplified heuristic — not a real tax calculation.  It exists
    solely to inflate the gross withdrawal so that, after taxes, the net
    amount meets the spending goal.  Real tax liability is computed separately
    by ``TaxApplier.compute_year_tax``.

    Previously lived as ``Simulator._estimate_effective_tax_rate``.
    Extracted to ``tax_application`` in P4.2e because it is tax knowledge.

    Args:
        withdrawal_amount: Array of withdrawal amounts (shape: ``(n_sims,)``).
        ss_income: Social Security income (scalar, same for all simulations).
        filing_status: Scenario filing status — str or an enum whose string
            representation is compared case-insensitively.

    Returns:
        Array of estimated effective tax rates (shape: ``(n_sims,)``),
        values in ``{0.05, 0.12, 0.18, 0.25}``.
    """
    fs_str = (
        filing_status.lower()
        if isinstance(filing_status, str)
        else str(filing_status).lower()
    )

    # Approximate taxable income: ~50 % of withdrawals are pre-tax,
    # ~50 % of SS is taxable.
    estimated_taxable_income = withdrawal_amount * 0.5 + ss_income * 0.5

    if fs_str == "married_filing_jointly":
        low_threshold = 30_000
        mid_threshold = 100_000
        high_threshold = 200_000
    else:
        low_threshold = 15_000
        mid_threshold = 50_000
        high_threshold = 100_000

    effective_rates = np.zeros_like(estimated_taxable_income)
    effective_rates[estimated_taxable_income < low_threshold] = 0.05
    effective_rates[
        (estimated_taxable_income >= low_threshold)
        & (estimated_taxable_income < mid_threshold)
    ] = 0.12
    effective_rates[
        (estimated_taxable_income >= mid_threshold)
        & (estimated_taxable_income < high_threshold)
    ] = 0.18
    effective_rates[estimated_taxable_income >= high_threshold] = 0.25

    return effective_rates


@runtime_checkable
class TaxApplier(Protocol):
    """Computes per-sim, per-year federal + state tax from income breakdown.

    Returns a ``(federal_tax, state_tax)`` pair of shape-``(n_sims,)`` arrays.
    Callers that only need total tax can sum the two arrays.
    """

    def compute_year_tax(
        self,
        year: int,
        ordinary_income: NDArray[np.float64],
        capital_gains: NDArray[np.float64],
        ss_income: NDArray[np.float64],
        rmd_income: NDArray[np.float64],
        _scenario_filing_status,
        _state_of_residence: str,
    ) -> tuple[NDArray[np.float64], NDArray[np.float64]]: ...


class StandardTaxApplier:
    """Default: federal + state via TaxEngine with P3.3 Additional Medicare fix.

    Encapsulates what was previously inline in
    ``Simulator._simulate_distribution_year`` (simulator.py:1752-1764).

    Additional Medicare Tax fix
    ---------------------------
    ``TaxEngine.calculate_federal_tax_vectorized`` applies the 0.9% Additional
    Medicare surcharge to *all* ordinary income above the threshold.  Per IRS
    §3101(b)(2) the surcharge applies only to wages and self-employment income.
    Pre-tax account withdrawals (RMDs, voluntary traditional IRA/401k
    distributions) and taxable Social Security are not wages.  This class
    subtracts the incorrectly applied surcharge before returning
    ``federal_tax``.

    For scenarios with actual wage income (e.g., part-time work in early
    retirement), a subclass should override ``compute_year_tax`` and pass the
    wage portion to a custom Additional Medicare calculation.

    TODO(P4.2b): IRMAA tier lookup is not yet included here.  IRMAA affects
    Medicare Part B/D premiums (an expense item), not income tax liability.
    Tracked separately.
    """

    def __init__(self, tax_engine) -> None:
        """
        Args:
            tax_engine: A configured ``TaxEngine`` instance
                (``retire.engine.tax_engine.TaxEngine``).  Simulator passes
                the already-cached engine so construction is free.
        """
        self._engine = tax_engine

    def compute_year_tax(
        self,
        year: int,
        ordinary_income: NDArray[np.float64],
        capital_gains: NDArray[np.float64],
        ss_income: NDArray[np.float64],
        rmd_income: NDArray[np.float64],
        _scenario_filing_status=None,
        _state_of_residence: str = "",
    ) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
        """Compute ``(federal_tax, state_tax)`` for one simulation year.

        Args:
            year: Year index used as ``year_offset`` for bracket inflation
                inside ``TaxEngine``.
            ordinary_income: Pre-tax account withdrawals *before* SS taxation
                is added (shape: ``n_sims``).  Corresponds to ``from_pretax``
                in ``_simulate_distribution_year``.
            capital_gains: Realised capital gains from taxable-account
                withdrawals (shape: ``n_sims``).
            ss_income: Raw Social Security benefit (scalar broadcast or
                ``n_sims`` array).  The taxable portion is derived internally
                using the provisional-income formula.
            rmd_income: Portion of ``ordinary_income`` sourced from RMDs or
                voluntary pre-tax withdrawals.  Used to identify non-wage
                income for the P3.3 Additional Medicare fix.  In the
                retirement distribution phase this equals ``ordinary_income``
                (all pre-tax withdrawals are non-wage).
            _scenario_filing_status: Unused; present for protocol uniformity
                and future multi-scenario routing.
            _state_of_residence: Unused; the wrapped ``TaxEngine`` is already
                configured with the correct state.  Present for protocol
                uniformity.

        Returns:
            ``(federal_tax, state_tax)`` — both ``float64`` arrays of shape
            ``(n_sims,)``.
        """
        # ------------------------------------------------------------------
        # Step 1: Taxable portion of Social Security (provisional-income rule)
        # ------------------------------------------------------------------
        taxable_ss = self._engine.calculate_ss_taxation_vectorized(
            ss_income, ordinary_income, year
        )
        total_ordinary = ordinary_income + taxable_ss

        # ------------------------------------------------------------------
        # Step 2: Federal tax via vectorized engine.
        # Includes: bracket tax on ordinary income (net of standard deduction),
        # capital gains tax (stacked correctly), NIIT, and — incorrectly —
        # Additional Medicare Tax on all ordinary income.
        # ------------------------------------------------------------------
        federal_tax = self._engine.calculate_federal_tax_vectorized(
            total_ordinary, capital_gains, year
        )

        # ------------------------------------------------------------------
        # Step 3 (P3.3 fix): Remove Additional Medicare surcharge on non-wage
        # income.  rmd_income + taxable_ss = total non-wage ordinary income
        # in the distribution phase (RMDs and SS are not wages).  Per IRS
        # §3101(b)(2) the 0.9% surcharge must not apply to this portion.
        # ------------------------------------------------------------------
        medicare_threshold = self._engine.additional_medicare_threshold
        medicare_rate = self._engine.additional_medicare_rate
        non_wage_ordinary = rmd_income + taxable_ss
        non_wage_surcharge = (
            np.maximum(0.0, non_wage_ordinary - medicare_threshold) * medicare_rate
        )
        federal_tax = np.maximum(0.0, federal_tax - non_wage_surcharge)

        # ------------------------------------------------------------------
        # Step 4: State tax
        # ------------------------------------------------------------------
        state_tax = self._engine.calculate_state_tax_vectorized(total_ordinary, year)

        return federal_tax, state_tax
