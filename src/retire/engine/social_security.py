"""Social Security benefit calculation engine.

This module calculates Social Security retirement benefits including:
- Average Indexed Monthly Earnings (AIME) calculation
- Primary Insurance Amount (PIA) using bend points
- Benefit adjustments for early/late claiming
- Spousal and survivor benefits
- Full Retirement Age determination by birth year
"""

import logging
from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel

import numpy as np
from numpy.typing import NDArray

# Import constants
import sys
from pathlib import Path

_project_root = Path(__file__).parent.parent.parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

try:
    from utils.constants import (
        DEFAULT_COLA_RATE,
        DEFAULT_INFLATION_RATE,
        DEFAULT_WAGE_GROWTH_RATE,
        DEFAULT_BEND_POINT_COLA,
        FRA_BASE_AGE,
        FRA_TRANSITIONAL_START,
        FRA_MID_AGE,
        FRA_TRANSITIONAL_END,
        FRA_FULL_AGE,
        SS_EARLY_REDUCTION_FIRST_36,
        SS_EARLY_REDUCTION_BEYOND_36,
        SS_DELAYED_CREDIT_PER_MONTH,
        SS_MIN_CLAIMING_AGE,
        SS_MAX_CLAIMING_AGE,
    )
except ImportError:
    # Fallback constants if import fails
    DEFAULT_COLA_RATE = 0.02
    DEFAULT_INFLATION_RATE = 0.03
    DEFAULT_WAGE_GROWTH_RATE = 0.035
    DEFAULT_BEND_POINT_COLA = 0.025
    FRA_BASE_AGE = 65
    FRA_TRANSITIONAL_START = 1938
    FRA_MID_AGE = 66
    FRA_TRANSITIONAL_END = 1959
    FRA_FULL_AGE = 67
    SS_EARLY_REDUCTION_FIRST_36 = 5 / 9 / 100
    SS_EARLY_REDUCTION_BEYOND_36 = 5 / 12 / 100
    SS_DELAYED_CREDIT_PER_MONTH = 2 / 3 / 100
    SS_MIN_CLAIMING_AGE = 62
    SS_MAX_CLAIMING_AGE = 70

logger = logging.getLogger(__name__)


# Historical AWI values (source: SSA.gov/oact/cola/AWI.html)
# Extended with full SSA published history from 1951 onwards.
AWI_HISTORY = {
    1951: 2799.16, 1952: 2973.32, 1953: 3139.44, 1954: 3155.64,
    1955: 3301.44, 1956: 3532.36, 1957: 3641.72, 1958: 3673.80,
    1959: 3855.80, 1960: 4007.12, 1961: 4086.76, 1962: 4291.40,
    1963: 4396.64, 1964: 4576.32, 1965: 4658.72, 1966: 4938.36,
    1967: 5213.44, 1968: 5571.76, 1969: 5893.76, 1970: 6186.24,
    1971: 6497.08, 1972: 7133.80, 1973: 7580.16, 1974: 8030.76,
    1975: 8630.92, 1976: 9226.48, 1977: 9779.44, 1978: 10556.03,
    1979: 11479.46, 1980: 12513.46, 1981: 13773.10, 1982: 14531.34,
    1983: 15239.24, 1984: 16135.07, 1985: 16822.51, 1986: 17321.82,
    1987: 18426.51, 1988: 19334.04, 1989: 20099.55, 1990: 21027.98,
    1991: 21811.60, 1992: 22935.42, 1993: 23132.67, 1994: 23753.53,
    1995: 24705.66, 1996: 25913.90, 1997: 27426.00, 1998: 28861.44,
    1999: 30469.84, 2000: 32154.82, 2001: 32921.92, 2002: 33252.09,
    2003: 34064.95, 2004: 35648.55, 2005: 36952.94, 2006: 38651.41,
    2007: 40405.48, 2008: 41334.97, 2009: 40711.61, 2010: 41673.83,
    2011: 42979.61, 2012: 44321.67, 2013: 44888.16, 2014: 46481.52,
    2015: 48098.63, 2016: 48642.15, 2017: 50321.89, 2018: 52145.80,
    2019: 54099.99, 2020: 55628.60, 2021: 60575.07, 2022: 63795.13,
    2023: 66621.80,
}
AWI_2023 = AWI_HISTORY[2023]  # Keep backward compatibility

# Historical Social Security wage base (taxable maximum) by year.
# Source: SSA.gov/oact/cola/cbb.html
SS_WAGE_BASE_HISTORY: dict[int, float] = {
    1937: 3000, 1938: 3000, 1939: 3000, 1940: 3000, 1941: 3000, 1942: 3000,
    1943: 3000, 1944: 3000, 1945: 3000, 1946: 3000, 1947: 3000, 1948: 3000,
    1949: 3000, 1950: 3000, 1951: 3600, 1952: 3600, 1953: 3600, 1954: 3600,
    1955: 4200, 1956: 4200, 1957: 4200, 1958: 4200, 1959: 4800, 1960: 4800,
    1961: 4800, 1962: 4800, 1963: 4800, 1964: 4800, 1965: 4800, 1966: 6600,
    1967: 6600, 1968: 7800, 1969: 7800, 1970: 7800, 1971: 7800, 1972: 9000,
    1973: 10800, 1974: 13200, 1975: 14100, 1976: 15300, 1977: 16500, 1978: 17700,
    1979: 22900, 1980: 25900, 1981: 29700, 1982: 32400, 1983: 35700, 1984: 37800,
    1985: 39600, 1986: 42000, 1987: 43800, 1988: 45000, 1989: 48000, 1990: 51300,
    1991: 53400, 1992: 55500, 1993: 57600, 1994: 60600, 1995: 61200, 1996: 62700,
    1997: 65400, 1998: 68400, 1999: 72600, 2000: 76200, 2001: 80400, 2002: 84900,
    2003: 87000, 2004: 87900, 2005: 90000, 2006: 94200, 2007: 97500, 2008: 102000,
    2009: 106800, 2010: 106800, 2011: 106800, 2012: 110100, 2013: 113700, 2014: 117000,
    2015: 118500, 2016: 118500, 2017: 127200, 2018: 128400, 2019: 132900, 2020: 137700,
    2021: 142800, 2022: 147000, 2023: 160200, 2024: 168600, 2025: 176100,
}


# WEP maximum monthly reduction by year (source: SSA WEP guarantee).
# Equals roughly 50% of the first PIA bend point for that year.
# Update this dict each October when SSA announces new bend points.
WEP_MAX_REDUCTION_BY_YEAR: dict[int, Decimal] = {
    2023: Decimal("557"),
    2024: Decimal("574"),
    2025: Decimal("587"),
}


class WEPParams(BaseModel):
    """Parameters for the Windfall Elimination Provision."""

    non_covered_pension_monthly: float
    years_of_substantial_earnings: int = 30


# WEP first-bend-point replacement factor by years of substantial earnings.
# Linear: 0.40 at 20 YoS, +0.05 per additional year, 0.90 at 30+ YoS.
_WEP_FACTOR_BY_YOS: dict[int, float] = {yos: 0.40 + (yos - 20) * 0.05 for yos in range(20, 30)}


def apply_wep(
    pia: float,
    params: WEPParams,
    aime: float = 0.0,
    bend_1: float = 0.0,
    year: int = 2025,
) -> float:
    """Apply Windfall Elimination Provision reduction to *pia*.

    Args:
        pia: Primary Insurance Amount before WEP.
        params: WEPParams with pension amount and years of substantial earnings.
        aime: AIME used to compute *pia* (provides precise reduction calculation).
        bend_1: First PIA bend point for *year* (needed for precise reduction).
        year: Benefit year, used to look up WEP maximum reduction.

    Returns:
        WEP-adjusted PIA (≥ 0).
    """
    yos = params.years_of_substantial_earnings
    if yos >= 30:
        return pia

    # Clamp to the defined range
    yos_clamped = max(20, min(29, yos))
    wep_factor = _WEP_FACTOR_BY_YOS[yos_clamped]

    # Uncapped WEP reduction = (0.90 - wep_factor) × AIME_below_first_bend
    if aime > 0 and bend_1 > 0:
        first_segment = min(aime, bend_1)
        uncapped_reduction = (0.90 - wep_factor) * first_segment
    else:
        # Fallback: estimate from PIA (assumes all earnings below bend_1)
        uncapped_reduction = (0.90 - wep_factor) / 0.90 * pia

    # Cap 1: 50% of the non-covered pension monthly amount
    half_pension = float(params.non_covered_pension_monthly) / 2.0

    # Cap 2: statutory WEP maximum from WEP_MAX_REDUCTION_BY_YEAR
    max_year_in_table = max(WEP_MAX_REDUCTION_BY_YEAR.keys())
    wep_max_year = min(year, max_year_in_table)
    wep_statutory_max = float(
        WEP_MAX_REDUCTION_BY_YEAR.get(wep_max_year, WEP_MAX_REDUCTION_BY_YEAR[max_year_in_table])
    )

    capped_reduction = min(uncapped_reduction, half_pension, wep_statutory_max)
    return max(0.0, pia - capped_reduction)


class GPOParams(BaseModel):
    """Parameters for the Government Pension Offset."""

    government_pension_monthly: float


def apply_gpo(
    spousal_or_survivor_benefit: float,
    params: GPOParams,
) -> float:
    """Apply Government Pension Offset to a spousal or survivor benefit.

    Reduction = 2/3 of the government pension monthly amount.

    Args:
        spousal_or_survivor_benefit: Gross spousal/survivor benefit before GPO.
        params: GPOParams with government_pension_monthly.

    Returns:
        GPO-adjusted benefit (≥ 0).
    """
    reduction = (2 / 3) * float(params.government_pension_monthly)
    return max(0.0, spousal_or_survivor_benefit - reduction)


def _awi_trailing_growth_rate() -> float:
    """Return the trailing 10-year geometric mean AWI growth rate."""
    max_year = max(AWI_HISTORY.keys())
    base_year = max_year - 10
    return (AWI_HISTORY[max_year] / AWI_HISTORY[base_year]) ** (1 / 10) - 1


def _get_awi(year: int) -> float:
    """Return SSA AWI for *year*, projecting if beyond published data."""
    if year in AWI_HISTORY:
        return AWI_HISTORY[year]
    min_year = min(AWI_HISTORY.keys())
    max_year = max(AWI_HISTORY.keys())
    rate = _awi_trailing_growth_rate()
    if year < min_year:
        return AWI_HISTORY[min_year] / ((1 + rate) ** (min_year - year))
    return AWI_HISTORY[max_year] * (1 + rate) ** (year - max_year)


def _get_ss_wage_base(year: int) -> float:
    """Return the SS taxable wage base for *year*.

    Looks up SS_WAGE_BASE_HISTORY; for years beyond the table, projects
    forward using the trailing 10-year AWI growth rate (the wage base
    tracks AWI growth).
    """
    if year in SS_WAGE_BASE_HISTORY:
        return float(SS_WAGE_BASE_HISTORY[year])
    min_known = min(SS_WAGE_BASE_HISTORY.keys())
    max_known = max(SS_WAGE_BASE_HISTORY.keys())
    if year < min_known:
        return float(SS_WAGE_BASE_HISTORY[min_known])
    # year > max_known: project forward
    rate = _awi_trailing_growth_rate()
    return float(SS_WAGE_BASE_HISTORY[max_known]) * (1 + rate) ** (year - max_known)

# 2024 bend points (SSA published)
BEND_POINT_1_2024 = 1174
BEND_POINT_2_2024 = 7078
# 2025 bend points (SSA published Oct 2024)
BEND_POINT_1_2025 = 1226
BEND_POINT_2_2025 = 7391

BEND_POINTS_BY_YEAR = {
    2024: (BEND_POINT_1_2024, BEND_POINT_2_2024),
    2025: (BEND_POINT_1_2025, BEND_POINT_2_2025),
}


def get_bend_points(year: int, cola: float = DEFAULT_BEND_POINT_COLA) -> tuple[float, float]:
    """Get PIA bend points for a given year.

    If the year has published bend points, return them directly.
    Otherwise, project from the closest known year using *cola* as the
    annual adjustment rate.
    """
    if year in BEND_POINTS_BY_YEAR:
        return BEND_POINTS_BY_YEAR[year]
    base_year = max(y for y in BEND_POINTS_BY_YEAR if y <= year) \
        if any(y <= year for y in BEND_POINTS_BY_YEAR) \
        else max(BEND_POINTS_BY_YEAR.keys())
    base_bp1, base_bp2 = BEND_POINTS_BY_YEAR[base_year]
    factor = (1 + cola) ** (year - base_year)
    return (base_bp1 * factor, base_bp2 * factor)

# Replacement rates
REPLACEMENT_RATE_1 = 0.90  # 90% of first bend point
REPLACEMENT_RATE_2 = 0.32  # 32% between bend points
REPLACEMENT_RATE_3 = 0.15  # 15% above second bend point

# Maximum taxable earnings (2024)
MAX_TAXABLE_EARNINGS_2024 = 168600

# Full Retirement Age by birth year (IRS rules, fractional years)
# CRITICAL-004: Must use exact fractional ages, not integer approximations
FRA_TABLE = {
    1938: 65 + 2 / 12,   # 65 years, 2 months
    1939: 65 + 4 / 12,   # 65 years, 4 months
    1940: 65 + 6 / 12,   # 65 years, 6 months
    1941: 65 + 8 / 12,   # 65 years, 8 months
    1942: 65 + 10 / 12,  # 65 years, 10 months
    1955: 66 + 2 / 12,   # 66 years, 2 months
    1956: 66 + 4 / 12,   # 66 years, 4 months
    1957: 66 + 6 / 12,   # 66 years, 6 months
    1958: 66 + 8 / 12,   # 66 years, 8 months
    1959: 66 + 10 / 12,  # 66 years, 10 months
}

# Early/late claiming adjustments
EARLY_REDUCTION_PER_MONTH = 5 / 9 / 100  # First 36 months before FRA
EARLY_REDUCTION_ADDITIONAL = 5 / 12 / 100  # Additional months beyond 36
DELAYED_CREDIT_PER_MONTH = 2 / 3 / 100  # Per month after FRA (born 1943+)


@dataclass
class EarningsRecord:
    """A single year of earnings."""
    year: int
    earnings: float  # Nominal earnings


@dataclass
class SSBenefit:
    """Calculated Social Security benefit."""
    aime: float  # Average Indexed Monthly Earnings
    pia: float  # Primary Insurance Amount (at FRA)
    benefit_at_age: dict[int, float]  # Monthly benefit by claiming age
    optimal_claiming_age: int
    optimal_monthly_benefit: float
    lifetime_value: dict[int, float]  # NPV of lifetime benefits by claiming age


class SocialSecurityCalculator:
    """Calculate Social Security benefits."""

    def __init__(
        self,
        birth_year: int = 1960,
        life_expectancy: int = 95,
        discount_rate: float = 0.03,
        cola_rate: float = None,
        wage_growth_rate: float = None,
        bend_point_cola: float = None,
    ):
        """
        Initialize Social Security calculator.

        Args:
            birth_year: Year of birth
            life_expectancy: Expected age at death
            discount_rate: Rate for NPV calculations
            cola_rate: Annual cost-of-living adjustment (defaults to DEFAULT_COLA_RATE)
            wage_growth_rate: Annual wage growth rate for indexing (defaults to DEFAULT_WAGE_GROWTH_RATE)
            bend_point_cola: Annual adjustment for bend points (defaults to DEFAULT_BEND_POINT_COLA)
        """
        self.birth_year = birth_year
        self.life_expectancy = life_expectancy
        self.discount_rate = discount_rate
        self.cola_rate = cola_rate if cola_rate is not None else DEFAULT_COLA_RATE
        self.wage_growth_rate = wage_growth_rate if wage_growth_rate is not None else DEFAULT_WAGE_GROWTH_RATE
        self.bend_point_cola = bend_point_cola if bend_point_cola is not None else DEFAULT_BEND_POINT_COLA
        self.fra = self._get_fra()

    @classmethod
    def from_scenario(cls, scenario) -> "SocialSecurityCalculator":
        """
        Create a SocialSecurityCalculator from a Scenario object.

        This factory method extracts birth_year from the scenario's primary person
        and uses scenario's inflation_rate as a basis for COLA estimation.

        Args:
            scenario: The retirement scenario

        Returns:
            SocialSecurityCalculator configured with scenario values
        """
        from datetime import date
        current_year = date.today().year
        birth_year = current_year - scenario.primary.age

        # Use scenario inflation rate as proxy for COLA (SS COLA typically tracks inflation)
        cola_rate = scenario.inflation_rate if hasattr(scenario, 'inflation_rate') else DEFAULT_COLA_RATE

        return cls(
            birth_year=birth_year,
            cola_rate=cola_rate,
        )

    def _get_fra(self) -> float:
        """Get Full Retirement Age based on birth year per IRS rules.

        Returns fractional years (e.g. 66.167 for birth year 1955 = 66 years, 2 months).
        See CRITICAL-004 for details.
        """
        if self.birth_year <= 1937:
            return 65.0
        elif self.birth_year in FRA_TABLE:
            return FRA_TABLE[self.birth_year]
        elif 1943 <= self.birth_year <= 1954:
            return 66.0
        elif self.birth_year >= 1960:
            return 67.0
        else:
            return 67.0

    def calculate_aime(
        self,
        earnings_history: list[EarningsRecord],
        reference_year: int = 2024,
    ) -> float:
        """
        Calculate Average Indexed Monthly Earnings.

        Uses highest 35 years of indexed earnings.

        Args:
            earnings_history: List of yearly earnings records
            reference_year: Year to use for indexing

        Returns:
            AIME (monthly amount)
        """
        # Index each year's earnings to the reference year
        indexed_earnings = []

        for record in earnings_history:
            # A) Cap at the correct per-year SS taxable wage base.
            capped = min(record.earnings, _get_ss_wage_base(record.year))

            # B) Index using SSA AWI history (AWI[reference_year] / AWI[earnings_year]).
            # Earnings at or after the reference year are not indexed (factor = 1.0).
            if record.year >= reference_year:
                index_factor = 1.0
            else:
                index_factor = _get_awi(reference_year) / _get_awi(record.year)
            indexed = capped * index_factor

            indexed_earnings.append(indexed)

        # Sort and take highest 35 years
        indexed_earnings.sort(reverse=True)
        top_35 = indexed_earnings[:35]

        # Pad with zeros if less than 35 years
        while len(top_35) < 35:
            top_35.append(0)

        # AIME = total of 35 years / 420 months
        total = sum(top_35)
        aime = total / 420

        return aime

    def calculate_pia(
        self,
        aime: float,
        reference_year: int = 2024,
        wep_params: Optional["WEPParams"] = None,
    ) -> float:
        """
        Calculate Primary Insurance Amount using bend point formula.

        PIA = 90% of first bend point
            + 32% between bend points
            + 15% above second bend point

        Args:
            aime: Average Indexed Monthly Earnings
            reference_year: Year for bend point values
            wep_params: Optional WEP parameters; if provided, applies WEP reduction.

        Returns:
            PIA (monthly benefit at Full Retirement Age), WEP-adjusted if applicable
        """
        bend_1, bend_2 = get_bend_points(reference_year, cola=self.bend_point_cola)

        # Apply replacement rates
        if aime <= bend_1:
            pia = aime * REPLACEMENT_RATE_1
        elif aime <= bend_2:
            pia = (
                bend_1 * REPLACEMENT_RATE_1
                + (aime - bend_1) * REPLACEMENT_RATE_2
            )
        else:
            pia = (
                bend_1 * REPLACEMENT_RATE_1
                + (bend_2 - bend_1) * REPLACEMENT_RATE_2
                + (aime - bend_2) * REPLACEMENT_RATE_3
            )

        if wep_params is not None:
            pia = apply_wep(pia, wep_params, aime=aime, bend_1=bend_1, year=reference_year)

        return pia

    def calculate_benefit_at_age(
        self,
        pia: float,
        claiming_age: int,
    ) -> float:
        """
        Calculate monthly benefit for a specific claiming age.

        Early claiming (62-FRA): Reduced benefit
        Late claiming (FRA-70): Increased benefit (Delayed Retirement Credits)

        Args:
            pia: Primary Insurance Amount
            claiming_age: Age when benefits begin

        Returns:
            Monthly benefit amount
        """
        if claiming_age < 62:
            raise ValueError("Cannot claim before age 62")
        if claiming_age > 70:
            claiming_age = 70  # No additional credit after 70

        fra = self.fra
        months_diff = (claiming_age - fra) * 12

        if months_diff < 0:
            # Early claiming reduction
            months_early = -months_diff

            if months_early <= 36:
                # First 36 months: 5/9 of 1% per month
                reduction = months_early * EARLY_REDUCTION_PER_MONTH
            else:
                # Additional months: 5/12 of 1% per month
                reduction = (
                    36 * EARLY_REDUCTION_PER_MONTH
                    + (months_early - 36) * EARLY_REDUCTION_ADDITIONAL
                )

            return pia * (1 - reduction)

        elif months_diff > 0:
            # Delayed retirement credits
            months_late = months_diff
            credit = months_late * DELAYED_CREDIT_PER_MONTH
            return pia * (1 + credit)

        else:
            # Claiming at FRA
            return pia

    def calculate_full_benefit(
        self,
        earnings_history: Optional[list[EarningsRecord]] = None,
        estimated_pia: Optional[float] = None,
    ) -> SSBenefit:
        """
        Calculate full Social Security benefit analysis.

        Args:
            earnings_history: Historical earnings for AIME calculation
            estimated_pia: Direct PIA input if no earnings history

        Returns:
            SSBenefit with all claiming scenarios
        """
        if earnings_history:
            aime = self.calculate_aime(earnings_history)
            pia = self.calculate_pia(aime)
        elif estimated_pia:
            aime = 0  # Not calculated
            pia = estimated_pia
        else:
            raise ValueError("Must provide earnings_history or estimated_pia")

        # Calculate benefit at each claiming age
        benefit_at_age = {}
        for age in range(62, 71):
            benefit_at_age[age] = self.calculate_benefit_at_age(pia, age)

        # Calculate lifetime value (NPV) for each claiming age
        lifetime_value = {}
        for claiming_age in range(62, 71):
            npv = self._calculate_lifetime_npv(
                benefit_at_age[claiming_age],
                claiming_age,
            )
            lifetime_value[claiming_age] = npv

        # Find optimal claiming age (highest NPV)
        optimal_age = max(lifetime_value, key=lifetime_value.get)

        return SSBenefit(
            aime=aime,
            pia=pia,
            benefit_at_age=benefit_at_age,
            optimal_claiming_age=optimal_age,
            optimal_monthly_benefit=benefit_at_age[optimal_age],
            lifetime_value=lifetime_value,
        )

    def _calculate_lifetime_npv(
        self,
        monthly_benefit: float,
        claiming_age: int,
    ) -> float:
        """
        Calculate NPV of lifetime benefits.

        Args:
            monthly_benefit: Monthly benefit amount
            claiming_age: Age when benefits start

        Returns:
            Net Present Value of all benefits
        """
        from retire.utils.money import to_decimal, to_float, money_round, Decimal

        annual_benefit_d = to_decimal(monthly_benefit) * Decimal("12")
        npv = Decimal("0")
        cola = Decimal("1") + to_decimal(self.cola_rate)
        discount = Decimal("1") + to_decimal(self.discount_rate)

        for age in range(claiming_age, self.life_expectancy + 1):
            years_from_now = age - claiming_age
            discount_factor = discount ** years_from_now
            npv += annual_benefit_d / discount_factor
            annual_benefit_d *= cola

        return to_float(money_round(npv))

    def calculate_spousal_benefit(
        self,
        higher_earner_pia: float,
        lower_earner_pia: float,
        claiming_age: int,
        gpo_params: Optional["GPOParams"] = None,
    ) -> float:
        """
        Calculate spousal benefit.

        Spousal benefit = max(own benefit, 50% of spouse's PIA)

        Args:
            higher_earner_pia: PIA of higher-earning spouse
            lower_earner_pia: PIA of lower-earning spouse
            claiming_age: Age when claiming
            gpo_params: Optional GPO parameters; if provided, applies GPO reduction.

        Returns:
            Monthly spousal benefit
        """
        # Own benefit at claiming age
        own_benefit = self.calculate_benefit_at_age(lower_earner_pia, claiming_age)

        # Spousal benefit (50% of higher earner's PIA)
        # Note: Spousal benefit is reduced if claimed before FRA
        spousal_max = higher_earner_pia * 0.5

        if claiming_age < self.fra:
            # Two-tier reduction for early claiming:
            # First 36 months: 25/36 of 1% per month (≈0.694%/month)
            # Beyond 36 months: 5/12 of 1% per month (≈0.417%/month)
            months_early = (self.fra - claiming_age) * 12
            if months_early <= 36:
                reduction = months_early * (25 / 36 / 100)
            else:
                reduction = (
                    36 * (25 / 36 / 100)
                    + (months_early - 36) * (5 / 12 / 100)
                )
            spousal_benefit = spousal_max * (1 - reduction)
        else:
            spousal_benefit = spousal_max

        result = max(own_benefit, spousal_benefit)

        if gpo_params is not None:
            result = apply_gpo(result, gpo_params)

        return result

    def calculate_survivor_benefit(
        self,
        deceased_pia: float,
        survivor_claiming_age: int,
    ) -> float:
        """
        Calculate survivor benefit.

        Survivor can receive up to 100% of deceased's benefit.

        Args:
            deceased_pia: PIA of deceased spouse
            survivor_claiming_age: Age when survivor claims

        Returns:
            Monthly survivor benefit
        """
        # Full survivor benefit is deceased's PIA (or actual benefit if higher)
        full_benefit = deceased_pia

        # Reduced if claimed before survivor's FRA
        if survivor_claiming_age < self.fra:
            # Reduction starts at 60 (earliest eligibility)
            months_early = (self.fra - survivor_claiming_age) * 12
            max_months_early = (self.fra - 60) * 12
            reduction = 0.285 * (months_early / max_months_early)  # Max 28.5% reduction
            return full_benefit * (1 - reduction)

        return full_benefit

    def estimate_benefit_from_income(
        self,
        current_annual_income: float,
        years_worked: int = 35,
    ) -> float:
        """
        Quick estimate of PIA from current income.

        Useful when full earnings history isn't available.

        Args:
            current_annual_income: Current annual income
            years_worked: Years expected to work

        Returns:
            Estimated PIA (monthly)
        """
        # Assume income was consistent (inflation-adjusted)
        # This is a rough estimate
        capped_income = min(current_annual_income, MAX_TAXABLE_EARNINGS_2024)

        # Create synthetic earnings history
        earnings = [
            EarningsRecord(year=2024 - i, earnings=capped_income / ((1.035) ** i))
            for i in range(years_worked)
        ]

        aime = self.calculate_aime(earnings)
        pia = self.calculate_pia(aime)

        return pia
