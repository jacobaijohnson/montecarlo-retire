"""Protocol (interface) definitions for sub-engines.

Defines abstract interfaces for all pluggable engine components using
Python's ``typing.Protocol``. This enables type-safe duck typing and
makes it easier to swap implementations without touching the Simulator.

Addresses the code-review finding that there were no interface/protocol
definitions for sub-engines.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

import numpy as np
from numpy.typing import NDArray


@runtime_checkable
class ReturnEngine(Protocol):
    """Protocol for investment return generators."""

    def generate_returns(
        self,
        n_simulations: int,
        n_years: int,
    ) -> NDArray:
        """Generate an (n_simulations, n_years) array of annual returns."""
        ...


@runtime_checkable
class TaxCalculator(Protocol):
    """Protocol for tax calculation engines."""

    def calculate_federal_tax(
        self,
        ordinary_income: float,
        capital_gains: float = 0,
        year_offset: int = 0,
    ) -> float:
        """Calculate federal income tax."""
        ...

    def calculate_federal_tax_vectorized(
        self,
        ordinary_incomes: NDArray[np.float64],
        capital_gains: NDArray[np.float64],
        year_offset: int = 0,
    ) -> NDArray[np.float64]:
        """Vectorized federal tax calculation."""
        ...

    def calculate_state_tax(
        self,
        taxable_income: float,
        year_offset: int = 0,
    ) -> float:
        """Calculate state income tax."""
        ...

    def calculate_state_tax_vectorized(
        self,
        taxable_incomes: NDArray[np.float64],
        year_offset: int = 0,
    ) -> NDArray[np.float64]:
        """Vectorized state tax calculation."""
        ...

    def get_bracket_space(
        self,
        current_income: float,
        year_offset: int = 0,
    ) -> float:
        """Calculate room remaining in current tax bracket."""
        ...

    def get_marginal_rate(
        self,
        taxable_income: float,
        year_offset: int = 0,
    ) -> float:
        """Get the marginal federal tax rate."""
        ...


@runtime_checkable
class RMDEngine(Protocol):
    """Protocol for Required Minimum Distribution calculators."""

    def calculate(self, age: int, balance: float) -> float:
        """Calculate RMD for a single balance."""
        ...

    def calculate_vectorized(self, age: int, balances: NDArray) -> NDArray:
        """Vectorized RMD calculation."""
        ...


@runtime_checkable
class SocialSecurityEngine(Protocol):
    """Protocol for Social Security benefit calculators."""

    def calculate_monthly_benefit(
        self,
        claiming_age: int,
        pia: float,
    ) -> float:
        """Calculate monthly SS benefit based on claiming age and PIA."""
        ...


@runtime_checkable
class WithdrawalEngine(Protocol):
    """Protocol for withdrawal strategy implementations."""

    def calculate_withdrawal(
        self,
        portfolio_balance: float,
        initial_balance: float,
        year: int,
        inflation_cumulative: float,
        prior_withdrawal: float,
    ) -> float:
        """Calculate withdrawal amount for this year."""
        ...


@runtime_checkable
class InflationEngine(Protocol):
    """Protocol for inflation generators (deterministic or stochastic)."""

    def generate(
        self,
        n_simulations: int,
        n_years: int,
    ) -> NDArray:
        """Generate (n_simulations, n_years) annual inflation rates."""
        ...
