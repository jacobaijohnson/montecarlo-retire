"""401k Contribution Optimization and Paycheck Planning.

This module helps optimize 401k contributions throughout the year by:
- Modeling paychecks with tax withholdings
- Optimizing Traditional vs Roth 401k allocations
- Maximizing employer match
- Planning mega backdoor Roth contributions
- Handling bonus timing and allocation strategies
"""

from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import Optional


# 401k Contribution Limits by Year

# IRS 401k limits - update annually
CONTRIBUTION_LIMITS = {
    2024: {
        "employee_deferral": 23000,      # Traditional + Roth 401k
        "catch_up_50_plus": 7500,        # Additional for 50+
        "total_annual_additions": 69000,  # 415 limit (employee + employer)
        "total_with_catch_up": 76500,
    },
    2025: {
        "employee_deferral": 23500,      # Traditional + Roth 401k
        "catch_up_50_plus": 7500,        # Additional for 50+
        "catch_up_60_64": 11250,         # SECURE 2.0: Higher catch-up for 60-64
        "total_annual_additions": 70000,  # 415 limit (employee + employer)
        "total_with_catch_up": 77500,
        "total_with_super_catch_up": 81250,  # For ages 60-64
    },
    2026: {
        # Estimated - will be updated
        "employee_deferral": 24000,
        "catch_up_50_plus": 7500,
        "catch_up_60_64": 11250,
        "total_annual_additions": 71000,
        "total_with_catch_up": 78500,
        "total_with_super_catch_up": 82250,
    },
}


def get_401k_limits(year: int, age: int = 40) -> dict:
    """
    Get 401k contribution limits for a specific year and age.

    Args:
        year: Tax year
        age: Person's age for catch-up eligibility

    Returns:
        Dict with applicable limits
    """
    # Use most recent known year if future year requested
    if year not in CONTRIBUTION_LIMITS:
        year = max(CONTRIBUTION_LIMITS.keys())

    limits = CONTRIBUTION_LIMITS[year].copy()

    # Calculate applicable employee limit based on age
    if age >= 60 and age <= 64 and "catch_up_60_64" in limits:
        limits["employee_max"] = limits["employee_deferral"] + limits["catch_up_60_64"]
        limits["total_max"] = limits.get("total_with_super_catch_up", limits["total_with_catch_up"])
    elif age >= 50:
        limits["employee_max"] = limits["employee_deferral"] + limits["catch_up_50_plus"]
        limits["total_max"] = limits["total_with_catch_up"]
    else:
        limits["employee_max"] = limits["employee_deferral"]
        limits["total_max"] = limits["total_annual_additions"]

    return limits


# Tax Withholding Rates

# OASDI (Social Security) wage base by year - update annually
OASDI_WAGE_BASE = {
    2023: 160200,
    2024: 168600,
    2025: 176100,
    2026: 183000,  # Estimated
    2027: 190000,  # Estimated
}


def get_oasdi_wage_base(year: int) -> float:
    """Get OASDI wage base for a specific year."""
    if year in OASDI_WAGE_BASE:
        return OASDI_WAGE_BASE[year]
    # For future years, estimate with ~4% growth
    max_known_year = max(OASDI_WAGE_BASE.keys())
    max_known_base = OASDI_WAGE_BASE[max_known_year]
    years_ahead = year - max_known_year
    return max_known_base * (1.04 ** years_ahead)


# State tax rates - comprehensive coverage
STATE_TAX_RATES = {
    # No income tax states
    "AK": (0.0, {}),              # Alaska
    "FL": (0.0, {}),              # Florida
    "NV": (0.0, {}),              # Nevada
    "NH": (0.0, {}),              # New Hampshire (interest/dividends only)
    "SD": (0.0, {}),              # South Dakota
    "TN": (0.0, {}),              # Tennessee
    "TX": (0.0, {}),              # Texas
    "WA": (0.0, {"WA PFL": 0.0058}),  # Washington - no income tax, but PFL
    "WY": (0.0, {}),              # Wyoming

    # Low tax states (< 5%)
    "AZ": (0.025, {}),            # Arizona - flat 2.5%
    "ND": (0.0195, {}),           # North Dakota - max 1.95%
    "PA": (0.0307, {}),           # Pennsylvania - flat 3.07%
    "IN": (0.0305, {}),           # Indiana - flat 3.05%
    "MI": (0.0425, {}),           # Michigan - flat 4.25%
    "CO": (0.044, {}),            # Colorado - flat 4.4%
    "IL": (0.0495, {}),           # Illinois - flat 4.95%
    "UT": (0.0465, {}),           # Utah - flat 4.65%

    # Medium tax states (5-7%)
    "OH": (0.04, {}),             # Ohio - max 4%
    "OK": (0.0475, {}),           # Oklahoma - max 4.75%
    "GA": (0.0549, {}),           # Georgia - flat 5.49%
    "VA": (0.0575, {}),           # Virginia - max 5.75%
    "NC": (0.0525, {}),           # North Carolina - flat 5.25%
    "MO": (0.048, {}),            # Missouri - max 4.8%
    "KS": (0.057, {}),            # Kansas - max 5.7%
    "LA": (0.0425, {}),           # Louisiana - max 4.25%
    "AL": (0.05, {}),             # Alabama - max 5%
    "MS": (0.05, {}),             # Mississippi - flat 5%
    "AR": (0.047, {}),            # Arkansas - max 4.7%
    "KY": (0.04, {}),             # Kentucky - flat 4%
    "SC": (0.064, {}),            # South Carolina - max 6.4%
    "WI": (0.0765, {}),           # Wisconsin - max 7.65%
    "ID": (0.058, {}),            # Idaho - flat 5.8%
    "MT": (0.059, {}),            # Montana - max 5.9%
    "NM": (0.059, {}),            # New Mexico - max 5.9%
    "RI": (0.0599, {}),           # Rhode Island - max 5.99%
    "NE": (0.0584, {}),           # Nebraska - max 5.84%
    "WV": (0.0512, {}),           # West Virginia - max 5.12%
    "ME": (0.0715, {}),           # Maine - max 7.15%
    "DE": (0.066, {}),            # Delaware - max 6.6%
    "MD": (0.0575, {"Local": 0.032}),  # Maryland - max 5.75% + local ~3.2%
    "CT": (0.0699, {}),           # Connecticut - max 6.99%
    "MA": (0.05, {}),             # Massachusetts - flat 5%
    "VT": (0.0875, {}),           # Vermont - max 8.75%
    "IA": (0.057, {}),            # Iowa - max 5.7%
    "MN": (0.0985, {}),           # Minnesota - max 9.85%

    # High tax states (> 7%)
    "NY": (0.109, {"NYC": 0.03876}),  # New York - max 10.9% + NYC 3.876%
    "CA": (0.133, {"SDI": 0.011}),    # California - max 13.3% + SDI 1.1%
    "NJ": (0.1075, {}),           # New Jersey - max 10.75%
    "OR": (0.099, {}),            # Oregon - max 9.9%
    "HI": (0.11, {}),             # Hawaii - max 11%
    "DC": (0.105, {}),            # DC - max 10.5%
}


def _validate_rate(value: float, name: str, min_val: float = 0.0, max_val: float = 1.0) -> float:
    """Validate a tax/contribution rate is within bounds."""
    if not min_val <= value <= max_val:
        raise ValueError(
            f"{name} must be between {min_val*100:.0f}% and {max_val*100:.0f}%. "
            f"Got: {value*100:.1f}%"
        )
    return value


@dataclass
class TaxWithholdings:
    """Tax withholding configuration for paycheck calculations."""

    # FICA taxes (fixed rates)
    oasdi_rate: float = 0.062          # Social Security (6.2%)
    oasdi_wage_base: float = None      # Will be set based on year
    medicare_rate: float = 0.0145      # Medicare (1.45%)
    medicare_additional_rate: float = 0.009  # Additional Medicare > $200k
    medicare_additional_threshold: float = 200000

    # Federal income tax (marginal estimate or flat)
    federal_rate: float = 0.22         # Default to 22% bracket
    use_marginal_federal: bool = False  # If True, calculate from brackets

    # State taxes
    state_rate: float = 0.0            # State income tax rate
    state_name: str = ""               # For display

    # Other withholdings
    other_withholdings: dict = field(default_factory=dict)
    # Example: {"WA PFL": 0.0058, "Local Tax": 0.01}

    def __post_init__(self):
        """Validate rates and set OASDI wage base if not provided."""
        # Validate all tax rates are reasonable (0-100%)
        _validate_rate(self.oasdi_rate, "OASDI rate")
        _validate_rate(self.medicare_rate, "Medicare rate")
        _validate_rate(self.medicare_additional_rate, "Medicare additional rate")
        _validate_rate(self.federal_rate, "Federal rate", 0.0, 0.50)  # Max 50%
        _validate_rate(self.state_rate, "State rate", 0.0, 0.20)  # Max 20%

        # Validate other withholdings
        for name, rate in self.other_withholdings.items():
            _validate_rate(rate, f"Other withholding '{name}'", 0.0, 0.10)

        # Set OASDI wage base if not provided
        if self.oasdi_wage_base is None:
            self.oasdi_wage_base = get_oasdi_wage_base(date.today().year)

    @classmethod
    def for_state(
        cls,
        state: str,
        federal_rate: float = 0.22,
        year: int = None,
        include_local: bool = False,
    ) -> "TaxWithholdings":
        """
        Create TaxWithholdings for a specific state.

        Args:
            state: Two-letter state code
            federal_rate: Federal withholding rate (default 22%)
            year: Tax year for OASDI wage base (default: current year)
            include_local: Whether to include local taxes (e.g., NYC)

        Returns:
            TaxWithholdings configured for the state
        """
        year = year or date.today().year
        state_upper = state.upper()

        # Get state rate and other withholdings
        state_rate, other = STATE_TAX_RATES.get(state_upper, (0.05, {}))

        # Filter out local taxes if not requested
        if not include_local:
            other = {k: v for k, v in other.items() if k not in ["NYC", "Local"]}

        return cls(
            federal_rate=federal_rate,
            state_rate=state_rate,
            state_name=state_upper,
            other_withholdings=other.copy(),
            oasdi_wage_base=get_oasdi_wage_base(year),
        )

    @classmethod
    def get_available_states(cls) -> list[str]:
        """Get list of all supported state codes."""
        return sorted(STATE_TAX_RATES.keys())


# Paycheck Model

class PayFrequency(str, Enum):
    """Pay frequency options."""
    WEEKLY = "weekly"           # 52 paychecks
    BIWEEKLY = "biweekly"       # 26 paychecks
    SEMIMONTHLY = "semimonthly" # 24 paychecks
    MONTHLY = "monthly"         # 12 paychecks


@dataclass
class PaycheckInput:
    """Input for a single paycheck calculation."""
    gross_pay: float
    is_bonus: bool = False
    pay_period: int = 1          # Which pay period (1-26 for biweekly, etc.)

    # 401k contribution settings for this paycheck
    traditional_401k_percent: float = 0.0
    roth_401k_percent: float = 0.0
    after_tax_percent: float = 0.0  # Mega backdoor Roth source

    # Or use flat dollar amounts
    traditional_401k_amount: Optional[float] = None
    roth_401k_amount: Optional[float] = None
    after_tax_amount: Optional[float] = None

    def __post_init__(self):
        """Validate contribution percentages."""
        # Validate individual percentages
        if self.traditional_401k_percent < 0 or self.traditional_401k_percent > 1.0:
            raise ValueError(
                f"traditional_401k_percent must be 0-100%. Got: {self.traditional_401k_percent*100:.1f}%"
            )
        if self.roth_401k_percent < 0 or self.roth_401k_percent > 1.0:
            raise ValueError(
                f"roth_401k_percent must be 0-100%. Got: {self.roth_401k_percent*100:.1f}%"
            )
        if self.after_tax_percent < 0 or self.after_tax_percent > 1.0:
            raise ValueError(
                f"after_tax_percent must be 0-100%. Got: {self.after_tax_percent*100:.1f}%"
            )

        # Validate total doesn't exceed 100%
        total_percent = (self.traditional_401k_percent +
                        self.roth_401k_percent +
                        self.after_tax_percent)
        if total_percent > 1.0:
            raise ValueError(
                f"Total contribution percent cannot exceed 100%. "
                f"Got: {total_percent*100:.1f}% "
                f"(Traditional: {self.traditional_401k_percent*100:.1f}%, "
                f"Roth: {self.roth_401k_percent*100:.1f}%, "
                f"After-Tax: {self.after_tax_percent*100:.1f}%)"
            )

        # Validate gross pay
        if self.gross_pay < 0:
            raise ValueError(f"gross_pay must be non-negative. Got: {self.gross_pay}")

        # Validate pay period
        if self.pay_period < 1 or self.pay_period > 52:
            raise ValueError(f"pay_period must be 1-52. Got: {self.pay_period}")


@dataclass
class PaycheckResult:
    """Calculated paycheck breakdown."""
    # Input
    pay_period: int
    gross_pay: float
    is_bonus: bool

    # 401k contributions (from gross)
    traditional_401k: float
    roth_401k: float
    after_tax_401k: float  # Mega backdoor
    employer_match: float

    # Taxable income after pre-tax deductions
    taxable_income: float

    # Tax withholdings
    oasdi_tax: float
    medicare_tax: float
    federal_tax: float
    state_tax: float
    other_taxes: dict
    total_taxes: float

    # Net pay
    net_pay: float

    # Year-to-date totals
    ytd_gross: float
    ytd_traditional_401k: float
    ytd_roth_401k: float
    ytd_after_tax_401k: float
    ytd_employer_match: float
    ytd_total_401k: float
    ytd_oasdi: float
    ytd_federal_tax: float


@dataclass
class EmployerMatchConfig:
    """Employer 401k match configuration."""

    # Common match formulas
    match_percent: float = 0.50       # 50% match
    match_up_to_percent: float = 0.06  # Up to 6% of salary

    # Optional: match vesting
    immediate_vesting: bool = True

    # Optional: true-up provision (catch up if maxed early)
    has_true_up: bool = False

    # Optional: per-paycheck match vs annual
    per_paycheck_match: bool = True  # Most common

    # Max match amount (if dollar-based instead of %)
    max_annual_match: Optional[float] = None

    def calculate_match(
        self,
        employee_contribution: float,
        gross_pay: float,
        ytd_match: float = 0,
    ) -> float:
        """
        Calculate employer match for a paycheck.

        Args:
            employee_contribution: Employee's 401k contribution this paycheck
            gross_pay: Gross pay this paycheck
            ytd_match: Year-to-date match already received

        Returns:
            Employer match amount for this paycheck
        """
        # Calculate max matchable amount for this paycheck
        max_matchable = gross_pay * self.match_up_to_percent

        # Employee contribution that qualifies for match
        qualifying_contribution = min(employee_contribution, max_matchable)

        # Match amount
        match = qualifying_contribution * self.match_percent

        # Apply annual cap if specified
        if self.max_annual_match:
            remaining_cap = max(0, self.max_annual_match - ytd_match)
            match = min(match, remaining_cap)

        return match


# Paycheck Calculator

class PaycheckCalculator:
    """Calculate net pay and 401k contributions for paychecks."""

    def __init__(
        self,
        annual_salary: float,
        pay_frequency: PayFrequency,
        tax_config: TaxWithholdings,
        match_config: EmployerMatchConfig,
        year: int = None,
        age: int = 40,
    ):
        """
        Initialize paycheck calculator.

        Args:
            annual_salary: Base annual salary
            pay_frequency: How often paid
            tax_config: Tax withholding configuration
            match_config: Employer match configuration
            year: Tax year for limits
            age: Age for catch-up eligibility
        """
        self.annual_salary = annual_salary
        self.pay_frequency = pay_frequency
        self.tax_config = tax_config
        self.match_config = match_config
        self.year = year or date.today().year
        self.age = age

        # Get applicable limits
        self.limits = get_401k_limits(self.year, self.age)

        # Calculate paychecks per year
        self.pay_periods = {
            PayFrequency.WEEKLY: 52,
            PayFrequency.BIWEEKLY: 26,
            PayFrequency.SEMIMONTHLY: 24,
            PayFrequency.MONTHLY: 12,
        }[pay_frequency]

        # Regular paycheck amount
        self.regular_gross = annual_salary / self.pay_periods

        # Year-to-date tracking
        self.reset_ytd()

    def reset_ytd(self):
        """Reset year-to-date accumulators."""
        self.ytd_gross = 0
        self.ytd_traditional_401k = 0
        self.ytd_roth_401k = 0
        self.ytd_after_tax_401k = 0
        self.ytd_employer_match = 0
        self.ytd_oasdi = 0
        self.ytd_oasdi_wages = 0  # Track wages separately for accurate OASDI cap
        self.ytd_medicare = 0
        self.ytd_federal_tax = 0
        self.ytd_state_tax = 0

    def calculate_paycheck(
        self,
        paycheck: PaycheckInput,
    ) -> PaycheckResult:
        """
        Calculate a single paycheck.

        Args:
            paycheck: Paycheck input parameters

        Returns:
            PaycheckResult with full breakdown
        """
        gross = paycheck.gross_pay

        # === Calculate 401k Contributions ===

        # Traditional 401k (pre-tax)
        if paycheck.traditional_401k_amount is not None:
            trad_401k = paycheck.traditional_401k_amount
        else:
            trad_401k = gross * paycheck.traditional_401k_percent

        # Roth 401k (after-tax but counts toward employee limit)
        if paycheck.roth_401k_amount is not None:
            roth_401k = paycheck.roth_401k_amount
        else:
            roth_401k = gross * paycheck.roth_401k_percent

        # Check employee deferral limit (Traditional + Roth)
        employee_limit = self.limits["employee_max"]
        ytd_employee = self.ytd_traditional_401k + self.ytd_roth_401k
        remaining_employee = max(0, employee_limit - ytd_employee)

        # Cap contributions at remaining limit
        total_employee = trad_401k + roth_401k
        if total_employee > remaining_employee:
            # Scale both down proportionally
            if total_employee > 0:
                scale = remaining_employee / total_employee
                trad_401k *= scale
                roth_401k *= scale

        # After-tax contributions (mega backdoor Roth)
        if paycheck.after_tax_amount is not None:
            after_tax = paycheck.after_tax_amount
        else:
            after_tax = gross * paycheck.after_tax_percent

        # Employer match
        employee_contribution = trad_401k + roth_401k  # Only these qualify for match typically
        employer_match = self.match_config.calculate_match(
            employee_contribution=employee_contribution,
            gross_pay=gross,
            ytd_match=self.ytd_employer_match,
        )

        # Check total annual additions limit (415 limit)
        total_limit = self.limits["total_max"]
        ytd_total = (self.ytd_traditional_401k + self.ytd_roth_401k +
                     self.ytd_after_tax_401k + self.ytd_employer_match)
        remaining_total = max(0, total_limit - ytd_total)

        # This paycheck's total
        this_total = trad_401k + roth_401k + after_tax + employer_match
        if this_total > remaining_total:
            # Need to reduce - prioritize employee contributions, then match
            # Reduce after-tax first (can do outside 401k), then scale rest
            if after_tax > 0 and this_total - after_tax <= remaining_total:
                after_tax = max(0, remaining_total - (trad_401k + roth_401k + employer_match))
            else:
                # Scale everything down
                scale = remaining_total / this_total if this_total > 0 else 0
                trad_401k *= scale
                roth_401k *= scale
                after_tax *= scale
                employer_match *= scale

        # === Calculate Taxable Income ===

        # Pre-tax deductions reduce taxable income
        pretax_deductions = trad_401k  # Traditional 401k is pre-tax
        taxable_income = gross - pretax_deductions

        # === Calculate Taxes ===

        # Social Security (OASDI) - capped at wage base
        # Track wages directly instead of recovering from tax (more accurate)
        remaining_oasdi_wages = max(0, self.tax_config.oasdi_wage_base - self.ytd_oasdi_wages)
        oasdi_wages = min(gross, remaining_oasdi_wages)  # SS is on gross, not reduced by 401k
        oasdi_tax = oasdi_wages * self.tax_config.oasdi_rate

        # Medicare - no cap, additional tax above threshold
        medicare_tax = gross * self.tax_config.medicare_rate
        if self.ytd_gross + gross > self.tax_config.medicare_additional_threshold:
            excess = (self.ytd_gross + gross) - self.tax_config.medicare_additional_threshold
            excess_this_check = min(gross, max(0, excess))
            medicare_tax += excess_this_check * self.tax_config.medicare_additional_rate

        # Federal income tax (on taxable income after pre-tax deductions)
        federal_tax = taxable_income * self.tax_config.federal_rate

        # State tax
        state_tax = taxable_income * self.tax_config.state_rate

        # Other withholdings
        other_taxes = {}
        for name, rate in self.tax_config.other_withholdings.items():
            other_taxes[name] = gross * rate

        total_taxes = oasdi_tax + medicare_tax + federal_tax + state_tax + sum(other_taxes.values())

        # === Calculate Net Pay ===

        # Net = Gross - 401k contributions - Taxes
        # Note: Roth 401k and after-tax are deducted from net, not pre-tax
        net_pay = gross - trad_401k - roth_401k - after_tax - total_taxes

        # === Update YTD ===

        self.ytd_gross += gross
        self.ytd_traditional_401k += trad_401k
        self.ytd_roth_401k += roth_401k
        self.ytd_after_tax_401k += after_tax
        self.ytd_employer_match += employer_match
        self.ytd_oasdi += oasdi_tax
        self.ytd_oasdi_wages += oasdi_wages  # Track wages for accurate OASDI cap
        self.ytd_federal_tax += federal_tax
        self.ytd_state_tax += state_tax

        ytd_total_401k = (self.ytd_traditional_401k + self.ytd_roth_401k +
                         self.ytd_after_tax_401k + self.ytd_employer_match)

        return PaycheckResult(
            pay_period=paycheck.pay_period,
            gross_pay=gross,
            is_bonus=paycheck.is_bonus,
            traditional_401k=trad_401k,
            roth_401k=roth_401k,
            after_tax_401k=after_tax,
            employer_match=employer_match,
            taxable_income=taxable_income,
            oasdi_tax=oasdi_tax,
            medicare_tax=medicare_tax,
            federal_tax=federal_tax,
            state_tax=state_tax,
            other_taxes=other_taxes,
            total_taxes=total_taxes,
            net_pay=net_pay,
            ytd_gross=self.ytd_gross,
            ytd_traditional_401k=self.ytd_traditional_401k,
            ytd_roth_401k=self.ytd_roth_401k,
            ytd_after_tax_401k=self.ytd_after_tax_401k,
            ytd_employer_match=self.ytd_employer_match,
            ytd_total_401k=ytd_total_401k,
            ytd_oasdi=self.ytd_oasdi,
            ytd_federal_tax=self.ytd_federal_tax,
        )


# 401k Optimization Strategy

@dataclass
class ContributionStrategy:
    """A 401k contribution strategy configuration."""

    name: str
    description: str

    # Regular paycheck contributions (as %)
    regular_traditional_percent: float = 0.0
    regular_roth_percent: float = 0.0
    regular_after_tax_percent: float = 0.0

    # Bonus contributions (as %)
    bonus_traditional_percent: float = 0.0
    bonus_roth_percent: float = 0.0
    bonus_after_tax_percent: float = 0.0

    # Or use "max available" flags
    max_traditional: bool = False
    max_roth: bool = False
    max_after_tax: bool = False


@dataclass
class OptimizationResult:
    """Result of 401k optimization analysis."""

    strategy_name: str

    # Annual totals
    total_traditional_401k: float
    total_roth_401k: float
    total_after_tax_401k: float
    total_employer_match: float
    total_401k_contributions: float

    # Tax impact
    total_federal_tax: float
    total_state_tax: float
    total_fica: float

    # Net income
    total_net_pay: float

    # Did we max out?
    maxed_employee_deferral: bool
    maxed_total_limit: bool
    employee_limit_used: float
    total_limit_used: float

    # Paycheck-by-paycheck breakdown
    paychecks: list[PaycheckResult]

    # Warnings or notes
    warnings: list[str]


class ContributionOptimizer:
    """Optimize 401k contributions for the year."""

    def __init__(
        self,
        annual_salary: float,
        pay_frequency: PayFrequency,
        tax_config: TaxWithholdings,
        match_config: EmployerMatchConfig,
        bonuses: list[tuple[int, float]] = None,  # [(pay_period, amount), ...]
        year: int = None,
        age: int = 40,
    ):
        """
        Initialize optimizer.

        Args:
            annual_salary: Base annual salary
            pay_frequency: Pay frequency
            tax_config: Tax configuration
            match_config: Employer match config
            bonuses: List of (pay_period, bonus_amount) tuples
            year: Tax year
            age: Age for catch-up eligibility
        """
        self.annual_salary = annual_salary
        self.pay_frequency = pay_frequency
        self.tax_config = tax_config
        self.match_config = match_config
        self.bonuses = bonuses or []
        self.year = year or date.today().year
        self.age = age

        self.limits = get_401k_limits(self.year, self.age)

        self.pay_periods = {
            PayFrequency.WEEKLY: 52,
            PayFrequency.BIWEEKLY: 26,
            PayFrequency.SEMIMONTHLY: 24,
            PayFrequency.MONTHLY: 12,
        }[pay_frequency]

    def simulate_year(
        self,
        strategy: ContributionStrategy,
    ) -> OptimizationResult:
        """
        Simulate an entire year with a given contribution strategy.

        Args:
            strategy: Contribution strategy to simulate

        Returns:
            OptimizationResult with full year breakdown
        """
        calc = PaycheckCalculator(
            annual_salary=self.annual_salary,
            pay_frequency=self.pay_frequency,
            tax_config=self.tax_config,
            match_config=self.match_config,
            year=self.year,
            age=self.age,
        )

        paychecks = []
        warnings = []

        # Create bonus lookup
        bonus_by_period = {period: amount for period, amount in self.bonuses}

        regular_gross = self.annual_salary / self.pay_periods

        for period in range(1, self.pay_periods + 1):
            # Check if this period has a bonus
            bonus_amount = bonus_by_period.get(period, 0)
            is_bonus_period = bonus_amount > 0

            if is_bonus_period:
                # Process bonus paycheck
                bonus_input = PaycheckInput(
                    gross_pay=bonus_amount,
                    is_bonus=True,
                    pay_period=period,
                    traditional_401k_percent=strategy.bonus_traditional_percent,
                    roth_401k_percent=strategy.bonus_roth_percent,
                    after_tax_percent=strategy.bonus_after_tax_percent,
                )
                bonus_result = calc.calculate_paycheck(bonus_input)
                paychecks.append(bonus_result)

            # Process regular paycheck
            regular_input = PaycheckInput(
                gross_pay=regular_gross,
                is_bonus=False,
                pay_period=period,
                traditional_401k_percent=strategy.regular_traditional_percent,
                roth_401k_percent=strategy.regular_roth_percent,
                after_tax_percent=strategy.regular_after_tax_percent,
            )
            regular_result = calc.calculate_paycheck(regular_input)
            paychecks.append(regular_result)

        # Calculate totals
        total_traditional = sum(p.traditional_401k for p in paychecks)
        total_roth = sum(p.roth_401k for p in paychecks)
        total_after_tax = sum(p.after_tax_401k for p in paychecks)
        total_match = sum(p.employer_match for p in paychecks)
        total_401k = total_traditional + total_roth + total_after_tax + total_match

        total_federal = sum(p.federal_tax for p in paychecks)
        total_state = sum(p.state_tax for p in paychecks)
        total_fica = sum(p.oasdi_tax + p.medicare_tax for p in paychecks)
        total_net = sum(p.net_pay for p in paychecks)

        # Check limits
        employee_used = total_traditional + total_roth
        employee_max = self.limits["employee_max"]
        total_max = self.limits["total_max"]

        maxed_employee = employee_used >= employee_max * 0.99
        maxed_total = total_401k >= total_max * 0.99

        # Generate warnings
        if not maxed_employee:
            remaining = employee_max - employee_used
            warnings.append(f"${remaining:,.0f} remaining in employee deferral limit")

        if not maxed_total and total_after_tax == 0:
            remaining = total_max - total_401k
            warnings.append(f"${remaining:,.0f} remaining in total 415 limit - consider mega backdoor Roth")

        return OptimizationResult(
            strategy_name=strategy.name,
            total_traditional_401k=total_traditional,
            total_roth_401k=total_roth,
            total_after_tax_401k=total_after_tax,
            total_employer_match=total_match,
            total_401k_contributions=total_401k,
            total_federal_tax=total_federal,
            total_state_tax=total_state,
            total_fica=total_fica,
            total_net_pay=total_net,
            maxed_employee_deferral=maxed_employee,
            maxed_total_limit=maxed_total,
            employee_limit_used=employee_used,
            total_limit_used=total_401k,
            paychecks=paychecks,
            warnings=warnings,
        )

    def find_optimal_percentages(
        self,
        prefer_roth: bool = True,
        max_mega_backdoor: bool = True,
    ) -> ContributionStrategy:
        """
        Calculate optimal contribution percentages to max out 401k.

        Args:
            prefer_roth: If True, prioritize Roth over Traditional
            max_mega_backdoor: If True, try to max total 415 limit

        Returns:
            ContributionStrategy that maximizes contributions
        """
        employee_limit = self.limits["employee_max"]
        total_limit = self.limits["total_max"]

        # Calculate total compensation (salary + bonuses)
        total_bonus = sum(amount for _, amount in self.bonuses)
        total_comp = self.annual_salary + total_bonus

        # Estimate employer match (rough - assumes full match captured)
        estimated_match = min(
            self.annual_salary * self.match_config.match_up_to_percent * self.match_config.match_percent,
            self.match_config.max_annual_match or float('inf')
        )

        # Calculate percentages needed
        # Employee deferral from salary only (bonuses can contribute too but let's keep it simple)
        employee_percent = min(employee_limit / self.annual_salary, 0.90)  # Cap at 90%

        if prefer_roth:
            roth_percent = employee_percent
            trad_percent = 0.0
        else:
            trad_percent = employee_percent
            roth_percent = 0.0

        # Mega backdoor Roth
        after_tax_percent = 0.0
        if max_mega_backdoor:
            # Remaining space after employee contributions and match
            remaining_415 = total_limit - employee_limit - estimated_match
            if remaining_415 > 0:
                after_tax_percent = min(remaining_415 / self.annual_salary, 0.50)

        return ContributionStrategy(
            name="Optimized Max",
            description=f"Max {'Roth' if prefer_roth else 'Traditional'} 401k" +
                       (" + Mega Backdoor Roth" if max_mega_backdoor else ""),
            regular_traditional_percent=trad_percent,
            regular_roth_percent=roth_percent,
            regular_after_tax_percent=after_tax_percent,
            bonus_traditional_percent=trad_percent,
            bonus_roth_percent=roth_percent,
            bonus_after_tax_percent=after_tax_percent,
        )

    def compare_strategies(
        self,
        strategies: list[ContributionStrategy] = None,
    ) -> list[OptimizationResult]:
        """
        Compare multiple contribution strategies.

        Args:
            strategies: List of strategies to compare (defaults to common ones)

        Returns:
            List of OptimizationResult for each strategy
        """
        if strategies is None:
            strategies = self._get_default_strategies()

        results = []
        for strategy in strategies:
            result = self.simulate_year(strategy)
            results.append(result)

        return results

    def _get_default_strategies(self) -> list[ContributionStrategy]:
        """Get default strategies to compare."""
        # Calculate match-only percentage
        match_percent = self.match_config.match_up_to_percent

        return [
            ContributionStrategy(
                name="Match Only",
                description=f"Contribute just enough for full match ({match_percent*100:.0f}%)",
                regular_traditional_percent=match_percent,
                regular_roth_percent=0,
                regular_after_tax_percent=0,
                bonus_traditional_percent=0,
                bonus_roth_percent=0,
                bonus_after_tax_percent=0,
            ),
            ContributionStrategy(
                name="Max Traditional",
                description="Maximize pre-tax contributions",
                regular_traditional_percent=0.50,  # Will be capped at limit
                regular_roth_percent=0,
                regular_after_tax_percent=0,
                bonus_traditional_percent=0.50,
                bonus_roth_percent=0,
                bonus_after_tax_percent=0,
            ),
            ContributionStrategy(
                name="Max Roth",
                description="Maximize Roth contributions",
                regular_traditional_percent=0,
                regular_roth_percent=0.50,  # Will be capped at limit
                regular_after_tax_percent=0,
                bonus_traditional_percent=0,
                bonus_roth_percent=0.50,
                bonus_after_tax_percent=0,
            ),
            ContributionStrategy(
                name="Max Everything",
                description="Maximize 401k + Mega Backdoor Roth",
                regular_traditional_percent=0,
                regular_roth_percent=0.50,
                regular_after_tax_percent=0.30,
                bonus_traditional_percent=0,
                bonus_roth_percent=0.50,
                bonus_after_tax_percent=0.30,
            ),
            ContributionStrategy(
                name="50/50 Split",
                description="Split between Traditional and Roth",
                regular_traditional_percent=0.25,
                regular_roth_percent=0.25,
                regular_after_tax_percent=0,
                bonus_traditional_percent=0.25,
                bonus_roth_percent=0.25,
                bonus_after_tax_percent=0,
            ),
        ]
