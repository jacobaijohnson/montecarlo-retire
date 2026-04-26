"""Correctness tests for Social Security fixes.

Backend review §Critical Correctness · Financial — Social Security and tax items.
Covers: per-year wage cap, AWI indexing, WEP, GPO, SS provisional income,
85% taxable cap.
"""

import pytest

from retire.engine.social_security import (
    AWI_HISTORY,
    SS_WAGE_BASE_HISTORY,
    WEP_MAX_REDUCTION_BY_YEAR,
    SocialSecurityCalculator,
    EarningsRecord,
    WEPParams,
    GPOParams,
    apply_wep,
    apply_gpo,
    _get_ss_wage_base,
    _get_awi,
    get_bend_points,
)
from retire.engine.tax_engine import TaxEngine


# ---------------------------------------------------------------------------
# A) Per-year wage cap
# ---------------------------------------------------------------------------


def test_aime_uses_per_year_wage_cap():
    """Earnings in 1990 must be capped at $51,300 (not $168,600).

    The 2024 taxable max ($168,600) is wrong for historical years.
    """
    assert SS_WAGE_BASE_HISTORY[1990] == 51300, "Sanity-check: 1990 wage base"

    calc = SocialSecurityCalculator(birth_year=1960)
    earnings = [EarningsRecord(year=1990, earnings=200_000)]
    aime = calc.calculate_aime(earnings, reference_year=2024)

    # With correct per-year cap, indexed earnings = 51300 × (AWI[2024]/AWI[1990])
    # Spread over 35 years (34 zero years padded) → /420
    awi_2024 = _get_awi(2024)
    awi_1990 = _get_awi(1990)
    expected_indexed = 51_300 * (awi_2024 / awi_1990)
    expected_aime = expected_indexed / 420

    assert abs(aime - expected_aime) < 0.01, (
        f"AIME {aime:.4f} does not match expected {expected_aime:.4f}. "
        "Likely still using 2024 cap ($168,600) instead of per-year cap."
    )

    # Also verify that using the wrong 2024 cap would give a different (wrong) result
    wrong_aime = 168_600 * (awi_2024 / awi_1990) / 420
    assert abs(aime - wrong_aime) > 1, (
        "AIME matches the wrong (2024-cap) value — per-year cap not applied."
    )


# ---------------------------------------------------------------------------
# B) AWI indexing
# ---------------------------------------------------------------------------


def test_aime_indexed_via_awi():
    """Indexing factor for earnings_year→reference_year must equal AWI ratio.

    For earnings in 2000 indexed to 2023, factor = AWI[2023] / AWI[2000].
    Must match SSA published values within 0.1%.
    """
    earnings_year = 2000
    reference_year = 2023
    earnings_amount = 76_200  # exactly at 2000 wage base

    expected_factor = AWI_HISTORY[reference_year] / AWI_HISTORY[earnings_year]
    expected_indexed = earnings_amount * expected_factor

    calc = SocialSecurityCalculator(birth_year=1960)
    earnings = [EarningsRecord(year=earnings_year, earnings=earnings_amount)]
    aime = calc.calculate_aime(earnings, reference_year=reference_year)

    # AIME = indexed / 420 (35 years, 34 of which are zero)
    expected_aime = expected_indexed / 420
    tolerance = expected_aime * 0.001  # 0.1%
    assert abs(aime - expected_aime) < tolerance, (
        f"AIME {aime:.4f} differs from AWI-based expected {expected_aime:.4f} "
        f"by more than 0.1%. AWI indexing is incorrect."
    )


# ---------------------------------------------------------------------------
# C) WEP
# ---------------------------------------------------------------------------


def test_wep_no_reduction_at_30_plus_yos():
    """With 30+ years of substantial earnings, WEP applies no reduction."""
    pia = 2000.0
    params = WEPParams(non_covered_pension_monthly=1000.0, years_of_substantial_earnings=30)
    result = apply_wep(pia, params)
    assert result == pia, "WEP must not reduce PIA when YoS >= 30"

    # Also verify 35 YoS
    params_35 = WEPParams(non_covered_pension_monthly=500.0, years_of_substantial_earnings=35)
    assert apply_wep(pia, params_35) == pia


def test_wep_reduction_capped_at_pension_half():
    """WEP reduction is capped at 50% of the non-covered pension.

    Set pension low enough ($200/mo) that half_pension ($100) is less than
    both the uncapped WEP reduction and the statutory maximum.
    """
    bend_1, _ = get_bend_points(2025)
    aime = bend_1 * 1.5  # AIME comfortably above first bend point

    # Normal PIA (without WEP)
    calc = SocialSecurityCalculator()
    pia = calc.calculate_pia(aime, reference_year=2025)

    # With 20 YoS (factor=0.40): uncapped reduction = (0.90-0.40)*bend_1 = 0.5*bend_1
    # That is >> $100, so the pension/2 cap must apply.
    pension_monthly = 200.0
    params = WEPParams(
        non_covered_pension_monthly=pension_monthly,
        years_of_substantial_earnings=20,
    )
    wep_pia = apply_wep(pia, params, aime=aime, bend_1=bend_1, year=2025)

    reduction = pia - wep_pia
    assert reduction <= pension_monthly / 2 + 0.01, (
        f"Reduction {reduction:.2f} exceeds half-pension cap {pension_monthly/2:.2f}"
    )
    # Reduction should be exactly at the cap (pension/2), not zero
    assert reduction > 0, "WEP must apply some reduction with 20 YoS"
    assert abs(reduction - pension_monthly / 2) < 0.01, (
        f"Expected reduction == pension/2 = {pension_monthly/2:.2f}, got {reduction:.2f}"
    )


# ---------------------------------------------------------------------------
# D) GPO
# ---------------------------------------------------------------------------


def test_gpo_reduces_spousal_by_two_thirds_pension():
    """GPO reduces spousal/survivor benefit by 2/3 of government pension."""
    spousal_benefit = 1500.0
    govt_pension = 900.0
    params = GPOParams(government_pension_monthly=govt_pension)

    result = apply_gpo(spousal_benefit, params)

    expected_reduction = (2 / 3) * govt_pension  # 600
    expected = spousal_benefit - expected_reduction  # 900
    assert abs(result - expected) < 0.01, (
        f"GPO result {result:.2f} != expected {expected:.2f}"
    )


def test_gpo_cannot_go_below_zero():
    """GPO reduction can eliminate the benefit but not create a negative amount."""
    result = apply_gpo(500.0, GPOParams(government_pension_monthly=1500.0))
    assert result == 0.0, "GPO should floor at 0, not go negative"


def test_gpo_plumbed_into_spousal_benefit():
    """apply_gpo is wired into calculate_spousal_benefit via gpo_params."""
    calc = SocialSecurityCalculator(birth_year=1960)
    higher_pia = 3000.0
    lower_pia = 1000.0
    claiming_age = 67

    without_gpo = calc.calculate_spousal_benefit(higher_pia, lower_pia, claiming_age)
    govt_pension = 1800.0  # 2/3 * 1800 = 1200; should eliminate most of spousal
    with_gpo = calc.calculate_spousal_benefit(
        higher_pia, lower_pia, claiming_age,
        gpo_params=GPOParams(government_pension_monthly=govt_pension),
    )
    assert with_gpo < without_gpo, "GPO must reduce the spousal benefit"
    expected_reduction = (2 / 3) * govt_pension
    assert abs(without_gpo - with_gpo - expected_reduction) < 0.01


# ---------------------------------------------------------------------------
# E) Provisional income includes tax-exempt interest
# ---------------------------------------------------------------------------


def test_provisional_income_includes_tax_exempt_interest():
    """Adding muni bond interest must increase the taxable SS amount.

    Without tax_exempt_interest the formula underestimates provisional income,
    causing SS to appear less taxable than the IRS requires.
    """
    engine = TaxEngine(filing_status="single", state="TX", inflation_rate=0.03)

    ss_income = 24_000.0
    other_income = 18_000.0  # Provisional without muni = 18k + 12k = 30k (above $25k threshold)
    muni_interest = 5_000.0  # Provisional with muni = 30k + 5k = 35k

    taxable_without = engine.calculate_ss_taxation(ss_income, other_income)
    taxable_with = engine.calculate_ss_taxation(
        ss_income, other_income, tax_exempt_interest=muni_interest
    )

    assert taxable_with > taxable_without, (
        f"tax_exempt_interest should increase taxable SS: "
        f"without={taxable_without:.2f}, with={taxable_with:.2f}"
    )


# ---------------------------------------------------------------------------
# F) 85% cap on SS taxable income in withdrawal bracket space
# ---------------------------------------------------------------------------


def test_ss_taxable_capped_at_85_percent():
    """Even with pathological income, taxable SS must not exceed 85% of benefits.

    This tests the TaxEngine directly; the withdrawal.py fix ensures the engine
    is consulted (instead of using 100% of SS for bracket-space calculation).
    """
    engine = TaxEngine(filing_status="single", state="TX", inflation_rate=0.03)

    ss_income = 50_000.0
    # Huge other income to push well into 85% tier
    other_income = 500_000.0

    taxable_ss = engine.calculate_ss_taxation(ss_income, other_income)

    max_taxable = 0.85 * ss_income
    assert taxable_ss <= max_taxable + 0.01, (
        f"Taxable SS {taxable_ss:.2f} exceeds 85% cap {max_taxable:.2f}"
    )
    # Verify it actually hits the cap (not a trivially small number)
    assert taxable_ss >= max_taxable - 0.01, (
        f"Taxable SS {taxable_ss:.2f} should equal 85% of SS = {max_taxable:.2f} "
        "for high-income scenario"
    )
