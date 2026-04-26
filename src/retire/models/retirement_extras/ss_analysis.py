"""Social Security claiming strategy analysis."""

from dataclasses import dataclass, field

# SSA early/delayed adjustment factors
_EARLY_REDUCTION_FIRST_36 = 5 / 9 / 100  # per month, first 36 months before FRA
_EARLY_REDUCTION_BEYOND_36 = 5 / 12 / 100  # per month, months 37+
_DELAYED_CREDIT_PER_MONTH = 2 / 3 / 100  # per month after FRA

MIN_CLAIMING_AGE = 62
MAX_CLAIMING_AGE = 70

# Full Retirement Age by birth year (IRS rules, fractional years)
# Must use exact fractional ages for all birth cohorts
FRA_BY_BIRTH_YEAR = {
    1938: 65 + 2 / 12,  # 65 years, 2 months
    1939: 65 + 4 / 12,  # 65 years, 4 months
    1940: 65 + 6 / 12,  # 65 years, 6 months
    1941: 65 + 8 / 12,  # 65 years, 8 months
    1942: 65 + 10 / 12,  # 65 years, 10 months
    1955: 66 + 2 / 12,  # 66 years, 2 months
    1956: 66 + 4 / 12,  # 66 years, 4 months
    1957: 66 + 6 / 12,  # 66 years, 6 months
    1958: 66 + 8 / 12,  # 66 years, 8 months
    1959: 66 + 10 / 12,  # 66 years, 10 months
}


def _get_fra(birth_year: int) -> float:
    """Return Full Retirement Age as a float (e.g., 66.5) per IRS rules.

    Covers all birth cohorts including fractional ages for 1938-1942
    and 1955-1959 transitional periods.
    """
    if birth_year <= 1937:
        return 65.0
    elif birth_year in FRA_BY_BIRTH_YEAR:
        return FRA_BY_BIRTH_YEAR[birth_year]
    elif 1943 <= birth_year <= 1954:
        return 66.0
    else:  # 1960+
        return 67.0


def _monthly_benefit_at_age(pia: float, claiming_age: int, fra: float) -> float:
    """Calculate monthly SS benefit for a given claiming age."""
    if claiming_age < MIN_CLAIMING_AGE:
        return 0.0
    if claiming_age > MAX_CLAIMING_AGE:
        claiming_age = MAX_CLAIMING_AGE

    months_from_fra = round((claiming_age - fra) * 12)

    if months_from_fra < 0:
        # Early claiming — reduction
        months_early = abs(months_from_fra)
        if months_early <= 36:
            reduction = months_early * _EARLY_REDUCTION_FIRST_36
        else:
            reduction = (
                36 * _EARLY_REDUCTION_FIRST_36 + (months_early - 36) * _EARLY_REDUCTION_BEYOND_36
            )
        return pia * (1 - reduction)
    elif months_from_fra > 0:
        # Delayed claiming — credits
        months_delayed = months_from_fra
        credit = months_delayed * _DELAYED_CREDIT_PER_MONTH
        return pia * (1 + credit)
    else:
        return pia


def _npv_at_claiming_age(
    pia: float,
    claiming_age: int,
    current_age: int,
    life_expectancy: int,
    fra: float,
    discount_rate: float = 0.03,
    cola: float = 0.02,
) -> float:
    """Calculate NPV of lifetime SS benefits for a given claiming age."""
    monthly = _monthly_benefit_at_age(pia, claiming_age, fra)
    annual = monthly * 12
    npv = 0.0
    for age in range(claiming_age, life_expectancy + 1):
        years_collecting = age - claiming_age
        years_from_now = age - current_age
        if years_from_now < 0:
            continue
        adjusted_benefit = annual * (1 + cola) ** years_collecting
        npv += adjusted_benefit / (1 + discount_rate) ** years_from_now
    return round(npv, 2)


@dataclass
class SSClaimingAnalysis:
    """Result of Social Security claiming strategy analysis."""

    benefit_at_62: float = 0.0
    benefit_at_67: float = 0.0
    benefit_at_70: float = 0.0
    npv_at_62: float = 0.0
    npv_at_67: float = 0.0
    npv_at_70: float = 0.0
    breakeven_62_vs_67: int = 0
    breakeven_67_vs_70: int = 0
    optimal_claiming_age: int = 67
    optimal_reason: str = ""
    all_ages: dict = field(default_factory=dict)


def _find_breakeven(
    pia: float,
    age_a: int,
    age_b: int,
    fra: float,
    cola: float = 0.02,
) -> int:
    """Find the age where cumulative benefits of age_b surpass age_a."""
    monthly_a = _monthly_benefit_at_age(pia, age_a, fra)
    monthly_b = _monthly_benefit_at_age(pia, age_b, fra)
    annual_a = monthly_a * 12
    annual_b = monthly_b * 12

    cumulative_a = 0.0
    cumulative_b = 0.0
    for age in range(age_a, 100):
        years_a = max(0, age - age_a)
        years_b = max(0, age - age_b)
        cumulative_a += annual_a * (1 + cola) ** years_a if age >= age_a else 0
        cumulative_b += annual_b * (1 + cola) ** years_b if age >= age_b else 0
        if cumulative_b > cumulative_a and age >= age_b:
            return age
    return 95  # fallback


def analyze_ss_claiming(
    pia: float,
    current_age: int,
    life_expectancy: int,
    discount_rate: float = 0.03,
    cola: float = 0.02,
    birth_year: int | None = None,
) -> SSClaimingAnalysis:
    """Analyze Social Security claiming strategies across ages 62-70.

    Args:
        pia: Monthly Primary Insurance Amount at FRA.
        current_age: Person's current age.
        life_expectancy: Expected lifespan.
        discount_rate: Discount rate for NPV calculation.
        cola: Assumed annual COLA adjustment.
        birth_year: Birth year for FRA lookup. If None, assumes 1960+.

    Returns:
        SSClaimingAnalysis with benefit/NPV at key ages and optimal strategy.
    """
    if birth_year is None:
        from datetime import date

        birth_year = date.today().year - current_age

    fra = _get_fra(birth_year)

    benefit_62 = _monthly_benefit_at_age(pia, 62, fra)
    benefit_67 = _monthly_benefit_at_age(pia, 67, fra)
    benefit_70 = _monthly_benefit_at_age(pia, 70, fra)

    npv_62 = _npv_at_claiming_age(pia, 62, current_age, life_expectancy, fra, discount_rate, cola)
    npv_67 = _npv_at_claiming_age(pia, 67, current_age, life_expectancy, fra, discount_rate, cola)
    npv_70 = _npv_at_claiming_age(pia, 70, current_age, life_expectancy, fra, discount_rate, cola)

    breakeven_62_67 = _find_breakeven(pia, 62, 67, fra, cola)
    breakeven_67_70 = _find_breakeven(pia, 67, 70, fra, cola)

    # Compute NPV for every valid claiming age
    all_ages = {}
    best_age = 67
    best_npv = npv_67
    for age in range(max(MIN_CLAIMING_AGE, current_age), MAX_CLAIMING_AGE + 1):
        npv = _npv_at_claiming_age(pia, age, current_age, life_expectancy, fra, discount_rate, cola)
        monthly = _monthly_benefit_at_age(pia, age, fra)
        all_ages[age] = {
            "monthly_benefit": round(monthly, 2),
            "annual_benefit": round(monthly * 12, 2),
            "npv": npv,
        }
        if npv > best_npv:
            best_npv = npv
            best_age = age

    # Build reason
    if best_age == 62:
        reason = "Shorter life expectancy favors early claiming for maximum total benefits."
    elif best_age == 70:
        reason = "Longer life expectancy and delayed credits maximize lifetime NPV."
    elif best_age <= round(fra):
        reason = f"Claiming near FRA ({fra:.0f}) balances benefit size and collection years."
    else:
        reason = f"Delayed claiming to {best_age} optimizes NPV given life expectancy of {life_expectancy}."

    return SSClaimingAnalysis(
        benefit_at_62=round(benefit_62, 2),
        benefit_at_67=round(benefit_67, 2),
        benefit_at_70=round(benefit_70, 2),
        npv_at_62=npv_62,
        npv_at_67=npv_67,
        npv_at_70=npv_70,
        breakeven_62_vs_67=breakeven_62_67,
        breakeven_67_vs_70=breakeven_67_70,
        optimal_claiming_age=best_age,
        optimal_reason=reason,
        all_ages=all_ages,
    )
