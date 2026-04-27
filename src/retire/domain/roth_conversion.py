"""Roth conversion planning as an injectable component.

Extracted from ``Simulator._calculate_roth_conversion`` as part of the
P4.2e final decomposition.

Design notes
------------
* ``RothConversionPlanner`` is a ``@runtime_checkable`` Protocol so tests can
  use ``isinstance`` without importing the concrete class.
* ``StandardRothConversionPlanner`` mirrors the bracket-filling logic that was
  previously an unused (dead-code) method on Simulator.
* ``NoOpRothConversionPlanner`` is a lightweight sentinel for the common case
  where Roth conversion is disabled — avoids conditional checks inside the
  year loop.

Refs: Architecture review C2 (Simulator god class); Plan Phase 4.2e.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

import numpy as np
from numpy.typing import NDArray


@runtime_checkable
class RothConversionPlanner(Protocol):
    """Decides how much pre-tax balance to convert to Roth each year.

    Returns ``(conversion_amount, tax_on_conversion)`` — both arrays of
    shape ``(n_sims,)``.  Callers that disable Roth conversion should use
    ``NoOpRothConversionPlanner`` (or pass ``roth_planner=None`` to
    Simulator, which will default to the no-op).
    """

    def plan_year_conversion(
        self,
        pretax_balance: NDArray,
        age: int,
        other_income: float,
        year_idx: int,
    ) -> tuple[NDArray, NDArray]: ...


class NoOpRothConversionPlanner:
    """Returns zero conversion — used when Roth conversion is disabled."""

    def plan_year_conversion(
        self,
        pretax_balance: NDArray,
        age: int,
        other_income: float,
        year_idx: int,
    ) -> tuple[NDArray, NDArray]:
        zeros = np.zeros_like(pretax_balance)
        return zeros, zeros


class StandardRothConversionPlanner:
    """Bracket-filling Roth conversion strategy.

    Fills up to the 12 % federal tax bracket during the conversion window
    (retirement age → RMD start age by default) to reduce future RMD tax
    burden.  Mirrors the logic previously inline in
    ``Simulator._calculate_roth_conversion``.

    Args:
        tax_engine: Configured ``TaxEngine`` instance (used for scalar
            ``calculate_federal_tax`` calls to compute the tax cost of each
            conversion tranche).
        scenario: The retirement scenario (provides filing status, ages, and
            Roth-conversion settings).
        rmd_calc: Primary person's ``RMDCalculator`` — used to read
            ``rmd_start_age`` as the default end of the conversion window.
    """

    def __init__(
        self,
        tax_engine,
        scenario,
        rmd_calc,
    ) -> None:
        self._tax_engine = tax_engine
        self._scenario = scenario
        self._rmd_calc = rmd_calc

        # Read Roth-conversion settings once from scenario
        self._enabled: bool = bool(getattr(scenario, "roth_conversion_strategy", False))
        self._limit: float = float(getattr(scenario, "roth_conversion_limit", 50_000))
        self._start_age: int | None = getattr(
            scenario, "roth_conversion_start_age", None
        )
        self._end_age: int | None = getattr(scenario, "roth_conversion_end_age", None)

    def plan_year_conversion(
        self,
        pretax_balance: NDArray,
        age: int,
        other_income: float,
        year_idx: int,
    ) -> tuple[NDArray, NDArray]:
        """Return ``(conversion_amount, tax_on_conversion)`` arrays.

        Returns zero arrays when:
        * Roth conversion is disabled in the scenario.
        * ``age`` falls outside the conversion window.

        Args:
            pretax_balance: Pre-tax account balances for all simulations
                (shape: ``(n_sims,)``).
            age: Current age of the primary person.
            other_income: Other taxable income for the year (SS, pensions …).
                Scalar — the same for all simulations in the vectorised loop.
            year_idx: Year index within the simulation horizon; used as the
                ``year_offset`` when calling ``TaxEngine.calculate_federal_tax``.

        Returns:
            ``(conversion, tax_on_conversion)`` — float64 arrays of shape
            ``(n_sims,)``.
        """
        if not self._enabled:
            zeros = np.zeros_like(pretax_balance)
            return zeros, zeros

        rmd_start_age: int = self._rmd_calc.rmd_start_age
        retirement_age: int = self._scenario.primary.retirement_age

        conversion_start = (
            self._start_age if self._start_age is not None else retirement_age
        )
        conversion_end = self._end_age if self._end_age is not None else rmd_start_age

        if age < conversion_start or age >= conversion_end:
            zeros = np.zeros_like(pretax_balance)
            return zeros, zeros

        # Tax-bracket ceilings depend on filing status
        filing_status = self._scenario.filing_status
        fs_str = (
            filing_status.lower()
            if isinstance(filing_status, str)
            else str(filing_status).lower()
        )
        if fs_str == "married_filing_jointly":
            bracket_12_ceiling = 94_300
        else:
            bracket_12_ceiling = 47_150

        # Amount of room remaining in the 12 % bracket after other income
        room_in_12 = np.maximum(0.0, bracket_12_ceiling - other_income)

        # Conversion = min(room in bracket, pre-tax balance, user limit)
        conversion = np.minimum(room_in_12, pretax_balance)
        conversion = np.minimum(conversion, self._limit)

        # Compute marginal tax cost: tax(other_income + conversion) − tax(other_income)
        tax_with = np.array(
            [
                self._tax_engine.calculate_federal_tax(
                    float(other_income + c), year_offset=year_idx
                )
                for c in conversion
            ]
        )
        tax_without = self._tax_engine.calculate_federal_tax(
            float(other_income), year_offset=year_idx
        )
        tax_on_conversion = np.maximum(0.0, tax_with - tax_without)

        return conversion, tax_on_conversion
