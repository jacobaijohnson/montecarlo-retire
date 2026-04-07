"""Dividend and income yield modeling.

Models the income component of investment returns separately from
capital appreciation, enabling tax-efficient handling of dividends
vs capital gains.

Addresses the code-review finding that there was no dividend/income
yield modeling.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np
from numpy.typing import NDArray


# Dividend yield assumptions by asset class (as of 2024).
# These are approximations and should be updated periodically.
# US Equity: S&P 500 yield ~1.3% (2025), using 1.5% as long-run average
# International: MSCI EAFE yield ~3.0%
# Bonds: Bloomberg Agg yield ~4.5%
DIVIDEND_YIELDS: dict[str, float] = {
    "us_equity": 0.015,      # ~1.5% S&P 500 dividend yield
    "intl_equity": 0.025,    # ~2.5% international equity yield
    "us_bond": 0.04,         # ~4.0% US aggregate bond yield
    "tips": 0.02,            # ~2.0% TIPS real yield
    "cash": 0.045,           # ~4.5% money market (current)
    "reit": 0.04,            # ~4.0% REIT dividend yield
}

# Qualified dividend percentages (eligible for lower CG tax rates)
QUALIFIED_DIVIDEND_PCT: dict[str, float] = {
    "us_equity": 0.95,       # Most S&P dividends are qualified
    "intl_equity": 0.70,     # Many international dividends are qualified
    "us_bond": 0.0,          # Bond interest is ordinary income
    "tips": 0.0,             # TIPS interest is ordinary income
    "cash": 0.0,             # Money market interest is ordinary income
    "reit": 0.0,             # REIT dividends are generally ordinary
}


@dataclass
class DividendIncome:
    """Breakdown of dividend/yield income by tax treatment."""
    qualified_dividends: float
    ordinary_dividends: float
    interest_income: float
    total_income: float

    @property
    def capital_gains_eligible(self) -> float:
        """Income eligible for capital gains tax rates."""
        return self.qualified_dividends

    @property
    def ordinary_taxable(self) -> float:
        """Income taxed as ordinary income."""
        return self.ordinary_dividends + self.interest_income


def calculate_dividend_income(
    balance: float,
    asset_class: str = "us_equity",
    yield_override: Optional[float] = None,
) -> DividendIncome:
    """Calculate annual dividend/yield income from a position.

    Args:
        balance: Current account balance
        asset_class: Asset class for default yield lookup
        yield_override: Override the default yield

    Returns:
        DividendIncome with qualified/ordinary breakdown.
    """
    # NOTE: Using static yield without dividend growth model.
    # Dividend growth has historically tracked GDP growth (~2-3% real).
    # Gordon Growth Model: expected_return = dividend_yield + growth_rate
    total_yield = yield_override if yield_override is not None else DIVIDEND_YIELDS.get(asset_class, 0.015)
    total_income = balance * total_yield

    qualified_pct = QUALIFIED_DIVIDEND_PCT.get(asset_class, 0.0)

    if asset_class in ("us_bond", "tips", "cash"):
        return DividendIncome(
            qualified_dividends=0.0,
            ordinary_dividends=0.0,
            interest_income=total_income,
            total_income=total_income,
        )

    return DividendIncome(
        qualified_dividends=total_income * qualified_pct,
        ordinary_dividends=total_income * (1 - qualified_pct),
        interest_income=0.0,
        total_income=total_income,
    )


def calculate_portfolio_dividend_income(
    balances: dict[str, float],
) -> DividendIncome:
    """Calculate aggregate dividend income across a multi-asset portfolio.

    Args:
        balances: Dict mapping asset_class → balance

    Returns:
        Aggregate DividendIncome.
    """
    total_qualified = 0.0
    total_ordinary = 0.0
    total_interest = 0.0

    for asset_class, balance in balances.items():
        income = calculate_dividend_income(balance, asset_class)
        total_qualified += income.qualified_dividends
        total_ordinary += income.ordinary_dividends
        total_interest += income.interest_income

    return DividendIncome(
        qualified_dividends=total_qualified,
        ordinary_dividends=total_ordinary,
        interest_income=total_interest,
        total_income=total_qualified + total_ordinary + total_interest,
    )


def calculate_dividend_income_vectorized(
    balances: NDArray,
    dividend_yield: float = 0.02,
    qualified_pct: float = 0.60,
) -> tuple[NDArray, NDArray, NDArray]:
    """Vectorized dividend income calculation.

    Args:
        balances: (n_simulations,) array of portfolio balances
        dividend_yield: Blended portfolio dividend yield
        qualified_pct: Fraction of dividends that are qualified

    Returns:
        Tuple of (total_dividends, qualified_dividends, ordinary_dividends)
    """
    total = balances * dividend_yield
    qualified = total * qualified_pct
    ordinary = total * (1 - qualified_pct)
    return total, qualified, ordinary
