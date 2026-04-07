"""Simulation-aware utility functions.

This module provides projection functions that:
1. Use Monte Carlo simulation results when available (preferred)
2. Fall back to deterministic calculations with geometric return (volatility drag)
3. Clearly indicate which method was used

These utilities help ensure consistency across all tabs in the UI.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Optional
import numpy as np

if TYPE_CHECKING:
    from retire.models.simulation import SimulationResult
    from retire.models.scenario import Scenario


@dataclass
class ProjectionResult:
    """Result of a portfolio projection calculation."""

    # Core values
    value: float  # The projected value (median or deterministic)

    # Uncertainty bounds (only available with simulation)
    value_p5: Optional[float] = None   # 5th percentile (worst 5%)
    value_p25: Optional[float] = None  # 25th percentile
    value_p75: Optional[float] = None  # 75th percentile
    value_p95: Optional[float] = None  # 95th percentile (best 5%)

    # Metadata
    method: str = "deterministic"  # "simulation" or "deterministic"
    num_simulations: Optional[int] = None
    years_projected: int = 0

    @property
    def has_uncertainty_bounds(self) -> bool:
        """Whether uncertainty bounds are available."""
        return self.value_p5 is not None and self.value_p95 is not None

    @property
    def uncertainty_range(self) -> Optional[float]:
        """Range between p5 and p95 (if available)."""
        if self.has_uncertainty_bounds:
            return self.value_p95 - self.value_p5
        return None

    @property
    def is_simulation_based(self) -> bool:
        """Whether this projection came from simulation results."""
        return self.method == "simulation"


@dataclass
class IncomeProjection:
    """Projected retirement income breakdown."""

    portfolio_withdrawal: float
    social_security: float
    spouse_ss: float = 0.0
    pension: float = 0.0
    other_income: float = 0.0

    # Uncertainty bounds for portfolio withdrawal
    withdrawal_p5: Optional[float] = None
    withdrawal_p95: Optional[float] = None

    method: str = "deterministic"

    @property
    def total(self) -> float:
        """Total projected annual income."""
        return (self.portfolio_withdrawal + self.social_security +
                self.spouse_ss + self.pension + self.other_income)

    @property
    def total_p5(self) -> Optional[float]:
        """5th percentile total (if simulation-based)."""
        if self.withdrawal_p5 is not None:
            return (self.withdrawal_p5 + self.social_security +
                    self.spouse_ss + self.pension + self.other_income)
        return None

    @property
    def total_p95(self) -> Optional[float]:
        """95th percentile total (if simulation-based)."""
        if self.withdrawal_p95 is not None:
            return (self.withdrawal_p95 + self.social_security +
                    self.spouse_ss + self.pension + self.other_income)
        return None


def calculate_geometric_return(
    arithmetic_return: float,
    std_dev: float
) -> float:
    """Calculate geometric return from arithmetic return and volatility.

    Applies the volatility drag formula:
    geometric ≈ arithmetic - (variance / 2)

    This is crucial for accurate long-term projections because:
    - Arithmetic return: average of annual returns
    - Geometric return: compound annual growth rate
    - With volatility, geometric < arithmetic

    Example:
    - 7% arithmetic return, 15% std dev
    - Volatility drag = (0.15^2) / 2 = 0.01125 = 1.125%
    - Geometric return ≈ 5.875%
    """
    variance = std_dev ** 2
    volatility_drag = variance / 2
    return arithmetic_return - volatility_drag


def project_portfolio_at_age(
    scenario: "Scenario",
    target_age: int,
    simulation_result: Optional["SimulationResult"] = None,
    use_geometric_return: bool = True,
) -> ProjectionResult:
    """Project portfolio value at a specific age.

    If simulation_result is provided and contains trajectory data,
    uses the simulated percentiles. Otherwise falls back to
    deterministic projection with geometric return.

    Args:
        scenario: The retirement scenario
        target_age: Age to project to
        simulation_result: Optional Monte Carlo simulation result
        use_geometric_return: Whether to apply volatility drag in deterministic mode

    Returns:
        ProjectionResult with value and optional uncertainty bounds
    """
    current_age = scenario.primary.current_age
    years_to_project = target_age - current_age

    if years_to_project <= 0:
        return ProjectionResult(
            value=scenario.total_balance,
            method="current",
            years_projected=0,
        )

    # Try to use simulation results first
    if simulation_result is not None:
        # Check if we have trajectory data for the target year
        if hasattr(simulation_result, 'balance_p50') and simulation_result.balance_p50:
            trajectories_len = len(simulation_result.balance_p50)

            if years_to_project < trajectories_len:
                return ProjectionResult(
                    value=simulation_result.balance_p50[years_to_project],
                    value_p5=simulation_result.balance_p5[years_to_project] if simulation_result.balance_p5 else None,
                    value_p25=simulation_result.balance_p25[years_to_project] if simulation_result.balance_p25 else None,
                    value_p75=simulation_result.balance_p75[years_to_project] if simulation_result.balance_p75 else None,
                    value_p95=simulation_result.balance_p95[years_to_project] if simulation_result.balance_p95 else None,
                    method="simulation",
                    num_simulations=simulation_result.num_simulations,
                    years_projected=years_to_project,
                )

    # Fall back to deterministic projection
    expected_return = scenario.expected_return
    std_dev = scenario.return_std_dev

    if use_geometric_return and std_dev > 0:
        effective_return = calculate_geometric_return(expected_return, std_dev)
    else:
        effective_return = expected_return

    # Project with contributions (only until retirement)
    current_portfolio = scenario.total_balance
    annual_contribution = sum(a.annual_contribution for a in scenario.accounts)
    retirement_age = scenario.primary.retirement_age
    withdrawal_rate = scenario.withdrawal_rate
    annual_expenses = scenario.annual_expenses

    portfolio = current_portfolio

    for year in range(years_to_project):
        age = current_age + year

        # Growth
        portfolio *= (1 + effective_return)

        # Contributions (before retirement)
        if age < retirement_age:
            portfolio += annual_contribution
        else:
            # Withdrawals (after retirement)
            withdrawal = portfolio * withdrawal_rate
            portfolio -= min(withdrawal, portfolio)

    return ProjectionResult(
        value=max(0, portfolio),
        method="deterministic",
        years_projected=years_to_project,
    )


def project_portfolio_at_retirement(
    scenario: "Scenario",
    simulation_result: Optional["SimulationResult"] = None,
) -> ProjectionResult:
    """Project portfolio value at retirement age.

    Convenience wrapper around project_portfolio_at_age.
    """
    return project_portfolio_at_age(
        scenario=scenario,
        target_age=scenario.primary.retirement_age,
        simulation_result=simulation_result,
    )


def project_retirement_income(
    scenario: "Scenario",
    simulation_result: Optional["SimulationResult"] = None,
    retirement_portfolio: Optional[float] = None,
) -> IncomeProjection:
    """Project annual retirement income from all sources.

    Uses simulation results for portfolio withdrawal uncertainty if available.

    Args:
        scenario: The retirement scenario
        simulation_result: Optional Monte Carlo results
        retirement_portfolio: Override portfolio value (otherwise projected)

    Returns:
        IncomeProjection with breakdown and uncertainty bounds
    """
    # Get retirement portfolio
    if retirement_portfolio is not None:
        portfolio = retirement_portfolio
        portfolio_p5 = None
        portfolio_p95 = None
        method = "provided"
    else:
        proj = project_portfolio_at_retirement(scenario, simulation_result)
        portfolio = proj.value
        portfolio_p5 = proj.value_p5
        portfolio_p95 = proj.value_p95
        method = proj.method

    # Calculate withdrawals
    withdrawal_rate = scenario.withdrawal_rate
    portfolio_withdrawal = portfolio * withdrawal_rate
    withdrawal_p5 = portfolio_p5 * withdrawal_rate if portfolio_p5 else None
    withdrawal_p95 = portfolio_p95 * withdrawal_rate if portfolio_p95 else None

    # Social Security
    ss_monthly = scenario.primary.estimated_ss_benefit or 0
    ss_annual = ss_monthly * 12

    spouse_ss_annual = 0
    if scenario.spouse and scenario.spouse.estimated_ss_benefit:
        spouse_ss_annual = scenario.spouse.estimated_ss_benefit * 12

    return IncomeProjection(
        portfolio_withdrawal=portfolio_withdrawal,
        social_security=ss_annual,
        spouse_ss=spouse_ss_annual,
        withdrawal_p5=withdrawal_p5,
        withdrawal_p95=withdrawal_p95,
        method=method,
    )


def get_success_rate(
    simulation_result: Optional["SimulationResult"],
    default: float = 0.0,
) -> tuple[float, bool]:
    """Get success rate from simulation result.

    Returns:
        Tuple of (success_rate, is_from_simulation)
    """
    if simulation_result is not None and hasattr(simulation_result, 'success_rate'):
        return (simulation_result.success_rate, True)
    return (default, False)


def get_safe_withdrawal_rate(
    simulation_result: Optional["SimulationResult"],
    default: float = 0.04,
) -> tuple[float, bool]:
    """Get safe withdrawal rate from simulation result.

    Returns:
        Tuple of (swr, is_from_simulation)
    """
    if simulation_result is not None:
        swr = getattr(simulation_result, 'safe_withdrawal_rate_90', None)
        if swr is not None:
            return (swr, True)
    return (default, False)


def format_projection_source(
    method: str,
    num_simulations: Optional[int] = None,
) -> str:
    """Format a human-readable source label for a projection.

    Returns strings like:
    - "Based on 1,000,000 Monte Carlo simulations"
    - "Estimated (deterministic calculation)"
    """
    if method == "simulation" and num_simulations:
        return f"Based on {num_simulations:,} Monte Carlo simulations"
    elif method == "simulation":
        return "Based on Monte Carlo simulation"
    elif method == "current":
        return "Current value"
    else:
        return "Estimated (run Monte Carlo simulation for probabilistic results)"


def create_uncertainty_message(
    value_p5: Optional[float],
    value_p95: Optional[float],
    label: str = "value",
) -> Optional[str]:
    """Create a message describing uncertainty range.

    Returns None if no uncertainty bounds available.
    """
    if value_p5 is None or value_p95 is None:
        return None

    return f"The {label} could range from ${value_p5:,.0f} (pessimistic) to ${value_p95:,.0f} (optimistic)"


def interpolate_trajectory(
    trajectory: list[float],
    target_year: int,
) -> Optional[float]:
    """Safely get a value from a trajectory list.

    Returns None if index out of bounds.
    """
    if not trajectory or target_year < 0:
        return None
    if target_year >= len(trajectory):
        return trajectory[-1] if trajectory else None
    return trajectory[target_year]


def estimate_years_until_depleted(
    simulation_result: Optional["SimulationResult"],
    scenario: "Scenario",
) -> Optional[int]:
    """Estimate years until portfolio depletion in worst-case scenario.

    Uses 5th percentile trajectory if available.
    """
    if simulation_result is None:
        return None

    if hasattr(simulation_result, 'balance_p5') and simulation_result.balance_p5:
        for i, balance in enumerate(simulation_result.balance_p5):
            if balance <= 0:
                return i
    return None


def calculate_portfolio_projection(
    initial_balance: float,
    annual_contribution: float,
    years: int,
    expected_return: float,
    volatility_std_dev: float = 0.0,
) -> float:
    """Calculate future portfolio value with geometric return (volatility drag).

    This is a simplified accumulation-only projection (no withdrawals).
    For projections that include retirement withdrawals, use project_portfolio_at_age.

    Args:
        initial_balance: Current portfolio balance
        annual_contribution: Annual contribution amount
        years: Number of years to project
        expected_return: Expected annual return (as decimal, e.g., 0.07 for 7%)
        volatility_std_dev: Standard deviation of returns (for volatility drag)

    Returns:
        Projected portfolio value
    """
    if years <= 0:
        return initial_balance

    # Apply geometric return (volatility drag) for deterministic projection
    volatility_drag = (volatility_std_dev ** 2) / 2
    geometric_return = expected_return - volatility_drag

    if geometric_return != 0:
        g = (1 + geometric_return) ** years
        return initial_balance * g + annual_contribution * ((g - 1) / geometric_return)
    else:
        return initial_balance + annual_contribution * years


def apply_inflation_adjustment(amount: float, years: float, inflation_rate: float) -> float:
    """Convert from future dollars to today's dollars (deflate).

    Args:
        amount: Future dollar amount
        years: Number of years to deflate
        inflation_rate: Annual inflation rate (as decimal)

    Returns:
        Present value in today's dollars
    """
    if years <= 0 or inflation_rate <= 0:
        return amount
    return amount * (1 + inflation_rate) ** -years


def get_inflation_deflator(years: float, inflation_rate: float) -> float:
    """Get inflation deflator for a given time period.

    Args:
        years: Number of years
        inflation_rate: Annual inflation rate (as decimal)

    Returns:
        Deflator to multiply future values by
    """
    if years <= 0 or inflation_rate <= 0:
        return 1.0
    return (1 + inflation_rate) ** -years


def find_years_to_target(
    initial_balance: float,
    annual_contribution: float,
    target_balance: float,
    expected_return: float,
    max_years: int = 100,
) -> int:
    """Find number of years until portfolio reaches a target value.

    Args:
        initial_balance: Current portfolio balance
        annual_contribution: Annual contribution amount
        target_balance: Target portfolio value to reach
        expected_return: Expected annual return (as decimal)
        max_years: Maximum years to search

    Returns:
        Number of years to reach target, or max_years if not reached
    """
    if initial_balance >= target_balance:
        return 0

    portfolio = initial_balance
    for year in range(1, max_years + 1):
        portfolio = portfolio * (1 + expected_return) + annual_contribution
        if portfolio >= target_balance:
            return year

    return max_years
