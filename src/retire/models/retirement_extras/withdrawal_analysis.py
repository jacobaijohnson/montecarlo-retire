"""Withdrawal strategy analysis: RMD projections, bucket strategy, SEPP/72(t)."""

from __future__ import annotations

from dataclasses import dataclass, field

# SECURE 2.0 RMD start ages by birth year
_RMD_START_AGES: dict[str, int] = {
    "1950_and_before": 72,
    "1951_to_1959": 73,
    "1960_and_after": 75,
}


def get_rmd_start_age(birth_year: int) -> int:
    """Return the RMD start age based on birth year (SECURE 2.0 rules).

    - Born 1950 or earlier: age 72
    - Born 1951-1959: age 73
    - Born 1960 or later: age 75
    """
    if birth_year <= 1950:
        return 72
    elif birth_year <= 1959:
        return 73
    else:
        return 75


def analyze_rmd_projections(
    birth_year: int,
    pretax_balance: float,
    expected_return: float = 0.06,
    inflation_rate: float = 0.03,
    life_expectancy: int = 90,
) -> dict:
    """Project RMD amounts year-by-year from start age through life expectancy.

    Uses IRS Uniform Lifetime Table divisors.
    """
    # Subset of IRS Uniform Lifetime Table (age → divisor)
    uniform_table = {
        72: 27.4,
        73: 26.5,
        74: 25.5,
        75: 24.6,
        76: 23.7,
        77: 22.9,
        78: 22.0,
        79: 21.1,
        80: 20.2,
        81: 19.4,
        82: 18.5,
        83: 17.7,
        84: 16.8,
        85: 16.0,
        86: 15.2,
        87: 14.4,
        88: 13.7,
        89: 12.9,
        90: 12.2,
        91: 11.5,
        92: 10.8,
        93: 10.1,
        94: 9.5,
        95: 8.9,
        96: 8.4,
        97: 7.8,
        98: 7.3,
        99: 6.8,
        100: 6.4,
    }

    start_age = get_rmd_start_age(birth_year)
    balance = pretax_balance
    projections = []
    total_rmds = 0.0

    for age in range(start_age, max(life_expectancy + 1, start_age + 1)):
        divisor = uniform_table.get(age, max(6.4, 27.4 - (age - 72) * 0.5))
        rmd = balance / divisor if divisor > 0 else 0
        years_from_start = age - start_age
        rmd_real = rmd / (1 + inflation_rate) ** years_from_start

        projections.append(
            {
                "age": age,
                "balance": round(balance, 2),
                "divisor": round(divisor, 1),
                "rmd": round(rmd, 2),
                "rmd_real": round(rmd_real, 2),
                "rmd_rate": round(rmd / balance * 100, 2) if balance > 0 else 0,
            }
        )

        total_rmds += rmd
        balance = max(0, balance - rmd) * (1 + expected_return)

    return {
        "start_age": start_age,
        "birth_year": birth_year,
        "initial_balance": round(pretax_balance, 2),
        "total_lifetime_rmds": round(total_rmds, 2),
        "projections": projections,
        "peak_rmd": max((p["rmd"] for p in projections), default=0),
        "peak_rmd_age": max(projections, key=lambda p: p["rmd"])["age"]
        if projections
        else start_age,
    }


@dataclass
class BucketStrategyAnalysis:
    """Result of bucket (time-segmented) withdrawal analysis."""

    buckets: list[dict] = field(default_factory=list)
    shortfall: float = 0.0
    recommendations: list[str] = field(default_factory=list)
    total_allocated: float = 0.0


def analyze_bucket_strategy(
    total_portfolio: float,
    annual_expenses: float,
    current_age: int,
    retirement_age: int,
    cash_balance: float = 0.0,
    bond_balance: float = 0.0,
    stock_balance: float = 0.0,
) -> BucketStrategyAnalysis:
    """Analyze a three-bucket withdrawal strategy.

    Bucket 1 (Cash/MM): 1-2 years expenses — immediate needs, no market risk
    Bucket 2 (Bonds): 3-7 years expenses — medium-term, low volatility
    Bucket 3 (Stocks): Remainder — long-term growth

    Args:
        total_portfolio: Total investable assets.
        annual_expenses: Annual spending need.
        current_age: Current age.
        retirement_age: Target retirement age.
        cash_balance: Current cash/money market.
        bond_balance: Current bond allocation.
        stock_balance: Current stock allocation.
    """
    # Target allocations
    bucket1_target = annual_expenses * 2  # 2 years cash
    bucket2_target = annual_expenses * 5  # 5 years bonds
    bucket3_target = max(0, total_portfolio - bucket1_target - bucket2_target)

    buckets = [
        {
            "name": "Bucket 1: Cash Reserve",
            "purpose": "1-2 years of living expenses in cash/money market",
            "target_balance": round(bucket1_target, 2),
            "current_balance": round(cash_balance, 2),
            "is_funded": cash_balance >= bucket1_target * 0.90,
            "shortfall": round(max(0, bucket1_target - cash_balance), 2),
            "years_covered": round(cash_balance / annual_expenses, 1) if annual_expenses > 0 else 0,
        },
        {
            "name": "Bucket 2: Income Reserve",
            "purpose": "3-7 years in bonds/fixed income for stability",
            "target_balance": round(bucket2_target, 2),
            "current_balance": round(bond_balance, 2),
            "is_funded": bond_balance >= bucket2_target * 0.90,
            "shortfall": round(max(0, bucket2_target - bond_balance), 2),
            "years_covered": round(bond_balance / annual_expenses, 1) if annual_expenses > 0 else 0,
        },
        {
            "name": "Bucket 3: Growth",
            "purpose": "Long-term growth in equities (7+ year horizon)",
            "target_balance": round(bucket3_target, 2),
            "current_balance": round(stock_balance, 2),
            "is_funded": True,  # Remainder goes to growth
            "shortfall": 0.0,
            "years_covered": round(stock_balance / annual_expenses, 1)
            if annual_expenses > 0
            else 0,
        },
    ]

    total_shortfall = sum(b["shortfall"] for b in buckets)
    total_allocated = sum(b["current_balance"] for b in buckets)

    recommendations = []
    if cash_balance < bucket1_target * 0.5:
        recommendations.append(
            f"⚠️ Cash reserve is below 50% of target. Move ${bucket1_target - cash_balance:,.0f} to cash/MM."
        )
    if bond_balance < bucket2_target * 0.5:
        recommendations.append(
            "Consider rebalancing from equities to bonds to build your income reserve bucket."
        )
    if stock_balance > total_portfolio * 0.80:
        recommendations.append(
            "Portfolio is >80% equities — high sequence-of-returns risk near retirement."
        )
    if total_shortfall == 0:
        recommendations.append("✅ All buckets are adequately funded.")

    years_until_retire = max(0, retirement_age - current_age)
    if years_until_retire > 5:
        recommendations.append(
            f"With {years_until_retire} years to retirement, gradual rebalancing into buckets is recommended."
        )

    return BucketStrategyAnalysis(
        buckets=buckets,
        shortfall=round(total_shortfall, 2),
        recommendations=recommendations,
        total_allocated=round(total_allocated, 2),
    )


@dataclass
class SEPP72tAnalysis:
    """Result of SEPP/72(t) substantially equal periodic payment analysis."""

    years_to_59_5: float = 0.0
    calculations: list[dict] = field(default_factory=list)
    recommended_method: str = ""
    recommended_amount: float = 0.0
    risks: list[str] = field(default_factory=list)


def calculate_sepp_72t(
    current_age: float,
    ira_balance: float,
    interest_rate: float = 0.05,
) -> SEPP72tAnalysis:
    """Calculate SEPP/72(t) distributions for penalty-free early IRA access.

    Three IRS-approved methods:
    1. Required Minimum Distribution (simplest, lowest amount)
    2. Fixed Amortization (middle amount, most common)
    3. Fixed Annuitization (highest amount)

    Args:
        current_age: Current age (can be fractional, e.g. 52.5).
        ira_balance: IRA balance to apply SEPP against.
        interest_rate: Reasonable interest rate (≤120% of mid-term AFR).
    """
    age = int(current_age)
    years_to_59_5 = max(0, 59.5 - current_age)
    # SEPP must continue for the longer of 5 years or until 59½
    sepp_duration = max(5, years_to_59_5)

    # Life expectancy factor (simplified from IRS Single Life Table)
    _life_table = {
        40: 43.6,
        45: 38.8,
        50: 34.2,
        52: 32.3,
        55: 29.6,
        57: 27.9,
        58: 27.0,
        59: 26.1,
        60: 25.2,
    }
    le_factor = _life_table.get(age, max(20.0, 50.0 - (age - 40) * 0.6))

    calculations = []

    # Method 1: RMD (balance / life expectancy factor)
    rmd_annual = ira_balance / le_factor if le_factor > 0 else 0
    calculations.append(
        {
            "method": "Required Minimum Distribution",
            "annual_distribution": round(rmd_annual, 2),
            "monthly_distribution": round(rmd_annual / 12, 2),
            "total_distributions": round(rmd_annual * sepp_duration, 2),
            "recalculated_annually": True,
            "notes": "Simplest method. Amount changes annually based on balance and life expectancy.",
        }
    )

    # Method 2: Fixed Amortization
    if interest_rate > 0:
        r = interest_rate
        n = le_factor
        # Amortization: P * r / (1 - (1+r)^-n)
        amort_annual = ira_balance * r / (1 - (1 + r) ** (-n))
    else:
        amort_annual = ira_balance / le_factor
    calculations.append(
        {
            "method": "Fixed Amortization",
            "annual_distribution": round(amort_annual, 2),
            "monthly_distribution": round(amort_annual / 12, 2),
            "total_distributions": round(amort_annual * sepp_duration, 2),
            "recalculated_annually": False,
            "notes": "Fixed amount based on life expectancy and interest rate. Most commonly used.",
        }
    )

    # Method 3: Fixed Annuitization
    # Uses annuity factor from IRS mortality table (simplified)
    annuity_factor = le_factor * 0.95  # slightly lower factor = higher payment
    annuit_annual = ira_balance / annuity_factor if annuity_factor > 0 else 0
    calculations.append(
        {
            "method": "Fixed Annuitization",
            "annual_distribution": round(annuit_annual, 2),
            "monthly_distribution": round(annuit_annual / 12, 2),
            "total_distributions": round(annuit_annual * sepp_duration, 2),
            "recalculated_annually": False,
            "notes": "Highest distribution. Uses IRS annuity factor.",
        }
    )

    # Recommend the middle method (amortization) as it's most commonly used
    recommended = "Fixed Amortization"
    recommended_amount = amort_annual

    risks = [
        f"Must continue distributions for {sepp_duration:.1f} years (longer of 5 years or until 59½).",
        "ANY modification triggers 10% penalty on ALL prior distributions retroactively.",
        "Cannot add to or roll over into the SEPP IRA during the distribution period.",
        "Consider using only a portion of IRA assets — split IRA before starting SEPP.",
        f"At {interest_rate:.1%} rate, annual withdrawal is {amort_annual / ira_balance:.1%} of balance.",
    ]

    return SEPP72tAnalysis(
        years_to_59_5=round(years_to_59_5, 1),
        calculations=calculations,
        recommended_method=recommended,
        recommended_amount=round(recommended_amount, 2),
        risks=risks,
    )
