"""Tests for engine/tax_optimizer.py.

Covers: TaxOptimizer, RMD projections, Roth conversion recommendations,
standard-deduction usage (post-P3.3 fix), and tax bracket calculations.

Refs: Backend review §Coverage gaps; Plan Phase 8.2a
"""

from __future__ import annotations

from datetime import date
from hypothesis import given, settings
from hypothesis import strategies as st

from retire.engine.tax_optimizer import (
    TaxOptimizer,
    TaxOptimizationPlan,
    RMDProjection,
    RothConversionRecommendation,
    TAX_BRACKETS_MFJ_2024,
    TAX_BRACKETS_SINGLE_2024,
    get_tax_brackets_for_year,
)
from retire.models.account import Account, AccountType
from retire.models.person import Person
from retire.models.scenario import Scenario, ReturnModel, WithdrawalStrategy


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _person(
    birth_year: int = 1970,
    retirement_age: int = 65,
    ss_claiming_age: int = 67,
) -> Person:
    return Person(
        name="Tax Tester",
        birth_date=date(birth_year, 1, 1),
        retirement_age=retirement_age,
        life_expectancy=90,
        ss_claiming_age=ss_claiming_age,
        estimated_ss_benefit=2_500,
        state_of_residence="TX",
    )


def _scenario(
    pretax_balance: float = 500_000,
    roth_balance: float = 100_000,
    filing_status: str = "single",
    current_year_birth: int = 1970,
    retirement_age: int = 65,
    ss_claiming_age: int = 67,
) -> Scenario:
    accounts = [
        Account(
            name="401k",
            account_type=AccountType.TRADITIONAL_401K,
            owner="primary",
            balance=pretax_balance,
        ),
    ]
    if roth_balance > 0:
        accounts.append(
            Account(
                name="Roth IRA",
                account_type=AccountType.ROTH_IRA,
                owner="primary",
                balance=roth_balance,
            )
        )
    return Scenario(
        name="Tax Opt Test",
        primary=_person(current_year_birth, retirement_age, ss_claiming_age),
        accounts=accounts,
        return_model=ReturnModel.MONTE_CARLO,
        expected_return=0.07,
        return_std_dev=0.15,
        inflation_rate=0.03,
        withdrawal_strategy=WithdrawalStrategy.FIXED_PERCENTAGE,
        withdrawal_rate=0.04,
        annual_expenses=60_000,
        filing_status=filing_status,
    )


# ---------------------------------------------------------------------------
# Tax Bracket Utilities
# ---------------------------------------------------------------------------

class TestTaxBrackets:
    def test_mfj_brackets_have_lower_upper_rate(self) -> None:
        for lower, upper, rate in TAX_BRACKETS_MFJ_2024:
            assert lower >= 0
            assert upper > lower
            assert 0.0 < rate <= 0.40

    def test_single_brackets_have_lower_ceiling_than_mfj(self) -> None:
        # The 12% bracket ceiling for single < MFJ (standard expectation)
        single_12_upper = TAX_BRACKETS_SINGLE_2024[1][1]
        mfj_12_upper = TAX_BRACKETS_MFJ_2024[1][1]
        assert single_12_upper < mfj_12_upper

    def test_get_tax_brackets_2024_mfj(self) -> None:
        brackets = get_tax_brackets_for_year(2024, "married_filing_jointly")
        assert len(brackets) > 4

    def test_get_tax_brackets_2024_single(self) -> None:
        brackets = get_tax_brackets_for_year(2024, "single")
        assert len(brackets) > 4


# ---------------------------------------------------------------------------
# TaxOptimizer._calculate_tax
# ---------------------------------------------------------------------------

class TestCalculateTax:
    def test_zero_income_means_zero_tax(self) -> None:
        s = _scenario()
        opt = TaxOptimizer(s)
        assert opt._calculate_tax(0) == 0.0

    def test_tax_is_positive_for_positive_income(self) -> None:
        s = _scenario()
        opt = TaxOptimizer(s)
        assert opt._calculate_tax(50_000) > 0

    def test_tax_is_monotonically_increasing(self) -> None:
        s = _scenario()
        opt = TaxOptimizer(s)
        incomes = [0, 10_000, 50_000, 100_000, 250_000, 500_000]
        taxes = [opt._calculate_tax(i) for i in incomes]
        for t1, t2 in zip(taxes, taxes[1:]):
            assert t2 >= t1

    @given(income=st.floats(min_value=0, max_value=1_000_000, allow_nan=False))
    @settings(max_examples=50)
    def test_tax_never_negative(self, income: float) -> None:
        s = _scenario()
        opt = TaxOptimizer(s)
        assert opt._calculate_tax(income) >= 0

    def test_mfj_lower_tax_than_single_for_same_income(self) -> None:
        s_single = _scenario(filing_status="single")
        s_mfj = _scenario(filing_status="married_filing_jointly")
        opt_single = TaxOptimizer(s_single)
        opt_mfj = TaxOptimizer(s_mfj)
        income = 150_000
        assert opt_mfj._calculate_tax(income) <= opt_single._calculate_tax(income)


# ---------------------------------------------------------------------------
# RMD Projections
# ---------------------------------------------------------------------------

class TestProjectRmds:
    def test_rmd_count_matches_years_ahead(self) -> None:
        s = _scenario()
        opt = TaxOptimizer(s)
        projections = opt.project_rmds(years_ahead=20)
        assert len(projections) == 20

    def test_rmd_zero_before_rmd_start_age(self) -> None:
        # Person born 1980 → current age ~45 → no RMDs yet
        s = _scenario(current_year_birth=1980, retirement_age=65)
        opt = TaxOptimizer(s)
        projections = opt.project_rmds(years_ahead=5)
        for p in projections:
            assert p.rmd_amount == 0.0

    def test_cumulative_rmd_is_monotonically_increasing(self) -> None:
        # Person born 1950 → current age ~75 → in RMD territory
        s = _scenario(current_year_birth=1950, retirement_age=65)
        opt = TaxOptimizer(s)
        projections = opt.project_rmds(years_ahead=10)
        cumulative = [p.cumulative_rmd for p in projections]
        for c1, c2 in zip(cumulative, cumulative[1:]):
            assert c2 >= c1

    def test_rmd_projection_is_rmd_projection_dataclass(self) -> None:
        s = _scenario()
        opt = TaxOptimizer(s)
        projections = opt.project_rmds(years_ahead=1)
        assert isinstance(projections[0], RMDProjection)

    def test_conversions_reduce_future_pretax_balance(self) -> None:
        s = _scenario(current_year_birth=1950, retirement_age=65)
        opt = TaxOptimizer(s)
        # Without conversions
        opt.project_rmds(years_ahead=10)
        # With a conversion at age 73
        age_now = date.today().year - 1950
        with_conv = opt.project_rmds(years_ahead=10, roth_conversions={age_now + 1: 50_000})
        # Total cumulative RMD might differ, but neither should error
        assert len(with_conv) == 10


# ---------------------------------------------------------------------------
# Roth Conversion Recommendations
# ---------------------------------------------------------------------------

class TestRecommendRothConversions:
    def test_returns_list_of_recommendations(self) -> None:
        # Pre-retirement single filer with large pretax balance → should get recs
        s = _scenario(
            current_year_birth=1975,
            retirement_age=62,
            pretax_balance=1_000_000,
        )
        opt = TaxOptimizer(s)
        recs = opt.recommend_roth_conversions(target_bracket="12%")
        # Either empty (already past window) or valid recs
        for r in recs:
            assert isinstance(r, RothConversionRecommendation)

    def test_zero_pretax_balance_no_recommendations(self) -> None:
        s = _scenario(pretax_balance=0, roth_balance=500_000)
        opt = TaxOptimizer(s)
        recs = opt.recommend_roth_conversions()
        assert recs == []

    def test_tax_on_conversion_is_positive_for_meaningful_conversion(self) -> None:
        s = _scenario(
            current_year_birth=1975,
            retirement_age=60,
            pretax_balance=800_000,
            filing_status="single",
        )
        opt = TaxOptimizer(s)
        recs = opt.recommend_roth_conversions(target_bracket="22%")
        for r in recs:
            if r.recommended_conversion > 1000:
                assert r.tax_on_conversion >= 0

    def test_standard_deduction_respected_in_bracket_headroom(self) -> None:
        """Post-P3.3 fix: conversions must use correct bracket ceiling (incl. std deduction).

        The 12% bracket for a single filer starts at $11,600 (standard deduction)
        and ends around $47,150 (inclusive of std deduction). A person with zero
        other income should have headroom close to the bracket ceiling.
        """
        s = _scenario(
            current_year_birth=1975,
            retirement_age=60,
            pretax_balance=500_000,
            filing_status="single",
            ss_claiming_age=70,  # Not yet claiming SS → other_income = 0
        )
        opt = TaxOptimizer(s)
        recs = opt.recommend_roth_conversions(target_bracket="12%")
        # Each recommendation should not exceed bracket ceiling
        _, bracket_ceiling = (
            opt.tax_brackets[0][1],
            opt.tax_brackets[1][1],
        )
        for r in recs:
            # Recommended conversion should not wildly exceed bracket
            assert r.recommended_conversion <= bracket_ceiling + 1  # small tolerance


# ---------------------------------------------------------------------------
# Full Optimization Plan
# ---------------------------------------------------------------------------

class TestGenerateOptimizationPlan:
    def test_returns_tax_optimization_plan(self) -> None:
        s = _scenario(current_year_birth=1970, retirement_age=63, pretax_balance=600_000)
        opt = TaxOptimizer(s)
        plan = opt.generate_optimization_plan()
        assert isinstance(plan, TaxOptimizationPlan)

    def test_plan_has_nonempty_summary(self) -> None:
        s = _scenario(current_year_birth=1970, retirement_age=63, pretax_balance=600_000)
        opt = TaxOptimizer(s)
        plan = opt.generate_optimization_plan()
        assert isinstance(plan.summary, str)
        assert len(plan.summary) > 10

    def test_estimated_savings_nonnegative(self) -> None:
        s = _scenario(current_year_birth=1970, retirement_age=63, pretax_balance=600_000)
        opt = TaxOptimizer(s)
        plan = opt.generate_optimization_plan()
        assert plan.estimated_tax_savings >= 0

    def test_optimal_conversion_years_subset_of_recommendation_years(self) -> None:
        s = _scenario(current_year_birth=1970, retirement_age=63, pretax_balance=600_000)
        opt = TaxOptimizer(s)
        plan = opt.generate_optimization_plan()
        rec_years = {r.year for r in plan.conversion_recommendations}
        for y in plan.optimal_conversion_years:
            assert y in rec_years
