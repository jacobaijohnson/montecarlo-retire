"""Financial precision utilities using Decimal for monetary calculations.

This module provides Decimal-based financial calculation helpers to prevent
floating-point precision drift in long-horizon retirement simulations.

Key design decisions:
- Non-vectorized financial calculations (tax brackets, withdrawal ordering,
  RMD, Social Security) use Decimal for precision
- NumPy vectorized paths (Monte Carlo simulations) remain float64 since
  Decimal cannot be vectorized and the stochastic nature dominates precision
- Conversion helpers make the boundary clean: float→Decimal at entry,
  Decimal→float at exit for storage/display

NOTE: This module does NOT mutate the global Decimal context.
Each rounding call passes an explicit rounding mode to .quantize() so the
result is independent of whatever the caller has set on getcontext().
"""

import warnings
from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP
from typing import Union

# Standard rounding for currency display (2 decimal places)
CENTS = Decimal("0.01")
# Rounding for rates/percentages (6 decimal places)
RATE_PRECISION = Decimal("0.000001")


def to_decimal(value: Union[float, int, str, Decimal]) -> Decimal:
    """Convert a numeric value to Decimal safely.

    Uses string conversion from float to avoid float→Decimal precision artifacts.
    For example: Decimal(0.1) = 0.1000000000000000055511151231257827021181583404541015625
    But: Decimal(str(0.1)) = 0.1
    """
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def to_float(value: Decimal) -> float:
    """Convert Decimal back to float for storage/display/NumPy interop."""
    return float(value)


def money_round_half_up(value: Decimal) -> Decimal:
    """Round to 2 decimal places (cents) using ROUND_HALF_UP (round half away from zero).

    This is the conventional cash-register rounding: 0.5 rounds up.
    Use this for most consumer-facing monetary calculations.
    """
    return value.quantize(CENTS, rounding=ROUND_HALF_UP)


def money_round_banker(value: Decimal) -> Decimal:
    """Round to 2 decimal places (cents) using banker's rounding (ROUND_HALF_EVEN).

    Rounds half to the nearest *even* cent, which is statistically unbiased
    over large datasets.  Preferred for actuarial and aggregated calculations.
    """
    return value.quantize(CENTS, rounding=ROUND_HALF_EVEN)


def money_round(value: Decimal) -> Decimal:
    """Deprecated alias for money_round_half_up.

    .. deprecated::
        Use ``money_round_half_up`` or ``money_round_banker`` explicitly.
        The old name was ambiguous (docstring said "banker's" but implementation
        used ROUND_HALF_UP).  This alias will be removed in a future version.
    """
    warnings.warn(
        "money_round() is deprecated; use money_round_half_up() or "
        "money_round_banker() explicitly.",
        DeprecationWarning,
        stacklevel=2,
    )
    return money_round_half_up(value)


def rate_round(value: Decimal) -> Decimal:
    """Round a rate/percentage to 6 decimal places."""
    return value.quantize(RATE_PRECISION, rounding=ROUND_HALF_UP)


def calculate_progressive_tax(
    taxable_income: float,
    brackets: list[tuple[float, float]],
    year_offset: int = 0,
    inflation_rate: float = 0.0,
) -> float:
    """Calculate progressive tax using Decimal precision.

    Args:
        taxable_income: Income subject to tax
        brackets: List of (bracket_ceiling, rate) tuples. Use float('inf') for last bracket.
        year_offset: Years from base year (for inflation adjustment)
        inflation_rate: Annual inflation rate for bracket adjustment

    Returns:
        Total tax as float (converted from Decimal calculation)
    """
    if taxable_income < 0:
        raise ValueError(f"Taxable income cannot be negative: {taxable_income}")
    if not brackets:
        raise ValueError("Tax brackets list cannot be empty")
    # Verify brackets are sorted by threshold
    thresholds = [b[0] for b in brackets]
    if thresholds != sorted(thresholds):
        raise ValueError("Tax brackets must be sorted by threshold in ascending order")

    income = to_decimal(taxable_income)
    inflation = to_decimal(inflation_rate)
    inflation_factor = (Decimal("1") + inflation) ** year_offset

    tax = Decimal("0")
    prev_ceiling = Decimal("0")

    for ceiling, rate in brackets:
        # Use Decimal("Infinity") instead of a finite sentinel to correctly
        # handle the top bracket without an arbitrary cap.
        adj_ceiling = (
            Decimal("Infinity")
            if ceiling == float("inf")
            else to_decimal(ceiling) * inflation_factor
        )
        bracket_rate = to_decimal(rate)

        if income <= prev_ceiling:
            break

        income_in_bracket = min(income, adj_ceiling) - prev_ceiling
        if income_in_bracket > 0:
            tax += income_in_bracket * bracket_rate

        prev_ceiling = adj_ceiling

    return to_float(money_round_half_up(tax))


def compound_growth(principal: float, rate: float, years: int) -> float:
    """Calculate compound growth using Decimal precision.

    Args:
        principal: Starting amount
        rate: Annual growth rate (e.g., 0.07 for 7%)
        years: Number of years

    Returns:
        Final amount as float
    """
    p = to_decimal(principal)
    r = to_decimal(rate)
    result = p * (Decimal("1") + r) ** years
    return to_float(money_round_half_up(result))


def accumulate_with_contributions(
    principal: float,
    annual_contribution: float,
    rate: float,
    years: int,
) -> float:
    """Calculate future value with annual contributions using Decimal.

    Applies contribution at start of year, then growth.

    Args:
        principal: Starting balance
        annual_contribution: Added at start of each year
        rate: Annual return rate
        years: Number of years

    Returns:
        Final balance as float
    """
    balance = to_decimal(principal)
    contrib = to_decimal(annual_contribution)
    r = Decimal("1") + to_decimal(rate)

    for _ in range(years):
        balance = (balance + contrib) * r

    return to_float(money_round_half_up(balance))


def calculate_inflation_adjusted(
    amount: float, inflation_rate: float, years: int
) -> float:
    """Calculate inflation-adjusted amount using Decimal.

    Args:
        amount: Nominal amount
        inflation_rate: Annual inflation rate
        years: Years of inflation

    Returns:
        Inflation-adjusted amount as float
    """
    amt = to_decimal(amount)
    factor = (Decimal("1") + to_decimal(inflation_rate)) ** years
    return to_float(money_round_half_up(amt * factor))


def calculate_npv(cash_flows: list[float], discount_rate: float) -> float:
    """Calculate Net Present Value using Decimal precision.

    Args:
        cash_flows: List of annual cash flows (index 0 = year 0)
        discount_rate: Annual discount rate

    Returns:
        NPV as float
    """
    rate = Decimal("1") + to_decimal(discount_rate)
    npv = Decimal("0")
    for i, cf in enumerate(cash_flows):
        npv += to_decimal(cf) / (rate**i)
    return to_float(money_round_half_up(npv))


def sum_money(*amounts: float) -> float:
    """Sum multiple monetary amounts using Decimal to avoid float summation drift.

    This is the Decimal equivalent of sum() for financial values.
    """
    total = Decimal("0")
    for amount in amounts:
        total += to_decimal(amount)
    return to_float(money_round_half_up(total))


def subtract_money(a: float, b: float) -> float:
    """Subtract monetary amounts using Decimal."""
    return to_float(money_round_half_up(to_decimal(a) - to_decimal(b)))


def multiply_money(amount: float, factor: float) -> float:
    """Multiply a monetary amount by a factor using Decimal."""
    return to_float(money_round_half_up(to_decimal(amount) * to_decimal(factor)))


def divide_money(amount: float, divisor: float) -> float:
    """Divide a monetary amount using Decimal. Returns 0 if divisor is 0."""
    if divisor == 0:
        return 0.0
    return to_float(money_round_half_up(to_decimal(amount) / to_decimal(divisor)))


def safe_ratio(numerator: float, denominator: float) -> float:
    """Calculate a ratio using Decimal. Returns 0 if denominator is 0."""
    if denominator == 0:
        return 0.0
    return to_float(rate_round(to_decimal(numerator) / to_decimal(denominator)))
