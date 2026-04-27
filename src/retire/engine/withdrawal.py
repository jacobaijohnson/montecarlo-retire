"""Withdrawal strategy implementations.

This module provides various withdrawal strategies for retirement distribution phase:
- FixedPercentageStrategy: Classic 4% rule with inflation adjustment
- FixedDollarStrategy: Fixed dollar amount, inflation-adjusted
- DynamicPercentageStrategy: Guyton-Klinger dynamic strategy
- GuardrailsStrategy: Spending floors and ceilings with adjustments
- VariablePercentageStrategy: VPW based on remaining life expectancy
- CAPEAdjustedStrategy: Initial rate based on market valuations

Institutional Enhancements:
- CAPE-based initial withdrawal rate (Kitces research, r=0.77 correlation)
- IRMAA-aware withdrawal planning
- Dynamic Ceiling/Floor (Vanguard approach)
"""

import logging
from abc import ABC, abstractmethod
from enum import Enum
from typing import TypedDict, Optional

import numpy as np
from numpy.typing import NDArray

# utils.constants and utils.constants_bridge don't exist; inline the fallback.
DEFAULT_INFLATION_RATE = 0.03


# CAPE-based withdrawal rate adjustment (Kitces research)
# Correlation between starting CAPE and 30-year SWR is 0.77
CAPE_WITHDRAWAL_ADJUSTMENTS = {
    # (min_cape, max_cape): base_adjustment
    (0, 10): 0.015,  # Very cheap: +1.5% (can withdraw up to 5.5%)
    (10, 15): 0.010,  # Cheap: +1.0%
    (15, 20): 0.005,  # Average: +0.5%
    (20, 25): 0.0,  # Elevated: no adjustment
    (25, 30): -0.005,  # Expensive: -0.5%
    (30, 50): -0.010,  # Very expensive: -1.0% (withdraw 3.0%)
}


def get_cape_adjusted_withdrawal_rate(
    base_rate: float,
    current_cape: float,
) -> tuple[float, str]:
    """Get CAPE-adjusted withdrawal rate.

    Based on Kitces research showing 0.77 correlation between
    starting CAPE and achievable 30-year safe withdrawal rate.

    Args:
        base_rate: Base withdrawal rate (e.g., 0.04)
        current_cape: Current Shiller CAPE ratio

    Returns:
        Tuple of (adjusted_rate, explanation)
    """
    adjustment = 0.0
    explanation = ""

    for (min_cape, max_cape), adj in CAPE_WITHDRAWAL_ADJUSTMENTS.items():
        if min_cape <= current_cape < max_cape:
            adjustment = adj
            if adj > 0:
                explanation = f"CAPE of {current_cape:.1f} is below average. Safe to withdraw {adj * 100:+.1f}% more."
            elif adj < 0:
                explanation = f"CAPE of {current_cape:.1f} is elevated. Reduce withdrawal by {abs(adj) * 100:.1f}%."
            else:
                explanation = f"CAPE of {current_cape:.1f} is near historical average. Base rate appropriate."
            break

    adjusted_rate = base_rate + adjustment
    # Bound between 2.5% and 6%
    adjusted_rate = max(0.025, min(0.06, adjusted_rate))

    return adjusted_rate, explanation


# IRMAA thresholds by year (CMS published).
# These ARE inflation-indexed annually by CMS, unlike NIIT thresholds.
IRMAA_THRESHOLDS_BY_YEAR = {
    2024: {
        "single": [
            (103_000, (244.60 - 174.70) * 12),  # Tier 1: MAGI > $103k
            (129_000, (349.40 - 174.70) * 12),  # Tier 2: MAGI > $129k
            (161_000, (454.20 - 174.70) * 12),  # Tier 3: MAGI > $161k
            (193_000, (559.00 - 174.70) * 12),  # Tier 4: MAGI > $193k
            (500_000, (594.00 - 174.70) * 12),  # Tier 5: MAGI > $500k
        ],
        "mfj": [
            (206_000, (244.60 - 174.70) * 12),  # Tier 1: MAGI > $206k
            (258_000, (349.40 - 174.70) * 12),  # Tier 2: MAGI > $258k
            (322_000, (454.20 - 174.70) * 12),  # Tier 3: MAGI > $322k
            (386_000, (559.00 - 174.70) * 12),  # Tier 4: MAGI > $386k
            (750_000, (594.00 - 174.70) * 12),  # Tier 5: MAGI > $750k
        ],
    },
    2025: {
        "single": [
            (106_000, (244.60 - 174.70) * 12),  # Tier 1: MAGI > $106k
            (133_500, (349.40 - 174.70) * 12),  # Tier 2: MAGI > $133.5k
            (167_000, (454.20 - 174.70) * 12),  # Tier 3: MAGI > $167k
            (200_000, (559.00 - 174.70) * 12),  # Tier 4: MAGI > $200k
            (500_000, (594.00 - 174.70) * 12),  # Tier 5: MAGI > $500k
        ],
        "mfj": [
            (212_000, (244.60 - 174.70) * 12),  # Tier 1: MAGI > $212k
            (267_000, (349.40 - 174.70) * 12),  # Tier 2: MAGI > $267k
            (334_000, (454.20 - 174.70) * 12),  # Tier 3: MAGI > $334k
            (400_000, (559.00 - 174.70) * 12),  # Tier 4: MAGI > $400k
            (750_000, (594.00 - 174.70) * 12),  # Tier 5: MAGI > $750k
        ],
    },
}


def get_irmaa_thresholds(
    is_married: bool = False, year: int = 2024
) -> list[tuple[float, float]]:
    """Get IRMAA thresholds for a given year and filing status."""
    if year not in IRMAA_THRESHOLDS_BY_YEAR:
        year = max(IRMAA_THRESHOLDS_BY_YEAR.keys())
    key = "mfj" if is_married else "single"
    return IRMAA_THRESHOLDS_BY_YEAR[year][key]


# Medicare starts at age 65
MEDICARE_AGE = 65

# IRMAA uses MAGI from 2 years prior
IRMAA_LOOKBACK_YEARS = 2

# FIN-005: IRS Uniform Lifetime Table III (2024) for RMD calculations
# Table shows distribution period (divisor) by age
# Used for account owners whose spouse is not more than 10 years younger
RMD_UNIFORM_LIFETIME_TABLE = {
    72: 27.4,
    73: 26.5,
    74: 25.5,
    75: 24.6,
    76: 23.7,
    77: 22.9,
    78: 22.0,
    79: 21.1,
    80: 20.2,
    81: 19.4,
    82: 18.5,
    83: 17.7,
    84: 16.8,
    85: 16.0,
    86: 15.2,
    87: 14.4,
    88: 13.7,
    89: 12.9,
    90: 12.2,
    91: 11.5,
    92: 10.8,
    93: 10.1,
    94: 9.5,
    95: 8.9,
    96: 8.4,
    97: 7.8,
    98: 7.3,
    99: 6.8,
    100: 6.4,
    101: 6.0,
    102: 5.6,
    103: 5.2,
    104: 4.9,
    105: 4.6,
    106: 4.3,
    107: 4.1,
    108: 3.9,
    109: 3.7,
    110: 3.5,
    111: 3.4,
    112: 3.3,
    113: 3.1,
    114: 3.0,
    115: 2.9,
    116: 2.8,
    117: 2.7,
    118: 2.5,
    119: 2.3,
    120: 2.0,
}

logger = logging.getLogger(__name__)

# Single source of truth for RMD start age is rmd.py; import it here.
from retire.engine.rmd import get_rmd_start_age  # noqa: E402


def get_rmd_divisor(age: int) -> float:
    """
    Get the RMD distribution period (divisor) for a given age.

    Args:
        age: Current age (72-120)

    Returns:
        Distribution period from Uniform Lifetime Table III
        Returns 2.0 for ages above 120 (minimum divisor)
    """
    if age < 72:
        return 0.0  # No RMD required yet
    if age > 120:
        return 2.0  # Minimum divisor
    return RMD_UNIFORM_LIFETIME_TABLE.get(age, 2.0)


def calculate_rmd(
    pretax_balance: float,
    age: int,
    birth_year: Optional[int] = None,
) -> tuple[float, str]:
    """
    Calculate Required Minimum Distribution (RMD) for a given year.

    Uses IRS Uniform Lifetime Table III (2024 version).

    Args:
        pretax_balance: Total pre-tax retirement account balance as of Dec 31 prior year
        age: Age at end of this year
        birth_year: Optional birth year to determine RMD start age (SECURE 2.0)
                   If not provided, assumes RMDs are required starting at age 73

    Returns:
        Tuple of (rmd_amount, explanation)
            - rmd_amount: Required distribution amount
            - explanation: Human-readable explanation

    Example:
        >>> calculate_rmd(1_000_000, 75)
        (40650.41, 'Age 75: $1,000,000 ÷ 24.6 = $40,650.41 RMD required')
    """
    # Determine RMD start age
    if birth_year:
        rmd_start_age = get_rmd_start_age(birth_year)
    else:
        rmd_start_age = 73  # Default to current law

    # Check if RMDs are required yet
    if age < rmd_start_age:
        return 0.0, f"No RMD required until age {rmd_start_age}"

    # Get divisor from Uniform Lifetime Table
    divisor = get_rmd_divisor(age)

    if divisor <= 0:
        return 0.0, "No RMD required"

    # Calculate RMD
    rmd = pretax_balance / divisor

    explanation = (
        f"Age {age}: ${pretax_balance:,.0f} ÷ {divisor} = ${rmd:,.2f} RMD required"
    )

    return rmd, explanation


def calculate_rmd_vectorized(
    pretax_balances: NDArray,
    ages: NDArray,
    rmd_start_age: int = 73,
    birth_year: Optional[int] = None,
) -> NDArray:
    """
    Vectorized RMD calculation for Monte Carlo simulations.

    When ``birth_year`` is provided the RMD start age is derived from
    ``get_rmd_start_age(birth_year)`` (SECURE 2.0 cohort-aware logic):
    - Born ≤ 1950 → 72
    - Born 1951–1959 → 73
    - Born ≥ 1960 → 75
    The explicit ``rmd_start_age`` parameter is only used as a fallback when
    ``birth_year`` is not supplied, preserving backward compatibility.

    Args:
        pretax_balances: Array of pre-tax balances (n_simulations,)
        ages: Array of ages or single age value
        rmd_start_age: Fallback start age when birth_year is not provided.
        birth_year: Year of birth; when given, overrides rmd_start_age.

    Returns:
        Array of RMD amounts (n_simulations,)
    """
    if birth_year is not None:
        rmd_start_age = get_rmd_start_age(birth_year)
    # Handle scalar age
    if np.isscalar(ages):
        age = int(ages)
        if age < rmd_start_age:
            return np.zeros_like(pretax_balances)
        divisor = get_rmd_divisor(age)
        if divisor <= 0:
            return np.zeros_like(pretax_balances)
        return pretax_balances / divisor

    # Handle array of ages
    rmds = np.zeros_like(pretax_balances)

    for i, (balance, age) in enumerate(zip(pretax_balances, ages)):
        if age >= rmd_start_age:
            divisor = get_rmd_divisor(int(age))
            if divisor > 0:
                rmds[i] = balance / divisor

    return rmds


def get_irmaa_threshold(is_married: bool = False, year: int = 2024) -> float:
    """
    Get the first IRMAA threshold based on filing status and year.

    Args:
        is_married: True for Married Filing Jointly, False for Single
        year: Tax year for threshold lookup (defaults to 2024).
              For years beyond the table, projects forward using CPI (~3%).

    Returns:
        Income threshold above which IRMAA surcharges apply
    """
    latest_year = max(IRMAA_THRESHOLDS_BY_YEAR.keys())
    if year in IRMAA_THRESHOLDS_BY_YEAR:
        thresholds = get_irmaa_thresholds(is_married=is_married, year=year)
        return thresholds[0][0]
    elif year > latest_year:
        # Project forward using ~3% CPI
        base_threshold = get_irmaa_thresholds(is_married=is_married, year=latest_year)[0][0]
        return base_threshold * (1.03 ** (year - latest_year))
    else:
        # Year before table — use earliest available
        thresholds = get_irmaa_thresholds(is_married=is_married, year=min(IRMAA_THRESHOLDS_BY_YEAR.keys()))
        return thresholds[0][0]


def get_irmaa_surcharge(magi: float, is_married: bool = False, year: int = 2024) -> float:
    """
    Calculate IRMAA surcharge based on MAGI and filing status.

    IRMAA affects Medicare Part B and D premiums when MAGI exceeds thresholds.
    Note: IRMAA uses MAGI from 2 years prior (lookback period).

    Args:
        magi: Modified Adjusted Gross Income
        is_married: True for Married Filing Jointly, False for Single
        year: Tax year for threshold lookup (defaults to 2024)

    Returns:
        Annual IRMAA surcharge amount (Part B only)
    """
    thresholds = get_irmaa_thresholds(is_married=is_married, year=year)

    surcharge = 0.0
    for threshold, annual_surcharge in thresholds:
        if magi > threshold:
            surcharge = annual_surcharge
        else:
            # MAGI is below this threshold, stop checking higher thresholds
            break

    return surcharge


def get_irmaa_safe_income(
    current_income: float, is_married: bool = False
) -> tuple[float, float]:
    """
    Calculate safe income space before triggering IRMAA.

    Args:
        current_income: Current MAGI before additional withdrawals
        is_married: True for Married Filing Jointly, False for Single

    Returns:
        Tuple of (remaining_space, first_threshold)
        - remaining_space: How much income can be added before hitting IRMAA
        - first_threshold: The first IRMAA threshold
    """
    first_threshold = get_irmaa_threshold(is_married)
    remaining_space = max(0, first_threshold - current_income)
    return remaining_space, first_threshold


def get_irmaa_impact_analysis(
    proposed_income: float,
    is_married: bool = False,
    current_age: int = 63,
) -> dict:
    """
    Analyze IRMAA impact for a proposed income level.

    This is useful for withdrawal planning and Roth conversion decisions.
    Remember: Income at ages 63-64 affects Medicare premiums at ages 65-66.

    Args:
        proposed_income: Proposed MAGI
        is_married: True for MFJ, False for Single
        current_age: Current age (IRMAA is relevant at 63+ due to lookback)

    Returns:
        Dict with IRMAA analysis including:
        - triggers_irmaa: Whether income triggers IRMAA
        - surcharge: Annual IRMAA surcharge
        - threshold_gap: Distance to/from first threshold (+ = under, - = over)
        - medicare_impact_age: Age when this income affects Medicare premiums
        - in_irmaa_window: Whether currently in the IRMAA-sensitive window
    """
    first_threshold = get_irmaa_threshold(is_married)
    threshold_gap = first_threshold - proposed_income
    surcharge = get_irmaa_surcharge(proposed_income, is_married)
    triggers_irmaa = surcharge > 0

    # IRMAA uses income from 2 years prior
    # So income at age 63 affects Medicare (age 65) premiums
    # Income at age 64 affects Medicare (age 66) premiums
    medicare_impact_age = current_age + IRMAA_LOOKBACK_YEARS

    # In IRMAA-sensitive window if age 63-70 (impacts Medicare years 65-72)
    in_irmaa_window = current_age >= (MEDICARE_AGE - IRMAA_LOOKBACK_YEARS)

    return {
        "triggers_irmaa": triggers_irmaa,
        "surcharge": surcharge,
        "threshold_gap": threshold_gap,  # Positive = room, negative = over
        "medicare_impact_age": medicare_impact_age,
        "in_irmaa_window": in_irmaa_window,
        "first_threshold": first_threshold,
    }


# TypedDict for withdrawal optimization results
class WithdrawalResult(TypedDict):
    """Result of optimal withdrawal calculation."""

    pretax: float
    roth: float
    taxable: float
    capital_gains: float


class WithdrawalStrategyType(str, Enum):
    """Types of withdrawal strategies."""

    FIXED_PERCENTAGE = "fixed_percentage"
    FIXED_DOLLAR = "fixed_dollar"
    DYNAMIC_PERCENTAGE = "dynamic_percentage"
    GUARDRAILS = "guardrails"
    VARIABLE_PERCENTAGE = "variable_percentage"


class WithdrawalStrategy(ABC):
    """Base class for withdrawal strategies."""

    @abstractmethod
    def calculate_withdrawal(
        self,
        portfolio_balance: float,
        initial_balance: float,
        year: int,
        inflation_cumulative: float,
        prior_withdrawal: float,
    ) -> float:
        """
        Calculate the withdrawal amount for this year.

        Args:
            portfolio_balance: Current portfolio value
            initial_balance: Portfolio value at retirement start
            year: Years since retirement
            inflation_cumulative: Cumulative inflation since retirement
            prior_withdrawal: Last year's withdrawal amount

        Returns:
            Withdrawal amount for this year
        """
        pass


class FixedPercentageStrategy(WithdrawalStrategy):
    """
    Classic fixed percentage (e.g., 4% rule).

    Withdraws a fixed percentage of the initial balance,
    adjusted for inflation each year.
    """

    def __init__(self, withdrawal_rate: float = 0.04):
        """
        Args:
            withdrawal_rate: Annual withdrawal rate (e.g., 0.04 for 4%)
        """
        self.withdrawal_rate = withdrawal_rate

    def calculate_withdrawal(
        self,
        portfolio_balance: float,
        initial_balance: float,
        year: int,
        inflation_cumulative: float,
        prior_withdrawal: float,
    ) -> float:
        # First year: percentage of initial balance
        base_withdrawal = initial_balance * self.withdrawal_rate

        # Adjust for cumulative inflation
        withdrawal = base_withdrawal * inflation_cumulative

        # Can't withdraw more than available
        return min(withdrawal, portfolio_balance)

    def calculate_withdrawal_vectorized(
        self,
        portfolio_balance: NDArray,
        initial_balance: NDArray,
        year: int = 0,
        inflation_cumulative: float = 1.0,
        **kwargs,
    ) -> NDArray:
        """Vectorized withdrawal calculation for all simulations at once."""
        # For fixed percentage, withdraw rate * initial balance, adjusted for inflation
        base_withdrawal = initial_balance * self.withdrawal_rate * inflation_cumulative
        # Cap at current portfolio balance
        return np.minimum(base_withdrawal, portfolio_balance)


class FixedDollarStrategy(WithdrawalStrategy):
    """
    Fixed dollar amount, inflation-adjusted.

    Withdraws a specific dollar amount each year,
    adjusted for inflation.
    """

    def __init__(self, annual_amount: float):
        """
        Args:
            annual_amount: Annual withdrawal in today's dollars
        """
        self.annual_amount = annual_amount

    def calculate_withdrawal(
        self,
        portfolio_balance: float,
        initial_balance: float,
        year: int,
        inflation_cumulative: float,
        prior_withdrawal: float,
    ) -> float:
        withdrawal = self.annual_amount * inflation_cumulative
        return min(withdrawal, portfolio_balance)

    def calculate_withdrawal_vectorized(
        self,
        portfolio_balance: NDArray,
        initial_balance: NDArray,
        year: int = 0,
        inflation_cumulative: float = 1.0,
        **kwargs,
    ) -> NDArray:
        """Vectorized fixed dollar withdrawal for all simulations."""
        withdrawal = np.full_like(
            portfolio_balance, self.annual_amount * inflation_cumulative
        )
        return np.minimum(withdrawal, portfolio_balance)


class DynamicPercentageStrategy(WithdrawalStrategy):
    """
    Guyton-Klinger dynamic strategy.

    Adjusts withdrawals based on portfolio performance:
    - Prosperity rule: Increase withdrawal if portfolio is doing well
    - Capital preservation rule: Decrease if doing poorly
    """

    def __init__(
        self,
        initial_rate: float = 0.05,
        floor_rate: float = 0.04,
        ceiling_rate: float = 0.06,
        adjustment_threshold: float = 0.20,
        adjustment_amount: float = 0.10,
        inflation_rate: float = None,
    ):
        """
        Args:
            initial_rate: Starting withdrawal rate
            floor_rate: Minimum withdrawal rate
            ceiling_rate: Maximum withdrawal rate
            adjustment_threshold: Portfolio change % that triggers adjustment
            adjustment_amount: How much to adjust (10% of withdrawal)
            inflation_rate: Annual inflation rate for adjustments (defaults to DEFAULT_INFLATION_RATE)
        """
        self.initial_rate = initial_rate
        self.floor_rate = floor_rate
        self.ceiling_rate = ceiling_rate
        self.adjustment_threshold = adjustment_threshold
        self.adjustment_amount = adjustment_amount
        self.inflation_rate = (
            inflation_rate if inflation_rate is not None else DEFAULT_INFLATION_RATE
        )

    def calculate_withdrawal(
        self,
        portfolio_balance: float,
        initial_balance: float,
        year: int,
        inflation_cumulative: float,
        prior_withdrawal: float,
    ) -> float:
        if year == 0:
            # First year: use initial rate
            return portfolio_balance * self.initial_rate

        # Calculate current withdrawal rate
        if portfolio_balance > 0:
            current_rate = prior_withdrawal / portfolio_balance
        else:
            current_rate = 0.0  # Portfolio depleted

        # Apply guardrails
        if current_rate > self.ceiling_rate:
            # Portfolio declined - reduce withdrawal
            withdrawal = prior_withdrawal * (1 - self.adjustment_amount)
        elif current_rate < self.floor_rate:
            # Portfolio grew - can increase withdrawal
            withdrawal = prior_withdrawal * (1 + self.adjustment_amount)
        else:
            # Within range - inflation adjustment only
            withdrawal = prior_withdrawal * (1 + self.inflation_rate)

        # Never withdraw more than ceiling rate of portfolio
        max_withdrawal = portfolio_balance * self.ceiling_rate
        withdrawal = min(withdrawal, max_withdrawal)

        return min(withdrawal, portfolio_balance)

    def calculate_withdrawal_vectorized(
        self,
        portfolio_balance: NDArray,
        initial_balance: NDArray,
        year: int = 0,
        prior_withdrawal: NDArray = None,
        **kwargs,
    ) -> NDArray:
        """Vectorized Guyton-Klinger dynamic withdrawal for all simulations."""
        if year == 0 or prior_withdrawal is None:
            return portfolio_balance * self.initial_rate

        current_rate = np.where(
            portfolio_balance > 0, prior_withdrawal / portfolio_balance, 0.0
        )

        # Start with inflation-adjusted prior withdrawal
        withdrawal = prior_withdrawal * (1 + self.inflation_rate)

        # Apply ceiling rule: reduce if rate > ceiling
        withdrawal = np.where(
            current_rate > self.ceiling_rate,
            prior_withdrawal * (1 - self.adjustment_amount),
            withdrawal,
        )

        # Apply floor rule: increase if rate < floor
        withdrawal = np.where(
            current_rate < self.floor_rate,
            prior_withdrawal * (1 + self.adjustment_amount),
            withdrawal,
        )

        # Cap at ceiling_rate * portfolio
        max_withdrawal = portfolio_balance * self.ceiling_rate
        withdrawal = np.minimum(withdrawal, max_withdrawal)

        return np.minimum(withdrawal, portfolio_balance)


class GuardrailsStrategy(WithdrawalStrategy):
    """
    Guardrails strategy with spending floors and ceilings.

    Sets upper and lower guardrails around the withdrawal rate.
    When breached, spending is adjusted.
    """

    def __init__(
        self,
        initial_rate: float = 0.05,
        upper_guardrail: float = 0.06,  # Increase spending if rate drops here
        lower_guardrail: float = 0.04,  # Decrease spending if rate rises here
        adjustment_to_rate: float = 0.045,  # Adjust back to this rate
        inflation_rate: float = None,
    ):
        """
        Args:
            initial_rate: Starting withdrawal rate
            upper_guardrail: Decrease spending if rate rises to this level
            lower_guardrail: Increase spending if rate drops to this level
            adjustment_to_rate: Target rate when guardrails are breached
            inflation_rate: Annual inflation rate for adjustments (defaults to DEFAULT_INFLATION_RATE)
        """
        self.initial_rate = initial_rate
        self.upper_guardrail = upper_guardrail
        self.lower_guardrail = lower_guardrail
        self.adjustment_to_rate = adjustment_to_rate
        self.inflation_rate = (
            inflation_rate if inflation_rate is not None else DEFAULT_INFLATION_RATE
        )

    def calculate_withdrawal(
        self,
        portfolio_balance: float,
        initial_balance: float,
        year: int,
        inflation_cumulative: float,
        prior_withdrawal: float,
    ) -> float:
        if year == 0:
            return portfolio_balance * self.initial_rate

        if portfolio_balance <= 0:
            return 0

        # Calculate what rate the prior withdrawal represents now
        if portfolio_balance > 0:
            implied_rate = prior_withdrawal / portfolio_balance
        else:
            implied_rate = 0.0  # Portfolio depleted

        # Check guardrails
        if implied_rate <= self.lower_guardrail:
            # Portfolio grew a lot - increase spending
            withdrawal = portfolio_balance * self.adjustment_to_rate
        elif implied_rate >= self.upper_guardrail:
            # Portfolio declined - decrease spending
            withdrawal = portfolio_balance * self.adjustment_to_rate
        else:
            # Within guardrails - maintain real spending
            withdrawal = prior_withdrawal * (1 + self.inflation_rate)

        return min(withdrawal, portfolio_balance)

    def calculate_withdrawal_vectorized(
        self,
        portfolio_balance: NDArray,
        initial_balance: NDArray,
        year: int = 0,
        prior_withdrawal: NDArray = None,
        **kwargs,
    ) -> NDArray:
        """Vectorized guardrails withdrawal for all simulations."""
        if year == 0 or prior_withdrawal is None:
            return portfolio_balance * self.initial_rate

        safe_balance = np.maximum(portfolio_balance, 1e-10)
        implied_rate = prior_withdrawal / safe_balance

        # Default: inflation-adjusted
        withdrawal = prior_withdrawal * (1 + self.inflation_rate)

        # Lower guardrail breach: portfolio grew, increase spending
        withdrawal = np.where(
            implied_rate <= self.lower_guardrail,
            portfolio_balance * self.adjustment_to_rate,
            withdrawal,
        )

        # Upper guardrail breach: portfolio declined, decrease spending
        withdrawal = np.where(
            implied_rate >= self.upper_guardrail,
            portfolio_balance * self.adjustment_to_rate,
            withdrawal,
        )

        # Zero balance case
        withdrawal = np.where(portfolio_balance <= 0, 0.0, withdrawal)

        return np.minimum(withdrawal, portfolio_balance)


def _vpw_annuity_rate(years_remaining: int, real_return: float = 0.03) -> float:
    """Compute VPW withdrawal rate using the annuity present-value factor.

    Based on Waring & Siegel (2015) and Bogleheads VPW methodology:
        rate = 1 / PV_annuity_factor
    where
        PV_annuity_factor = (1 - (1+r)^{-n}) / r   for r > 0
        PV_annuity_factor = n                         for r = 0

    Args:
        years_remaining: Number of years left in the distribution period (>= 1).
        real_return: Real (inflation-adjusted) expected annual return.

    Returns:
        Withdrawal rate as a fraction of current portfolio value.
    """
    n = max(1, years_remaining)
    if real_return > 0 and n > 1:
        annuity_factor = (1 - (1 + real_return) ** (-n)) / real_return
    else:
        annuity_factor = n
    return 1.0 / annuity_factor


class VariablePercentageStrategy(WithdrawalStrategy):
    """
    Variable Percentage Withdrawal (VPW).

    Withdrawal rate varies based on age/time remaining,
    similar to RMD methodology but typically more aggressive.
    """

    def __init__(self, life_expectancy: int = 95):
        """
        Args:
            life_expectancy: Expected end age for withdrawal planning
        """
        self.life_expectancy = life_expectancy

    def calculate_withdrawal(
        self,
        portfolio_balance: float,
        initial_balance: float,
        year: int,
        inflation_cumulative: float,
        prior_withdrawal: float,
        current_age: int = 65,
    ) -> float:
        # Years remaining based on life expectancy
        years_remaining = max(1, self.life_expectancy - current_age - year)

        # Academic VPW formula using annuity factor
        # Based on Waring & Siegel (2015) and Bogleheads VPW methodology
        # Rate = 1 / annuity_present_value_factor
        # where annuity PV factor = (1 - (1+r)^-n) / r
        # Using a conservative real return assumption of 3%
        rate = _vpw_annuity_rate(years_remaining, real_return=0.03)

        # Apply reasonable floor and ceiling
        rate = max(rate, 0.03)  # Floor at 3%
        rate = min(rate, 0.15)  # Ceiling at 15%

        return portfolio_balance * rate

    def calculate_withdrawal_vectorized(
        self,
        portfolio_balance: NDArray,
        initial_balance: NDArray,
        year: int = 0,
        current_age: int = 65,
        **kwargs,
    ) -> NDArray:
        """Vectorized VPW calculation — uses the same annuity-factor formula as the scalar path."""
        years_remaining = max(1, self.life_expectancy - current_age - year)
        vpw_rate = _vpw_annuity_rate(years_remaining, real_return=0.03)
        # Apply same floor/ceiling as scalar path
        vpw_rate = float(np.clip(vpw_rate, 0.03, 0.15))
        return portfolio_balance * vpw_rate


def get_withdrawal_strategy(
    strategy_type: WithdrawalStrategyType,
    **kwargs,
) -> WithdrawalStrategy:
    """
    Factory function to get a withdrawal strategy.

    Args:
        strategy_type: Type of strategy
        **kwargs: Strategy-specific parameters

    Returns:
        Configured WithdrawalStrategy instance
    """
    strategies = {
        WithdrawalStrategyType.FIXED_PERCENTAGE: FixedPercentageStrategy,
        WithdrawalStrategyType.FIXED_DOLLAR: FixedDollarStrategy,
        WithdrawalStrategyType.DYNAMIC_PERCENTAGE: DynamicPercentageStrategy,
        WithdrawalStrategyType.GUARDRAILS: GuardrailsStrategy,
        WithdrawalStrategyType.VARIABLE_PERCENTAGE: VariablePercentageStrategy,
    }

    strategy_class = strategies.get(strategy_type)
    if not strategy_class:
        raise ValueError(f"Unknown strategy type: {strategy_type}")

    return strategy_class(**kwargs)


def missed_rmd_excise(
    actual_withdrawal: float, required: float, year: int = 0
) -> float:
    """Compute the SECURE 2.0 excise tax on a missed (or under-distributed) RMD.

    Per IRC § 4974 as amended by SECURE 2.0:
    - 25% of the shortfall between the required and actual distribution.
    - Reducible to 10% if corrected within the 2-year correction window, but
      this function returns the base 25% penalty; the caller should halve it
      when a timely correction is modeled.

    Args:
        actual_withdrawal: Amount actually withdrawn from the pre-tax account.
        required: Required Minimum Distribution for the year.
        year: Simulation year offset (unused here, preserved for future use).

    Returns:
        Excise tax amount (0 if RMD was fully satisfied).
    """
    shortfall = max(0.0, required - actual_withdrawal)
    return shortfall * 0.25


class WithdrawalOptimizer:
    """Optimize withdrawal order across account types."""

    def __init__(
        self,
        pretax_balance: float,
        roth_balance: float,
        taxable_balance: float,
        taxable_cost_basis: float,
    ):
        self.pretax = pretax_balance
        self.roth = roth_balance
        self.taxable = taxable_balance
        self.cost_basis = taxable_cost_basis

    def calculate_optimal_withdrawal(
        self,
        target_amount: float,
        rmd_amount: float,
        tax_engine,
        year_offset: int = 0,
        ss_income: float = 0.0,
    ) -> dict:
        """
        Determine optimal withdrawal from each account type.

        Tax-efficient ordering:
        1. RMDs (mandatory from pre-tax)
        2. Taxable (favorable capital gains rates)
        3. Additional pre-tax (fill low tax brackets)
        4. Roth (last resort, tax-free)

        Args:
            target_amount: Total withdrawal needed
            rmd_amount: Required Minimum Distribution
            tax_engine: TaxEngine for bracket calculations
            year_offset: Years from base for inflation
            ss_income: Taxable Social Security income (for bracket space calc)

        Returns:
            Dict with amounts from each account type
        """
        result = {
            "pretax": 0.0,
            "roth": 0.0,
            "taxable": 0.0,
            "capital_gains": 0.0,
            "rmd_excise_tax": 0.0,
        }

        remaining_need = target_amount

        # 1. RMDs first (mandatory)
        pretax_withdrawal = min(rmd_amount, self.pretax)
        result["pretax"] = pretax_withdrawal
        # Model excise tax if RMD is not fully satisfied
        result["rmd_excise_tax"] = missed_rmd_excise(
            pretax_withdrawal, rmd_amount, year_offset
        )
        remaining_need -= pretax_withdrawal

        if remaining_need <= 0:
            return result

        # 2. Taxable account (capital gains treatment)
        taxable_withdrawal = min(remaining_need, self.taxable)
        if taxable_withdrawal > 0:
            result["taxable"] = taxable_withdrawal
            # Calculate capital gains portion
            if self.taxable > 0:
                gains_ratio = (self.taxable - self.cost_basis) / self.taxable
            else:
                gains_ratio = 0.0  # No taxable balance, no gains
            result["capital_gains"] = taxable_withdrawal * gains_ratio
            remaining_need -= taxable_withdrawal

        if remaining_need <= 0:
            return result

        # 3. Additional pre-tax (fill low brackets)
        # Include SS income + RMD in bracket space calculation
        total_ordinary = result["pretax"] + ss_income
        bracket_space = tax_engine.get_bracket_space(
            total_ordinary,
            year_offset,
        )
        additional_pretax = min(
            remaining_need,
            bracket_space,
            self.pretax - result["pretax"],
        )
        result["pretax"] += additional_pretax
        remaining_need -= additional_pretax

        if remaining_need <= 0:
            return result

        # 4. Roth (last, no tax impact)
        roth_withdrawal = min(remaining_need, self.roth)
        result["roth"] = roth_withdrawal
        remaining_need -= roth_withdrawal

        # If still need more, take from pre-tax even if in higher brackets
        if remaining_need > 0:
            more_pretax = min(remaining_need, self.pretax - result["pretax"])
            result["pretax"] += more_pretax

        return result
