"""RSU withholding and tax calculation engine.

Models the actual withholding mechanics for RSU (Restricted Stock Unit) vests:
- Federal supplemental wage rate: 22% (flat) for vests under $1M/year
- Federal supplemental wage rate: 37% (flat) for vests over $1M/year
- Social Security (OASDI): 6.2% up to wage base (year-dependent)
- Medicare: 1.45% (no cap)
- Additional Medicare: 0.9% on earnings over $200k single / $250k MFJ
- State taxes: Varies by state

The withholding rate is NOT the final tax rate — actual tax liability may be
higher or lower depending on total income and deductions.

All year-specific constants are loaded from ``TaxYearConfig`` so adding a new
tax year only requires updating ``tax_year_config.py``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum

from retire.engine.tax_year_config import TaxYearConfig, get_tax_year_config

logger = logging.getLogger(__name__)


class FilingStatus(str, Enum):
    SINGLE = "single"
    MARRIED_FILING_JOINTLY = "married_filing_jointly"
    HEAD_OF_HOUSEHOLD = "head_of_household"


# ---------------------------------------------------------------------------
# Public constants — kept as module-level aliases to preserve backwards compat
# with existing tests and UI code that import them directly.
# ---------------------------------------------------------------------------
_DEFAULT_CFG = get_tax_year_config()

FEDERAL_SUPPLEMENTAL_RATE = _DEFAULT_CFG.federal_supplemental_rate
FEDERAL_SUPPLEMENTAL_RATE_OVER_1M = _DEFAULT_CFG.federal_supplemental_rate_over_1m
OASDI_RATE = _DEFAULT_CFG.oasdi_rate
OASDI_WAGE_BASE_2024 = _DEFAULT_CFG.oasdi_wage_base
MEDICARE_RATE = _DEFAULT_CFG.medicare_rate
ADDITIONAL_MEDICARE_RATE = _DEFAULT_CFG.additional_medicare_rate
ADDITIONAL_MEDICARE_THRESHOLD_SINGLE = _DEFAULT_CFG.additional_medicare_threshold_single
ADDITIONAL_MEDICARE_THRESHOLD_MFJ = _DEFAULT_CFG.additional_medicare_threshold_mfj
STATE_SUPPLEMENTAL_RATES: dict[str, float] = _DEFAULT_CFG.state_supplemental_rates


@dataclass
class RSUWithholdingResult:
    """Result of RSU withholding calculation."""

    gross_value: float
    shares: float
    price_per_share: float

    # Federal
    federal_withholding: float
    federal_rate: float

    # FICA
    social_security: float
    medicare: float
    additional_medicare: float
    total_fica: float

    # State
    state_withholding: float
    state: str
    state_rate: float

    # Totals
    total_withholding: float
    net_value: float
    effective_rate: float

    # For tax planning
    estimated_additional_tax_owed: float


@dataclass
class RSUTaxEstimate:
    """Estimated actual tax liability (vs withholding) for tax planning."""

    marginal_federal_rate: float
    estimated_federal_tax: float
    estimated_state_tax: float
    estimated_fica: float
    total_estimated_tax: float
    withholding_shortfall: float  # Positive = owe more, Negative = refund


class RSUWithholdingEngine:
    """Calculate RSU withholding and estimate actual tax liability.

    Parameters
    ----------
    state:
        Two-letter US state code (upper-cased automatically).
    filing_status:
        IRS filing status enum.
    ytd_gross_wages:
        Year-to-date gross W-2 wages (affects OASDI cap & Medicare
        thresholds).
    ytd_supplemental_wages:
        Year-to-date supplemental wages (affects $1 M threshold).
    tax_year:
        Tax year whose constants to use.  Defaults to
        ``DEFAULT_TAX_YEAR`` (2024).
    """

    def __init__(
        self,
        state: str = "CA",
        filing_status: FilingStatus = FilingStatus.SINGLE,
        ytd_gross_wages: float = 0.0,
        ytd_supplemental_wages: float = 0.0,
        tax_year: int | None = None,
    ):
        self.state = state.upper()
        self.filing_status = filing_status
        self.ytd_gross_wages = ytd_gross_wages
        self.ytd_supplemental_wages = ytd_supplemental_wages
        self.cfg: TaxYearConfig = get_tax_year_config(tax_year)

    # ------------------------------------------------------------------
    # Core withholding
    # ------------------------------------------------------------------

    def calculate_withholding(
        self,
        shares: float,
        price_per_share: float,
        dry_run: bool = False,
    ) -> RSUWithholdingResult:
        """Calculate withholding for an RSU vest event.

        Args:
            shares: Number of shares vesting
            price_per_share: Fair market value per share at vest
            dry_run: When True, compute withholding as if ytd_gross_wages and
                ytd_supplemental_wages are both 0 (i.e., beginning of year).
                Use this in ``estimate_actual_tax`` to avoid double-counting
                state that was mutated by prior vest events.

        Returns:
            RSUWithholdingResult with full breakdown

        Raises:
            ValueError: If shares or price_per_share are negative.
        """
        if shares < 0:
            raise ValueError(f"shares must be >= 0, got {shares}")
        if price_per_share < 0:
            raise ValueError(f"price_per_share must be >= 0, got {price_per_share}")

        cfg = self.cfg
        gross_value = shares * price_per_share

        ytd_gross = 0.0 if dry_run else self.ytd_gross_wages
        ytd_supp = 0.0 if dry_run else self.ytd_supplemental_wages

        # Supplemental income flat rate withholding (IRS Publication 15-T):
        #   - 22% for supplemental wages up to $1M
        #   - 37% for supplemental wages over $1M
        # For more accurate withholding, use the aggregate method which considers
        # YTD wages and simulates pay-period-level withholding.
        total_supplemental = ytd_supp + gross_value
        if total_supplemental <= cfg.supplemental_threshold:
            federal_rate = cfg.federal_supplemental_rate
            federal_withholding = gross_value * federal_rate
        else:
            under_1m = max(0, cfg.supplemental_threshold - ytd_supp)
            over_1m = gross_value - under_1m
            federal_withholding = (
                under_1m * cfg.federal_supplemental_rate
                + over_1m * cfg.federal_supplemental_rate_over_1m
            )
            federal_rate = federal_withholding / gross_value if gross_value > 0 else 0

        # Social Security (OASDI) — only on wages up to wage base
        remaining_oasdi_cap = max(0, cfg.oasdi_wage_base - ytd_gross)
        oasdi_taxable = min(gross_value, remaining_oasdi_cap)
        social_security = oasdi_taxable * cfg.oasdi_rate

        # Medicare — no cap
        medicare = gross_value * cfg.medicare_rate

        # Additional Medicare Tax — on wages over threshold
        threshold = (
            cfg.additional_medicare_threshold_mfj
            if self.filing_status == FilingStatus.MARRIED_FILING_JOINTLY
            else cfg.additional_medicare_threshold_single
        )
        total_wages = ytd_gross + gross_value
        if total_wages > threshold:
            wages_over = total_wages - threshold
            vest_portion_over = min(gross_value, wages_over)
            additional_medicare = vest_portion_over * cfg.additional_medicare_rate
        else:
            additional_medicare = 0.0

        total_fica = social_security + medicare + additional_medicare

        # State withholding — unknown states default to 0% with a warning
        state_rate = cfg.state_supplemental_rates.get(self.state, None)
        if state_rate is None:
            logger.warning(
                f"State '{self.state}' not in withholding database. Using 0% state tax. "
                f"Supported states: {', '.join(sorted(cfg.state_supplemental_rates.keys()))}. "
                f"Actual state taxes may apply — consult a tax professional."
            )
            state_rate = 0.0
        state_withholding = gross_value * state_rate

        # Totals
        total_withholding = federal_withholding + total_fica + state_withholding
        net_value = gross_value - total_withholding
        effective_rate = total_withholding / gross_value if gross_value > 0 else 0

        return RSUWithholdingResult(
            gross_value=round(gross_value, 2),
            shares=shares,
            price_per_share=price_per_share,
            federal_withholding=round(federal_withholding, 2),
            federal_rate=round(federal_rate, 4),
            social_security=round(social_security, 2),
            medicare=round(medicare, 2),
            additional_medicare=round(additional_medicare, 2),
            total_fica=round(total_fica, 2),
            state_withholding=round(state_withholding, 2),
            state=self.state,
            state_rate=round(state_rate, 4),
            total_withholding=round(total_withholding, 2),
            net_value=round(net_value, 2),
            effective_rate=round(effective_rate, 4),
            estimated_additional_tax_owed=0.0,
        )

    # ------------------------------------------------------------------
    # Multi-vest annual plan
    # ------------------------------------------------------------------

    def calculate_annual_vest_withholding(
        self,
        vest_events: list[dict],
    ) -> list[RSUWithholdingResult]:
        """Calculate withholding for multiple vest events in a year.

        Each event should have 'shares' and 'price_per_share'.
        YTD totals accumulate across events.

        Args:
            vest_events: List of dicts with 'shares' and 'price_per_share'

        Returns:
            List of RSUWithholdingResult, one per event
        """
        results = []
        for event in vest_events:
            result = self.calculate_withholding(
                shares=event["shares"],
                price_per_share=event["price_per_share"],
            )
            results.append(result)
            # Update YTD totals for next event
            self.ytd_gross_wages += result.gross_value
            self.ytd_supplemental_wages += result.gross_value
        return results

    # ------------------------------------------------------------------
    # Tax estimate
    # ------------------------------------------------------------------

    def estimate_actual_tax(
        self,
        gross_vest_value: float,
        other_w2_income: float = 0.0,
        other_deductions: float = 0.0,
    ) -> RSUTaxEstimate:
        """Estimate actual tax liability vs withholding for tax planning.

        Args:
            gross_vest_value: Total RSU vest value for the year
            other_w2_income: Other W-2 income (base salary, bonuses, etc.)
            other_deductions: Itemized deductions beyond standard

        Returns:
            RSUTaxEstimate with breakdown and shortfall estimate
        """
        cfg = self.cfg
        total_income = gross_vest_value + other_w2_income

        # Standard deduction
        standard_deduction = (
            cfg.standard_deduction_mfj
            if self.filing_status == FilingStatus.MARRIED_FILING_JOINTLY
            else cfg.standard_deduction_single
        )
        deductions = max(standard_deduction, other_deductions)
        taxable_income = max(0, total_income - deductions)

        # Progressive federal tax (from TaxYearConfig brackets)
        brackets = (
            cfg.brackets_mfj
            if self.filing_status == FilingStatus.MARRIED_FILING_JOINTLY
            else cfg.brackets_single
        )

        remaining = taxable_income
        federal_tax = 0.0
        marginal_rate = 0.10
        for bracket_size, rate in brackets:
            if remaining <= 0:
                break
            taxable_in_bracket = min(remaining, bracket_size)
            federal_tax += taxable_in_bracket * rate
            marginal_rate = rate
            remaining -= taxable_in_bracket

        # Allocate federal tax to RSU portion
        rsu_share = gross_vest_value / total_income if total_income > 0 else 1.0
        estimated_federal = federal_tax * rsu_share

        # State tax estimate — unknown states default to 0%
        state_rate = cfg.state_supplemental_rates.get(self.state, None)
        if state_rate is None:
            logger.warning(
                "Unknown state '%s' for tax year %d; defaulting state rate to 0%%",
                self.state,
                cfg.year,
            )
            state_rate = 0.0
        estimated_state = gross_vest_value * state_rate

        # FICA
        remaining_oasdi = max(0, cfg.oasdi_wage_base - other_w2_income)
        oasdi = min(gross_vest_value, remaining_oasdi) * cfg.oasdi_rate
        medicare = gross_vest_value * cfg.medicare_rate
        threshold = (
            cfg.additional_medicare_threshold_mfj
            if self.filing_status == FilingStatus.MARRIED_FILING_JOINTLY
            else cfg.additional_medicare_threshold_single
        )
        add_medicare = 0.0
        if total_income > threshold:
            add_medicare = min(gross_vest_value, total_income - threshold) * cfg.additional_medicare_rate
        estimated_fica = oasdi + medicare + add_medicare

        total_estimated = estimated_federal + estimated_state + estimated_fica

        # Use dry_run=True so this planning estimate is not affected by YTD state
        # mutated by prior calls to calculate_annual_vest_withholding.
        # (dry_run resets ytd_gross_wages / ytd_supplemental_wages to 0 for the call.)
        withholding_result = self.calculate_withholding(
            shares=1, price_per_share=gross_vest_value, dry_run=True
        )
        withholding_shortfall = total_estimated - withholding_result.total_withholding

        return RSUTaxEstimate(
            marginal_federal_rate=marginal_rate,
            estimated_federal_tax=round(estimated_federal, 2),
            estimated_state_tax=round(estimated_state, 2),
            estimated_fica=round(estimated_fica, 2),
            total_estimated_tax=round(total_estimated, 2),
            withholding_shortfall=round(withholding_shortfall, 2),
        )
