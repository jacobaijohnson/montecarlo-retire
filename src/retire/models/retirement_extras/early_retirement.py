"""Early retirement roadmap and spouse mortality analysis."""

from __future__ import annotations

from dataclasses import dataclass, field

from retire.models.retirement_extras.retirement_timing import (
    MEDICARE_AGE,
    PENALTY_FREE_AGE,
    RULE_OF_55_AGE,
)


@dataclass
class EarlyRetirementRoadmap:
    """Result of early retirement feasibility analysis."""

    feasibility_score: float = 0.0
    milestones: dict = field(default_factory=dict)
    key_challenges: list[str] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)
    timeline_events: list[dict] = field(default_factory=list)
    annual_projections: list[dict] = field(default_factory=list)


def calculate_early_retirement_roadmap(
    retirement_age: float,
    current_age: int,
    life_expectancy: int,
    pretax_balance: float,
    roth_balance: float,
    taxable_balance: float,
    hsa_balance: float = 0.0,
    annual_expenses: float = 60_000,
    ss_benefit_monthly: float = 2_500,
    ss_claiming_age: int = 67,
    spouse_ss_benefit: float = 0.0,
    filing_status: str = "single",
    has_rule_of_55_access: bool = False,
    expected_return: float = 0.07,
    inflation_rate: float = 0.03,
    annual_contribution_until_retire: float = 0.0,
) -> EarlyRetirementRoadmap:
    """Generate an early retirement roadmap with phase-by-phase funding plan.

    Phases:
    1. Retirement → 59½: Taxable + Roth contributions (or Rule of 55 / SEPP)
    2. 59½ → 65: All accounts accessible; ACA healthcare
    3. 65 → SS claiming: Medicare; pre-SS income from portfolio
    4. SS claiming → end: SS supplements portfolio withdrawals
    """
    retire_age = int(retirement_age)
    years_to_retire = max(0, retire_age - current_age)
    total_balance = pretax_balance + roth_balance + taxable_balance + hsa_balance

    # Project balances to retirement date
    growth = (1 + expected_return) ** years_to_retire
    contribution_fv = 0.0
    if years_to_retire > 0 and expected_return > 0:
        contribution_fv = annual_contribution_until_retire * (
            ((1 + expected_return) ** years_to_retire - 1) / expected_return
        )

    projected_total = total_balance * growth + contribution_fv
    projected_pretax = pretax_balance * growth
    projected_roth = roth_balance * growth
    projected_taxable = taxable_balance * growth
    projected_hsa = hsa_balance * growth

    # Phase analysis
    phases = []
    challenges = []
    recommendations = []
    projections = []

    # Phase 1: Retirement → 59½
    if retire_age < PENALTY_FREE_AGE:
        phase1_years = PENALTY_FREE_AGE - retire_age
        phase1_expenses = annual_expenses * phase1_years
        accessible = projected_taxable + projected_roth * 0.3  # Only contributions, ~30% estimate

        if has_rule_of_55_access and retire_age >= RULE_OF_55_AGE:
            accessible += projected_pretax
            phases.append(
                {
                    "name": "Phase 1: Rule of 55 Access",
                    "ages": f"{retire_age}-{PENALTY_FREE_AGE}",
                    "years": phase1_years,
                    "funding": "401k (Rule of 55) + Taxable + Roth contributions",
                    "expenses": round(phase1_expenses, 2),
                    "accessible_balance": round(accessible, 2),
                    "funded": accessible >= phase1_expenses,
                }
            )
        else:
            phases.append(
                {
                    "name": "Phase 1: Pre-59½ Bridge",
                    "ages": f"{retire_age}-{PENALTY_FREE_AGE}",
                    "years": phase1_years,
                    "funding": "Taxable brokerage + Roth contributions + SEPP/72(t)",
                    "expenses": round(phase1_expenses, 2),
                    "accessible_balance": round(accessible, 2),
                    "funded": accessible >= phase1_expenses,
                }
            )
            if accessible < phase1_expenses:
                shortfall = phase1_expenses - accessible
                challenges.append(
                    f"${shortfall:,.0f} shortfall in pre-59½ phase. "
                    "Consider building taxable savings or setting up SEPP/72(t)."
                )

    # Phase 2: 59½ → 65 (pre-Medicare)
    if retire_age < MEDICARE_AGE:
        phase2_start = max(retire_age, PENALTY_FREE_AGE)
        phase2_years = MEDICARE_AGE - phase2_start
        if phase2_years > 0:
            healthcare_annual = 12_000  # ACA estimate
            phase2_expenses = (annual_expenses + healthcare_annual) * phase2_years
            phases.append(
                {
                    "name": "Phase 2: Pre-Medicare",
                    "ages": f"{phase2_start}-{MEDICARE_AGE}",
                    "years": phase2_years,
                    "funding": "All accounts + ACA marketplace healthcare",
                    "expenses": round(phase2_expenses, 2),
                    "healthcare_cost": round(healthcare_annual * phase2_years, 2),
                }
            )
            challenges.append(
                f"Healthcare coverage gap: ~${healthcare_annual:,}/yr for {phase2_years} years on ACA."
            )

    # Phase 3: 65 → SS claiming
    if ss_claiming_age > MEDICARE_AGE and retire_age < ss_claiming_age:
        phase3_start = max(retire_age, MEDICARE_AGE)
        phase3_years = ss_claiming_age - phase3_start
        if phase3_years > 0:
            phases.append(
                {
                    "name": "Phase 3: Medicare, Pre-SS",
                    "ages": f"{phase3_start}-{ss_claiming_age}",
                    "years": phase3_years,
                    "funding": "Portfolio withdrawals, Medicare healthcare",
                }
            )

    # Phase 4: SS claiming onward
    ss_annual = (ss_benefit_monthly + spouse_ss_benefit) * 12
    phases.append(
        {
            "name": "Phase 4: Social Security",
            "ages": f"{ss_claiming_age}+",
            "years": life_expectancy - ss_claiming_age,
            "funding": f"SS (${ss_annual:,.0f}/yr) + portfolio withdrawals",
            "ss_covers_pct": round(min(100, ss_annual / annual_expenses * 100), 1)
            if annual_expenses > 0
            else 0,
        }
    )

    # Timeline events
    timeline = [
        {"age": current_age, "event": "📍 Today", "type": "current"},
        {"age": retire_age, "event": "🎯 Early Retirement", "type": "retirement"},
    ]
    if retire_age <= RULE_OF_55_AGE and has_rule_of_55_access:
        timeline.append({"age": RULE_OF_55_AGE, "event": "🔓 Rule of 55", "type": "milestone"})
    timeline.extend(
        [
            {"age": PENALTY_FREE_AGE, "event": "🔓 59½ Penalty-Free", "type": "milestone"},
            {"age": 62, "event": "📋 SS Earliest Claiming", "type": "milestone"},
            {"age": MEDICARE_AGE, "event": "🏥 Medicare", "type": "milestone"},
            {"age": ss_claiming_age, "event": "💰 SS Claiming", "type": "income"},
        ]
    )
    timeline.sort(key=lambda t: t["age"])

    # Milestones dict
    milestones = {
        "retirement": retire_age,
        "rule_of_55": RULE_OF_55_AGE,
        "penalty_free": PENALTY_FREE_AGE,
        "earliest_ss": 62,
        "medicare": MEDICARE_AGE,
        "ss_claiming": ss_claiming_age,
        "life_expectancy": life_expectancy,
    }

    # Feasibility score (0-100)
    retirement_years = life_expectancy - retire_age
    real_return = expected_return - inflation_rate
    if real_return > 0 and annual_expenses > 0:
        import math

        ratio = projected_total * real_return / annual_expenses
        if ratio >= 1.0:
            years_funded = 100
        else:
            try:
                years_funded = -math.log(1 - ratio) / math.log(1 + real_return)
            except (ValueError, ZeroDivisionError):
                years_funded = projected_total / annual_expenses
    else:
        years_funded = projected_total / annual_expenses if annual_expenses > 0 else 100

    score = min(100, round(years_funded / max(1, retirement_years) * 100))

    # Recommendations
    if score < 70:
        recommendations.append(
            "⚠️ Early retirement at this age carries significant risk. Consider delaying 2-3 years."
        )
    if not has_rule_of_55_access and retire_age < PENALTY_FREE_AGE:
        recommendations.append(
            "Build taxable brokerage to at least 5 years of expenses for the pre-59½ bridge."
        )
    if retire_age < MEDICARE_AGE:
        recommendations.append(
            "Budget $800-1,500/month for ACA healthcare premiums in the pre-Medicare gap."
        )
    if projected_pretax / max(1, projected_total) > 0.6:
        recommendations.append(
            "Consider Roth conversions during gap years to reduce future RMD tax burden."
        )
    recommendations.append(
        "Maintain 1-2 years of expenses in cash/short-term bonds for sequence-of-returns protection."
    )

    return EarlyRetirementRoadmap(
        feasibility_score=score,
        milestones=milestones,
        key_challenges=challenges,
        recommendations=recommendations,
        timeline_events=timeline,
        annual_projections=projections,
    )
