"""FICA tax modeling (Social Security + Medicare payroll taxes).

Models employer and employee FICA contributions during the accumulation
phase. Addresses the code-review finding that FICA taxes were not modeled.
"""

from __future__ import annotations

from dataclasses import dataclass

from retire.domain.tax_year_config import SS_WAGE_BASE, AWI_GROWTH_RATE

# 2024 FICA parameters (updated annually by SSA)
OASDI_RATE_EMPLOYEE = 0.062
OASDI_RATE_EMPLOYER = 0.062
OASDI_WAGE_BASE_2024 = SS_WAGE_BASE[2024]
OASDI_WAGE_BASE_2025 = SS_WAGE_BASE[2025]


def get_ss_wage_base(year: int) -> float:
    """Get SS wage base for a given year. Falls back to latest available."""
    if year in SS_WAGE_BASE:
        return SS_WAGE_BASE[year]
    latest = max(SS_WAGE_BASE.keys())
    return SS_WAGE_BASE[latest]


MEDICARE_RATE_EMPLOYEE = 0.0145
MEDICARE_RATE_EMPLOYER = 0.0145
ADDITIONAL_MEDICARE_RATE = 0.009
ADDITIONAL_MEDICARE_THRESHOLD_SINGLE = 200_000
ADDITIONAL_MEDICARE_THRESHOLD_MFJ = 250_000


@dataclass(frozen=True)
class FICAResult:
    """Result of FICA tax calculation."""

    employee_oasdi: float
    employee_medicare: float
    employee_additional_medicare: float
    employer_oasdi: float
    employer_medicare: float
    total_employee: float
    total_employer: float
    total_fica: float


def calculate_fica(
    gross_wages: float,
    ytd_wages: float = 0.0,
    filing_status: str = "single",
    year_offset: int = 0,
    inflation_rate: float = 0.03,
) -> FICAResult:
    """Calculate FICA taxes for a given wage amount.

    Args:
        gross_wages: Current period gross wages
        ytd_wages: Year-to-date wages already earned (for OASDI cap)
        filing_status: Tax filing status for Additional Medicare threshold
        year_offset: Years from 2024 for wage base inflation
        inflation_rate: Annual inflation for wage base adjustment

    Returns:
        FICAResult with all FICA components.
    """
    # SSA adjusts the wage base by AWI (~3.5%/yr), not CPI.
    # Using inflation_rate (CPI) here underestimates future wage bases.
    # Project from the latest known year using AWI_GROWTH_RATE.
    latest_year = max(SS_WAGE_BASE.keys())
    wage_base = SS_WAGE_BASE[latest_year] * (1 + AWI_GROWTH_RATE) ** year_offset

    # OASDI (Social Security) — capped at wage base
    oasdi_subject = max(0, min(gross_wages, wage_base - ytd_wages))
    employee_oasdi = oasdi_subject * OASDI_RATE_EMPLOYEE
    employer_oasdi = oasdi_subject * OASDI_RATE_EMPLOYER

    # Medicare — no cap
    employee_medicare = gross_wages * MEDICARE_RATE_EMPLOYEE
    employer_medicare = gross_wages * MEDICARE_RATE_EMPLOYER

    # Additional Medicare Tax (employee only, above threshold)
    if filing_status == "married_filing_jointly":
        medicare_threshold = ADDITIONAL_MEDICARE_THRESHOLD_MFJ
    else:
        medicare_threshold = ADDITIONAL_MEDICARE_THRESHOLD_SINGLE

    total_wages = ytd_wages + gross_wages
    additional_medicare_subject = max(0, total_wages - medicare_threshold)
    # Only count the portion in this period
    prior_additional = max(0, ytd_wages - medicare_threshold)
    period_additional = max(0, additional_medicare_subject - prior_additional)
    employee_additional_medicare = period_additional * ADDITIONAL_MEDICARE_RATE

    total_employee = employee_oasdi + employee_medicare + employee_additional_medicare
    total_employer = employer_oasdi + employer_medicare

    # Minor: round() uses banker's rounding. For payroll-level precision,
    # consider Decimal quantize with ROUND_HALF_UP. Immaterial for planning.
    return FICAResult(
        employee_oasdi=round(employee_oasdi, 2),
        employee_medicare=round(employee_medicare, 2),
        employee_additional_medicare=round(employee_additional_medicare, 2),
        employer_oasdi=round(employer_oasdi, 2),
        employer_medicare=round(employer_medicare, 2),
        total_employee=round(total_employee, 2),
        total_employer=round(total_employer, 2),
        total_fica=round(total_employee + total_employer, 2),
    )


def effective_fica_rate(
    gross_wages: float,
    filing_status: str = "single",
    year_offset: int = 0,
    inflation_rate: float = 0.03,
) -> float:
    """Calculate the effective FICA rate for planning purposes.

    Returns:
        Effective employee FICA rate as a decimal (e.g., 0.0765).
    """
    if gross_wages <= 0:
        return 0.0
    result = calculate_fica(
        gross_wages=gross_wages,
        ytd_wages=0.0,
        filing_status=filing_status,
        year_offset=year_offset,
        inflation_rate=inflation_rate,
    )
    return result.total_employee / gross_wages
