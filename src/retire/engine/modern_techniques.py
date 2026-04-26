"""
Modern Retirement Planning Techniques (Post-2020)

Implements cutting-edge retirement planning methodologies including:
- Mortality-Weighted Probability of Success (MWPS)
- Rising Equity Glide Path
- Roth Conversion Optimization
- Spending Flexibility Score
- Antithetic Variates for variance reduction
- Correlated return/inflation modeling
"""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

# Actuarial Tables (SSA 2023 Period Life Table)

# Probability of surviving from age X to age X+1 (simplified)
# Based on SSA 2023 Period Life Table, unisex average
SURVIVAL_PROBABILITIES = {
    55: 0.9945,
    56: 0.9940,
    57: 0.9934,
    58: 0.9927,
    59: 0.9919,
    60: 0.9910,
    61: 0.9899,
    62: 0.9886,
    63: 0.9871,
    64: 0.9854,
    65: 0.9835,
    66: 0.9813,
    67: 0.9788,
    68: 0.9760,
    69: 0.9728,
    70: 0.9692,
    71: 0.9651,
    72: 0.9605,
    73: 0.9553,
    74: 0.9494,
    75: 0.9428,
    76: 0.9354,
    77: 0.9271,
    78: 0.9178,
    79: 0.9074,
    80: 0.8958,
    81: 0.8828,
    82: 0.8683,
    83: 0.8522,
    84: 0.8343,
    85: 0.8145,
    86: 0.7927,
    87: 0.7687,
    88: 0.7425,
    89: 0.7141,
    90: 0.6835,
    91: 0.6508,
    92: 0.6161,
    93: 0.5796,
    94: 0.5417,
    95: 0.5027,
    96: 0.4631,
    97: 0.4233,
    98: 0.3839,
    99: 0.3454,
    100: 0.3084,
}


def get_cumulative_survival_probability(
    start_age: int,
    end_age: int,
) -> float:
    """
    Calculate probability of surviving from start_age to end_age.

    Args:
        start_age: Current age
        end_age: Target age

    Returns:
        Probability of survival (0.0 to 1.0)
    """
    if end_age <= start_age:
        return 1.0

    prob = 1.0
    for age in range(start_age, min(end_age, 101)):
        yearly_prob = SURVIVAL_PROBABILITIES.get(age, 0.5)
        prob *= yearly_prob

    return prob


def get_mortality_weights(
    current_age: int,
    life_expectancy: int,
) -> NDArray[np.float64]:
    """
    Generate mortality-weighted factors for each year of retirement.

    Returns array where weights[i] = probability of being alive at year i.
    """
    # Validate age range for mortality weighting
    if not (0 <= current_age <= 120):
        raise ValueError(f"Age {current_age} outside valid range for mortality tables (0-120)")
    years = life_expectancy - current_age + 1
    weights = np.zeros(years)

    for i in range(years):
        target_age = current_age + i
        weights[i] = get_cumulative_survival_probability(current_age, target_age)

    return weights


# Mortality-Weighted Probability of Success (MWPS)


def calculate_mwps(
    yearly_success_mask: NDArray[np.bool_],
    current_age: int,
    life_expectancy: int,
) -> float:
    """
    Calculate Mortality-Weighted Probability of Success.

    Traditional success rate treats a 95-year-old running out of money
    the same as a 66-year-old. MWPS weights failures by the probability
    of actually being alive at that age.

    Args:
        yearly_success_mask: Boolean array (n_sims, n_years) - True if portfolio survived that year
        current_age: Starting age
        life_expectancy: Planning horizon age

    Returns:
        MWPS score (0.0 to 1.0)
    """
    n_sims, n_years = yearly_success_mask.shape
    mortality_weights = get_mortality_weights(current_age, life_expectancy)

    # Truncate or pad weights to match years
    if len(mortality_weights) > n_years:
        mortality_weights = mortality_weights[:n_years]
    elif len(mortality_weights) < n_years:
        padding = np.zeros(n_years - len(mortality_weights))
        mortality_weights = np.concatenate([mortality_weights, padding])

    # For each simulation, calculate weighted success
    weighted_scores = np.zeros(n_sims)

    for sim in range(n_sims):
        # Find first failure year (if any)
        failure_years = np.where(~yearly_success_mask[sim])[0]

        if len(failure_years) == 0:
            # Complete success - full weight
            weighted_scores[sim] = 1.0
        else:
            first_failure = failure_years[0]
            # Weight by probability of being alive at failure
            # If you fail at age where survival prob is low, it's less bad
            survival_to_failure = mortality_weights[first_failure]
            weighted_scores[sim] = 1.0 - survival_to_failure

    return float(np.mean(weighted_scores))


# Glide Path Strategies (Rising, Declining, Bond Tent)

from enum import Enum


class GlidePathType(str, Enum):
    """
    Types of glide path strategies for managing sequence-of-returns risk.

    RISING_EQUITY: Start conservative, increase equity over time (Kitces/Pfau research)
        - Best for: Sequence-of-returns risk mitigation
        - Logic: Portfolio is largest at retirement, so reduce risk then

    DECLINING_EQUITY: Traditional approach - start aggressive, become conservative
        - Best for: Traditional risk reduction as you age
        - Logic: Less time to recover from losses as you age

    BOND_TENT: Peak bonds around retirement, then increase equity
        - Best for: Hybrid approach balancing both concerns
        - Logic: Maximum protection during critical early retirement years

    STATIC: Maintain constant allocation throughout retirement
        - Best for: Simplicity and rebalancing ease
        - Logic: Time-tested 60/40 or similar fixed allocation
    """

    RISING_EQUITY = "rising_equity"
    DECLINING_EQUITY = "declining_equity"
    BOND_TENT = "bond_tent"
    STATIC = "static"


@dataclass
class GlidePathConfig:
    """
    Configuration for glide path allocation strategies.

    Supports multiple strategy types to address sequence-of-returns risk:
    - Rising Equity: 30% → 60% over 15 years (research-backed)
    - Declining Equity: 70% → 30% over 20 years (traditional)
    - Bond Tent: 70% → 30% → 50% with peak bonds at retirement
    - Static: Maintain constant allocation
    """

    # Strategy selection
    strategy_type: GlidePathType = GlidePathType.RISING_EQUITY

    # Common parameters
    initial_equity_pct: float = 0.30  # Starting equity at retirement
    final_equity_pct: float = 0.60  # Target equity (end of transition)
    transition_years: int = 15  # Years to complete transition
    min_equity_pct: float = 0.20  # Floor - never go below
    max_equity_pct: float = 0.80  # Ceiling - never go above

    # Pre-retirement allocation (before retirement date)
    pre_retirement_equity_pct: float = 0.70

    # Bond Tent specific parameters
    tent_peak_year: int = 0  # Year of maximum bond allocation (0 = at retirement)
    tent_equity_at_peak: float = 0.30  # Lowest equity % at tent peak
    tent_recovery_years: int = 10  # Years to recover from tent peak to final

    # Declining equity specific parameters
    decline_start_equity: float = 0.70  # Starting equity for declining strategy
    decline_end_equity: float = 0.30  # Ending equity for declining strategy
    decline_years: int = 20  # Years over which to decline


@dataclass
class GlidePathResult:
    """Result from glide path calculation with detailed breakdown."""

    equity_pct: float
    bond_pct: float
    strategy_type: GlidePathType
    years_into_retirement: int
    phase: str  # "pre_retirement", "transition", "final", "tent_descent", "tent_recovery"
    rationale: str


def calculate_rising_glide_path(
    years_into_retirement: int,
    config: GlidePathConfig = GlidePathConfig(),
) -> tuple[float, float]:
    """
    Calculate equity/bond allocation using rising equity glide path.

    Research (Kitces, Pfau 2014) shows that increasing equity allocation
    during retirement can improve outcomes by reducing sequence-of-returns
    risk when the portfolio is largest (early retirement).

    Args:
        years_into_retirement: Number of years since retirement
        config: Glide path configuration

    Returns:
        Tuple of (equity_pct, bond_pct)
    """
    if years_into_retirement <= 0:
        equity_pct = config.initial_equity_pct
    elif years_into_retirement >= config.transition_years:
        equity_pct = config.final_equity_pct
    else:
        # Linear interpolation
        progress = years_into_retirement / config.transition_years
        equity_pct = config.initial_equity_pct + progress * (
            config.final_equity_pct - config.initial_equity_pct
        )

    # Apply bounds
    equity_pct = max(config.min_equity_pct, min(config.max_equity_pct, equity_pct))
    bond_pct = 1.0 - equity_pct

    return equity_pct, bond_pct


def calculate_declining_glide_path(
    years_into_retirement: int,
    config: GlidePathConfig = GlidePathConfig(),
) -> tuple[float, float]:
    """
    Calculate equity/bond allocation using traditional declining equity glide path.

    Traditional approach: Start with higher equity allocation and gradually
    reduce exposure as the retiree ages, based on the logic that there's
    less time to recover from market downturns.

    Note: Research suggests this may not be optimal for sequence-of-returns
    risk, but it remains a widely used approach.

    Args:
        years_into_retirement: Number of years since retirement
        config: Glide path configuration

    Returns:
        Tuple of (equity_pct, bond_pct)
    """
    if years_into_retirement <= 0:
        equity_pct = config.decline_start_equity
    elif years_into_retirement >= config.decline_years:
        equity_pct = config.decline_end_equity
    else:
        # Linear interpolation from high to low
        progress = years_into_retirement / config.decline_years
        equity_pct = config.decline_start_equity - progress * (
            config.decline_start_equity - config.decline_end_equity
        )

    # Apply bounds
    equity_pct = max(config.min_equity_pct, min(config.max_equity_pct, equity_pct))
    bond_pct = 1.0 - equity_pct

    return equity_pct, bond_pct


def calculate_bond_tent_glide_path(
    years_into_retirement: int,
    config: GlidePathConfig = GlidePathConfig(),
) -> tuple[float, float]:
    """
    Calculate equity/bond allocation using bond tent strategy.

    The bond tent (or "bond ladder with equity rising") strategy:
    1. Starts with moderate equity pre-retirement
    2. Increases bonds leading up to and through early retirement (the "tent peak")
    3. Gradually increases equity back up after the critical early years

    This addresses sequence-of-returns risk by having maximum bond allocation
    during the most vulnerable period (first 5-10 years of retirement).

    Example with defaults:
        Year -5 (pre-retirement): 70% equity
        Year 0 (retirement): 30% equity (tent peak)
        Year 10: 50% equity (recovered)
        Year 15+: 60% equity (final target)

    Args:
        years_into_retirement: Number of years since retirement (can be negative for pre-retirement)
        config: Glide path configuration

    Returns:
        Tuple of (equity_pct, bond_pct)
    """
    tent_peak = config.tent_peak_year

    if years_into_retirement < tent_peak:
        # Before tent peak - descending toward minimum equity
        # Assume 5 years of pre-retirement descent
        pre_tent_years = 5
        years_to_peak = tent_peak - years_into_retirement

        if years_to_peak >= pre_tent_years:
            equity_pct = config.pre_retirement_equity_pct
        else:
            # Linear descent from pre-retirement allocation to tent peak
            progress = 1.0 - (years_to_peak / pre_tent_years)
            equity_pct = config.pre_retirement_equity_pct - progress * (
                config.pre_retirement_equity_pct - config.tent_equity_at_peak
            )

    elif years_into_retirement == tent_peak:
        # At tent peak - minimum equity
        equity_pct = config.tent_equity_at_peak

    elif years_into_retirement <= tent_peak + config.tent_recovery_years:
        # Recovery phase - rising back up
        years_past_peak = years_into_retirement - tent_peak
        progress = years_past_peak / config.tent_recovery_years
        equity_pct = config.tent_equity_at_peak + progress * (
            config.final_equity_pct - config.tent_equity_at_peak
        )

    else:
        # Post-recovery - at final allocation
        equity_pct = config.final_equity_pct

    # Apply bounds
    equity_pct = max(config.min_equity_pct, min(config.max_equity_pct, equity_pct))
    bond_pct = 1.0 - equity_pct

    return equity_pct, bond_pct


def calculate_glide_path(
    years_into_retirement: int,
    config: GlidePathConfig = GlidePathConfig(),
) -> tuple[float, float]:
    """
    Calculate equity/bond allocation based on configured strategy type.

    This is the main entry point for glide path calculations. It delegates
    to the appropriate strategy-specific function based on config.strategy_type.

    Args:
        years_into_retirement: Number of years since retirement
        config: Glide path configuration with strategy_type

    Returns:
        Tuple of (equity_pct, bond_pct)
    """
    if config.strategy_type == GlidePathType.RISING_EQUITY:
        return calculate_rising_glide_path(years_into_retirement, config)
    elif config.strategy_type == GlidePathType.DECLINING_EQUITY:
        return calculate_declining_glide_path(years_into_retirement, config)
    elif config.strategy_type == GlidePathType.BOND_TENT:
        return calculate_bond_tent_glide_path(years_into_retirement, config)
    elif config.strategy_type == GlidePathType.STATIC:
        equity_pct = config.initial_equity_pct
        equity_pct = max(config.min_equity_pct, min(config.max_equity_pct, equity_pct))
        return equity_pct, 1.0 - equity_pct
    else:
        # Default to rising equity
        return calculate_rising_glide_path(years_into_retirement, config)


def calculate_glide_path_detailed(
    years_into_retirement: int,
    config: GlidePathConfig = GlidePathConfig(),
) -> GlidePathResult:
    """
    Calculate glide path allocation with detailed breakdown and rationale.

    Provides additional context about the current phase and reasoning
    for the allocation, useful for UI display and AI advisor context.

    Args:
        years_into_retirement: Number of years since retirement
        config: Glide path configuration

    Returns:
        GlidePathResult with allocation and explanatory details
    """
    equity_pct, bond_pct = calculate_glide_path(years_into_retirement, config)

    # Determine phase and rationale based on strategy
    if config.strategy_type == GlidePathType.RISING_EQUITY:
        if years_into_retirement <= 0:
            phase = "initial"
            rationale = (
                "Starting with conservative allocation to protect against sequence-of-returns risk"
            )
        elif years_into_retirement >= config.transition_years:
            phase = "final"
            rationale = "Reached target allocation; portfolio smaller, can accept more risk"
        else:
            phase = "transition"
            rationale = f"Gradually increasing equity ({years_into_retirement}/{config.transition_years} years)"

    elif config.strategy_type == GlidePathType.DECLINING_EQUITY:
        if years_into_retirement <= 0:
            phase = "initial"
            rationale = "Starting with aggressive allocation while portfolio has recovery time"
        elif years_into_retirement >= config.decline_years:
            phase = "final"
            rationale = "Reached conservative allocation; prioritizing capital preservation"
        else:
            phase = "transition"
            rationale = (
                f"Reducing equity exposure ({years_into_retirement}/{config.decline_years} years)"
            )

    elif config.strategy_type == GlidePathType.BOND_TENT:
        tent_peak = config.tent_peak_year
        if years_into_retirement < tent_peak:
            phase = "tent_descent"
            rationale = "Building bond tent - increasing bonds before retirement"
        elif years_into_retirement <= tent_peak + config.tent_recovery_years:
            phase = "tent_recovery"
            rationale = f"Recovering from tent peak ({years_into_retirement - tent_peak}/{config.tent_recovery_years} years)"
        else:
            phase = "final"
            rationale = "Past bond tent; maintaining target allocation"

    else:  # STATIC
        phase = "static"
        rationale = "Maintaining constant allocation for simplicity and rebalancing ease"

    return GlidePathResult(
        equity_pct=equity_pct,
        bond_pct=bond_pct,
        strategy_type=config.strategy_type,
        years_into_retirement=years_into_retirement,
        phase=phase,
        rationale=rationale,
    )


def get_glide_path_timeline(
    config: GlidePathConfig = GlidePathConfig(),
    years_before_retirement: int = 5,
    years_after_retirement: int = 30,
) -> list[dict]:
    """
    Generate a complete timeline of glide path allocations.

    Useful for visualization and planning - shows how allocation
    changes over time from pre-retirement through late retirement.

    Args:
        config: Glide path configuration
        years_before_retirement: Years before retirement to include (negative values)
        years_after_retirement: Years after retirement to include

    Returns:
        List of dicts with year, equity_pct, bond_pct, phase, rationale
    """
    timeline = []

    for year in range(-years_before_retirement, years_after_retirement + 1):
        result = calculate_glide_path_detailed(year, config)
        timeline.append(
            {
                "year": year,
                "label": f"Year {year}" if year >= 0 else f"{abs(year)} years before",
                "equity_pct": round(result.equity_pct * 100, 1),
                "bond_pct": round(result.bond_pct * 100, 1),
                "phase": result.phase,
                "rationale": result.rationale,
            }
        )

    return timeline


def apply_glide_path_to_returns(
    equity_returns: NDArray[np.float64],
    bond_returns: NDArray[np.float64],
    retirement_year: int,
    config: GlidePathConfig = GlidePathConfig(),
) -> NDArray[np.float64]:
    """
    Apply glide path allocation strategy to generate blended returns.

    Supports all strategy types: Rising, Declining, Bond Tent, and Static.

    Args:
        equity_returns: Array of equity returns (n_sims, n_years)
        bond_returns: Array of bond returns (n_sims, n_years)
        retirement_year: Year index when retirement starts
        config: Glide path configuration with strategy_type

    Returns:
        Blended returns array
    """
    n_sims, n_years = equity_returns.shape
    blended = np.zeros_like(equity_returns)

    for year in range(n_years):
        if year < retirement_year:
            # Pre-retirement: use configured pre-retirement allocation
            equity_pct = config.pre_retirement_equity_pct
        else:
            years_retired = year - retirement_year
            equity_pct, _ = calculate_glide_path(years_retired, config)

        blended[:, year] = (
            equity_pct * equity_returns[:, year] + (1 - equity_pct) * bond_returns[:, year]
        )

    return blended


def compare_glide_path_strategies(
    years_into_retirement: int = 10,
) -> dict[str, tuple[float, float]]:
    """
    Compare all glide path strategies at a given point in time.

    Useful for showing users how different strategies would allocate
    at the same point in retirement.

    Args:
        years_into_retirement: Year to compare (default: 10 years in)

    Returns:
        Dict mapping strategy name to (equity_pct, bond_pct)
    """
    strategies = {
        "Rising Equity (Kitces/Pfau)": GlidePathConfig(
            strategy_type=GlidePathType.RISING_EQUITY,
            initial_equity_pct=0.30,
            final_equity_pct=0.60,
            transition_years=15,
        ),
        "Declining Equity (Traditional)": GlidePathConfig(
            strategy_type=GlidePathType.DECLINING_EQUITY,
            decline_start_equity=0.70,
            decline_end_equity=0.30,
            decline_years=20,
        ),
        "Bond Tent": GlidePathConfig(
            strategy_type=GlidePathType.BOND_TENT,
            tent_equity_at_peak=0.30,
            tent_recovery_years=10,
            final_equity_pct=0.50,
        ),
        "Static 60/40": GlidePathConfig(
            strategy_type=GlidePathType.STATIC,
            initial_equity_pct=0.60,
        ),
    }

    results = {}
    for name, config in strategies.items():
        equity_pct, bond_pct = calculate_glide_path(years_into_retirement, config)
        results[name] = (round(equity_pct, 3), round(bond_pct, 3))

    return results


# Roth Conversion Optimizer


@dataclass
class RothConversionResult:
    """Result from Roth conversion analysis."""

    optimal_conversion_amount: float
    tax_cost: float
    projected_tax_savings: float
    effective_tax_rate: float
    recommended: bool
    reason: str


def calculate_optimal_roth_conversion(
    pretax_balance: float,
    current_taxable_income: float,
    years_to_retirement: int,
    years_in_retirement: int,
    expected_retirement_tax_rate: float,
    current_bracket_ceiling: float = 89450,  # 2024 22% bracket for single
    current_bracket_rate: float = 0.22,
    next_bracket_rate: float = 0.24,
) -> RothConversionResult:
    """
    Calculate optimal Roth conversion amount for current year.

    Strategy: Fill up to the top of current tax bracket each year
    when current rate < expected retirement rate.

    Args:
        pretax_balance: Current traditional IRA/401k balance
        current_taxable_income: This year's taxable income before conversion
        years_to_retirement: Years until retirement
        years_in_retirement: Expected years in retirement
        expected_retirement_tax_rate: Projected effective tax rate in retirement
        current_bracket_ceiling: Top of current tax bracket
        current_bracket_rate: Current marginal tax rate
        next_bracket_rate: Next bracket's rate

    Returns:
        RothConversionResult with recommendation
    """
    # Room in current bracket
    bracket_room = max(0, current_bracket_ceiling - current_taxable_income)

    # Don't convert more than available
    max_conversion = min(bracket_room, pretax_balance)

    # Compare current rate to expected retirement rate
    if current_bracket_rate >= expected_retirement_tax_rate:
        return RothConversionResult(
            optimal_conversion_amount=0,
            tax_cost=0,
            projected_tax_savings=0,
            effective_tax_rate=current_bracket_rate,
            recommended=False,
            reason=f"Current rate ({current_bracket_rate * 100:.0f}%) >= expected retirement rate ({expected_retirement_tax_rate * 100:.0f}%)",
        )

    # Calculate benefit
    tax_cost = max_conversion * current_bracket_rate
    future_tax_avoided = max_conversion * expected_retirement_tax_rate

    # Adjust for time value - tax-free growth
    growth_factor = (1.07) ** (years_to_retirement + years_in_retirement / 2)
    # Projected savings: Compare future tax avoided to the opportunity cost
    # of paying tax today (tax_cost grown at expected return rate)
    # If we pay tax today, that money could have grown tax-free in Roth
    projected_savings = future_tax_avoided - (tax_cost * growth_factor)

    return RothConversionResult(
        optimal_conversion_amount=max_conversion,
        tax_cost=tax_cost,
        projected_tax_savings=projected_savings,
        effective_tax_rate=current_bracket_rate,
        recommended=projected_savings > 0,
        reason=f"Convert ${max_conversion:,.0f} at {current_bracket_rate * 100:.0f}% to avoid {expected_retirement_tax_rate * 100:.0f}% in retirement",
    )


# Spending Flexibility Score


def calculate_spending_flexibility_score(
    success_rate_base: float,
    success_rate_minus_10: float,
    success_rate_minus_20: float,
    discretionary_spending_pct: float = 0.30,
) -> tuple[float, str]:
    """
    Calculate Spending Flexibility Score (0-100).

    Measures how much spending could be reduced in bad scenarios
    while maintaining quality of life.

    Args:
        success_rate_base: Success rate at current spending
        success_rate_minus_10: Success rate if spending reduced 10%
        success_rate_minus_20: Success rate if spending reduced 20%
        discretionary_spending_pct: Percent of spending that's discretionary

    Returns:
        Tuple of (score 0-100, interpretation string)
    """
    # How much does cutting spending help?
    improvement_10 = success_rate_minus_10 - success_rate_base
    improvement_20 = success_rate_minus_20 - success_rate_base

    # Higher discretionary = more flexibility
    flexibility_bonus = discretionary_spending_pct * 20

    # Calculate base score
    base_score = (
        50  # Start at 50
        + improvement_10 * 100  # Reward if 10% cut helps
        + improvement_20 * 50  # Reward if 20% cut helps (diminishing)
        + flexibility_bonus  # Bonus for discretionary spending
    )

    # Clamp to 0-100
    score = max(0, min(100, base_score))

    # Interpretation
    if score >= 80:
        interpretation = "Excellent - High flexibility to adjust spending if needed"
    elif score >= 60:
        interpretation = "Good - Moderate ability to reduce spending in downturns"
    elif score >= 40:
        interpretation = "Fair - Limited flexibility, consider building buffer"
    else:
        interpretation = "Low - Spending is tight, little room for adjustment"

    return score, interpretation


# Expected Shortfall (CVaR)


def calculate_expected_shortfall(
    final_balances: NDArray[np.float64],
    annual_expenses: float,
    years_remaining: int,
    percentile: float = 5,
) -> float:
    """
    Calculate Expected Shortfall (Conditional Value at Risk).

    Measures the average shortfall in the worst X% of scenarios.
    More informative than just looking at the 5th percentile.

    Args:
        final_balances: Array of final portfolio balances from simulations
        annual_expenses: Required annual spending
        years_remaining: Years of expenses needed
        percentile: Bottom percentile to analyze (default 5%)

    Returns:
        Average shortfall in worst scenarios (negative = shortfall)
    """
    threshold = np.percentile(final_balances, percentile)
    worst_cases = final_balances[final_balances <= threshold]

    if len(worst_cases) == 0:
        return 0.0

    # Calculate shortfall relative to needed amount
    needed = annual_expenses * years_remaining
    shortfalls = worst_cases - needed

    return float(np.mean(shortfalls))


# Sequence Risk Score


def calculate_sequence_risk_score(
    returns: NDArray[np.float64],
    retirement_year: int,
    withdrawal_rate: float,
) -> float:
    """
    Calculate Sequence-of-Returns Risk Score (0-100).

    Higher scores indicate more vulnerability to early retirement losses.

    Args:
        returns: Array of simulated returns (n_sims, n_years)
        retirement_year: Year index when retirement starts
        withdrawal_rate: Annual withdrawal rate

    Returns:
        Risk score 0-100 (higher = more risk)
    """
    n_sims, n_years = returns.shape

    if retirement_year >= n_years:
        return 0.0

    # Look at first 5 years of retirement
    early_retirement_years = min(5, n_years - retirement_year)
    early_returns = returns[:, retirement_year : retirement_year + early_retirement_years]

    # Calculate impact of bad early returns
    # Simulations with negative average early returns
    early_avg = np.mean(early_returns, axis=1)
    bad_start_mask = early_avg < 0

    if not np.any(bad_start_mask):
        return 10.0  # Low risk if no bad starts

    # How much worse do bad-start scenarios perform?
    # This is a simplified metric
    bad_start_pct = np.mean(bad_start_mask) * 100

    # Withdrawal rate impact
    wr_factor = withdrawal_rate / 0.04  # Normalize to 4% rule

    # Score based on both factors
    score = (bad_start_pct * 0.6 + wr_factor * 20) * 1.2

    return max(0, min(100, score))


# Antithetic Variates for Variance Reduction


def generate_antithetic_returns(
    base_returns: NDArray[np.float64],
    mean: float,
) -> NDArray[np.float64]:
    """
    Generate antithetic returns for variance reduction.

    For each random return r, also use (2*mean - r) as its antithetic pair.
    This ensures negative and positive deviations are balanced.

    Args:
        base_returns: Original random returns (n_sims, n_years)
        mean: Expected mean return

    Returns:
        Combined array with original + antithetic returns (2*n_sims, n_years)
    """
    # Antithetic variates: for each random path Z, generate mirror path -Z.
    # Variance reduction works when paths are negatively correlated.
    # NOTE: If paths include non-linear transformations (e.g., option pricing),
    # antithetic pairing may not achieve optimal variance reduction.

    # Calculate antithetic pairs: reflect around the mean
    antithetic = 2 * mean - base_returns

    # Combine original and antithetic
    combined = np.vstack([base_returns, antithetic])

    return combined


# Correlated Returns and Inflation


def generate_correlated_returns_inflation(
    n_sims: int,
    n_years: int,
    equity_mean: float = 0.07,
    equity_std: float = 0.16,
    inflation_mean: float = 0.03,
    inflation_std: float = 0.02,
    correlation: float = 0.20,  # Modest positive correlation
    seed: int | None = None,
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """
    Generate correlated equity returns and inflation.

    Historical data shows modest positive correlation between stocks
    and inflation, especially over longer periods.

    Args:
        n_sims: Number of simulations
        n_years: Years per simulation
        equity_mean: Expected equity return
        equity_std: Equity volatility
        inflation_mean: Expected inflation
        inflation_std: Inflation volatility
        correlation: Correlation coefficient (-1 to 1)
        seed: Random seed

    Returns:
        Tuple of (equity_returns, inflation_rates) arrays
    """
    rng = np.random.default_rng(seed)

    # Cholesky decomposition for correlation
    cov_matrix = np.array(
        [
            [equity_std**2, correlation * equity_std * inflation_std],
            [correlation * equity_std * inflation_std, inflation_std**2],
        ]
    )

    # Generate correlated standard normals
    L = np.linalg.cholesky(cov_matrix)

    # Generate independent standard normals
    z = rng.standard_normal((n_sims, n_years, 2))

    # Transform to correlated
    correlated = np.einsum("ijk,lk->ijl", z, L)

    # Extract and add means
    equity_returns = correlated[:, :, 0] + equity_mean
    inflation_rates = np.maximum(
        0, correlated[:, :, 1] + inflation_mean
    )  # Inflation can't be negative

    return equity_returns, inflation_rates


# Legacy Analysis


def calculate_legacy_metrics(
    final_balances: NDArray[np.float64],
    inheritance_threshold: float = 100_000,
) -> tuple[float, float]:
    """
    Calculate legacy/inheritance metrics.

    Args:
        final_balances: Array of final portfolio values
        inheritance_threshold: Threshold for "leaving inheritance"

    Returns:
        Tuple of (probability_leave_inheritance, median_inheritance)
    """
    above_threshold = final_balances > inheritance_threshold
    prob_inheritance = float(np.mean(above_threshold))

    # Median of positive balances only
    positive_balances = final_balances[final_balances > 0]
    if len(positive_balances) > 0:
        median_inheritance = float(np.median(positive_balances))
    else:
        median_inheritance = 0.0

    return prob_inheritance, median_inheritance
