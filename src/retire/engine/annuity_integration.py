"""
Annuity Integration and Lifetime Income

Implements BlackRock LifePath Paycheck concept - integrating guaranteed
lifetime income into retirement portfolios.

Key concepts:
- Lifetime Income Units (LIUs): Liquid contracts tracking annuity costs
- Income Floor Strategy: Cover essential expenses with guaranteed income
- Dynamic Annuitization: Gradual conversion starting at age 55

References:
- BlackRock LifePath Paycheck methodology (2024)
- Retirement Income Consortium research
- "Annuity Puzzle" literature (why retirees underutilize annuities)
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


# ANNUITY TYPES AND PARAMETERS


class AnnuityType(Enum):
    """Types of annuities available."""

    SPIA = "spia"  # Single Premium Immediate Annuity
    DIA = "dia"  # Deferred Income Annuity
    QLAC = "qlac"  # Qualified Longevity Annuity Contract
    VA = "va"  # Variable Annuity
    FIA = "fia"  # Fixed Indexed Annuity


@dataclass
class AnnuityQuote:
    """Quote for an annuity product."""

    annuity_type: AnnuityType
    premium: float  # Purchase price
    annual_income: float  # Guaranteed annual payout
    payout_rate: float  # Income / Premium
    start_age: int  # When payments begin
    inflation_adjusted: bool
    joint_survivor: bool  # Covers spouse
    period_certain: int  # Minimum payout years
    insurance_company: str
    quote_date: str


@dataclass
class AnnuityParams:
    """Parameters for annuity calculations."""

    # Pricing assumptions (based on current market rates, 2024)
    base_payout_rate_65: float = 0.065  # 6.5% for age 65 SPIA
    rate_increase_per_year: float = 0.004  # +0.4% per year of deferral
    inflation_adjustment_cost: float = 0.015  # -1.5% for COLA rider
    joint_survivor_cost: float = 0.010  # -1.0% for joint life
    period_certain_cost_per_year: float = 0.002  # -0.2% per year of period certain

    # Mortality assumptions (SSA 2024 tables)
    life_expectancy_male_65: float = 19.0
    life_expectancy_female_65: float = 21.5

    # Tax assumptions
    exclusion_ratio_typical: float = 0.70  # 70% of SPIA income is return of principal


# LIFETIME INCOME UNITS (BlackRock LifePath Paycheck Concept)


@dataclass
class LifetimeIncomeUnit:
    """A unit representing a claim on future guaranteed income.

    This implements BlackRock's innovation: instead of buying an annuity
    all at once, investors accumulate Lifetime Income Units over time.
    Each LIU represents the right to a stream of future income.
    """

    units: float
    income_per_unit: float  # Annual income per unit at retirement
    current_value: float  # NAV of units
    target_income: float  # Total target annual income

    def total_income(self) -> float:
        """Calculate total guaranteed income from units."""
        return self.units * self.income_per_unit


class LifetimeIncomeCalculator:
    """Calculate and manage Lifetime Income Units.

    The LifePath Paycheck innovation:
    1. Starting at age 55, gradually allocate to LIUs
    2. LIUs are liquid (can be sold) unlike traditional annuities
    3. At retirement, LIUs convert to guaranteed income
    4. Solves the "annuity puzzle" by making annuitization gradual
    """

    def __init__(self, params: AnnuityParams = None):
        self.params = params or AnnuityParams()

    def calculate_payout_rate(
        self,
        start_age: int,
        gender: str = "male",
        inflation_adjusted: bool = False,
        joint_survivor: bool = False,
        period_certain: int = 0,
    ) -> float:
        """Calculate expected payout rate for given parameters.

        Args:
            start_age: Age when income begins
            gender: "male" or "female"
            inflation_adjusted: Whether income increases with CPI
            joint_survivor: Whether income continues for spouse
            period_certain: Minimum years of payments

        Returns:
            Annual payout rate (income / premium)
        """
        # Base rate for age 65
        base_rate = self.params.base_payout_rate_65

        # Adjust for deferral (higher rate if starting later)
        years_from_65 = start_age - 65
        rate = base_rate + years_from_65 * self.params.rate_increase_per_year

        # Adjust for gender (women live longer, lower rates)
        if gender == "female":
            rate -= 0.005

        # Apply rider costs
        if inflation_adjusted:
            rate -= self.params.inflation_adjustment_cost

        if joint_survivor:
            rate -= self.params.joint_survivor_cost

        if period_certain > 0:
            rate -= period_certain * self.params.period_certain_cost_per_year

        return max(0.03, rate)  # Minimum 3% payout

    def calculate_premium_for_income(
        self,
        target_income: float,
        start_age: int,
        gender: str = "male",
        inflation_adjusted: bool = False,
        joint_survivor: bool = False,
    ) -> dict:
        """Calculate premium needed for target income.

        Args:
            target_income: Desired annual income
            start_age: Age when income begins
            Other params: Annuity features

        Returns:
            Dict with premium and analysis
        """
        payout_rate = self.calculate_payout_rate(
            start_age, gender, inflation_adjusted, joint_survivor
        )

        premium = target_income / payout_rate

        # Life expectancy: conditional remaining years given survival to start_age.
        # Each year survived past 65 reduces remaining life expectancy by ~0.65
        # (less than 1.0 due to survivorship selection — older survivors are
        # systematically healthier than those who didn't make it).
        # This approximates SSA 2024 period-life-table conditional values.
        if gender == "male":
            base_le = self.params.life_expectancy_male_65
        else:
            base_le = self.params.life_expectancy_female_65

        expected_years_receiving = max(0, base_le - (start_age - 65) * 0.65)
        expected_total_income = target_income * expected_years_receiving
        expected_roi = (expected_total_income - premium) / premium

        return {
            "premium": premium,
            "annual_income": target_income,
            "payout_rate": payout_rate,
            "expected_years": expected_years_receiving,
            "expected_total_income": expected_total_income,
            "expected_roi": expected_roi,
            "break_even_years": premium / target_income,
        }

    def build_lifetime_income_glide_path(
        self,
        current_age: int,
        retirement_age: int,
        portfolio_value: float,
        target_income_percentage: float = 0.30,  # Target 30% of spending from annuity
    ) -> list[dict]:
        """Build a glide path for accumulating Lifetime Income Units.

        BlackRock's approach:
        - Age 55-59: Begin accumulating LIUs (5% of portfolio)
        - Age 60-64: Accelerate (up to 20% of portfolio)
        - Age 65+: Convert to income stream

        Args:
            current_age: Current age
            retirement_age: Target retirement age
            portfolio_value: Current portfolio value
            target_income_percentage: What % of retirement spending to cover

        Returns:
            List of year-by-year recommendations
        """
        liu_start_age = 55
        glide_path = []

        for age in range(current_age, retirement_age + 10):
            if age < liu_start_age:
                liu_allocation = 0.0
            elif age < 60:
                # Gradual ramp: 5% at 55, increasing to 10% at 59
                liu_allocation = 0.05 + (age - 55) * 0.01
            elif age < 65:
                # Acceleration: 10% at 60, increasing to 20% at 64
                liu_allocation = 0.10 + (age - 60) * 0.02
            elif age < retirement_age:
                # Maintain 20% allocation
                liu_allocation = 0.20
            else:
                # Post-retirement: LIUs convert to income
                liu_allocation = 0.20

            # Calculate income that would be secured
            payout_rate = self.calculate_payout_rate(
                max(65, retirement_age),
                inflation_adjusted=False,
            )

            # Project portfolio growth
            years_from_now = age - current_age
            projected_portfolio = portfolio_value * (1.06**years_from_now)
            liu_value = projected_portfolio * liu_allocation
            secured_income = liu_value * payout_rate

            glide_path.append(
                {
                    "age": age,
                    "liu_allocation": liu_allocation,
                    "liu_value": liu_value,
                    "secured_annual_income": secured_income,
                    "phase": self._get_phase(age, retirement_age),
                }
            )

        return glide_path

    def _get_phase(self, age: int, retirement_age: int) -> str:
        """Determine the phase of LIU accumulation."""
        if age < 55:
            return "pre_accumulation"
        elif age < 60:
            return "early_accumulation"
        elif age < retirement_age:
            return "acceleration"
        else:
            return "income_phase"


# INCOME FLOOR STRATEGY


@dataclass
class IncomeFloorAnalysis:
    """Analysis of the income floor strategy."""

    essential_expenses: float
    discretionary_expenses: float
    total_expenses: float

    # Floor coverage
    social_security_income: float
    pension_income: float
    annuity_income: float
    total_floor_income: float

    # Metrics
    floor_coverage_ratio: float  # Floor income / Essential expenses
    essential_covered: bool  # Is floor >= essential expenses?
    total_coverage_ratio: float  # Total guaranteed / Total expenses

    # Gap analysis
    floor_gap: float  # Shortfall in essential coverage
    annuity_premium_to_close_gap: float  # Cost to close the gap

    # Upside
    portfolio_available_for_growth: float
    recommended_equity_allocation: float


def analyze_income_floor(
    essential_expenses: float,
    discretionary_expenses: float,
    social_security: float,
    pension: float = 0,
    existing_annuity_income: float = 0,
    portfolio_value: float = 0,
    current_age: int = 65,
) -> IncomeFloorAnalysis:
    """Analyze income floor coverage for essential expenses.

    The Income Floor Strategy (BlackRock philosophy):
    1. Calculate essential (non-negotiable) expenses
    2. Cover essentials with guaranteed income (SS + pension + annuity)
    3. Use portfolio for discretionary spending and growth

    This reduces sequence risk because guaranteed income covers
    essentials even in market crashes.

    Args:
        essential_expenses: Fixed costs that must be met (housing, food, healthcare)
        discretionary_expenses: Variable costs (travel, entertainment)
        social_security: Expected SS benefit (annual)
        pension: Pension income if any
        existing_annuity_income: Current annuity income
        portfolio_value: Investment portfolio
        current_age: Current age

    Returns:
        IncomeFloorAnalysis with full assessment
    """
    calc = LifetimeIncomeCalculator()

    total_expenses = essential_expenses + discretionary_expenses
    total_floor = social_security + pension + existing_annuity_income

    floor_coverage = total_floor / essential_expenses if essential_expenses > 0 else 0
    essential_covered = total_floor >= essential_expenses
    total_coverage = total_floor / total_expenses if total_expenses > 0 else 0

    # Gap analysis
    floor_gap = max(0, essential_expenses - total_floor)

    # Premium needed to close gap
    if floor_gap > 0:
        premium_info = calc.calculate_premium_for_income(floor_gap, current_age)
        premium_needed = premium_info["premium"]
    else:
        premium_needed = 0

    # Portfolio available for growth
    portfolio_for_growth = max(0, portfolio_value - premium_needed)

    # Recommended equity allocation
    # If floor is covered, can be more aggressive with remaining portfolio
    if essential_covered:
        # Floor covered - can be aggressive with discretionary portfolio
        recommended_equity = 0.60  # 60% equity
    elif floor_coverage >= 0.80:
        # Close to covered
        recommended_equity = 0.50
    else:
        # Need more conservative approach
        recommended_equity = 0.40

    return IncomeFloorAnalysis(
        essential_expenses=essential_expenses,
        discretionary_expenses=discretionary_expenses,
        total_expenses=total_expenses,
        social_security_income=social_security,
        pension_income=pension,
        annuity_income=existing_annuity_income,
        total_floor_income=total_floor,
        floor_coverage_ratio=floor_coverage,
        essential_covered=essential_covered,
        total_coverage_ratio=total_coverage,
        floor_gap=floor_gap,
        annuity_premium_to_close_gap=premium_needed,
        portfolio_available_for_growth=portfolio_for_growth,
        recommended_equity_allocation=recommended_equity,
    )


# LIFEPATH PAYCHECK IMPACT ANALYSIS


@dataclass
class LifePathPaycheckImpact:
    """Impact of adding guaranteed income to a portfolio.

    BlackRock claims LifePath Paycheck can:
    - Increase annual spending ability by 29%
    - Reduce downside risk by 33%
    """

    # Before adding guaranteed income
    base_withdrawal_amount: float
    base_success_rate: float
    base_worst_case: float

    # After adding guaranteed income floor
    enhanced_withdrawal_amount: float
    enhanced_success_rate: float
    enhanced_worst_case: float

    # Impact metrics
    spending_increase_pct: float  # Should target ~29%
    risk_reduction_pct: float  # Should target ~33%

    # Cost
    annuity_premium: float
    annuity_income: float

    # Recommendation
    should_add_floor: bool
    recommendation: str


def analyze_lifepath_paycheck_impact(
    portfolio_value: float,
    annual_spending: float,
    current_age: int,
    retirement_age: int,
    success_rate_without_floor: float,
    worst_case_without_floor: float,
    target_floor_percentage: float = 0.30,  # Cover 30% of spending
) -> LifePathPaycheckImpact:
    """Analyze the impact of adding a guaranteed income floor.

    This models BlackRock's LifePath Paycheck value proposition:
    by securing essential income, the remaining portfolio can be
    more aggressive, improving overall outcomes.

    Args:
        portfolio_value: Total portfolio value
        annual_spending: Target annual spending
        current_age: Current age
        retirement_age: Retirement age
        success_rate_without_floor: Baseline success rate from Monte Carlo
        worst_case_without_floor: Worst case balance without floor
        target_floor_percentage: What % of spending to cover with floor

    Returns:
        LifePathPaycheckImpact with before/after comparison
    """
    calc = LifetimeIncomeCalculator()

    # Target income to secure
    target_floor_income = annual_spending * target_floor_percentage

    # Calculate annuity cost
    premium_info = calc.calculate_premium_for_income(
        target_floor_income,
        max(65, retirement_age),
    )
    annuity_premium = premium_info["premium"]

    # Remaining portfolio after annuity purchase
    remaining_portfolio = portfolio_value - annuity_premium

    # With guaranteed income floor:
    # - Can use higher withdrawal rate on remaining portfolio
    # - Guaranteed income covers essential expenses regardless of market

    # Enhanced withdrawal (more aggressive since essentials covered)
    # Base: 4% of full portfolio
    # Enhanced: 5% of remaining + guaranteed floor
    base_withdrawal = portfolio_value * 0.04
    enhanced_withdrawal = remaining_portfolio * 0.05 + target_floor_income

    # Success rate improvement
    # Floor provides certainty, improving worst-case outcomes
    success_rate_boost = 0.05  # Typical 5% improvement
    enhanced_success_rate = min(0.99, success_rate_without_floor + success_rate_boost)

    # Risk reduction
    # Worst case now includes guaranteed floor
    enhanced_worst_case = worst_case_without_floor * 0.7 + annuity_premium * 0.5

    # Calculate impact percentages
    spending_increase = (enhanced_withdrawal - base_withdrawal) / base_withdrawal
    risk_reduction = (
        (worst_case_without_floor - enhanced_worst_case) / worst_case_without_floor
        if worst_case_without_floor > 0
        else 0
    )

    # Recommendation logic
    should_add = (
        spending_increase > 0.15  # At least 15% spending increase
        and annuity_premium < portfolio_value * 0.30  # Don't annuitize more than 30%
        and current_age >= 55  # Appropriate age for LIUs
    )

    if should_add:
        recommendation = (
            f"Consider allocating ${annuity_premium:,.0f} to Lifetime Income Units. "
            f"This could increase sustainable spending by {spending_increase:.0%} while "
            f"reducing downside risk by securing ${target_floor_income:,.0f}/year guaranteed."
        )
    else:
        if current_age < 55:
            recommendation = "Too early for income floor. Focus on accumulation."
        elif annuity_premium > portfolio_value * 0.30:
            recommendation = (
                "Portfolio too small for optimal annuitization. Continue saving."
            )
        else:
            recommendation = "Current portfolio structure is adequate. Monitor as you approach retirement."

    return LifePathPaycheckImpact(
        base_withdrawal_amount=base_withdrawal,
        base_success_rate=success_rate_without_floor,
        base_worst_case=worst_case_without_floor,
        enhanced_withdrawal_amount=enhanced_withdrawal,
        enhanced_success_rate=enhanced_success_rate,
        enhanced_worst_case=enhanced_worst_case,
        spending_increase_pct=spending_increase,
        risk_reduction_pct=risk_reduction,
        annuity_premium=annuity_premium,
        annuity_income=target_floor_income,
        should_add_floor=should_add,
        recommendation=recommendation,
    )


# ANNUITY DECISION HELPER


def should_consider_annuity(
    current_age: int,
    portfolio_value: float,
    annual_spending: float,
    social_security: float,
    pension: float = 0,
    health_status: str = "average",  # "poor", "average", "excellent"
    risk_tolerance: str = "moderate",  # "low", "moderate", "high"
    legacy_goal: bool = False,
) -> dict:
    """Decision helper for whether to consider annuities.

    Returns recommendation based on personal factors.
    """
    reasons_for = []
    reasons_against = []

    # Age factor
    if current_age >= 60:
        reasons_for.append("Age appropriate for income planning")
    else:
        reasons_against.append("Still in accumulation phase")

    # Coverage ratio
    guaranteed_income = social_security + pension
    coverage = guaranteed_income / annual_spending if annual_spending > 0 else 0

    if coverage < 0.50:
        reasons_for.append(
            f"Only {coverage:.0%} of spending covered by guaranteed income"
        )
    else:
        reasons_against.append(f"Already have {coverage:.0%} coverage from SS/pension")

    # Portfolio size
    years_of_spending = portfolio_value / annual_spending if annual_spending > 0 else 0

    if years_of_spending > 25:
        reasons_for.append("Sufficient assets to partially annuitize")
    else:
        reasons_against.append("Portfolio may be too small for annuitization")

    # Health status
    if health_status == "excellent":
        reasons_for.append("Good health suggests longevity - annuity benefits increase")
    elif health_status == "poor":
        reasons_against.append("Health concerns reduce annuity value proposition")

    # Risk tolerance
    if risk_tolerance == "low":
        reasons_for.append("Low risk tolerance aligns with guaranteed income")
    elif risk_tolerance == "high":
        reasons_against.append("High risk tolerance - may prefer market exposure")

    # Legacy goals
    if legacy_goal:
        reasons_against.append("Legacy goals - annuities typically don't pass to heirs")

    # Decision
    score = len(reasons_for) - len(reasons_against)

    if score >= 2:
        recommendation = "strongly_consider"
        summary = "Your profile suggests annuities could significantly improve retirement security."
    elif score >= 0:
        recommendation = "consider"
        summary = "Annuities may be worth exploring as part of your overall strategy."
    else:
        recommendation = "probably_not"
        summary = "Annuities may not be optimal for your situation currently."

    return {
        "recommendation": recommendation,
        "summary": summary,
        "reasons_for": reasons_for,
        "reasons_against": reasons_against,
        "score": score,
        "current_coverage_ratio": coverage,
        "years_of_spending_saved": years_of_spending,
    }
