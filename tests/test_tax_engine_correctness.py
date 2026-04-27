"""Phase 3.3 correctness tests for the tax engine.

Covers:
A) Additional Medicare Tax applies only to wages + self-employment income.
B) Standard deduction included in Roth conversion and RMD tax math.
C) IRMAA threshold/surcharge lookup by year.
D) SS wage base for future years uses AWI projection, not flat 2025 value.
G) AMT scaffold: compute_amt returns > regular tax for synthetic high-AMTI case.
"""

from __future__ import annotations

from datetime import date

import pytest

from retire.domain.tax_engine import TaxEngine, IncomeBreakdown, compute_amt
from retire.domain.withdrawal import (
    get_irmaa_threshold,
    get_irmaa_surcharge,
    IRMAA_THRESHOLDS_BY_YEAR,
)
from retire.domain.tax_year_config import get_ss_wage_base, SS_WAGE_BASE, AWI_GROWTH_RATE


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_optimizer(pretax_balance: float = 500_000):
    """Build a minimal TaxOptimizer for tests."""
    from retire.domain.tax_optimizer import TaxOptimizer
    from retire.models.person import Person
    from retire.models.account import Account, AccountType
    from retire.models.scenario import Scenario

    birth_year = date.today().year - 60  # age 60
    person = Person(
        name="Test Person",
        birth_date=date(birth_year, 6, 1),
        retirement_age=62,
        life_expectancy=95,
        ss_claiming_age=67,
        estimated_ss_benefit=2_500,
        state_of_residence="TX",
    )
    accounts = [
        Account(
            name="401k",
            account_type=AccountType.TRADITIONAL_401K,
            owner="primary",
            balance=pretax_balance,
        ),
    ]
    scenario = Scenario(
        name="Test Optimizer Scenario",
        primary=person,
        accounts=accounts,
        filing_status="single",
        expected_return=0.07,
        inflation_rate=0.03,
        annual_expenses=50_000,
    )
    return TaxOptimizer(scenario)


# ---------------------------------------------------------------------------
# A) Additional Medicare Tax — earned-income-only base
# ---------------------------------------------------------------------------

class TestAdditionalMedicareEarnedOnly:
    """0.9% Additional Medicare Tax must not apply to pensions, RMDs, etc."""

    def test_additional_medicare_only_on_earned(self):
        """Pension + RMD income above the $200k threshold must NOT trigger 0.9%."""
        engine = TaxEngine(filing_status="single", state="TX")

        # $300k of pension + RMD income — no wages, no SE.
        tax_passive = engine.calculate_federal_tax(
            ordinary_income=300_000,
            income_breakdown=IncomeBreakdown(
                pension=200_000,
                rmd=100_000,
                # wages and self_employment remain 0
            ),
        )

        # Same income but classified as wages (should incur Additional Medicare Tax).
        tax_earned = engine.calculate_federal_tax(
            ordinary_income=300_000,
            income_breakdown=IncomeBreakdown(wages=300_000),
        )

        additional_medicare_on_100k = (300_000 - 200_000) * 0.009  # $900

        # Wage income should incur $900 more than pension/RMD income.
        assert tax_earned - tax_passive == pytest.approx(
            additional_medicare_on_100k, abs=5
        ), (
            "Wage income should incur Additional Medicare Tax; "
            "pension/RMD income of the same amount should not."
        )

    def test_no_earned_income_default_no_additional_medicare(self):
        """Without income_breakdown, Additional Medicare Tax defaults to zero."""
        engine = TaxEngine(filing_status="single", state="TX")
        tax_no_breakdown = engine.calculate_federal_tax(ordinary_income=500_000)

        # Manually add $300k of wages to see the expected uplift.
        tax_with_wages = engine.calculate_federal_tax(
            ordinary_income=500_000,
            income_breakdown=IncomeBreakdown(wages=300_000),
        )
        expected_additional = (300_000 - 200_000) * 0.009  # $900
        assert tax_with_wages - tax_no_breakdown == pytest.approx(expected_additional, abs=5)

    def test_wages_below_threshold_no_additional_medicare(self):
        """Wages below the $200k single threshold → no 0.9% additional medicare."""
        engine = TaxEngine(filing_status="single", state="TX")

        tax_wages = engine.calculate_federal_tax(
            ordinary_income=150_000,
            income_breakdown=IncomeBreakdown(wages=150_000),
        )
        tax_pension = engine.calculate_federal_tax(
            ordinary_income=150_000,
            income_breakdown=IncomeBreakdown(pension=150_000),
        )
        # Below threshold → same tax regardless of income type
        assert tax_wages == pytest.approx(tax_pension, abs=1)


# ---------------------------------------------------------------------------
# B) Standard deduction in Roth conversion / RMD tax computation
# ---------------------------------------------------------------------------

class TestRothConversionStandardDeduction:
    """Roth conversion tax must subtract standard deduction before applying brackets."""

    def test_income_within_std_deduction_is_zero_tax(self):
        """Income fully within the standard deduction should produce $0 tax."""
        optimizer = _make_optimizer()
        # $10k conversion with $0 other income — within single std deduction ($14,600+).
        tax_on_10k = optimizer._calculate_tax(10_000)
        assert tax_on_10k == pytest.approx(0.0, abs=1), (
            f"$10k income should have ~$0 tax (within standard deduction); "
            f"got {tax_on_10k}"
        )

    def test_conversion_above_std_deduction_is_taxed(self):
        """Income above the standard deduction is taxed at the bracket rate."""
        from retire.domain.tax_year_config import get_standard_deduction

        optimizer = _make_optimizer()
        std_ded = get_standard_deduction("single")
        above = std_ded + 10_000  # $10k into the 10% bracket (bracket width ~$11.6k for 2026 single)
        tax = optimizer._calculate_tax(above)
        expected = 10_000 * 0.10  # 10% bracket
        assert tax == pytest.approx(expected, abs=5)

    def test_rmd_tax_includes_standard_deduction(self):
        """RMD tax must be $0 when RMD amount is within the standard deduction."""
        from retire.domain.tax_year_config import get_standard_deduction

        optimizer = _make_optimizer(pretax_balance=200_000)
        std_ded = get_standard_deduction("single")
        rmd_within_ded = std_ded - 5_000  # Entirely within std deduction

        tax = optimizer._calculate_tax(rmd_within_ded)
        assert tax == pytest.approx(0.0, abs=1), (
            f"RMD of ${rmd_within_ded:,.0f} (< std deduction ${std_ded:,.0f}) "
            f"should have $0 tax; got {tax}"
        )

    def test_negative_income_clamped(self):
        """Negative income (after std deduction) must be clamped to $0 tax, not negative."""
        optimizer = _make_optimizer()
        # $5k income < std deduction: should produce $0 tax, not negative.
        tax = optimizer._calculate_tax(5_000)
        assert tax >= 0.0


# ---------------------------------------------------------------------------
# C) IRMAA lookup by year
# ---------------------------------------------------------------------------

class TestIRMAALookupByYear:
    """get_irmaa_threshold / get_irmaa_surcharge must use the requested year's table."""

    def test_2025_threshold_differs_from_2024(self):
        """2025 lookup returns 2025 thresholds, not 2024."""
        threshold_2024 = get_irmaa_threshold(is_married=False, year=2024)
        threshold_2025 = get_irmaa_threshold(is_married=False, year=2025)

        assert threshold_2024 == pytest.approx(103_000, abs=1)
        assert threshold_2025 == pytest.approx(106_000, abs=1)
        assert threshold_2025 != threshold_2024, "2025 threshold must differ from 2024"

    def test_surcharge_2024_vs_2025(self):
        """MAGI between 2024 and 2025 tier-1 thresholds behaves differently by year."""
        # 2024 single tier-1 threshold: $103,000
        # 2025 single tier-1 threshold: $106,000
        # MAGI of $105,000 → triggers surcharge in 2024 but not 2025.
        magi = 105_000

        surcharge_2024 = get_irmaa_surcharge(magi, is_married=False, year=2024)
        surcharge_2025 = get_irmaa_surcharge(magi, is_married=False, year=2025)

        assert surcharge_2024 > 0, "MAGI $105k should exceed 2024 threshold ($103k)"
        assert surcharge_2025 == 0.0, "MAGI $105k should be below 2025 threshold ($106k)"

    def test_backward_compat_default_year(self):
        """Calling without year still works (defaults to 2024)."""
        threshold = get_irmaa_threshold(is_married=False)
        assert threshold > 0
        surcharge = get_irmaa_surcharge(50_000, is_married=False)
        assert surcharge == 0.0

    def test_future_year_cpi_projects_higher_thresholds(self):
        """For a year beyond the table, thresholds are projected upward."""
        latest_year = max(IRMAA_THRESHOLDS_BY_YEAR.keys())
        future_year = latest_year + 5
        future_threshold = get_irmaa_threshold(is_married=False, year=future_year)
        latest_threshold = get_irmaa_threshold(is_married=False, year=latest_year)
        assert future_threshold > latest_threshold, (
            f"Year {future_year} threshold should exceed {latest_year} after CPI projection"
        )


# ---------------------------------------------------------------------------
# D) SS wage base for 2026 uses AWI projection
# ---------------------------------------------------------------------------

class TestSSWageBaseAWIProjection:
    """get_ss_wage_base must project via AWI for years beyond the table."""

    def test_2026_exceeds_2025(self):
        """2026 wage base > $176,100 (2025) — AWI projected, not stale."""
        base_2025 = SS_WAGE_BASE[2025]  # $176,100
        base_2026 = get_ss_wage_base(2026)
        assert base_2026 > base_2025, (
            f"2026 wage base ({base_2026}) should exceed 2025 ({base_2025})"
        )

    def test_2026_uses_awi_growth_rate(self):
        """2026 projection equals 2025 * (1 + AWI_GROWTH_RATE)."""
        expected = SS_WAGE_BASE[2025] * (1 + AWI_GROWTH_RATE)
        actual = get_ss_wage_base(2026)
        assert actual == pytest.approx(expected, rel=1e-6)

    def test_known_years_exact(self):
        """Published years return exact SSA values."""
        assert get_ss_wage_base(2024) == pytest.approx(168_600)
        assert get_ss_wage_base(2025) == pytest.approx(176_100)

    def test_multi_year_projection_compounds(self):
        """Multiple years ahead compound AWI growth correctly."""
        base = SS_WAGE_BASE[2025]
        for years_ahead in [1, 5, 10]:
            future_year = 2025 + years_ahead
            expected = base * (1 + AWI_GROWTH_RATE) ** years_ahead
            assert get_ss_wage_base(future_year) == pytest.approx(expected, rel=1e-6)


# ---------------------------------------------------------------------------
# G) AMT scaffold
# ---------------------------------------------------------------------------

class TestAMTScaffold:
    """compute_amt returns sensible values and exceeds regular tax for high AMTI."""

    def test_amt_kicks_in_for_high_amti(self):
        """AMT must exceed regular tax when AMTI >> regular taxable income.

        Synthetic case: $80k ordinary income (regular tax ~$9k) but AMTI of
        $1.5M from hypothetical ISO exercises / AMT preference items.
        """
        engine = TaxEngine(filing_status="single", state="TX")
        regular_tax = engine.calculate_federal_tax(
            ordinary_income=80_000,
            income_breakdown=IncomeBreakdown(wages=80_000),
        )
        amt = compute_amt(amti=1_500_000, filing_status="single", year=2024)

        assert amt > regular_tax, (
            f"AMT ({amt:,.0f}) should exceed regular tax ({regular_tax:,.0f}) "
            "for synthetic high-AMTI case"
        )

    def test_amt_zero_below_exemption(self):
        """AMTI below the exemption amount ($85,700 single) → $0 AMT."""
        amt = compute_amt(amti=50_000, filing_status="single", year=2024)
        assert amt == pytest.approx(0.0)

    def test_amt_26_pct_bracket(self):
        """AMTABLE in the 26% bracket is taxed at 26%."""
        # Single exemption: $85,700 (no phaseout — $200k < $609,350 phaseout start)
        amti = 200_000
        exemption = 85_700
        amtable = amti - exemption  # $114,300 — below $232,600 threshold
        expected = amtable * 0.26
        amt = compute_amt(amti, filing_status="single", year=2024)
        assert amt == pytest.approx(expected, rel=1e-6)

    def test_amt_28_pct_bracket(self):
        """AMTABLE above $232,600 is partially taxed at 28%."""
        amti = 500_000
        exemption = 85_700  # no phaseout ($500k < $609,350)
        amtable = amti - exemption  # $414,300
        expected = 232_600 * 0.26 + (amtable - 232_600) * 0.28
        amt = compute_amt(amti, filing_status="single", year=2024)
        assert amt == pytest.approx(expected, rel=1e-6)

    def test_amt_exemption_phases_out(self):
        """Exemption is reduced for very high AMTI."""
        amti = 850_000
        phaseout_start = 609_350
        reduction = (amti - phaseout_start) * 0.25
        exemption = max(0.0, 85_700 - reduction)
        amtable = amti - exemption
        expected = 232_600 * 0.26 + (amtable - 232_600) * 0.28
        amt = compute_amt(amti, filing_status="single", year=2024)
        assert amt == pytest.approx(expected, rel=1e-6)

    def test_amt_mfj_higher_exemption(self):
        """MFJ has higher exemption ($133,300) than single ($85,700)."""
        amti = 200_000
        amt_single = compute_amt(amti, "single", 2024)
        amt_mfj = compute_amt(amti, "married_filing_jointly", 2024)
        # MFJ has larger exemption → lower AMTABLE → lower or equal AMT
        assert amt_mfj <= amt_single
