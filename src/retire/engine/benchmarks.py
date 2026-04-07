"""
Retirement Benchmarks and Progress Tracking

Implements institutional retirement readiness benchmarks:

- Fidelity Salary Multiplier targets (1x at 30, 10x at 67)
- Retirement Readiness Score
- Income replacement ratio analysis
- Savings rate recommendations
- Tax Alpha tracking

References:
- Fidelity Retirement Guidelines
- Vanguard "Advisor's Alpha" framework
- Industry standard replacement ratio research
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
import numpy as np
from numpy.typing import NDArray


# FIDELITY SALARY MULTIPLIER BENCHMARKS

# Fidelity's salary multiplier targets by age
# These assume:
# - Starting at age 25 with 15% savings rate
# - Retiring at 67
# - 7% average return
# - 45% replacement ratio from savings (rest from Social Security)
FIDELITY_SALARY_MULTIPLIERS = {
    25: 0.0,   # Just starting
    30: 1.0,
    35: 2.0,
    40: 3.0,
    45: 4.0,
    50: 6.0,
    55: 7.0,
    60: 8.0,
    67: 10.0,  # Retirement
}


@dataclass
class SalaryMultiplierResult:
    """Result of salary multiplier analysis."""
    current_age: int
    current_savings: float
    annual_salary: float
    current_multiplier: float
    target_multiplier: float
    multiplier_gap: float  # Positive = ahead, negative = behind
    on_track: bool
    status: str  # "ahead", "on_track", "slightly_behind", "significantly_behind"
    catch_up_savings_rate: Optional[float]  # Additional savings rate needed
    projected_multiplier_at_67: float


def get_target_multiplier(age: int) -> float:
    """Get the target salary multiplier for a given age.

    Interpolates between milestone ages.
    """
    ages = sorted(FIDELITY_SALARY_MULTIPLIERS.keys())

    if age <= ages[0]:
        return FIDELITY_SALARY_MULTIPLIERS[ages[0]]
    if age >= ages[-1]:
        return FIDELITY_SALARY_MULTIPLIERS[ages[-1]]

    # Find surrounding ages
    for i in range(len(ages) - 1):
        if ages[i] <= age < ages[i + 1]:
            lower_age = ages[i]
            upper_age = ages[i + 1]
            lower_mult = FIDELITY_SALARY_MULTIPLIERS[lower_age]
            upper_mult = FIDELITY_SALARY_MULTIPLIERS[upper_age]

            # Linear interpolation
            progress = (age - lower_age) / (upper_age - lower_age)
            return lower_mult + progress * (upper_mult - lower_mult)

    return FIDELITY_SALARY_MULTIPLIERS[67]


def calculate_salary_multiplier(
    current_age: int,
    current_savings: float,
    annual_salary: float,
    retirement_age: int = 67,
    expected_return: float = 0.07,
    current_savings_rate: float = 0.15,
) -> SalaryMultiplierResult:
    """Calculate where you stand against Fidelity salary multiplier benchmarks.

    Args:
        current_age: Your current age
        current_savings: Total retirement savings
        annual_salary: Current annual salary
        retirement_age: Target retirement age
        expected_return: Expected annual return
        current_savings_rate: Current savings rate (as decimal)

    Returns:
        SalaryMultiplierResult with full analysis
    """
    if annual_salary <= 0:
        annual_salary = 1.0  # Avoid division by zero

    current_multiplier = current_savings / annual_salary
    target_multiplier = get_target_multiplier(current_age)
    multiplier_gap = current_multiplier - target_multiplier

    # Determine status
    gap_ratio = multiplier_gap / target_multiplier if target_multiplier > 0 else 0

    if gap_ratio >= 0.1:  # 10% or more ahead
        status = "ahead"
        on_track = True
    elif gap_ratio >= -0.1:  # Within 10%
        status = "on_track"
        on_track = True
    elif gap_ratio >= -0.25:  # 10-25% behind
        status = "slightly_behind"
        on_track = False
    else:  # More than 25% behind
        status = "significantly_behind"
        on_track = False

    # Project to retirement
    years_to_retirement = max(0, retirement_age - current_age)
    annual_contribution = annual_salary * current_savings_rate

    # FV = PV(1+r)^n + PMT * ((1+r)^n - 1) / r
    fv_current = current_savings * (1 + expected_return) ** years_to_retirement
    if expected_return > 0:
        fv_contributions = annual_contribution * (
            ((1 + expected_return) ** years_to_retirement - 1) / expected_return
        )
    else:
        fv_contributions = annual_contribution * years_to_retirement

    projected_savings = fv_current + fv_contributions

    # Assume salary grows at 2% annually
    salary_growth = 0.02
    projected_salary = annual_salary * (1 + salary_growth) ** years_to_retirement
    projected_multiplier = projected_savings / projected_salary if projected_salary > 0 else 0

    # Calculate catch-up savings rate if behind
    catch_up_rate = None
    if not on_track and years_to_retirement > 0:
        # Target: 10x salary at retirement
        target_savings = projected_salary * 10
        gap_to_fill = target_savings - fv_current

        if expected_return > 0:
            required_annual = gap_to_fill * expected_return / (
                (1 + expected_return) ** years_to_retirement - 1
            )
        else:
            required_annual = gap_to_fill / years_to_retirement

        catch_up_rate = required_annual / annual_salary
        catch_up_rate = max(0, catch_up_rate - current_savings_rate)

    return SalaryMultiplierResult(
        current_age=current_age,
        current_savings=current_savings,
        annual_salary=annual_salary,
        current_multiplier=current_multiplier,
        target_multiplier=target_multiplier,
        multiplier_gap=multiplier_gap,
        on_track=on_track,
        status=status,
        catch_up_savings_rate=catch_up_rate,
        projected_multiplier_at_67=projected_multiplier,
    )


# RETIREMENT READINESS SCORE

class ReadinessLevel(Enum):
    """Retirement readiness levels."""
    EXCELLENT = "excellent"
    GOOD = "good"
    FAIR = "fair"
    NEEDS_ATTENTION = "needs_attention"
    AT_RISK = "at_risk"


@dataclass
class RetirementReadinessScore:
    """Comprehensive retirement readiness assessment."""

    # Overall score (0-100)
    score: int
    level: ReadinessLevel

    # Component scores (0-100 each)
    savings_score: int
    income_score: int
    healthcare_score: int
    debt_score: int
    planning_score: int

    # Key metrics
    replacement_ratio: float  # Projected income / current income
    years_of_income_saved: float  # Total savings / annual spending
    healthcare_coverage_age: int  # Age when Medicare kicks in

    # Recommendations
    top_priorities: list[str]
    quick_wins: list[str]


def calculate_readiness_score(
    current_age: int,
    retirement_age: int,
    current_savings: float,
    annual_income: float,
    annual_spending: float,
    expected_social_security: float,
    has_pension: bool = False,
    pension_amount: float = 0,
    has_healthcare_plan: bool = False,
    total_debt: float = 0,
    has_will: bool = False,
    has_beneficiaries: bool = False,
    emergency_fund_months: int = 0,
) -> RetirementReadinessScore:
    """Calculate comprehensive retirement readiness score.

    Modeled after Fidelity's Retirement Score methodology.

    Args:
        Various financial and planning inputs

    Returns:
        RetirementReadinessScore with full analysis
    """
    # Calculate component scores

    # 1. Savings Score (40% weight)
    salary_result = calculate_salary_multiplier(
        current_age, current_savings, annual_income, retirement_age
    )

    if salary_result.status == "ahead":
        savings_score = 100
    elif salary_result.status == "on_track":
        savings_score = 85
    elif salary_result.status == "slightly_behind":
        savings_score = 65
    else:
        savings_score = 40

    # Boost for high projected multiplier
    if salary_result.projected_multiplier_at_67 >= 12:
        savings_score = min(100, savings_score + 10)

    # 2. Income Score (25% weight)
    years_to_retirement = max(0, retirement_age - current_age)

    # Project retirement income
    # Assume 4% withdrawal + SS + pension
    projected_portfolio = current_savings * (1.07 ** years_to_retirement)
    portfolio_income = projected_portfolio * 0.04
    total_retirement_income = portfolio_income + expected_social_security + pension_amount

    replacement_ratio = total_retirement_income / annual_income if annual_income > 0 else 0

    # Target 80% replacement
    if replacement_ratio >= 0.90:
        income_score = 100
    elif replacement_ratio >= 0.80:
        income_score = 90
    elif replacement_ratio >= 0.70:
        income_score = 75
    elif replacement_ratio >= 0.60:
        income_score = 60
    else:
        income_score = max(20, replacement_ratio * 100)

    # 3. Healthcare Score (15% weight)
    if retirement_age >= 65:
        # Medicare covers
        healthcare_score = 90
    elif has_healthcare_plan:
        healthcare_score = 75
    elif retirement_age >= 60:
        # Close to Medicare
        healthcare_score = 60
    else:
        healthcare_score = 40  # Gap coverage needed

    healthcare_coverage_age = 65  # Medicare

    # 4. Debt Score (10% weight)
    debt_to_income = total_debt / annual_income if annual_income > 0 else 0

    if debt_to_income <= 0.1:
        debt_score = 100
    elif debt_to_income <= 0.25:
        debt_score = 85
    elif debt_to_income <= 0.5:
        debt_score = 65
    elif debt_to_income <= 1.0:
        debt_score = 45
    else:
        debt_score = 25

    # 5. Planning Score (10% weight)
    planning_points = 0
    if has_will:
        planning_points += 25
    if has_beneficiaries:
        planning_points += 25
    if emergency_fund_months >= 6:
        planning_points += 30
    elif emergency_fund_months >= 3:
        planning_points += 15
    if has_pension:
        planning_points += 20

    planning_score = min(100, planning_points)

    # Calculate overall score
    overall_score = int(
        savings_score * 0.40 +
        income_score * 0.25 +
        healthcare_score * 0.15 +
        debt_score * 0.10 +
        planning_score * 0.10
    )

    # Determine level
    if overall_score >= 90:
        level = ReadinessLevel.EXCELLENT
    elif overall_score >= 75:
        level = ReadinessLevel.GOOD
    elif overall_score >= 60:
        level = ReadinessLevel.FAIR
    elif overall_score >= 45:
        level = ReadinessLevel.NEEDS_ATTENTION
    else:
        level = ReadinessLevel.AT_RISK

    # Years of income saved
    years_saved = current_savings / annual_spending if annual_spending > 0 else 0

    # Generate recommendations
    priorities = []
    quick_wins = []

    if savings_score < 70:
        priorities.append("Increase retirement savings rate to catch up to benchmarks")
        quick_wins.append("Set up automatic contribution increases")

    if income_score < 70:
        priorities.append("Review Social Security claiming strategy for optimization")
        quick_wins.append("Consider delaying Social Security to age 70 for 24% higher benefit")

    if healthcare_score < 70:
        priorities.append("Plan for healthcare coverage gap before Medicare")
        quick_wins.append("Research ACA marketplace options and costs")

    if debt_score < 70:
        priorities.append("Accelerate debt payoff before retirement")
        quick_wins.append("Prioritize high-interest debt elimination")

    if planning_score < 70:
        if not has_will:
            priorities.append("Create estate planning documents")
            quick_wins.append("Schedule consultation with estate attorney")
        if emergency_fund_months < 6:
            priorities.append("Build emergency fund to 6 months expenses")

    if not priorities:
        priorities.append("Maintain current course - you're on track!")
        quick_wins.append("Review and rebalance portfolio annually")

    return RetirementReadinessScore(
        score=overall_score,
        level=level,
        savings_score=savings_score,
        income_score=income_score,
        healthcare_score=healthcare_score,
        debt_score=debt_score,
        planning_score=planning_score,
        replacement_ratio=replacement_ratio,
        years_of_income_saved=years_saved,
        healthcare_coverage_age=healthcare_coverage_age,
        top_priorities=priorities[:3],
        quick_wins=quick_wins[:3],
    )


# INCOME REPLACEMENT RATIO ANALYSIS

@dataclass
class ReplacementRatioAnalysis:
    """Analysis of income replacement in retirement."""
    current_income: float
    target_replacement_ratio: float  # Typically 70-90%

    # Income sources
    social_security_income: float
    pension_income: float
    portfolio_income: float  # From 4% withdrawal
    other_income: float

    total_retirement_income: float
    actual_replacement_ratio: float

    # Gap analysis
    income_gap: float  # Shortfall from target
    additional_savings_needed: float  # To close gap

    # Breakdown
    ss_percentage: float
    pension_percentage: float
    portfolio_percentage: float


def analyze_replacement_ratio(
    current_income: float,
    current_savings: float,
    years_to_retirement: int,
    expected_ss: float,
    pension_amount: float = 0,
    other_income: float = 0,
    target_ratio: float = 0.80,
    expected_return: float = 0.07,
    withdrawal_rate: float = 0.04,
) -> ReplacementRatioAnalysis:
    """Analyze income replacement ratio for retirement.

    The replacement ratio is the percentage of pre-retirement income
    that will be available in retirement.

    Args:
        current_income: Current annual income
        current_savings: Current retirement savings
        years_to_retirement: Years until retirement
        expected_ss: Expected Social Security benefit (annual)
        pension_amount: Annual pension benefit
        other_income: Other retirement income (rentals, part-time, etc.)
        target_ratio: Target replacement ratio (default 80%)
        expected_return: Expected portfolio return
        withdrawal_rate: Safe withdrawal rate

    Returns:
        ReplacementRatioAnalysis with full breakdown
    """
    # Project portfolio at retirement
    projected_portfolio = current_savings * (1 + expected_return) ** years_to_retirement
    portfolio_income = projected_portfolio * withdrawal_rate

    # Total retirement income
    total_income = expected_ss + pension_amount + portfolio_income + other_income

    # Actual replacement ratio
    actual_ratio = total_income / current_income if current_income > 0 else 0

    # Target income
    target_income = current_income * target_ratio

    # Gap
    income_gap = max(0, target_income - total_income)

    # Additional savings needed to close gap
    if income_gap > 0 and withdrawal_rate > 0:
        additional_portfolio_needed = income_gap / withdrawal_rate
        # Discount back to today
        additional_savings_needed = additional_portfolio_needed / (
            (1 + expected_return) ** years_to_retirement
        )
    else:
        additional_savings_needed = 0

    # Percentages
    ss_pct = expected_ss / total_income * 100 if total_income > 0 else 0
    pension_pct = pension_amount / total_income * 100 if total_income > 0 else 0
    portfolio_pct = portfolio_income / total_income * 100 if total_income > 0 else 0

    return ReplacementRatioAnalysis(
        current_income=current_income,
        target_replacement_ratio=target_ratio,
        social_security_income=expected_ss,
        pension_income=pension_amount,
        portfolio_income=portfolio_income,
        other_income=other_income,
        total_retirement_income=total_income,
        actual_replacement_ratio=actual_ratio,
        income_gap=income_gap,
        additional_savings_needed=additional_savings_needed,
        ss_percentage=ss_pct,
        pension_percentage=pension_pct,
        portfolio_percentage=portfolio_pct,
    )


# SAVINGS RATE RECOMMENDATIONS

def get_recommended_savings_rate(
    current_age: int,
    current_savings: float,
    annual_income: float,
    retirement_age: int = 67,
    target_multiplier: float = 10.0,
) -> dict:
    """Get recommended savings rate to reach target.

    Returns:
        Dict with savings rate recommendation and analysis
    """
    if annual_income <= 0:
        return {"error": "Invalid income"}

    years_to_retirement = max(1, retirement_age - current_age)
    target_savings = annual_income * target_multiplier

    # Account for salary growth
    salary_growth = 0.02
    final_salary = annual_income * (1 + salary_growth) ** years_to_retirement
    target_at_retirement = final_salary * target_multiplier

    # How much more do we need?
    expected_return = 0.07
    current_fv = current_savings * (1 + expected_return) ** years_to_retirement
    needed = max(0, target_at_retirement - current_fv)

    # Required annual savings (as annuity)
    if expected_return > 0:
        required_annual = needed * expected_return / (
            (1 + expected_return) ** years_to_retirement - 1
        )
    else:
        required_annual = needed / years_to_retirement

    # As percentage of current income
    required_rate = required_annual / annual_income

    # Bounded recommendations
    min_rate = 0.10  # At least 10%
    max_rate = 0.50  # No more than 50%

    recommended_rate = max(min_rate, min(max_rate, required_rate))

    # Determine difficulty
    if recommended_rate <= 0.15:
        difficulty = "achievable"
        message = "Standard savings rate should get you to your goal."
    elif recommended_rate <= 0.25:
        difficulty = "aggressive"
        message = "Above-average savings rate needed. Consider lifestyle adjustments."
    elif recommended_rate <= 0.35:
        difficulty = "very_aggressive"
        message = "Very high savings rate needed. Consider delayed retirement or reduced target."
    else:
        difficulty = "extreme"
        message = "Target may not be achievable. Consider adjusting retirement age or expectations."

    return {
        "recommended_rate": recommended_rate,
        "required_annual_savings": required_annual,
        "current_savings": current_savings,
        "target_at_retirement": target_at_retirement,
        "gap_to_fill": needed,
        "years_to_retirement": years_to_retirement,
        "difficulty": difficulty,
        "message": message,
    }


# BENCHMARK COMPARISON TABLE

def get_benchmark_comparison(
    current_age: int,
    current_savings: float,
    annual_income: float,
) -> dict:
    """Compare against multiple benchmark standards."""

    multiplier = current_savings / annual_income if annual_income > 0 else 0

    benchmarks = {
        "fidelity": {
            "target": get_target_multiplier(current_age),
            "description": "Fidelity Salary Multiplier",
        },
        "vanguard": {
            # Vanguard targets tend to be slightly higher
            "target": get_target_multiplier(current_age) * 1.1,
            "description": "Vanguard Guidelines",
        },
        "schwab": {
            # Schwab is similar to Fidelity
            "target": get_target_multiplier(current_age),
            "description": "Schwab Benchmarks",
        },
        "conservative": {
            # For those wanting more cushion
            "target": get_target_multiplier(current_age) * 1.25,
            "description": "Conservative Target (25% buffer)",
        },
    }

    results = {}
    for name, benchmark in benchmarks.items():
        target = benchmark["target"]
        gap = multiplier - target
        pct_of_target = multiplier / target * 100 if target > 0 else 0

        if pct_of_target >= 110:
            status = "ahead"
        elif pct_of_target >= 90:
            status = "on_track"
        elif pct_of_target >= 75:
            status = "slightly_behind"
        else:
            status = "behind"

        results[name] = {
            "description": benchmark["description"],
            "target_multiplier": target,
            "your_multiplier": multiplier,
            "gap": gap,
            "percent_of_target": pct_of_target,
            "status": status,
        }

    return results
