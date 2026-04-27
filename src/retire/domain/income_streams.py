"""Income-stream calculation as an injectable component.

Extracted from Simulator god class as part of P4.2d decomposition.

Refs: Architecture review C2 (Simulator god class), M1 (engine not pluggable);
Plan Phase 4.2d.

Design notes
------------
* ``IncomeStreamCalculator`` is a ``@runtime_checkable`` Protocol so tests can
  use ``isinstance`` without importing the concrete class.
* ``compute_year_income`` returns a plain-dict of scalars rather than NDArrays
  because all income sources treated here (SS, pension, real-estate) are
  deterministic — the same for every Monte Carlo path.  The Simulator
  broadcasts to arrays where needed.
* Return keys:
    ``"ordinary"``      — pension / annuity / stream income taxed as ordinary
    ``"capital_gains"`` — stream income taxed at capital-gains rates
    ``"tax_free"``      — tax-free stream income
    ``"social_security"`` — SS benefit including COLA and spouse (0 if
                            age < claiming_age)
    ``"real_estate"``   — net annual cash flow from real-estate assets
                          (does **not** include one-time sale proceeds —
                          those remain in Simulator for P4.2e)

Entanglement note (P4.2d)
--------------------------
Real-estate *sale proceeds* mutate ``taxable[:, year_idx]`` after
``_simulate_year`` returns, so they carry cross-year array state that cannot
be cleanly extracted here.  Only the per-year ``annual_cash_flow`` scalar is
moved into this component; sale-proceeds remain in ``_run_sequential`` with a
``TODO(P4.2e)`` marker.
"""

from __future__ import annotations

import logging
from typing import Protocol, runtime_checkable

from retire.models.income import IncomeTaxTreatment

logger = logging.getLogger(__name__)


@runtime_checkable
class IncomeStreamCalculator(Protocol):
    """Computes per-year guaranteed and semi-guaranteed income sources.

    Implementations encapsulate Social Security (with COLA), pension /
    annuity / part-time income streams, and real-estate cash flows.

    The Protocol is intentionally narrow: only deterministic, per-year
    scalar income is covered.  Stochastic or cross-year income (e.g.
    dividend reinvestment, property-sale proceeds) remains in Simulator.
    """

    def compute_year_income(
        self,
        age: int,
        scenario,
        cumulative_inflation: float,
    ) -> dict[str, float]:
        """Return income breakdown for a single simulation year.

        Args:
            age: Primary person's age at the start of this year.
            scenario: The retirement scenario (provides income_streams,
                real_estate, primary/spouse SS details, inflation_rate).
            cumulative_inflation: Cumulative price-level change since
                retirement start expressed as a fraction (e.g. 0.15 for 15%).
                Used for CPI-indexed streams.

        Returns:
            Dict with float values for each income category:
            * ``"ordinary"``       — ordinary-income streams total
            * ``"capital_gains"``  — capital-gains-taxed streams total
            * ``"tax_free"``       — tax-free streams total
            * ``"social_security"``— SS benefit (0 if age < claiming_age)
            * ``"real_estate"``    — net annual RE cash flow
        """
        ...


class StandardIncomeStreamCalculator:
    """Default implementation — mirrors logic previously inline in Simulator.

    Encapsulates:
    * Social Security benefit calculation with COLA and spouse benefit
      (extracted from ``Simulator._calculate_ss_benefit``).
    * Income-stream enumeration with tax-treatment bucketing
      (extracted from ``Simulator._run_sequential`` lines 1376-1399).
    * Real-estate annual cash-flow aggregation
      (extracted from ``Simulator._run_sequential`` lines 1401-1408,
      *annual_cash_flow only* — sale proceeds remain in Simulator).

    No behaviour change relative to the original inline code is intended.
    Any divergence is a bug and should be fixed here, not in Simulator.

    Args:
        ss_calc_primary: ``SocialSecurityCalculator`` for the primary person.
        ss_calc_spouse: ``SocialSecurityCalculator`` for the spouse, or
            ``None`` if no spouse.
    """

    def __init__(self, ss_calc_primary, ss_calc_spouse=None) -> None:
        self._ss_calc_primary = ss_calc_primary
        self._ss_calc_spouse = ss_calc_spouse

    # ------------------------------------------------------------------
    # Protocol implementation
    # ------------------------------------------------------------------

    def compute_year_income(
        self,
        age: int,
        scenario,
        cumulative_inflation: float,
    ) -> dict[str, float]:
        """Compute per-year income breakdown.

        See ``IncomeStreamCalculator.compute_year_income`` for contract.
        """
        ss_income = self._compute_ss(age, scenario)
        ordinary, cap_gains, tax_free = self._compute_streams(
            age, scenario, cumulative_inflation
        )
        real_estate = self._compute_real_estate(scenario)
        return {
            "ordinary": ordinary,
            "capital_gains": cap_gains,
            "tax_free": tax_free,
            "social_security": ss_income,
            "real_estate": real_estate,
        }

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _compute_ss(self, age: int, scenario) -> float:
        """Calculate Social Security benefit, mirroring _calculate_ss_benefit.

        Returns 0 if the primary person has not yet reached their claiming age.
        Applies COLA using scenario.inflation_rate as a proxy for annual
        SS cost-of-living adjustments.
        """
        primary = scenario.primary

        if age < primary.ss_claiming_age:
            return 0.0

        # Determine PIA (Primary Insurance Amount)
        if primary.estimated_ss_benefit:
            pia = primary.estimated_ss_benefit
        elif primary.earnings_history:
            from retire.domain.social_security import EarningsRecord

            earnings = [
                EarningsRecord(year=e.year, earnings=e.earnings)
                for e in primary.earnings_history
            ]
            aime = self._ss_calc_primary.calculate_aime(earnings)
            pia = self._ss_calc_primary.calculate_pia(aime)
        else:
            logger.warning(
                "No SS benefit estimate or earnings history for %s. "
                "Using default PIA of $2,500/month (national average).",
                primary.name,
            )
            pia = 2500

        # Claiming-age adjustment (early/delayed)
        monthly = self._ss_calc_primary.calculate_benefit_at_age(
            pia, primary.ss_claiming_age
        )
        annual = monthly * 12

        # COLA: years since benefit started
        years_receiving = age - primary.ss_claiming_age
        if years_receiving > 0:
            annual *= (1 + scenario.inflation_rate) ** years_receiving

        # Spouse benefit
        if (
            scenario.spouse is not None
            and self._ss_calc_spouse is not None
            and age >= scenario.spouse.ss_claiming_age
        ):
            spouse = scenario.spouse
            spouse_pia = spouse.estimated_ss_benefit or 1500
            spouse_monthly = self._ss_calc_spouse.calculate_benefit_at_age(
                spouse_pia, spouse.ss_claiming_age
            )
            spouse_annual = spouse_monthly * 12
            spouse_years = age - spouse.ss_claiming_age
            if spouse_years > 0:
                spouse_annual *= (1 + scenario.inflation_rate) ** spouse_years
            annual += spouse_annual

        return annual

    def _compute_streams(
        self,
        age: int,
        scenario,
        cumulative_inflation: float,
    ) -> tuple[float, float, float]:
        """Aggregate income streams into three tax buckets.

        Returns:
            (ordinary, capital_gains, tax_free) totals.
        """
        ordinary = 0.0
        cap_gains = 0.0
        tax_free = 0.0

        for stream in scenario.income_streams:
            if not stream.is_active_at_age(age):
                continue
            amount = stream.get_amount_at_age(age, cumulative_inflation)
            treatment = getattr(stream, "tax_treatment", IncomeTaxTreatment.ORDINARY)
            if treatment == IncomeTaxTreatment.TAX_FREE:
                tax_free += amount
            elif treatment == IncomeTaxTreatment.CAPITAL_GAINS:
                cap_gains += amount
            else:
                ordinary += amount

        return ordinary, cap_gains, tax_free

    def _compute_real_estate(self, scenario) -> float:
        """Sum annual cash flow across all real-estate assets.

        Sale proceeds are intentionally excluded — they are cross-year
        mutations handled by Simulator._run_sequential (TODO P4.2e).
        """
        return sum(
            getattr(prop, "annual_cash_flow", 0.0) for prop in scenario.real_estate
        )
