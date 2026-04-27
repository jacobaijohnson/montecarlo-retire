"""Tax calculation engine with federal and state brackets."""

from typing import Optional

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel

from retire.exceptions import InvalidFilingStatusError, InvalidStateError
from retire.models.tax import TaxBracket

# utils.constants and utils.constants_bridge don't exist; inline the fallback.
DEFAULT_INFLATION_RATE = 0.03


class IncomeBreakdown(BaseModel):
    """Income breakdown for precise Additional Medicare Tax computation.

    The 0.9% Additional Medicare Tax applies only to wages and self-employment
    income (IRC §3101(b)(2)).  Pensions, RMDs, and IRA distributions are NOT
    subject to this tax.

    Pass an instance to ``TaxEngine.calculate_federal_tax`` via the
    ``income_breakdown`` keyword argument.  Omitting it causes the engine to
    assume zero earned income (the correct default for retirees).
    """

    wages: float = 0.0
    self_employment: float = 0.0
    pension: float = 0.0
    rmd: float = 0.0
    ira_distribution: float = 0.0
    other_ordinary: float = 0.0


def wages_and_se_only(income_breakdown: IncomeBreakdown) -> float:
    """Return the Additional Medicare Tax base: wages + self-employment only."""
    return income_breakdown.wages + income_breakdown.self_employment


# ---------------------------------------------------------------------------
# AMT scaffold (2024 parameters)
# ---------------------------------------------------------------------------
# AMT exemptions for 2024 (Rev. Proc. 2023-34).  Not inflation-indexed here;
# full year-by-year indexing deferred to TODO below.
_AMT_EXEMPTION = {
    "married_filing_jointly": 133_300.0,
    "single": 85_700.0,
    "head_of_household": 85_700.0,
}
# Phase-out starts for AMT exemption (§55(d)(3)).
_AMT_EXEMPTION_PHASEOUT = {
    "married_filing_jointly": 1_218_700.0,
    "single": 609_350.0,
    "head_of_household": 609_350.0,
}
# The 26% / 28% bracket crossover (same for all filers, 2024).
_AMT_RATE_THRESHOLD = 232_600.0


def compute_amt(amti: float, filing_status: str, year: int = 2024) -> float:
    """Compute tentative minimum tax (AMT).

    Uses 2024 exemption amounts and 26%/28% rate structure.

    # TODO(P3+): Add proper AMTI adjustments — ISO exercise income, AMT
    # preference items (accelerated depreciation, intangible drilling costs,
    # percentage depletion, etc.), state/local tax addback, and year-by-year
    # exemption indexing per Rev. Proc. for each tax year.

    Args:
        amti: Alternative Minimum Taxable Income (before exemption).
        filing_status: "married_filing_jointly", "single", or "head_of_household".
        year: Tax year (currently uses 2024 parameters for all years).

    Returns:
        Tentative minimum tax (before comparing to regular tax).
    """
    exemption = _AMT_EXEMPTION.get(filing_status, _AMT_EXEMPTION["single"])
    phaseout_start = _AMT_EXEMPTION_PHASEOUT.get(
        filing_status, _AMT_EXEMPTION_PHASEOUT["single"]
    )
    # Exemption phases out at $0.25 per $1.00 over the phaseout threshold.
    if amti > phaseout_start:
        reduction = (amti - phaseout_start) * 0.25
        exemption = max(0.0, exemption - reduction)

    amtable = max(0.0, amti - exemption)
    if amtable <= _AMT_RATE_THRESHOLD:
        return amtable * 0.26
    return _AMT_RATE_THRESHOLD * 0.26 + (amtable - _AMT_RATE_THRESHOLD) * 0.28


# IMPORTANT: Tax brackets are year-specific. When adding new years, update
# tax_year_config.py with that year's brackets. The engine will log a warning
# if projecting beyond configured years.
# Base year for all tax brackets - used to calculate proper year_offset
TAX_BRACKET_BASE_YEAR = 2024


# 2024 Federal Tax Brackets (Married Filing Jointly)
FEDERAL_BRACKETS_MFJ_2024 = [
    TaxBracket(min_income=0, max_income=23200, rate=0.10),
    TaxBracket(min_income=23200, max_income=94300, rate=0.12),
    TaxBracket(min_income=94300, max_income=201050, rate=0.22),
    TaxBracket(min_income=201050, max_income=383900, rate=0.24),
    TaxBracket(min_income=383900, max_income=487450, rate=0.32),
    TaxBracket(min_income=487450, max_income=731200, rate=0.35),
    TaxBracket(min_income=731200, max_income=float("inf"), rate=0.37),
]

# 2024 Federal Tax Brackets (Single)
FEDERAL_BRACKETS_SINGLE_2024 = [
    TaxBracket(min_income=0, max_income=11600, rate=0.10),
    TaxBracket(min_income=11600, max_income=47150, rate=0.12),
    TaxBracket(min_income=47150, max_income=100525, rate=0.22),
    TaxBracket(min_income=100525, max_income=191950, rate=0.24),
    TaxBracket(min_income=191950, max_income=243725, rate=0.32),
    TaxBracket(min_income=243725, max_income=609350, rate=0.35),
    TaxBracket(min_income=609350, max_income=float("inf"), rate=0.37),
]

# 2024 Federal Tax Brackets (Head of Household)
FEDERAL_BRACKETS_HOH_2024 = [
    TaxBracket(min_income=0, max_income=16550, rate=0.10),
    TaxBracket(min_income=16550, max_income=63100, rate=0.12),
    TaxBracket(min_income=63100, max_income=100500, rate=0.22),
    TaxBracket(min_income=100500, max_income=191950, rate=0.24),
    TaxBracket(min_income=191950, max_income=243700, rate=0.32),
    TaxBracket(min_income=243700, max_income=609350, rate=0.35),
    TaxBracket(min_income=609350, max_income=float("inf"), rate=0.37),
]

# Capital Gains Brackets 2024 (Head of Household)
CAPITAL_GAINS_BRACKETS_HOH_2024 = [
    TaxBracket(min_income=0, max_income=63000, rate=0.0),
    TaxBracket(min_income=63000, max_income=551350, rate=0.15),
    TaxBracket(min_income=551350, max_income=float("inf"), rate=0.20),
]

# Standard Deductions 2024
STANDARD_DEDUCTION_2024 = {
    "married_filing_jointly": 29200,
    "single": 14600,
    "head_of_household": 21900,
}

# Capital Gains Brackets 2024 (MFJ)
CAPITAL_GAINS_BRACKETS_MFJ_2024 = [
    TaxBracket(min_income=0, max_income=94050, rate=0.0),
    TaxBracket(min_income=94050, max_income=583750, rate=0.15),
    TaxBracket(min_income=583750, max_income=float("inf"), rate=0.20),
]

# Capital Gains Brackets 2024 (Single)
CAPITAL_GAINS_BRACKETS_SINGLE_2024 = [
    TaxBracket(min_income=0, max_income=47025, rate=0.0),
    TaxBracket(min_income=47025, max_income=518900, rate=0.15),
    TaxBracket(min_income=518900, max_income=float("inf"), rate=0.20),
]

# NOTE: These are effective flat-rate approximations. States like CA (13 brackets,
# max 13.3%), NY, NJ have progressive systems. For higher accuracy, implement
# progressive state brackets for the user's state of residence.
# Simplified state tax rates (flat or effective rates)
STATE_TAX_RATES = {
    "AL": 0.05,
    "AK": 0.0,
    "AZ": 0.025,
    "AR": 0.044,
    "CA": 0.093,  # Top marginal, simplified
    "CO": 0.044,
    "CT": 0.0699,
    "DE": 0.066,
    "FL": 0.0,
    "GA": 0.055,
    "HI": 0.11,
    "ID": 0.058,
    "IL": 0.0495,
    "IN": 0.0305,
    "IA": 0.057,
    "KS": 0.057,
    "KY": 0.045,
    "LA": 0.0425,
    "ME": 0.0715,
    "MD": 0.0575,
    "MA": 0.05,
    "MI": 0.0425,
    "MN": 0.0985,
    "MS": 0.05,
    "MO": 0.048,
    "MT": 0.059,
    "NE": 0.0584,
    "NV": 0.0,
    "NH": 0.0,  # No income tax on wages
    "NJ": 0.1075,
    "NM": 0.059,
    "NY": 0.109,  # Including NYC
    "NC": 0.0475,
    "ND": 0.0195,
    "OH": 0.035,
    "OK": 0.0475,
    "OR": 0.099,
    "PA": 0.0307,
    "RI": 0.0599,
    "SC": 0.064,
    "SD": 0.0,
    "TN": 0.0,
    "TX": 0.0,
    "UT": 0.0465,
    "VT": 0.0875,
    "VA": 0.0575,
    "WA": 0.0,
    "WV": 0.055,
    "WI": 0.0765,
    "WY": 0.0,
    "DC": 0.105,
}


class TaxEngine:
    """Calculate federal and state income taxes."""

    def __init__(
        self,
        filing_status: str = "married_filing_jointly",
        state: str = "CA",
        inflation_rate: float = None,
    ):
        """
        Initialize tax engine.

        Args:
            filing_status: Filing status for tax brackets
            state: Two-letter state code for state taxes
            inflation_rate: Annual inflation for bracket adjustments (defaults to DEFAULT_INFLATION_RATE)

        Raises:
            InvalidFilingStatusError: If filing_status is not valid
            InvalidStateError: If state code is not recognized
        """
        valid_filing_statuses = {"married_filing_jointly", "single", "head_of_household"}
        if filing_status not in valid_filing_statuses:
            raise InvalidFilingStatusError(
                f"Invalid filing status: '{filing_status}'. "
                f"Must be one of: {', '.join(sorted(valid_filing_statuses))}"
            )

        state_upper = state.upper().strip() if state else ""
        if state_upper and state_upper not in STATE_TAX_RATES:
            raise InvalidStateError(
                f"Invalid state code: '{state}'. "
                f"Must be a valid two-letter US state code (e.g., 'CA', 'NY', 'TX')."
            )

        self.filing_status = filing_status
        self.state = state_upper
        self.inflation_rate = inflation_rate if inflation_rate is not None else DEFAULT_INFLATION_RATE
        self.base_year = TAX_BRACKET_BASE_YEAR

        # Set brackets based on filing status
        if filing_status == "married_filing_jointly":
            self.federal_brackets = FEDERAL_BRACKETS_MFJ_2024
            self.capital_gains_brackets = CAPITAL_GAINS_BRACKETS_MFJ_2024
            self.standard_deduction = STANDARD_DEDUCTION_2024["married_filing_jointly"]
            self.ss_tax_threshold_1 = 32000
            self.ss_tax_threshold_2 = 44000
            # Per IRS rules, NIIT and Additional Medicare thresholds are NOT inflation-indexed.
            # $250,000 MFJ / $200,000 single have been fixed since 2013 (ACA).
            self.niit_threshold = 250000
            self.additional_medicare_threshold = 250000
        elif filing_status == "head_of_household":
            self.federal_brackets = FEDERAL_BRACKETS_HOH_2024
            self.capital_gains_brackets = CAPITAL_GAINS_BRACKETS_HOH_2024
            self.standard_deduction = STANDARD_DEDUCTION_2024["head_of_household"]
            self.ss_tax_threshold_1 = 25000
            self.ss_tax_threshold_2 = 34000
            self.niit_threshold = 200000
            self.additional_medicare_threshold = 200000
        else:
            self.federal_brackets = FEDERAL_BRACKETS_SINGLE_2024
            self.capital_gains_brackets = CAPITAL_GAINS_BRACKETS_SINGLE_2024
            self.standard_deduction = STANDARD_DEDUCTION_2024["single"]
            self.ss_tax_threshold_1 = 25000
            self.ss_tax_threshold_2 = 34000
            self.niit_threshold = 200000
            self.additional_medicare_threshold = 200000

        self.state_rate = STATE_TAX_RATES.get(self.state, 0.0)
        self.niit_rate = 0.038
        self.additional_medicare_rate = 0.009

        # Pre-compute bracket arrays for vectorized tax calculation
        self._fed_boundaries = np.array([b.min_income for b in self.federal_brackets])
        self._fed_rates = np.array([b.rate for b in self.federal_brackets])
        # Cumulative tax at each bracket boundary
        self._fed_cumulative = np.zeros(len(self.federal_brackets))
        for i in range(1, len(self.federal_brackets)):
            width = self._fed_boundaries[i] - self._fed_boundaries[i-1]
            self._fed_cumulative[i] = self._fed_cumulative[i-1] + width * self._fed_rates[i-1]

        # Same for capital gains
        self._cg_boundaries = np.array([b.min_income for b in self.capital_gains_brackets])
        self._cg_rates = np.array([b.rate for b in self.capital_gains_brackets])
        self._cg_cumulative = np.zeros(len(self.capital_gains_brackets))
        for i in range(1, len(self.capital_gains_brackets)):
            width = self._cg_boundaries[i] - self._cg_boundaries[i-1]
            self._cg_cumulative[i] = self._cg_cumulative[i-1] + width * self._cg_rates[i-1]

        # Try loading progressive state brackets
        self._progressive_state_brackets = self._load_progressive_brackets()

        # Pre-compute state bracket arrays if available
        if self._progressive_state_brackets:
            self._state_boundaries = np.array([b["begin"] for b in self._progressive_state_brackets])
            self._state_rates = np.array([b["rate"] for b in self._progressive_state_brackets])
            self._state_cumulative = np.zeros(len(self._progressive_state_brackets))
            for i in range(1, len(self._progressive_state_brackets)):
                width = self._state_boundaries[i] - self._state_boundaries[i-1]
                self._state_cumulative[i] = self._state_cumulative[i-1] + width * self._state_rates[i-1]

    def _load_progressive_brackets(self) -> Optional[list]:
        """Load progressive state tax brackets if available."""
        try:
            from retire.data.tax_brackets_progressive import BRACKETS
            filing_key = "MFJ" if self.filing_status == "married_filing_jointly" else "Single"
            key = (self.state, filing_key)
            brackets = BRACKETS.get(key)
            if brackets and len(brackets) > 1:
                return brackets
            if brackets and len(brackets) == 1 and brackets[0]["rate"] == 0.0:
                return brackets
            return brackets if brackets else None
        except ImportError:
            return None

    @classmethod
    def from_scenario(cls, scenario) -> "TaxEngine":
        """
        Create a TaxEngine from a Scenario object.

        This factory method automatically determines filing status from the scenario
        and uses the scenario's inflation_rate for bracket adjustments.

        Args:
            scenario: The retirement scenario

        Returns:
            TaxEngine configured with scenario values
        """
        # Determine filing status based on presence of spouse
        if scenario.spouse is not None:
            filing_status = "married_filing_jointly"
        else:
            filing_status = "single"

        # Use scenario state or default
        state = getattr(scenario, 'state', 'CA') or 'CA'

        return cls(
            filing_status=filing_status,
            state=state,
            inflation_rate=scenario.inflation_rate,
        )

    def calculate_federal_tax(
        self,
        ordinary_income: float,
        capital_gains: float = 0,
        year_offset: int = 0,
        income_breakdown: Optional[IncomeBreakdown] = None,
    ) -> float:
        """
        Calculate federal income tax.

        Args:
            ordinary_income: Taxable ordinary income (wages, pre-tax withdrawals)
            capital_gains: Long-term capital gains
            year_offset: Years from base year (for inflation adjustment)
            income_breakdown: Optional breakdown of ordinary income by type.
                When provided, Additional Medicare Tax is restricted to
                wages + self-employment income only (IRC §3101(b)(2)).
                When omitted, no Additional Medicare Tax is applied (correct
                default for retirement scenarios with no earned income).

        Returns:
            Total federal tax
        """
        from retire.utils.money import to_decimal, to_float, money_round_half_up, Decimal

        d_inflation = to_decimal(self.inflation_rate)
        inflation_factor = (Decimal("1") + d_inflation) ** year_offset
        std_ded = to_decimal(self.standard_deduction) * inflation_factor

        d_ordinary = to_decimal(ordinary_income)
        d_cap_gains = to_decimal(capital_gains)

        # Apply standard deduction to ordinary income
        taxable_ordinary = max(Decimal("0"), d_ordinary - std_ded)

        # Calculate ordinary income tax using brackets (Decimal precision)
        tax = Decimal("0")
        for bracket in self.federal_brackets:
            adj_min = to_decimal(bracket.min_income) * inflation_factor
            adj_max = to_decimal(bracket.max_income) * inflation_factor

            if taxable_ordinary > adj_min:
                income_in_bracket = min(taxable_ordinary, adj_max) - adj_min
                tax += income_in_bracket * to_decimal(bracket.rate)

        # Calculate capital gains tax (stacks on top of ordinary income)
        if capital_gains > 0:
            total_taxable = taxable_ordinary + d_cap_gains

            gains_tax = Decimal("0")
            gains_remaining = d_cap_gains

            for bracket in self.capital_gains_brackets:
                adj_min = to_decimal(bracket.min_income) * inflation_factor
                adj_max = to_decimal(bracket.max_income) * inflation_factor

                if total_taxable > adj_min:
                    bracket_start = max(adj_min, taxable_ordinary)
                    bracket_end = min(adj_max, total_taxable)

                    gains_in_bracket = max(Decimal("0"), bracket_end - bracket_start)
                    gains_in_bracket = min(gains_in_bracket, gains_remaining)

                    gains_tax += gains_in_bracket * to_decimal(bracket.rate)
                    gains_remaining -= gains_in_bracket

                if gains_remaining <= 0:
                    break

            tax += gains_tax

            # Net Investment Income Tax (3.8% on investment income above MAGI threshold)
            # IMPORTANT: NIIT threshold is NOT inflation-indexed per IRS rules (fixed since ACA 2013)
            magi = d_ordinary + d_cap_gains
            adj_niit_threshold = to_decimal(self.niit_threshold)  # No inflation adjustment
            if magi > adj_niit_threshold:
                niit_income = min(d_cap_gains, magi - adj_niit_threshold)
                tax += niit_income * to_decimal(self.niit_rate)

        # Additional Medicare Tax (0.9% on EARNED income above threshold only).
        # IRC §3101(b)(2): applies to wages + self-employment — NOT pensions,
        # RMDs, or IRA distributions.
        # IMPORTANT: Medicare threshold is NOT inflation-indexed per IRS rules (fixed since ACA 2013).
        adj_medicare_threshold = to_decimal(self.additional_medicare_threshold)  # No inflation adjustment
        if income_breakdown is not None:
            medicare_base = to_decimal(wages_and_se_only(income_breakdown))
        else:
            # No income_breakdown supplied → assume no earned income (retirement default).
            medicare_base = Decimal("0")
        if medicare_base > adj_medicare_threshold:
            tax += (medicare_base - adj_medicare_threshold) * to_decimal(self.additional_medicare_rate)

        # AMT scaffold: final_tax = max(regular_tax, tentative_minimum_tax).
        # AMTI proxy: use gross ordinary + gains income (before std deduction).
        # Real AMTI adds back std deduction, ISOs, and other preference items.
        # TODO(P3+): Compute proper AMTI with full preference item adjustments.
        amti_proxy = float(d_ordinary + d_cap_gains)
        amt = compute_amt(amti_proxy, self.filing_status)
        tax = max(tax, to_decimal(str(amt)))

        return to_float(money_round_half_up(tax))

    def calculate_federal_tax_vectorized(
        self,
        ordinary_incomes: NDArray[np.float64],
        capital_gains: NDArray[np.float64],
        year_offset: int = 0,
        wages: Optional[NDArray[np.float64]] = None,
    ) -> NDArray[np.float64]:
        """
        Vectorized federal tax calculation for all simulations.

        Properly stacks capital gains on top of ordinary income to determine
        the correct capital gains bracket for each simulation.

        Args:
            ordinary_incomes: Array of ordinary incomes (n_simulations,)
            capital_gains: Array of capital gains (n_simulations,)
            year_offset: Years from base year for inflation
            wages: Optional array of wage/self-employment income for Additional
                Medicare Tax base (n_simulations,).  When None, no Additional
                Medicare Tax is applied (correct default for retirement Monte Carlo
                where most ordinary income is pensions/RMDs, not wages).

        Returns:
            Array of federal taxes (n_simulations,)
        """
        # NOTE: Vectorized path uses float64 for performance. For individual tax returns
        # requiring cent-level precision, use the Decimal-based calculate_federal_tax().
        # Aggregate statistics (median, percentiles) are unaffected by float rounding.
        inflation_factor = (1 + self.inflation_rate) ** year_offset
        std_ded = self.standard_deduction * inflation_factor

        taxable_ordinary = np.maximum(0, ordinary_incomes - std_ded)

        # Vectorized ordinary income tax using searchsorted
        adj_boundaries = self._fed_boundaries * inflation_factor
        adj_cumulative = self._fed_cumulative * inflation_factor
        bracket_idx = np.searchsorted(adj_boundaries, taxable_ordinary, side='right') - 1
        bracket_idx = np.clip(bracket_idx, 0, len(self._fed_rates) - 1)
        taxes = adj_cumulative[bracket_idx] + (taxable_ordinary - adj_boundaries[bracket_idx]) * self._fed_rates[bracket_idx]
        taxes = np.maximum(0, taxes)

        # Capital gains tax - properly stacked on ordinary income
        # Use difference approach: cg_tax(total_income) - cg_tax(taxable_ordinary)
        # This correctly handles stacking since gains span from taxable_ordinary to total_income
        total_income = taxable_ordinary + capital_gains

        # Vectorized capital gains tax using searchsorted
        cg_adj_boundaries = self._cg_boundaries * inflation_factor
        cg_adj_cumulative = self._cg_cumulative * inflation_factor

        # Tax as if total_income was all capital gains
        total_idx = np.searchsorted(cg_adj_boundaries, total_income, side='right') - 1
        total_idx = np.clip(total_idx, 0, len(self._cg_rates) - 1)
        cg_tax_total = cg_adj_cumulative[total_idx] + (total_income - cg_adj_boundaries[total_idx]) * self._cg_rates[total_idx]

        # Tax as if taxable_ordinary was all capital gains (the base we subtract)
        base_idx = np.searchsorted(cg_adj_boundaries, taxable_ordinary, side='right') - 1
        base_idx = np.clip(base_idx, 0, len(self._cg_rates) - 1)
        cg_tax_base = cg_adj_cumulative[base_idx] + (taxable_ordinary - cg_adj_boundaries[base_idx]) * self._cg_rates[base_idx]

        # The difference gives us the marginal CG tax on gains stacked on ordinary income
        gains_tax = np.maximum(0, cg_tax_total - cg_tax_base)
        taxes += gains_tax

        # Net Investment Income Tax (3.8%) - uses MAGI (pre-deduction)
        # FIN-003 FIX: NIIT threshold is NOT inflation-indexed per IRS rules (fixed since ACA 2013)
        magi = ordinary_incomes + capital_gains
        adj_niit_threshold = self.niit_threshold  # Fixed - no inflation adjustment
        niit_income = np.maximum(0, np.minimum(capital_gains, magi - adj_niit_threshold))
        taxes += niit_income * self.niit_rate

        # Additional Medicare Tax (0.9% on EARNED income above threshold only).
        # IRC §3101(b)(2): wages + SE only — pass wages= to include earned income.
        # Defaults to zeros (correct for retirement Monte Carlo with no earned income).
        # FIN-003 FIX: Medicare threshold is also NOT inflation-indexed (fixed since ACA 2013)
        adj_medicare_threshold = self.additional_medicare_threshold  # Fixed - no inflation adjustment
        medicare_base = wages if wages is not None else np.zeros_like(ordinary_incomes)
        medicare_excess = np.maximum(0, medicare_base - adj_medicare_threshold)
        taxes += medicare_excess * self.additional_medicare_rate

        return taxes

    def calculate_state_tax(
        self,
        taxable_income: float,
        year_offset: int = 0,
    ) -> float:
        """
        Calculate state income tax.

        Uses progressive brackets if available for this state/filing combo,
        otherwise falls back to simplified flat rate.

        Args:
            taxable_income: State taxable income
            year_offset: Years from base year

        Returns:
            State income tax
        """
        if self._progressive_state_brackets:
            return self._calc_progressive_state(taxable_income, year_offset)
        return taxable_income * self.state_rate

    def _calc_progressive_state(
        self,
        taxable_income: float,
        year_offset: int = 0,
    ) -> float:
        """Calculate state tax using progressive brackets."""
        inflation_factor = (1 + self.inflation_rate) ** year_offset
        tax = 0.0
        for bracket in self._progressive_state_brackets:
            adj_begin = bracket["begin"] * inflation_factor
            adj_end = bracket["end"] * inflation_factor
            rate = bracket["rate"]
            if taxable_income > adj_begin:
                income_in_bracket = min(taxable_income, adj_end) - adj_begin
                tax += income_in_bracket * rate
        return tax

    def calculate_state_tax_vectorized(
        self,
        taxable_incomes: NDArray[np.float64],
        year_offset: int = 0,
    ) -> NDArray[np.float64]:
        """Vectorized state tax calculation."""
        if self._progressive_state_brackets:
            return self._calc_progressive_state_vectorized(taxable_incomes, year_offset)
        return taxable_incomes * self.state_rate

    def _calc_progressive_state_vectorized(
        self,
        taxable_incomes: NDArray[np.float64],
        year_offset: int = 0,
    ) -> NDArray[np.float64]:
        """Vectorized progressive state tax calculation using searchsorted."""
        inflation_factor = (1 + self.inflation_rate) ** year_offset
        incomes = taxable_incomes.astype(np.float64)

        # Vectorized state tax using searchsorted
        adj_boundaries = self._state_boundaries * inflation_factor
        adj_cumulative = self._state_cumulative * inflation_factor
        bracket_idx = np.searchsorted(adj_boundaries, incomes, side='right') - 1
        bracket_idx = np.clip(bracket_idx, 0, len(self._state_rates) - 1)
        taxes = adj_cumulative[bracket_idx] + (incomes - adj_boundaries[bracket_idx]) * self._state_rates[bracket_idx]
        return np.maximum(0, taxes)

    def calculate_ss_taxation(
        self,
        ss_income: float,
        other_income: float,
        year_offset: int = 0,
        tax_exempt_interest: float = 0.0,
    ) -> float:
        """
        Calculate how much Social Security is taxable.

        Uses provisional income formula:
        Provisional = AGI + tax-exempt interest + 50% of SS

        Args:
            ss_income: Total Social Security benefits
            other_income: Other taxable income (before SS)
            year_offset: Years from base year
            tax_exempt_interest: Tax-exempt interest (e.g., muni bonds)

        Returns:
            Taxable portion of Social Security
        """
        inflation_factor = (1 + self.inflation_rate) ** year_offset

        # Provisional income (includes tax-exempt interest per IRS formula)
        provisional = other_income + tax_exempt_interest + 0.5 * ss_income

        threshold_1 = self.ss_tax_threshold_1 * inflation_factor
        threshold_2 = self.ss_tax_threshold_2 * inflation_factor

        if provisional <= threshold_1:
            # No SS is taxable
            return 0.0
        elif provisional <= threshold_2:
            # Up to 50% of SS is taxable
            taxable = min(0.5 * ss_income, 0.5 * (provisional - threshold_1))
            return taxable
        else:
            # Up to 85% of SS is taxable
            taxable_at_50 = 0.5 * (threshold_2 - threshold_1)
            taxable_at_85 = 0.85 * (provisional - threshold_2)
            taxable = min(0.85 * ss_income, taxable_at_50 + taxable_at_85)
            return taxable

    def calculate_ss_taxation_vectorized(
        self,
        ss_income: NDArray[np.float64],
        other_income: NDArray[np.float64],
        year_offset: int = 0,
    ) -> NDArray[np.float64]:
        """
        Vectorized Social Security taxation calculation.

        Uses the proper provisional income formula with two-tier thresholds.

        Args:
            ss_income: Array of SS benefits (n_simulations,)
            other_income: Array of other taxable income (n_simulations,)
            year_offset: Years from base year for inflation

        Returns:
            Array of taxable SS portions (n_simulations,)
        """
        inflation_factor = (1 + self.inflation_rate) ** year_offset

        # Provisional income = other income + 50% of SS
        provisional = other_income + 0.5 * ss_income

        threshold_1 = self.ss_tax_threshold_1 * inflation_factor
        threshold_2 = self.ss_tax_threshold_2 * inflation_factor

        # Start with zeros
        taxable = np.zeros_like(ss_income)

        # Tier 1: Between threshold_1 and threshold_2 -> up to 50% taxable
        tier1_mask = (provisional > threshold_1) & (provisional <= threshold_2)
        tier1_taxable = np.minimum(
            0.5 * ss_income,
            0.5 * (provisional - threshold_1)
        )
        taxable = np.where(tier1_mask, tier1_taxable, taxable)

        # Tier 2: Above threshold_2 -> up to 85% taxable
        tier2_mask = provisional > threshold_2
        taxable_at_50 = 0.5 * (threshold_2 - threshold_1)
        taxable_at_85 = 0.85 * (provisional - threshold_2)
        tier2_taxable = np.minimum(0.85 * ss_income, taxable_at_50 + taxable_at_85)
        taxable = np.where(tier2_mask, tier2_taxable, taxable)

        return np.maximum(0, taxable)

    def get_bracket_space(
        self,
        current_income: float,
        year_offset: int = 0,
    ) -> float:
        """
        Calculate room remaining in current tax bracket.

        Useful for Roth conversion optimization.

        Args:
            current_income: Current taxable income
            year_offset: Years from base year

        Returns:
            Income that can be added before next bracket
        """
        inflation_factor = (1 + self.inflation_rate) ** year_offset
        taxable = current_income - self.standard_deduction * inflation_factor

        for bracket in self.federal_brackets:
            adj_max = bracket.max_income * inflation_factor
            if taxable < adj_max:
                # Don't return infinite space for the top bracket
                if bracket.max_income == float("inf"):
                    return 0.0
                return adj_max - taxable

        return 0.0

    def get_marginal_rate(
        self,
        taxable_income: float,
        year_offset: int = 0,
    ) -> float:
        """Get the marginal federal tax rate for a given income."""
        inflation_factor = (1 + self.inflation_rate) ** year_offset
        taxable = taxable_income - self.standard_deduction * inflation_factor

        for bracket in self.federal_brackets:
            adj_max = bracket.max_income * inflation_factor
            if taxable < adj_max:
                return bracket.rate

        return self.federal_brackets[-1].rate
