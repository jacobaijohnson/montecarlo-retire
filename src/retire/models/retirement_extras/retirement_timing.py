"""Retirement timing analysis and target-based calculations."""

from __future__ import annotations

# Key age milestones in retirement planning
RULE_OF_55_AGE: int = 55  # Penalty-free 401k access if separated from service
PENALTY_FREE_AGE: int = 59  # 59½ — penalty-free IRA/401k withdrawals (int approx)
MEDICARE_AGE: int = 65  # Medicare eligibility
IRMAA_LOOKBACK_YEARS: int = 2  # MAGI lookback for Medicare premium surcharges


def analyze_retirement_timing(scenario) -> dict:
    """Analyze whether retirement at the target age is feasible.

    Evaluates:
    - Years of expenses covered by current savings
    - Gap years between retirement and SS/Medicare/penalty-free access
    - Income bridge requirements
    - Healthcare coverage gap

    Args:
        scenario: Scenario object with primary person, accounts, expenses.

    Returns:
        dict with feasibility assessment and milestones.
    """
    primary = scenario.primary
    current_age = getattr(primary, "current_age", 45)
    retirement_age = getattr(primary, "retirement_age", 65)
    life_expectancy = getattr(primary, "life_expectancy", 90)
    ss_claiming_age = getattr(primary, "ss_claiming_age", 67)

    total_balance = getattr(scenario, "total_balance", 0)
    annual_expenses = getattr(scenario, "annual_expenses", 60_000)
    expected_return = getattr(scenario, "expected_return", 0.07)
    inflation_rate = getattr(scenario, "inflation_rate", 0.03)
    annual_contribution = sum(
        getattr(a, "annual_contribution", 0) for a in getattr(scenario, "accounts", [])
    )

    years_to_retire = max(0, retirement_age - current_age)
    retirement_years = max(1, life_expectancy - retirement_age)

    # Project balance at retirement
    projected_balance = total_balance
    for _ in range(years_to_retire):
        projected_balance = (projected_balance + annual_contribution) * (1 + expected_return)

    # Simple drawdown check: how many years of expenses?
    real_return = expected_return - inflation_rate
    if real_return > 0:
        years_funded = _years_portfolio_lasts(projected_balance, annual_expenses, real_return)
    else:
        years_funded = projected_balance / annual_expenses if annual_expenses > 0 else 999

    # Gap analysis
    gaps = []
    if retirement_age < RULE_OF_55_AGE:
        gaps.append(
            {
                "gap": "Pre-55 Access",
                "years": RULE_OF_55_AGE - retirement_age,
                "note": "Need taxable or Roth contributions for bridge income.",
            }
        )
    if retirement_age < PENALTY_FREE_AGE:
        gaps.append(
            {
                "gap": "Pre-59½ Penalty",
                "years": PENALTY_FREE_AGE - retirement_age,
                "note": "IRA/401k withdrawals subject to 10% penalty (SEPP/72t exception available).",
            }
        )
    if retirement_age < MEDICARE_AGE:
        gaps.append(
            {
                "gap": "Healthcare Coverage",
                "years": MEDICARE_AGE - retirement_age,
                "note": "Need ACA marketplace, COBRA, or private insurance until Medicare.",
            }
        )
    if retirement_age < ss_claiming_age:
        gaps.append(
            {
                "gap": "Pre-Social Security",
                "years": ss_claiming_age - retirement_age,
                "note": "No SS income; portfolio must cover full expenses.",
            }
        )

    # Milestones timeline
    milestones = [
        {"age": retirement_age, "event": "🎯 Target Retirement"},
    ]
    if retirement_age <= RULE_OF_55_AGE:
        milestones.append({"age": RULE_OF_55_AGE, "event": "🔓 Rule of 55 Access"})
    milestones.extend(
        [
            {"age": PENALTY_FREE_AGE, "event": "🔓 Penalty-Free Withdrawals (59½)"},
            {"age": 62, "event": "📋 Earliest SS Claiming"},
            {"age": MEDICARE_AGE, "event": "🏥 Medicare Eligibility"},
            {"age": ss_claiming_age, "event": "💰 Planned SS Claiming"},
        ]
    )
    milestones.sort(key=lambda m: m["age"])

    feasible = years_funded >= retirement_years
    score = min(100, round(years_funded / retirement_years * 100))

    return {
        "feasible": feasible,
        "feasibility_score": score,
        "projected_balance_at_retirement": round(projected_balance, 2),
        "years_funded": round(years_funded, 1),
        "years_needed": retirement_years,
        "annual_expenses": round(annual_expenses, 2),
        "gaps": gaps,
        "milestones": milestones,
        "recommendations": _timing_recommendations(
            feasible,
            gaps,
            years_funded,
            retirement_years,
            current_age,
            retirement_age,
        ),
    }


def calculate_target_retirement(
    current_age: int,
    current_savings: float,
    annual_contribution: float,
    target_retirement_age: int,
    target_annual_expenses: float,
    expected_return: float = 0.07,
    inflation_rate: float = 0.03,
    ss_benefit_monthly: float = 0.0,
    ss_claiming_age: int = 67,
    life_expectancy: int = 90,
) -> dict:
    """Calculate whether target retirement age is achievable.

    Uses the 4% rule and projected balance to assess feasibility.

    Returns:
        dict with target analysis, required savings rate, and projected outcomes.
    """
    years_to_retire = max(0, target_retirement_age - current_age)
    retirement_years = max(1, life_expectancy - target_retirement_age)
    real_return = expected_return - inflation_rate

    # Project balance at retirement
    projected_balance = current_savings
    for _ in range(years_to_retire):
        projected_balance = (projected_balance + annual_contribution) * (1 + expected_return)

    # Target portfolio: 25x expenses (4% rule) adjusted for SS
    ss_annual = ss_benefit_monthly * 12 if ss_claiming_age <= target_retirement_age + 5 else 0
    net_expenses = max(0, target_annual_expenses - ss_annual)
    target_portfolio = net_expenses * 25  # 4% rule

    shortfall = max(0, target_portfolio - projected_balance)

    # Required additional monthly savings to close gap
    if years_to_retire > 0 and expected_return > 0:
        # Future value of annuity formula
        fv_factor = ((1 + expected_return) ** years_to_retire - 1) / expected_return
        additional_annual = shortfall / fv_factor if fv_factor > 0 else shortfall
        additional_monthly = additional_annual / 12
    else:
        additional_monthly = shortfall / 12

    achievable = projected_balance >= target_portfolio

    return {
        "achievable": achievable,
        "target_retirement_age": target_retirement_age,
        "years_to_retire": years_to_retire,
        "projected_balance": round(projected_balance, 2),
        "target_portfolio": round(target_portfolio, 2),
        "shortfall": round(shortfall, 2),
        "surplus": round(max(0, projected_balance - target_portfolio), 2),
        "additional_monthly_savings_needed": round(additional_monthly, 2),
        "safe_withdrawal_amount": round(projected_balance * 0.04, 2),
        "target_annual_expenses": round(target_annual_expenses, 2),
        "ss_offset": round(ss_annual, 2),
        "net_expenses_from_portfolio": round(net_expenses, 2),
    }


def _years_portfolio_lasts(balance: float, annual_withdrawal: float, real_return: float) -> float:
    """Estimate how many years a portfolio lasts with constant real withdrawals."""
    if annual_withdrawal <= 0:
        return 100.0
    if real_return <= 0:
        return balance / annual_withdrawal

    # Solve: balance = W * (1 - (1+r)^-n) / r  →  n = -log(1 - balance*r/W) / log(1+r)
    import math

    ratio = balance * real_return / annual_withdrawal
    if ratio >= 1.0:
        return 100.0  # Portfolio never depletes (interest covers withdrawals)
    try:
        n = -math.log(1 - ratio) / math.log(1 + real_return)
        return round(n, 1)
    except (ValueError, ZeroDivisionError):
        return balance / annual_withdrawal


def _timing_recommendations(
    feasible: bool,
    gaps: list[dict],
    years_funded: float,
    years_needed: int,
    current_age: int,
    retirement_age: int,
) -> list[str]:
    """Generate retirement timing recommendations."""
    recs = []
    if not feasible:
        shortfall_years = years_needed - years_funded
        recs.append(
            f"⚠️ Portfolio projected to last {years_funded:.0f} years but "
            f"{years_needed} needed — {shortfall_years:.0f}-year shortfall."
        )
        recs.append(
            "Consider: delaying retirement 2-3 years, reducing expenses, or increasing savings rate."
        )

    for gap in gaps:
        if gap["gap"] == "Healthcare Coverage":
            recs.append(
                f"🏥 Plan for {gap['years']} years of private/ACA healthcare (~$800-1,500/mo)."
            )
        elif gap["gap"] == "Pre-Social Security":
            recs.append(f"💰 Need portfolio to cover {gap['years']} years before SS income begins.")

    if retirement_age - current_age <= 5:
        recs.append("⏰ Less than 5 years to retirement — prioritize catch-up contributions.")

    if feasible:
        recs.append("✅ Target retirement age appears feasible based on current trajectory.")

    return recs
