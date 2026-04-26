"""
Advanced Risk Metrics

Implements institutional-grade risk measures beyond simple success rate:

- CVaR (Conditional Value at Risk) / Expected Shortfall
- CAPE-based withdrawal rate adjustments
- VaR (Value at Risk) at multiple confidence levels
- Downside deviation and Sortino ratio
- Maximum drawdown analysis

References:
- BlackRock Aladdin risk methodology
- Kitces research on CAPE and SWR correlation (r=0.77)
- Modern Portfolio Theory extensions
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
import numpy as np
from numpy.typing import NDArray


# VALUE AT RISK (VaR) AND CONDITIONAL VALUE AT RISK (CVaR)

@dataclass
class VaRResult:
    """Value at Risk calculation result."""
    confidence_level: float  # e.g., 0.95 for 95%
    var_amount: float  # Dollar loss at confidence level
    var_percentage: float  # Percentage loss at confidence level
    cvar_amount: float  # Expected Shortfall (average loss beyond VaR)
    cvar_percentage: float  # Expected Shortfall as percentage
    worst_case_amount: float  # Absolute worst outcome
    n_observations: int


def calculate_var(
    outcomes: NDArray,
    confidence_level: float = 0.95,
    initial_value: Optional[float] = None,
) -> VaRResult:
    """Calculate Value at Risk and Conditional Value at Risk.

    VaR answers: "What is the maximum loss at X% confidence?"
    CVaR answers: "If losses exceed VaR, what is the average loss?"

    CVaR (Expected Shortfall) is preferred by BlackRock and regulators
    because it:
    1. Captures tail risk (what happens in the worst cases)
    2. Is a coherent risk measure (VaR is not)
    3. Doesn't encourage "gaming" to just barely avoid VaR threshold

    Args:
        outcomes: Array of final values or returns
        confidence_level: Confidence level (e.g., 0.95)
        initial_value: Starting value for percentage calculations

    Returns:
        VaRResult with VaR and CVaR metrics
    """
    if len(outcomes) == 0:
        return VaRResult(
            confidence_level=confidence_level,
            var_amount=0.0,
            var_percentage=0.0,
            cvar_amount=0.0,
            cvar_percentage=0.0,
            worst_case_amount=0.0,
            n_observations=0,
        )

    # Sort outcomes from worst to best
    sorted_outcomes = np.sort(outcomes)

    # VaR: the value at the (1 - confidence) percentile.
    # Use ceil so that e.g. 95% VaR on 100 observations picks the 5th-worst
    # (index 4) rather than index 5 (which would be 94th percentile).
    import math as _math
    var_percentile = 1.0 - confidence_level
    n = len(sorted_outcomes)
    var_index = min(_math.ceil(var_percentile * n) - 1, n - 1)
    var_amount = float(sorted_outcomes[var_index])

    # CVaR (Expected Shortfall): average of all outcomes at or worse than VaR.
    # Include the VaR observation itself (upper-inclusive tail).
    tail_outcomes = sorted_outcomes[: var_index + 1]
    cvar_amount = float(np.mean(tail_outcomes)) if len(tail_outcomes) > 0 else var_amount

    # Worst case
    worst_case = float(sorted_outcomes[0])

    # Calculate percentages if initial value provided
    if initial_value and initial_value > 0:
        var_percentage = (initial_value - var_amount) / initial_value
        cvar_percentage = (initial_value - cvar_amount) / initial_value
    else:
        # Treat outcomes as returns
        var_percentage = -var_amount if var_amount < 0 else 0
        cvar_percentage = -cvar_amount if cvar_amount < 0 else 0

    return VaRResult(
        confidence_level=confidence_level,
        var_amount=var_amount,
        var_percentage=var_percentage,
        cvar_amount=cvar_amount,
        cvar_percentage=cvar_percentage,
        worst_case_amount=worst_case,
        n_observations=len(outcomes),
    )


def calculate_multi_var(
    outcomes: NDArray,
    confidence_levels: list[float] = [0.90, 0.95, 0.99],
    initial_value: Optional[float] = None,
) -> dict[float, VaRResult]:
    """Calculate VaR at multiple confidence levels."""
    return {
        level: calculate_var(outcomes, level, initial_value)
        for level in confidence_levels
    }


# CAPE-BASED WITHDRAWAL RATE ADJUSTMENT

@dataclass
class CAPEAdjustment:
    """CAPE-based withdrawal rate adjustment."""
    current_cape: float
    historical_median_cape: float
    cape_percentile: float  # Where current CAPE falls historically
    base_withdrawal_rate: float
    adjusted_withdrawal_rate: float
    adjustment_reason: str
    confidence_note: str


# Historical CAPE data points for reference
# Source: Robert Shiller's dataset
CAPE_HISTORICAL_DATA = {
    "median": 16.0,  # Long-term median (1881-2023)
    "mean": 17.5,    # Long-term mean
    "10th_percentile": 10.0,  # Cheap markets
    "25th_percentile": 12.5,
    "75th_percentile": 22.0,
    "90th_percentile": 28.0,  # Expensive markets
    "max": 44.0,     # Dec 1999 peak
    "min": 5.0,      # 1920s trough
}


def calculate_cape_adjusted_withdrawal_rate(
    base_rate: float,
    current_cape: float,
    adjustment_strength: float = 0.5,
) -> CAPEAdjustment:
    """Calculate CAPE-adjusted initial withdrawal rate.

    Research by Kitces shows a 0.77 correlation between starting CAPE
    and achievable 30-year safe withdrawal rate. This allows for
    dynamic adjustment based on market valuations.

    The adjustment formula:
        Adjusted Rate = Base Rate + (Median CAPE - Current CAPE) / Median CAPE * Adjustment

    Args:
        base_rate: Base withdrawal rate (e.g., 0.04 for 4%)
        current_cape: Current Shiller CAPE ratio
        adjustment_strength: How strongly to adjust (0-1, default 0.5)

    Returns:
        CAPEAdjustment with adjusted rate and explanation
    """
    median_cape = CAPE_HISTORICAL_DATA["median"]

    # Calculate percentile
    if current_cape <= CAPE_HISTORICAL_DATA["10th_percentile"]:
        cape_percentile = 0.10
    elif current_cape >= CAPE_HISTORICAL_DATA["90th_percentile"]:
        cape_percentile = 0.90
    else:
        # Linear interpolation
        cape_percentile = (current_cape - CAPE_HISTORICAL_DATA["min"]) / (
            CAPE_HISTORICAL_DATA["max"] - CAPE_HISTORICAL_DATA["min"]
        )
        cape_percentile = max(0.0, min(1.0, cape_percentile))

    # Calculate adjustment
    # Positive when CAPE < median (can withdraw more)
    # Negative when CAPE > median (should withdraw less)
    valuation_gap = (median_cape - current_cape) / median_cape
    max_adjustment = 0.01  # Maximum ±1% adjustment
    adjustment = valuation_gap * adjustment_strength * max_adjustment

    # Apply adjustment with bounds
    adjusted_rate = base_rate + adjustment
    adjusted_rate = max(0.025, min(0.06, adjusted_rate))  # Bound between 2.5% and 6%

    # Generate explanation
    if current_cape > CAPE_HISTORICAL_DATA["75th_percentile"]:
        reason = "Market valuations are elevated (top quartile historically). Reducing withdrawal rate for safety."
        confidence = "Lower initial withdrawals increase success probability in expensive markets."
    elif current_cape < CAPE_HISTORICAL_DATA["25th_percentile"]:
        reason = "Market valuations are attractive (bottom quartile historically). Safe to withdraw more."
        confidence = "Low valuations historically support higher sustainable withdrawals."
    else:
        reason = "Market valuations are near historical norms. Base withdrawal rate is appropriate."
        confidence = "Standard withdrawal rules apply with average market conditions."

    return CAPEAdjustment(
        current_cape=current_cape,
        historical_median_cape=median_cape,
        cape_percentile=cape_percentile,
        base_withdrawal_rate=base_rate,
        adjusted_withdrawal_rate=adjusted_rate,
        adjustment_reason=reason,
        confidence_note=confidence,
    )


def get_cape_withdrawal_table() -> dict[str, tuple[float, float, str]]:
    """Get a reference table of CAPE ranges and suggested withdrawal rates.

    Based on Kitces/Pfau research showing CAPE-SWR correlation.

    Returns:
        Dict mapping CAPE range description to (low_cape, suggested_rate, note)
    """
    return {
        "Very Cheap (CAPE < 10)": (0, 0.055, "Historically rare; high SWR likely sustainable"),
        "Cheap (CAPE 10-15)": (10, 0.05, "Favorable valuations; above-average SWR supported"),
        "Average (CAPE 15-20)": (15, 0.045, "Historical norm; standard 4-4.5% rule applies"),
        "Elevated (CAPE 20-25)": (20, 0.04, "Slightly expensive; conservative 4% recommended"),
        "Expensive (CAPE 25-30)": (25, 0.035, "Expensive; below-average SWR advised"),
        "Very Expensive (CAPE > 30)": (30, 0.03, "Historically rare peaks; significant caution warranted"),
    }


# DOWNSIDE RISK METRICS

@dataclass
class DownsideMetrics:
    """Downside-focused risk metrics."""
    downside_deviation: float  # Std dev of negative returns only
    sortino_ratio: float  # Return / downside deviation
    upside_potential_ratio: float  # Upside capture / downside risk
    gain_loss_ratio: float  # Average gain / average loss
    max_drawdown: float  # Largest peak-to-trough decline
    max_drawdown_duration: int  # Months/years of longest drawdown
    calmar_ratio: float  # Annualized return / max drawdown


def calculate_downside_metrics(
    returns: NDArray,
    target_return: float = 0.0,
    risk_free_rate: float = 0.02,
) -> DownsideMetrics:
    """Calculate comprehensive downside risk metrics.

    These metrics are preferred over standard deviation because:
    1. Investors don't mind upside volatility
    2. Downside captures the risk that actually matters
    3. Better for non-normal return distributions

    Args:
        returns: Array of period returns (not prices)
        target_return: Minimum acceptable return (default 0)
        risk_free_rate: Risk-free rate for ratio calculations

    Returns:
        DownsideMetrics with all downside measurements
    """
    if len(returns) == 0:
        return DownsideMetrics(
            downside_deviation=0.0,
            sortino_ratio=0.0,
            upside_potential_ratio=0.0,
            gain_loss_ratio=0.0,
            max_drawdown=0.0,
            max_drawdown_duration=0,
            calmar_ratio=0.0,
        )

    # Separate returns into gains and losses relative to target
    excess_returns = returns - target_return
    downside_returns = excess_returns[excess_returns < 0]
    upside_returns = excess_returns[excess_returns > 0]

    # Downside deviation (semi-deviation)
    if len(downside_returns) > 0:
        downside_deviation = float(np.sqrt(np.mean(downside_returns ** 2)))
    else:
        downside_deviation = 0.0001  # Avoid division by zero

    # Sortino ratio
    mean_return = float(np.mean(returns))
    sortino_ratio = (mean_return - risk_free_rate) / downside_deviation if downside_deviation > 0 else 0

    # Upside potential ratio
    if len(upside_returns) > 0 and len(downside_returns) > 0:
        upside_mean = float(np.mean(upside_returns))
        downside_mean = float(np.mean(np.abs(downside_returns)))
        upside_potential_ratio = upside_mean / downside_mean if downside_mean > 0 else 0
    else:
        upside_potential_ratio = 0.0

    # Gain/loss ratio
    gains = returns[returns > 0]
    losses = returns[returns < 0]
    if len(gains) > 0 and len(losses) > 0:
        gain_loss_ratio = float(np.mean(gains) / np.abs(np.mean(losses)))
    else:
        gain_loss_ratio = 0.0

    # Maximum drawdown
    cumulative = np.cumprod(1 + returns)
    running_max = np.maximum.accumulate(cumulative)
    drawdowns = (cumulative - running_max) / running_max
    max_drawdown = float(np.abs(np.min(drawdowns)))

    # Max drawdown duration
    in_drawdown = drawdowns < 0
    if np.any(in_drawdown):
        # Find longest consecutive True sequence
        changes = np.diff(np.concatenate([[False], in_drawdown, [False]]).astype(int))
        starts = np.where(changes == 1)[0]
        ends = np.where(changes == -1)[0]
        if len(starts) > 0 and len(ends) > 0:
            max_drawdown_duration = int(np.max(ends - starts))
        else:
            max_drawdown_duration = 0
    else:
        max_drawdown_duration = 0

    # Calmar ratio — data is annual so no annualisation transformation needed.
    annualized_return = mean_return  # already annual
    calmar_ratio = annualized_return / max_drawdown if max_drawdown > 0 else 0

    return DownsideMetrics(
        downside_deviation=downside_deviation,
        sortino_ratio=sortino_ratio,
        upside_potential_ratio=upside_potential_ratio,
        gain_loss_ratio=gain_loss_ratio,
        max_drawdown=max_drawdown,
        max_drawdown_duration=max_drawdown_duration,
        calmar_ratio=calmar_ratio,
    )


# COMPREHENSIVE RISK ASSESSMENT

@dataclass
class ComprehensiveRiskAssessment:
    """Complete risk assessment combining all metrics."""

    # Success metrics
    success_rate: float
    median_final_balance: float
    mean_final_balance: float

    # VaR/CVaR
    var_95: VaRResult
    var_99: VaRResult

    # CAPE adjustment
    cape_adjustment: Optional[CAPEAdjustment]

    # Downside metrics
    downside: DownsideMetrics

    # Summary scores
    risk_score: float  # 0-100, higher = riskier
    risk_grade: str  # A, B, C, D, F

    # Recommendations
    recommendations: list[str]


def assess_portfolio_risk(
    final_balances: NDArray,
    returns: NDArray,
    initial_balance: float,
    current_cape: Optional[float] = None,
    target_spending: float = 40000,
    base_withdrawal_rate: float = 0.04,
) -> ComprehensiveRiskAssessment:
    """Perform comprehensive risk assessment.

    Combines all risk metrics into a single assessment with
    actionable recommendations.

    Args:
        final_balances: Array of final portfolio values from simulations
        returns: Array of annual returns (n_simulations, n_years)
        initial_balance: Starting portfolio value
        current_cape: Current CAPE ratio (optional)
        target_spending: Annual spending target
        base_withdrawal_rate: Base withdrawal rate

    Returns:
        ComprehensiveRiskAssessment with all metrics and recommendations
    """
    # Basic success metrics
    success_rate = float(np.mean(final_balances > 0))
    median_final = float(np.median(final_balances))
    mean_final = float(np.mean(final_balances))

    # VaR/CVaR
    var_95 = calculate_var(final_balances, 0.95, initial_balance)
    var_99 = calculate_var(final_balances, 0.99, initial_balance)

    # CAPE adjustment
    cape_adj = None
    if current_cape is not None:
        cape_adj = calculate_cape_adjusted_withdrawal_rate(
            base_withdrawal_rate, current_cape
        )

    # Downside metrics (flatten returns if 2D)
    flat_returns = returns.flatten() if returns.ndim > 1 else returns
    downside = calculate_downside_metrics(flat_returns)

    # Calculate composite risk score (0-100)
    risk_score = 0

    # Success rate contribution (40% weight)
    risk_score += (1 - success_rate) * 40

    # CVaR contribution (30% weight)
    cvar_risk = min(1.0, var_95.cvar_percentage) * 30
    risk_score += cvar_risk

    # Max drawdown contribution (20% weight)
    dd_risk = min(1.0, downside.max_drawdown / 0.5) * 20  # Normalize to 50% max DD
    risk_score += dd_risk

    # Downside deviation contribution (10% weight)
    dd_dev_risk = min(1.0, downside.downside_deviation / 0.15) * 10
    risk_score += dd_dev_risk

    risk_score = min(100, max(0, risk_score))

    # Grade
    if risk_score < 20:
        risk_grade = "A"
    elif risk_score < 35:
        risk_grade = "B"
    elif risk_score < 50:
        risk_grade = "C"
    elif risk_score < 70:
        risk_grade = "D"
    else:
        risk_grade = "F"

    # Generate recommendations
    recommendations = []

    if success_rate < 0.90:
        recommendations.append(
            f"Success rate ({success_rate:.1%}) is below 90%. Consider reducing "
            f"withdrawal rate or increasing savings."
        )

    if var_95.cvar_percentage > 0.30:
        recommendations.append(
            f"Expected Shortfall at 95% ({var_95.cvar_percentage:.1%}) indicates "
            f"significant tail risk. Consider more conservative allocation."
        )

    if downside.max_drawdown > 0.40:
        recommendations.append(
            f"Maximum drawdown ({downside.max_drawdown:.1%}) exceeds 40%. "
            f"Ensure you can tolerate this volatility emotionally."
        )

    if cape_adj and cape_adj.cape_percentile > 0.80:
        recommendations.append(
            f"Current CAPE ({current_cape:.1f}) is in the top 20% historically. "
            f"Consider the adjusted withdrawal rate of {cape_adj.adjusted_withdrawal_rate:.1%}."
        )

    if downside.sortino_ratio < 0.5:
        recommendations.append(
            f"Sortino ratio ({downside.sortino_ratio:.2f}) is low. "
            f"Risk-adjusted returns may be improved with different asset allocation."
        )

    if not recommendations:
        recommendations.append(
            "Risk metrics look healthy. Continue with current strategy "
            "while monitoring market conditions."
        )

    return ComprehensiveRiskAssessment(
        success_rate=success_rate,
        median_final_balance=median_final,
        mean_final_balance=mean_final,
        var_95=var_95,
        var_99=var_99,
        cape_adjustment=cape_adj,
        downside=downside,
        risk_score=risk_score,
        risk_grade=risk_grade,
        recommendations=recommendations,
    )


# SCENARIO STRESS TESTING

@dataclass
class StressScenario:
    """Definition of a stress scenario."""
    name: str
    description: str
    equity_shock: float  # e.g., -0.40 for 40% drop
    bond_shock: float
    inflation_shock: float
    duration_years: int
    recovery_years: int


# Historical stress scenarios
STRESS_SCENARIOS = {
    "great_depression": StressScenario(
        name="Great Depression (1929-1932)",
        description="Worst equity market decline in US history",
        equity_shock=-0.80,
        bond_shock=0.05,
        inflation_shock=-0.10,  # Deflation
        duration_years=3,
        recovery_years=25,
    ),
    "stagflation_1970s": StressScenario(
        name="1970s Stagflation",
        description="High inflation + weak markets",
        equity_shock=-0.45,
        bond_shock=-0.15,
        inflation_shock=0.12,
        duration_years=10,
        recovery_years=5,
    ),
    "dotcom_crash": StressScenario(
        name="Dot-Com Crash (2000-2002)",
        description="Tech bubble burst",
        equity_shock=-0.45,
        bond_shock=0.25,
        inflation_shock=0.02,
        duration_years=3,
        recovery_years=7,
    ),
    "great_financial_crisis": StressScenario(
        name="Great Financial Crisis (2008-2009)",
        description="Worst crisis since Great Depression",
        equity_shock=-0.55,
        bond_shock=0.15,
        inflation_shock=-0.01,
        duration_years=2,
        recovery_years=5,
    ),
    "covid_crash": StressScenario(
        name="COVID-19 Crash (2020)",
        description="Fastest market decline in history",
        equity_shock=-0.35,
        bond_shock=0.08,
        inflation_shock=0.05,
        duration_years=0.25,  # 3 months
        recovery_years=0.5,
    ),
    "2022_inflation": StressScenario(
        name="2022 Inflation Shock",
        description="Stocks and bonds both down",
        equity_shock=-0.18,
        bond_shock=-0.13,
        inflation_shock=0.08,
        duration_years=1,
        recovery_years=2,
    ),
    "japan_lost_decade": StressScenario(
        name="Japan Lost Decade (1990s)",
        description="Prolonged stagnation scenario",
        equity_shock=-0.60,
        bond_shock=0.05,
        inflation_shock=-0.01,
        duration_years=10,
        recovery_years=20,
    ),
}


def apply_stress_scenario(
    portfolio_value: float,
    equity_allocation: float,
    scenario: StressScenario,
    withdrawal_rate: float = 0.04,
    stress_period_return: float = 0.02,  # Modest return during stress (dividends, etc.)
) -> dict:
    """Apply a stress scenario to a portfolio.

    This enhanced version models year-by-year dynamics during the stress period,
    including reduced (but non-zero) returns from dividends and partial recoveries.

    Args:
        portfolio_value: Current portfolio value
        equity_allocation: Fraction in equities
        scenario: StressScenario to apply
        withdrawal_rate: Annual withdrawal rate
        stress_period_return: Annual return during stress period (default 2%)

    Returns:
        Dict with stress test results
    """
    bond_allocation = 1 - equity_allocation

    # Calculate portfolio shock (applied at start of stress period)
    portfolio_shock = (
        equity_allocation * scenario.equity_shock +
        bond_allocation * scenario.bond_shock
    )

    # Value after initial shock
    shocked_value = portfolio_value * (1 + portfolio_shock)

    # Simulate year-by-year during stress period
    # This is more realistic than assuming zero returns
    balance = shocked_value
    annual_withdrawal_base = portfolio_value * withdrawal_rate
    total_withdrawals = 0.0

    duration = int(max(1, scenario.duration_years))
    for year in range(duration):
        # Inflation-adjusted withdrawal for this year
        year_withdrawal = annual_withdrawal_base * ((1 + scenario.inflation_shock) ** year)
        total_withdrawals += year_withdrawal

        # Apply modest return (dividends, partial recovery) then withdraw
        balance = balance * (1 + stress_period_return) - year_withdrawal

        # Check if depleted mid-stress
        if balance <= 0:
            break

    # Can the portfolio survive?
    survival = balance > 0

    # Recovery potential
    if survival:
        # Assume 7% recovery returns
        recovery_return = 0.07
        recovered_value = balance * (
            (1 + recovery_return) ** scenario.recovery_years
        )
    else:
        recovered_value = 0.0

    return {
        "scenario": scenario.name,
        "initial_value": portfolio_value,
        "portfolio_shock": portfolio_shock,
        "shocked_value": shocked_value,
        "withdrawals_during_stress": total_withdrawals,
        "value_after_stress": balance,
        "survives": survival,
        "recovered_value": recovered_value,
        "recovery_to_initial": recovered_value / portfolio_value if portfolio_value > 0 else 0,
    }


def run_all_stress_tests(
    portfolio_value: float,
    equity_allocation: float,
    withdrawal_rate: float = 0.04,
) -> dict[str, dict]:
    """Run all stress scenarios on a portfolio."""
    results = {}
    for name, scenario in STRESS_SCENARIOS.items():
        results[name] = apply_stress_scenario(
            portfolio_value, equity_allocation, scenario, withdrawal_rate
        )
    return results
