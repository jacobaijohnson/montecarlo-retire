"""Shared calculation utilities for the Monte Carlo Retire.

This module contains common financial calculations used across multiple
modules to avoid code duplication and ensure consistency.
"""

import logging
from typing import Union

import numpy as np
from numpy.typing import NDArray

# Absolute import used here because the project adds the repo root to sys.path
# (e.g., via Streamlit's working directory or PYTHONPATH configuration).
from utils.constants import (
    FRA_BASE_AGE,
    FRA_TRANSITIONAL_START,
    FRA_MID_AGE,
    FRA_TRANSITIONAL_END,
    FRA_FULL_AGE,
    DEFAULT_INFLATION_RATE,
)

logger = logging.getLogger(__name__)


def calculate_full_retirement_age(birth_year: int) -> float:
    """
    Calculate Full Retirement Age (FRA) based on birth year.

    FRA determines when a person can receive full Social Security benefits.
    The age varies by birth year according to SSA/IRS rules, including
    fractional ages for transitional birth cohorts (CRITICAL-004).

    Args:
        birth_year: Year of birth (e.g., 1960)

    Returns:
        Full retirement age as fractional years (e.g., 66.167 for 66 years, 2 months)

    Examples:
        >>> calculate_full_retirement_age(1937)
        65.0
        >>> calculate_full_retirement_age(1955)
        66.16666666666667
        >>> calculate_full_retirement_age(1960)
        67.0
    """
    _FRA_TABLE = {
        1938: 65 + 2 / 12,
        1939: 65 + 4 / 12,
        1940: 65 + 6 / 12,
        1941: 65 + 8 / 12,
        1942: 65 + 10 / 12,
        1955: 66 + 2 / 12,
        1956: 66 + 4 / 12,
        1957: 66 + 6 / 12,
        1958: 66 + 8 / 12,
        1959: 66 + 10 / 12,
    }

    if birth_year <= 1937:
        return 65.0
    elif birth_year in _FRA_TABLE:
        return _FRA_TABLE[birth_year]
    elif 1943 <= birth_year <= 1954:
        return 66.0
    elif birth_year >= 1960:
        return 67.0
    else:
        return 67.0


def calculate_inflation_factor(
    years: int,
    inflation_rate: float = DEFAULT_INFLATION_RATE,
) -> float:
    """
    Calculate cumulative inflation factor over years.

    Args:
        years: Number of years
        inflation_rate: Annual inflation rate (default 3%)

    Returns:
        Multiplication factor for inflation adjustment
    """
    return (1 + inflation_rate) ** years


def calculate_inflation_factors_array(
    n_years: int,
    inflation_rate: float = DEFAULT_INFLATION_RATE,
) -> NDArray[np.float64]:
    """
    Calculate cumulative inflation factors for each year.

    Vectorized version for simulation efficiency.

    Args:
        n_years: Total number of years
        inflation_rate: Annual inflation rate

    Returns:
        Array of cumulative inflation factors [1.0, 1.03, 1.0609, ...]
    """
    return np.cumprod(
        np.concatenate([[1], np.full(n_years - 1, 1 + inflation_rate)])
    )


def safe_divide(
    numerator: Union[float, NDArray],
    denominator: Union[float, NDArray],
    default: float = 0.0,
) -> Union[float, NDArray]:
    """
    Safely divide with fallback for zero denominator.

    Handles both scalar and array operations with proper error suppression.

    Args:
        numerator: Value(s) to divide
        denominator: Value(s) to divide by
        default: Value to return when denominator is zero

    Returns:
        Division result or default value where denominator is zero
    """
    if isinstance(denominator, np.ndarray):
        with np.errstate(divide='ignore', invalid='ignore'):
            result = np.where(
                denominator != 0,
                numerator / denominator,
                default
            )
        return result
    else:
        if denominator == 0:
            return default
        return numerator / denominator


def calculate_present_value(
    future_value: float,
    years: int,
    discount_rate: float,
) -> float:
    """
    Calculate present value of a future amount.

    Args:
        future_value: Amount in future dollars
        years: Years until the amount is received
        discount_rate: Annual discount rate

    Returns:
        Present value
    """
    if years <= 0:
        return future_value
    return future_value / ((1 + discount_rate) ** years)


def calculate_future_value(
    present_value: float,
    years: int,
    growth_rate: float,
) -> float:
    """
    Calculate future value with compound growth.

    Args:
        present_value: Current amount
        years: Years of growth
        growth_rate: Annual growth rate

    Returns:
        Future value
    """
    if years <= 0:
        return present_value
    return present_value * ((1 + growth_rate) ** years)


def annuity_factor(
    years: int,
    discount_rate: float,
) -> float:
    """
    Calculate annuity factor for a stream of payments.

    Used for calculating present value of regular payments.

    Args:
        years: Number of payment years
        discount_rate: Annual discount rate

    Returns:
        Annuity factor (multiply by payment to get present value)
    """
    if discount_rate == 0:
        return float(years)
    if years <= 0:
        return 0.0
    return (1 - (1 + discount_rate) ** -years) / discount_rate


def calculate_real_return(
    nominal_return: float,
    inflation_rate: float,
) -> float:
    """
    Calculate real (inflation-adjusted) return.

    Uses Fisher equation: (1 + nominal) = (1 + real) * (1 + inflation)

    Args:
        nominal_return: Nominal return rate
        inflation_rate: Inflation rate

    Returns:
        Real return rate
    """
    return (1 + nominal_return) / (1 + inflation_rate) - 1
