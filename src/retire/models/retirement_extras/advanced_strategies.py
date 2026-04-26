"""Advanced retirement strategies: HSA, estate, Roth ladder, catch-up, and more."""

from __future__ import annotations

from dataclasses import dataclass, field

# 2024 contribution limits: (under_50_limit, over_50_limit)
CONTRIBUTION_LIMITS_2024: dict[str, tuple[int, int]] = {
    "traditional_401k": (23_000, 30_500),
    "roth_401k": (23_000, 30_500),
    "traditional_ira": (7_000, 8_000),
    "roth_ira": (7_000, 8_000),
    "hsa_individual": (4_150, 5_150),
    "hsa_family": (8_300, 9_300),
    "403b": (23_000, 30_500),
    "457b": (23_000, 30_500),
    "simple_ira": (16_000, 19_500),
}

# Roth conversion seasoning: 5 years before converted amounts can be withdrawn tax-free
ROTH_CONVERSION_SEASONING_YEARS: int = 5


@dataclass
class RothConversionLadder:
    """Result of Roth conversion ladder analysis."""

    how_it_works: list[str] = field(default_factory=list)
    total_conversions: float = 0.0
    conversion_schedule: list[dict] = field(default_factory=list)
    seasoning_years: int = ROTH_CONVERSION_SEASONING_YEARS
    tax_cost_estimate: float = 0.0
    breakeven_year: int = 0
    summary: str = ""


def calculate_roth_conversion_ladder(
    current_age: int,
    retirement_age: int,
    traditional_balance: float,
    roth_balance: float,
    annual_expenses: float = 60_000,
    target_annual_conversion: float | None = None,
    filing_status: str = "single",
    other_income: float = 0.0,
    expected_return: float = 0.07,
    traditional_balance_at_retirement: float | None = None,
    irmaa_aware: bool = True,
    conversion_window_years: int = 10,
    auto_calculate_amount: bool = True,
) -> RothConversionLadder:
    """Plan a Roth conversion ladder for early retirement access.

    A Roth conversion ladder converts Traditional IRA/401k money to Roth IRA
    each year. After the 5-year seasoning period, the converted principal
    can be withdrawn tax- and penalty-free at any age.

    Args:
        current_age: Current age.
        retirement_age: Target early retirement age.
        traditional_balance: Current Traditional IRA/401k balance.
        roth_balance: Current Roth IRA balance.
        annual_expenses: Annual spending need.
        target_annual_conversion: Manual conversion amount (or None for auto).
        filing_status: Tax filing status.
        other_income: Other taxable income during conversion years.
        expected_return: Expected annual return.
        traditional_balance_at_retirement: Projected trad balance at retirement.
        irmaa_aware: Whether to cap conversions below IRMAA thresholds.
        conversion_window_years: How many years to run the ladder.
        auto_calculate_amount: If True, auto-size conversions to fill bracket.
    """
    # Tax bracket thresholds (2024, simplified for conversion targeting)
    if filing_status.lower() == "married_filing_jointly":
        bracket_tops = [23_200, 94_300, 201_050, 383_900]
        standard_deduction = 29_200
        irmaa_threshold = 206_000
    else:
        bracket_tops = [11_600, 47_150, 100_525, 191_950]
        standard_deduction = 14_600
        irmaa_threshold = 103_000

    # Auto-calculate: fill up to the 22% bracket
    if auto_calculate_amount and target_annual_conversion is None:
        target_bracket = bracket_tops[2] if len(bracket_tops) > 2 else 100_000
        room = max(0, target_bracket - other_income - standard_deduction)
        if irmaa_aware:
            room = min(room, max(0, irmaa_threshold - other_income))
        target_annual_conversion = room

    if target_annual_conversion is None:
        target_annual_conversion = annual_expenses

    trad_bal = traditional_balance_at_retirement or traditional_balance
    roth_bal = roth_balance
    schedule = []
    total_converted = 0.0
    total_tax = 0.0

    for year in range(conversion_window_years):
        age = current_age + year
        if age < retirement_age - 5:
            # Only start ladder ~5 years before retirement for early access
            if retirement_age - current_age > 10:
                continue

        conversion = min(target_annual_conversion, trad_bal)
        if conversion <= 0:
            break

        # Estimate tax on conversion
        taxable_income = other_income + conversion
        # Simplified marginal rate estimate
        if taxable_income < bracket_tops[0] + standard_deduction:
            marginal_rate = 0.10
        elif taxable_income < bracket_tops[1] + standard_deduction:
            marginal_rate = 0.12
        elif taxable_income < bracket_tops[2] + standard_deduction:
            marginal_rate = 0.22
        else:
            marginal_rate = 0.24

        tax_cost = conversion * marginal_rate
        total_tax += tax_cost
        total_converted += conversion

        accessible_year = year + ROTH_CONVERSION_SEASONING_YEARS
        accessible_age = age + ROTH_CONVERSION_SEASONING_YEARS

        schedule.append(
            {
                "year": year + 1,
                "age": age,
                "conversion_amount": round(conversion, 2),
                "marginal_rate": marginal_rate,
                "tax_cost": round(tax_cost, 2),
                "accessible_year": accessible_year,
                "accessible_age": accessible_age,
                "cumulative_converted": round(total_converted, 2),
            }
        )

        trad_bal = max(0, trad_bal - conversion) * (1 + expected_return)
        roth_bal = (roth_bal + conversion) * (1 + expected_return)

    # Breakeven: when tax savings from lower future RMDs exceed conversion tax cost
    # Simplified: if future marginal rate > conversion rate, it's a win
    breakeven_year = current_age + ROTH_CONVERSION_SEASONING_YEARS + 2

    how_it_works = [
        "1. Convert a portion of Traditional IRA/401k to Roth IRA each year.",
        "2. Pay income tax on each conversion at current marginal rate.",
        f"3. After {ROTH_CONVERSION_SEASONING_YEARS} years, converted principal is accessible penalty-free.",
        "4. Repeat annually to create a 'ladder' of accessible funds.",
        "5. Meanwhile, existing Roth contributions are always accessible.",
    ]

    return RothConversionLadder(
        how_it_works=how_it_works,
        total_conversions=round(total_converted, 2),
        conversion_schedule=schedule,
        seasoning_years=ROTH_CONVERSION_SEASONING_YEARS,
        tax_cost_estimate=round(total_tax, 2),
        breakeven_year=breakeven_year,
        summary=(
            f"Convert ~${target_annual_conversion:,.0f}/yr for {len(schedule)} years. "
            f"Total: ${total_converted:,.0f}, est. tax: ${total_tax:,.0f}. "
            f"First conversion accessible at age {schedule[0]['accessible_age'] if schedule else 'N/A'}."
        ),
    )


def analyze_hsa_optimization(scenario) -> dict:
    """Analyze HSA optimization opportunities.

    HSA is the only triple-tax-advantaged account:
    - Tax-deductible contributions
    - Tax-free growth
    - Tax-free withdrawals for qualified medical expenses
    """
    current_age = getattr(getattr(scenario, "primary", None), "current_age", 45)
    is_married = getattr(scenario, "spouse", None) is not None

    limit_key = "hsa_family" if is_married else "hsa_individual"
    under_50, over_50 = CONTRIBUTION_LIMITS_2024.get(limit_key, (4_150, 5_150))
    max_contribution = over_50 if current_age >= 50 else under_50

    hsa_balance = getattr(scenario, "hsa_balance", 0)

    # Project HSA at age 65
    years_to_65 = max(0, 65 - current_age)
    projected = hsa_balance
    for _ in range(years_to_65):
        projected = (projected + max_contribution) * 1.07

    # Medicare Part B + D + supplemental estimate
    annual_medicare_costs = 8_000

    return {
        "current_hsa_balance": round(hsa_balance, 2),
        "annual_contribution_limit": max_contribution,
        "is_catch_up_eligible": current_age >= 55,
        "projected_balance_at_65": round(projected, 2),
        "years_of_medicare_costs_covered": round(projected / annual_medicare_costs, 1)
        if annual_medicare_costs > 0
        else 0,
        "strategy": "invest_and_defer",
        "recommendations": [
            f"Maximize HSA contributions (${max_contribution:,}/yr) if enrolled in HDHP.",
            "Pay current medical expenses out-of-pocket; let HSA grow tax-free.",
            "Keep receipts for future reimbursement at any time (no deadline).",
            "After 65, HSA funds can be used for any expense (taxed as income, no penalty).",
            f"Projected ${projected:,.0f} at 65 covers ~{projected / annual_medicare_costs:.0f} years of Medicare costs.",
        ],
    }


def analyze_emergency_fund(
    annual_expenses: float,
    months_of_coverage: int = 6,
    current_emergency_fund: float = 0.0,
) -> dict:
    """Analyze emergency fund adequacy."""
    monthly_expenses = annual_expenses / 12
    target = monthly_expenses * months_of_coverage
    shortfall = max(0, target - current_emergency_fund)
    months_covered = current_emergency_fund / monthly_expenses if monthly_expenses > 0 else 0

    status = (
        "adequate"
        if months_covered >= months_of_coverage
        else ("partial" if months_covered >= 3 else "critical")
    )

    return {
        "monthly_expenses": round(monthly_expenses, 2),
        "target_fund": round(target, 2),
        "current_fund": round(current_emergency_fund, 2),
        "shortfall": round(shortfall, 2),
        "months_covered": round(months_covered, 1),
        "target_months": months_of_coverage,
        "status": status,
        "recommendations": [
            f"Target: ${target:,.0f} ({months_of_coverage} months of expenses).",
        ]
        + (
            [f"Build ${shortfall:,.0f} more in high-yield savings."]
            if shortfall > 0
            else ["✅ Emergency fund is adequately funded."]
        ),
    }


def analyze_estate_planning(scenario) -> dict:
    """Basic estate planning analysis."""
    total = getattr(scenario, "net_worth", 0) or getattr(scenario, "total_balance", 0)
    is_married = getattr(scenario, "spouse", None) is not None

    # 2024 estate tax exemption
    exemption = 13_610_000 * (2 if is_married else 1)  # Portability for married
    taxable_estate = max(0, total - exemption)
    estate_tax = taxable_estate * 0.40  # Top federal rate

    accounts = getattr(scenario, "accounts", [])
    pretax_total = sum(
        getattr(a, "balance", 0)
        for a in accounts
        if "roth" not in str(getattr(a, "account_type", "")).lower()
        and "taxable" not in str(getattr(a, "account_type", "")).lower()
        and "hsa" not in str(getattr(a, "account_type", "")).lower()
    )
    roth_total = sum(
        getattr(a, "balance", 0)
        for a in accounts
        if "roth" in str(getattr(a, "account_type", "")).lower()
    )

    recommendations = [
        "Ensure beneficiary designations are up-to-date on all accounts.",
        "Consider a revocable living trust to avoid probate.",
    ]
    if pretax_total > roth_total * 2:
        recommendations.append(
            "Pre-tax accounts pass income tax burden to heirs. "
            "Consider Roth conversions to leave tax-free inheritance."
        )
    if total > exemption * 0.5:
        recommendations.append(
            "Consult estate planning attorney — estate may approach exemption limits."
        )
    if is_married:
        recommendations.append("Review spousal portability election for estate tax exemption.")

    return {
        "estimated_estate_value": round(total, 2),
        "federal_exemption": round(exemption, 2),
        "taxable_estate": round(taxable_estate, 2),
        "estimated_estate_tax": round(estate_tax, 2),
        "is_taxable": taxable_estate > 0,
        "pretax_ira_401k_total": round(pretax_total, 2),
        "roth_total": round(roth_total, 2),
        "recommendations": recommendations,
    }


def stress_test_inflation(
    scenario,
    inflation_scenarios: list[float] | None = None,
) -> dict:
    """Stress-test retirement plan under different inflation assumptions.

    Default scenarios: 2%, 3% (base), 5%, 7%, 10%.
    """
    if inflation_scenarios is None:
        inflation_scenarios = [0.02, 0.03, 0.05, 0.07, 0.10]

    annual_expenses = getattr(scenario, "annual_expenses", 60_000)
    total_balance = getattr(scenario, "total_balance", 500_000)
    expected_return = getattr(scenario, "expected_return", 0.07)
    retirement_age = getattr(getattr(scenario, "primary", None), "retirement_age", 65)
    life_expectancy = getattr(getattr(scenario, "primary", None), "life_expectancy", 90)
    retirement_years = max(1, life_expectancy - retirement_age)

    results = []
    for inflation in inflation_scenarios:
        real_return = expected_return - inflation
        # How many years does portfolio last?
        if real_return > 0 and annual_expenses > 0:
            ratio = total_balance * real_return / annual_expenses
            if ratio >= 1.0:
                years_funded = retirement_years + 10
            else:
                import math

                try:
                    years_funded = -math.log(1 - ratio) / math.log(1 + real_return)
                except (ValueError, ZeroDivisionError):
                    years_funded = total_balance / annual_expenses
        else:
            years_funded = total_balance / annual_expenses if annual_expenses > 0 else 99

        # Purchasing power after 20 years
        purchasing_power_20yr = 1.0 / (1 + inflation) ** 20

        results.append(
            {
                "inflation_rate": inflation,
                "real_return": round(real_return, 4),
                "years_funded": round(min(years_funded, 100), 1),
                "survives_retirement": years_funded >= retirement_years,
                "purchasing_power_20yr": round(purchasing_power_20yr, 3),
                "expenses_in_20yr": round(annual_expenses * (1 + inflation) ** 20, 2),
            }
        )

    return {
        "base_expenses": round(annual_expenses, 2),
        "total_balance": round(total_balance, 2),
        "scenarios": results,
        "worst_case": min(results, key=lambda r: r["years_funded"]) if results else None,
        "recommendation": (
            "Consider TIPS allocation and I-bonds for inflation protection."
            if any(not r["survives_retirement"] for r in results)
            else "Portfolio appears resilient across tested inflation scenarios."
        ),
    }


def analyze_debt_payoff(scenario) -> dict:
    """Analyze debt payoff strategy (avalanche vs snowball)."""
    debts = getattr(scenario, "debts", []) or []

    if not debts:
        return {
            "total_debt": 0,
            "debts": [],
            "avalanche_order": [],
            "snowball_order": [],
            "recommendations": ["✅ No outstanding debts."],
        }

    debt_list = []
    for d in debts:
        debt_list.append(
            {
                "name": getattr(d, "name", "Unknown"),
                "balance": getattr(d, "balance", 0),
                "interest_rate": getattr(d, "interest_rate", 0),
                "minimum_payment": getattr(d, "minimum_payment", 0),
            }
        )

    total_debt = sum(d["balance"] for d in debt_list)

    # Avalanche: highest interest rate first (mathematically optimal)
    avalanche = sorted(debt_list, key=lambda d: d["interest_rate"], reverse=True)
    # Snowball: smallest balance first (psychologically motivating)
    snowball = sorted(debt_list, key=lambda d: d["balance"])

    recommendations = []
    high_rate = [d for d in debt_list if d["interest_rate"] > 0.07]
    if high_rate:
        recommendations.append(
            f"Prioritize {len(high_rate)} high-interest debt(s) above 7% before maximizing retirement contributions."
        )
    if total_debt > getattr(scenario, "annual_expenses", 60_000) * 0.5:
        recommendations.append(
            "Debt exceeds 50% of annual expenses — consider aggressive payoff before retirement."
        )

    return {
        "total_debt": round(total_debt, 2),
        "debts": debt_list,
        "avalanche_order": [d["name"] for d in avalanche],
        "snowball_order": [d["name"] for d in snowball],
        "recommended_strategy": "avalanche" if high_rate else "snowball",
        "recommendations": recommendations,
    }


def analyze_catch_up_contributions(
    current_age: int,
    accounts: list,
    filing_status: str = "single",
) -> dict:
    """Analyze catch-up contribution eligibility and amounts.

    Age 50+: Catch-up contributions available for 401k, IRA, HSA.
    Age 60-63: SECURE 2.0 super catch-up for 401k ($11,250 for 2025+).
    """
    is_catch_up = current_age >= 50
    is_super_catch_up = 60 <= current_age <= 63

    opportunities = []
    total_additional = 0

    for a in accounts:
        atype = str(getattr(a, "account_type", "")).lower()
        current_contrib = getattr(a, "annual_contribution", 0)

        if "401k" in atype or "403b" in atype:
            base, catch_up_limit = CONTRIBUTION_LIMITS_2024.get(
                "traditional_401k", (23_000, 30_500)
            )
            if is_super_catch_up:
                max_limit = base + 11_250  # SECURE 2.0 super catch-up
            elif is_catch_up:
                max_limit = catch_up_limit
            else:
                max_limit = base
            room = max(0, max_limit - current_contrib)
            if room > 0:
                opportunities.append(
                    {
                        "account": getattr(a, "name", atype),
                        "current_contribution": current_contrib,
                        "maximum": max_limit,
                        "additional_room": room,
                        "catch_up_type": "super"
                        if is_super_catch_up
                        else ("standard" if is_catch_up else "none"),
                    }
                )
                total_additional += room

        elif "ira" in atype:
            base, catch_up_limit = CONTRIBUTION_LIMITS_2024.get("traditional_ira", (7_000, 8_000))
            max_limit = catch_up_limit if is_catch_up else base
            room = max(0, max_limit - current_contrib)
            if room > 0:
                opportunities.append(
                    {
                        "account": getattr(a, "name", atype),
                        "current_contribution": current_contrib,
                        "maximum": max_limit,
                        "additional_room": room,
                        "catch_up_type": "standard" if is_catch_up else "none",
                    }
                )
                total_additional += room

        elif "hsa" in atype:
            is_family = filing_status != "single"
            key = "hsa_family" if is_family else "hsa_individual"
            base, catch_up_limit = CONTRIBUTION_LIMITS_2024.get(key, (4_150, 5_150))
            max_limit = catch_up_limit if current_age >= 55 else base
            room = max(0, max_limit - current_contrib)
            if room > 0:
                opportunities.append(
                    {
                        "account": getattr(a, "name", atype),
                        "current_contribution": current_contrib,
                        "maximum": max_limit,
                        "additional_room": room,
                        "catch_up_type": "hsa_55+" if current_age >= 55 else "none",
                    }
                )
                total_additional += room

    return {
        "is_catch_up_eligible": is_catch_up,
        "is_super_catch_up_eligible": is_super_catch_up,
        "current_age": current_age,
        "opportunities": opportunities,
        "total_additional_room": round(total_additional, 2),
        "tax_savings_estimate": round(total_additional * 0.22, 2),  # 22% bracket estimate
        "recommendations": [
            f"💰 ${total_additional:,.0f} additional tax-advantaged space available."
        ]
        + (
            ["🔥 SECURE 2.0 super catch-up: Extra $11,250 for 401k/403b (ages 60-63)."]
            if is_super_catch_up
            else []
        )
        + (
            ["Maximize catch-up contributions to accelerate retirement savings."]
            if is_catch_up and total_additional > 0
            else []
        ),
    }
