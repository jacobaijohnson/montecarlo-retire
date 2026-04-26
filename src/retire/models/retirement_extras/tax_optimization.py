"""State tax comparison, asset location, and IRMAA withdrawal optimization."""

from __future__ import annotations

from dataclasses import dataclass, field

# States with no personal income tax
NO_INCOME_TAX_STATES: set[str] = {
    "AK",
    "FL",
    "NV",
    "NH",
    "SD",
    "TN",
    "TX",
    "WA",
    "WY",
}

# States that do not tax Social Security benefits
NO_SS_TAX_STATES: set[str] = {
    "AK",
    "AL",
    "AR",
    "AZ",
    "CA",
    "DE",
    "FL",
    "GA",
    "HI",
    "IA",
    "ID",
    "IL",
    "IN",
    "KY",
    "LA",
    "MA",
    "MD",
    "ME",
    "MI",
    "MS",
    "NC",
    "NH",
    "NJ",
    "NV",
    "NY",
    "OH",
    "OK",
    "OR",
    "PA",
    "SC",
    "SD",
    "TN",
    "TX",
    "VA",
    "WA",
    "WI",
    "WV",
    "WY",
}

# 2024 IRMAA surcharges (monthly Part B add-on) by MAGI threshold
# Source: CMS Medicare Part B/D IRMAA tables for 2024
# Format: (magi_threshold, monthly_surcharge)
IRMAA_THRESHOLDS_SINGLE: list[tuple[float, float]] = [
    (103_000, 244.60 - 174.70),  # Tier 1: $69.90/mo
    (129_000, 349.40 - 174.70),  # Tier 2: $174.70/mo
    (161_000, 454.20 - 174.70),  # Tier 3: $279.50/mo
    (193_000, 559.00 - 174.70),  # Tier 4: $384.30/mo
    (500_000, 594.00 - 174.70),  # Tier 5: $419.30/mo
]

IRMAA_THRESHOLDS_MFJ: list[tuple[float, float]] = [
    (206_000, 244.60 - 174.70),  # Tier 1: $69.90/mo
    (258_000, 349.40 - 174.70),  # Tier 2: $174.70/mo
    (322_000, 454.20 - 174.70),  # Tier 3: $279.50/mo
    (386_000, 559.00 - 174.70),  # Tier 4: $384.30/mo
    (750_000, 594.00 - 174.70),  # Tier 5: $419.30/mo
]

# ACA premium subsidy cliffs (% of FPL above which subsidies phase out)
ACA_SUBSIDY_CLIFF_SINGLE: dict[str, float] = {
    "full_subsidy_fpl_pct": 1.50,
    "reduced_subsidy_fpl_pct": 4.00,
    "fpl_2024": 15_060,
    "per_person_add": 5_380,
}

ACA_SUBSIDY_CLIFF_COUPLE: dict[str, float] = {
    "full_subsidy_fpl_pct": 1.50,
    "reduced_subsidy_fpl_pct": 4.00,
    "fpl_2024": 20_440,
    "per_person_add": 5_380,
}

# Approximate flat state income tax rates for comparison
_STATE_TAX_RATES: dict[str, float] = {
    "AL": 0.050,
    "AZ": 0.025,
    "AR": 0.044,
    "CA": 0.093,
    "CO": 0.044,
    "CT": 0.065,
    "DE": 0.066,
    "GA": 0.055,
    "HI": 0.090,
    "ID": 0.058,
    "IL": 0.049,
    "IN": 0.031,
    "IA": 0.060,
    "KS": 0.057,
    "KY": 0.040,
    "LA": 0.042,
    "ME": 0.071,
    "MD": 0.058,
    "MA": 0.050,
    "MI": 0.042,
    "MN": 0.098,
    "MS": 0.050,
    "MO": 0.048,
    "MT": 0.068,
    "NE": 0.064,
    "NJ": 0.108,
    "NM": 0.059,
    "NY": 0.109,
    "NC": 0.046,
    "ND": 0.029,
    "OH": 0.040,
    "OK": 0.048,
    "OR": 0.099,
    "PA": 0.031,
    "RI": 0.059,
    "SC": 0.064,
    "UT": 0.047,
    "VT": 0.086,
    "VA": 0.058,
    "WI": 0.076,
    "WV": 0.065,
    "DC": 0.095,
}


@dataclass
class StateTaxComparison:
    """Compare state income tax burden between two states."""

    current_state: str
    target_state: str
    annual_retirement_income: float = 0.0
    ss_income: float = 0.0
    pension_income: float = 0.0

    @property
    def current_state_tax(self) -> float:
        rate = _STATE_TAX_RATES.get(self.current_state, 0.0)
        taxable = self.annual_retirement_income
        if self.current_state not in NO_SS_TAX_STATES:
            taxable += self.ss_income * 0.85  # up to 85% taxable
        taxable += self.pension_income
        return round(taxable * rate, 2)

    @property
    def target_state_tax(self) -> float:
        rate = _STATE_TAX_RATES.get(self.target_state, 0.0)
        taxable = self.annual_retirement_income
        if self.target_state not in NO_SS_TAX_STATES:
            taxable += self.ss_income * 0.85
        taxable += self.pension_income
        return round(taxable * rate, 2)

    def calculate_savings(self) -> float:
        """Annual tax savings from relocating current_state → target_state."""
        return round(self.current_state_tax - self.target_state_tax, 2)


def analyze_asset_location(accounts: list) -> dict:
    """Analyze asset location across account types and recommend placement.

    Tax-efficient asset location places:
    - High-growth / tax-inefficient assets in tax-deferred accounts
    - Tax-efficient / low-turnover assets in taxable accounts
    - Highest-growth assets in Roth (tax-free growth)

    Args:
        accounts: List of Account objects with account_type and balance.

    Returns:
        dict with allocation percentages and recommendations.
    """
    total = sum(getattr(a, "balance", 0) for a in accounts)
    if total == 0:
        return {"tax_deferred_pct": 0, "tax_free_pct": 0, "taxable_pct": 0, "recommendations": []}

    pre_tax = 0.0
    tax_free = 0.0
    taxable = 0.0

    for a in accounts:
        bal = getattr(a, "balance", 0)
        atype = str(getattr(a, "account_type", "")).lower()
        if "roth" in atype or "hsa" in atype:
            tax_free += bal
        elif "taxable" in atype or "brokerage" in atype:
            taxable += bal
        else:
            pre_tax += bal

    recommendations = []

    if pre_tax / total > 0.70:
        recommendations.append(
            {
                "rationale": "Over 70% in tax-deferred accounts creates large future RMDs.",
                "action": "Consider Roth conversions in low-income years to diversify tax treatment.",
                "tax_savings_estimate": round(pre_tax * 0.005, 2),
            }
        )

    if taxable / total > 0.40:
        recommendations.append(
            {
                "rationale": "Large taxable allocation generates annual capital gains drag.",
                "action": "Hold tax-efficient index funds in taxable; bonds in tax-deferred.",
                "tax_savings_estimate": round(taxable * 0.003, 2),
            }
        )

    if tax_free / total < 0.15:
        recommendations.append(
            {
                "rationale": "Low Roth/HSA balance limits tax-free income flexibility in retirement.",
                "action": "Maximize Roth IRA and HSA contributions; consider Roth 401k.",
                "tax_savings_estimate": round(total * 0.002, 2),
            }
        )

    for a in accounts:
        atype = str(getattr(a, "account_type", "")).lower()
        expense_ratio = getattr(a, "expense_ratio", 0.0) or 0.0
        if expense_ratio > 0.005:
            recommendations.append(
                {
                    "account_name": getattr(a, "name", "Unknown"),
                    "rationale": f"Expense ratio of {expense_ratio:.2%} is above 0.50% threshold.",
                    "action": "Switch to low-cost index fund alternatives.",
                    "tax_savings_estimate": round(
                        getattr(a, "balance", 0) * (expense_ratio - 0.0004), 2
                    ),
                }
            )

    return {
        "tax_deferred_pct": round(pre_tax / total * 100, 1),
        "tax_free_pct": round(tax_free / total * 100, 1),
        "taxable_pct": round(taxable / total * 100, 1),
        "total_balance": round(total, 2),
        "recommendations": recommendations,
    }


def _get_irmaa_surcharge(magi: float, filing_status: str) -> float:
    """Return annual IRMAA surcharge for given MAGI."""
    thresholds = (
        IRMAA_THRESHOLDS_MFJ
        if filing_status.lower() == "married_filing_jointly"
        else IRMAA_THRESHOLDS_SINGLE
    )
    surcharge = 0.0
    for threshold, monthly in thresholds:
        if magi > threshold:
            surcharge = monthly * 12
        else:
            break
    return surcharge


@dataclass
class IRMAAWithdrawalOptimization:
    """Result of IRMAA-aware withdrawal optimization."""

    total_irmaa_saved: float = 0.0
    total_aca_subsidies: float = 0.0
    recommended_withdrawals: list[dict] = field(default_factory=list)
    summary: str = ""


def optimize_withdrawals_for_irmaa(
    current_age: int,
    retirement_age: int,
    life_expectancy: int,
    pretax_balance: float,
    roth_balance: float,
    taxable_balance: float,
    hsa_balance: float = 0.0,
    annual_expenses: float = 60_000,
    ss_benefit_monthly: float = 2_500,
    ss_claiming_age: int = 67,
    filing_status: str = "single",
    spouse_ss_benefit: float = 0.0,
    expected_return: float = 0.07,
    inflation_rate: float = 0.03,
) -> IRMAAWithdrawalOptimization:
    """Optimize withdrawal sequencing to minimize IRMAA surcharges.

    Strategy: In years between retirement and SS claiming, draw from Roth/taxable
    to keep MAGI below IRMAA thresholds. Convert pre-tax to Roth during low-income
    gap years to reduce future RMD-driven IRMAA exposure.
    """
    thresholds = (
        IRMAA_THRESHOLDS_MFJ
        if filing_status.lower() == "married_filing_jointly"
        else IRMAA_THRESHOLDS_SINGLE
    )
    first_threshold = thresholds[0][0] if thresholds else 103_000

    withdrawals = []
    total_irmaa_saved = 0.0
    total_aca = 0.0

    pretax = pretax_balance
    roth = roth_balance
    taxable_bal = taxable_balance

    for age in range(retirement_age, min(life_expectancy + 1, retirement_age + 30)):
        year_expenses = annual_expenses * (1 + inflation_rate) ** (age - retirement_age)

        # SS income
        ss_annual = 0.0
        if age >= ss_claiming_age:
            ss_annual = (ss_benefit_monthly + spouse_ss_benefit) * 12

        # Target MAGI just below first IRMAA threshold
        magi_target = first_threshold * 0.95
        pretax_room = max(0, magi_target - ss_annual * 0.85)

        # Withdrawal plan for this year
        pretax_withdrawal = min(pretax_room, max(0, year_expenses - ss_annual))
        remaining_need = max(0, year_expenses - ss_annual - pretax_withdrawal)

        roth_withdrawal = min(roth, remaining_need)
        remaining_need -= roth_withdrawal

        taxable_withdrawal = min(taxable_bal, remaining_need)
        remaining_need -= taxable_withdrawal

        # If still short, pull more pre-tax (IRMAA hit unavoidable)
        if remaining_need > 0:
            pretax_withdrawal += remaining_need

        # Naive IRMAA estimate
        actual_magi = ss_annual * 0.85 + pretax_withdrawal
        irmaa_cost = _get_irmaa_surcharge(actual_magi, filing_status)
        irmaa_if_all_pretax = _get_irmaa_surcharge(ss_annual * 0.85 + year_expenses, filing_status)
        irmaa_saved = max(0, irmaa_if_all_pretax - irmaa_cost)
        total_irmaa_saved += irmaa_saved

        # ACA subsidy estimate (pre-Medicare)
        aca_subsidy = 0.0
        if age < 65 and actual_magi < first_threshold:
            aca_subsidy = max(0, 6_000 - actual_magi * 0.02)  # simplified
            total_aca += aca_subsidy

        # Grow balances
        pretax = max(0, pretax - pretax_withdrawal) * (1 + expected_return)
        roth = max(0, roth - roth_withdrawal) * (1 + expected_return)
        taxable_bal = max(0, taxable_bal - taxable_withdrawal) * (1 + expected_return)

        withdrawals.append(
            {
                "age": age,
                "pretax_withdrawal": round(pretax_withdrawal, 2),
                "roth_withdrawal": round(roth_withdrawal, 2),
                "taxable_withdrawal": round(taxable_withdrawal, 2),
                "ss_income": round(ss_annual, 2),
                "estimated_magi": round(actual_magi, 2),
                "irmaa_surcharge": round(irmaa_cost, 2),
                "irmaa_saved": round(irmaa_saved, 2),
                "aca_subsidy": round(aca_subsidy, 2),
            }
        )

    return IRMAAWithdrawalOptimization(
        total_irmaa_saved=round(total_irmaa_saved, 2),
        total_aca_subsidies=round(total_aca, 2),
        recommended_withdrawals=withdrawals,
        summary=(
            f"Optimized withdrawals to stay below ${first_threshold:,.0f} IRMAA threshold. "
            f"Estimated IRMAA savings: ${total_irmaa_saved:,.0f} over {len(withdrawals)} years."
        ),
    )


def analyze_tax_brackets(
    income: float,
    filing_status: str = "single",
    year_offset: int = 0,
    inflation_rate: float = 0.03,
) -> dict:
    """Analyze which federal tax brackets apply to a given income level.

    Returns bracket breakdown with marginal and effective rates.
    """
    if filing_status.lower() == "married_filing_jointly":
        brackets = [
            (0, 23_200, 0.10),
            (23_200, 94_300, 0.12),
            (94_300, 201_050, 0.22),
            (201_050, 383_900, 0.24),
            (383_900, 487_450, 0.32),
            (487_450, 731_200, 0.35),
            (731_200, float("inf"), 0.37),
        ]
        standard_deduction = 29_200
    else:
        brackets = [
            (0, 11_600, 0.10),
            (11_600, 47_150, 0.12),
            (47_150, 100_525, 0.22),
            (100_525, 191_950, 0.24),
            (191_950, 243_725, 0.32),
            (243_725, 609_350, 0.35),
            (609_350, float("inf"), 0.37),
        ]
        standard_deduction = 14_600

    # Inflation-adjust brackets
    factor = (1 + inflation_rate) ** year_offset
    adjusted_brackets = [(lo * factor, hi * factor, rate) for lo, hi, rate in brackets]
    adjusted_deduction = standard_deduction * factor

    taxable_income = max(0, income - adjusted_deduction)
    total_tax = 0.0
    bracket_breakdown = []

    for lo, hi, rate in adjusted_brackets:
        if taxable_income <= 0:
            break
        bracket_income = min(taxable_income, hi - lo)
        if bracket_income <= 0:
            continue
        tax_in_bracket = bracket_income * rate
        total_tax += tax_in_bracket
        bracket_breakdown.append(
            {
                "bracket_low": round(lo, 0),
                "bracket_high": round(hi, 0) if hi < 1e10 else "∞",
                "rate": rate,
                "income_in_bracket": round(bracket_income, 2),
                "tax_in_bracket": round(tax_in_bracket, 2),
            }
        )
        taxable_income -= bracket_income

    effective_rate = total_tax / income if income > 0 else 0
    marginal_rate = bracket_breakdown[-1]["rate"] if bracket_breakdown else 0.10

    return {
        "gross_income": round(income, 2),
        "standard_deduction": round(adjusted_deduction, 2),
        "taxable_income": round(max(0, income - adjusted_deduction), 2),
        "total_federal_tax": round(total_tax, 2),
        "effective_rate": round(effective_rate, 4),
        "marginal_rate": marginal_rate,
        "brackets": bracket_breakdown,
        "room_in_current_bracket": round(
            (bracket_breakdown[-1]["bracket_high"] - bracket_breakdown[-1]["income_in_bracket"])
            if bracket_breakdown and isinstance(bracket_breakdown[-1]["bracket_high"], (int, float))
            else 0,
            2,
        ),
    }


def analyze_spouse_mortality(
    scenario,
    event_age: int,
) -> dict:
    """Analyze financial impact if a spouse passes at a given age.

    Covers: filing status change, SS survivor benefits, expense reduction,
    and account consolidation.
    """
    if not hasattr(scenario, "spouse") or scenario.spouse is None:
        return {"error": "No spouse in scenario"}

    primary = scenario.primary
    spouse = scenario.spouse

    # Filing status change: MFJ → Single (2 years of qualifying widow(er) first)
    current_expenses = getattr(scenario, "annual_expenses", 60_000)
    reduced_expenses = current_expenses * 0.70  # ~30% reduction for single household

    # SS survivor benefit: larger of own or deceased spouse's benefit
    primary_ss = getattr(primary, "estimated_ss_benefit", 0) or 0
    spouse_ss = getattr(spouse, "estimated_ss_benefit", 0) or 0
    survivor_benefit = max(primary_ss, spouse_ss)
    ss_change = survivor_benefit - (primary_ss + spouse_ss)

    # Tax bracket compression (MFJ → Single brackets are roughly half)
    tax_increase_estimate = current_expenses * 0.03  # ~3% higher effective rate

    return {
        "event_age": event_age,
        "filing_status_change": "married_filing_jointly → single",
        "qualifying_widow_years": 2,
        "expense_reduction": round(current_expenses - reduced_expenses, 2),
        "new_annual_expenses": round(reduced_expenses, 2),
        "survivor_ss_benefit": round(survivor_benefit, 2),
        "ss_income_change": round(ss_change * 12, 2),
        "tax_bracket_compression_cost": round(tax_increase_estimate, 2),
        "recommendations": [
            "Update filing status after qualifying widow(er) period.",
            "Review IRMAA thresholds — single brackets are lower than MFJ.",
            "Consider accelerating Roth conversions to reduce future RMD tax burden.",
            "Review beneficiary designations on all accounts.",
            "Reassess long-term care insurance needs.",
        ],
    }
