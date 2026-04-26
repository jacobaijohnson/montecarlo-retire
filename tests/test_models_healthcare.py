"""Behavioral tests for retire.models.healthcare.

Refs: Backend review §Coverage gaps; post-P3.3 fix; Plan Phase 8.2d
"""

import pytest

from retire.models.healthcare import (
    FilingStatus,
    HealthcareConfig,
    HealthcareCostEngine,
    HealthcarePhase,
    IRMAACalculator,
    MedicarePlan,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _default_config(**kwargs) -> HealthcareConfig:
    defaults: dict = {}
    defaults.update(kwargs)
    return HealthcareConfig(**defaults)


def _default_engine(**config_kwargs) -> HealthcareCostEngine:
    return HealthcareCostEngine(_default_config(**config_kwargs))


# ---------------------------------------------------------------------------
# HealthcareConfig construction
# ---------------------------------------------------------------------------


class TestHealthcareConfigConstruction:
    def test_default_construction_succeeds(self):
        cfg = _default_config()
        assert cfg.pre_medicare_monthly_premium == pytest.approx(800.0)
        assert cfg.medicare_plan_type == MedicarePlan.MEDIGAP_G

    def test_negative_premium_rejected(self):
        with pytest.raises(Exception):
            _default_config(pre_medicare_monthly_premium=-1.0)

    def test_oop_max_less_than_deductible_rejected(self):
        with pytest.raises(ValueError, match="Out-of-pocket maximum"):
            _default_config(
                pre_medicare_annual_deductible=5000.0,
                pre_medicare_out_of_pocket_max=3000.0,
            )

    def test_ltc_insurance_with_zero_premium_rejected(self):
        with pytest.raises(ValueError, match="premium must be > 0"):
            _default_config(
                has_ltc_insurance=True,
                ltc_insurance_monthly_premium=0.0,
            )

    def test_healthcare_inflation_rate_bounds(self):
        with pytest.raises(Exception):
            _default_config(healthcare_inflation_rate=0.20)  # > le=0.15

    def test_utilization_rate_bounds(self):
        with pytest.raises(Exception):
            _default_config(pre_medicare_expected_utilization=1.5)  # > le=1


# ---------------------------------------------------------------------------
# IRMAACalculator — brackets by year
# ---------------------------------------------------------------------------


class TestIRMAABrackets:
    def test_2024_single_base_bracket_zero_adjustment(self):
        calc = IRMAACalculator(base_year=2024)
        # MAGI below first bracket threshold → no surcharge
        part_b, part_d = calc.calculate_irmaa(
            magi=50_000.0,
            filing_status=FilingStatus.SINGLE,
        )
        assert part_b == pytest.approx(0.0)
        assert part_d == pytest.approx(0.0)

    def test_2024_single_high_income_gets_surcharge(self):
        calc = IRMAACalculator(base_year=2024)
        part_b, part_d = calc.calculate_irmaa(
            magi=200_000.0,
            filing_status=FilingStatus.SINGLE,
        )
        assert part_b > 0
        assert part_d > 0

    def test_2025_brackets_differ_from_2024(self):
        calc = IRMAACalculator(base_year=2024)
        brackets_2024 = calc.get_brackets(FilingStatus.SINGLE, year=2024)
        brackets_2025 = calc.get_brackets(FilingStatus.SINGLE, year=2025)
        # 2025 thresholds should be higher (inflation-indexed)
        assert brackets_2025[1].min_magi > brackets_2024[1].min_magi

    def test_mfj_threshold_double_single(self):
        """MFJ base threshold should be roughly double the single threshold."""
        calc = IRMAACalculator()
        single_b = calc.get_brackets(FilingStatus.SINGLE, year=2024)
        mfj_b = calc.get_brackets(FilingStatus.MARRIED_FILING_JOINTLY, year=2024)
        assert mfj_b[0].max_magi == pytest.approx(single_b[0].max_magi * 2, rel=0.05)


# ---------------------------------------------------------------------------
# Post-P3.3: test_base_year_2024_not_hard_coded
# ---------------------------------------------------------------------------


def test_base_year_2024_not_hard_coded():
    """
    In 2026+, get_brackets must fall back to the most recent known year (2025),
    NOT silently use the 2024 brackets.

    Post-P3.3 fix: BRACKETS_BY_YEAR lookup falls back to max key, not to 2024 literal.
    """
    calc = IRMAACalculator(base_year=2024)

    # Request brackets for 2026 — not in BRACKETS_BY_YEAR
    brackets_2026 = calc.get_brackets(FilingStatus.SINGLE, year=2026)
    brackets_2025 = calc.get_brackets(FilingStatus.SINGLE, year=2025)
    brackets_2024 = calc.get_brackets(FilingStatus.SINGLE, year=2024)

    # Should use 2025 (max known), not 2024
    assert brackets_2026[0].max_magi == pytest.approx(
        brackets_2025[0].max_magi
    ), "Year 2026+ must fall back to 2025 brackets (max known), not 2024"
    # Sanity: 2025 thresholds differ from 2024
    assert brackets_2025[0].max_magi != brackets_2024[0].max_magi


# ---------------------------------------------------------------------------
# test_recursive_call_with_implicit_age_reset_does_not_loop
# ---------------------------------------------------------------------------


def test_recursive_call_with_implicit_age_reset_does_not_loop():
    """
    calculate_annual_cost for LTC phase calls itself with age=MEDICARE_ELIGIBILITY_AGE (65).
    Since 65 < ltc_start_age (85), the recursive call must NOT re-enter LTC phase,
    preventing infinite recursion.
    """
    engine = _default_engine(ltc_start_age=85)
    # Age 90 → LTC phase → recursive call with age=65 → MEDICARE phase (no further recursion)
    result = engine.calculate_annual_cost(
        age=90,
        filing_status=FilingStatus.SINGLE,
        magi=80_000.0,
        base_year=2024,
    )
    assert result["phase"] == HealthcarePhase.LONG_TERM_CARE.value
    assert result["total"] > 0
    # LTC component must be present
    assert result["ltc_component"] >= 0


# ---------------------------------------------------------------------------
# HealthcareCostEngine — phase determination
# ---------------------------------------------------------------------------


class TestHealthcarePhase:
    def test_pre_medicare_phase_below_65(self):
        engine = _default_engine()
        assert engine.get_healthcare_phase(60) == HealthcarePhase.PRE_MEDICARE
        assert engine.get_healthcare_phase(64) == HealthcarePhase.PRE_MEDICARE

    def test_medicare_phase_at_65(self):
        engine = _default_engine()
        assert engine.get_healthcare_phase(65) == HealthcarePhase.MEDICARE
        assert engine.get_healthcare_phase(80) == HealthcarePhase.MEDICARE

    def test_ltc_phase_at_ltc_start_age(self):
        engine = _default_engine(ltc_start_age=85)
        assert engine.get_healthcare_phase(85) == HealthcarePhase.LONG_TERM_CARE
        assert engine.get_healthcare_phase(95) == HealthcarePhase.LONG_TERM_CARE


# ---------------------------------------------------------------------------
# HealthcareCostEngine — annual cost calculation
# ---------------------------------------------------------------------------


class TestAnnualCostCalculation:
    def test_pre_medicare_cost_positive(self):
        engine = _default_engine()
        result = engine.calculate_annual_cost(age=60)
        assert result["total"] > 0
        assert result["premiums"] > 0
        assert result["irmaa"] == pytest.approx(0.0)

    def test_medicare_cost_includes_irmaa_for_high_income(self):
        engine = _default_engine()
        result = engine.calculate_annual_cost(
            age=70,
            magi=250_000.0,
            filing_status=FilingStatus.SINGLE,
        )
        assert result["irmaa"] > 0

    def test_ltc_phase_total_greater_than_medicare_total(self):
        engine = _default_engine(ltc_start_age=85)
        medicare_result = engine.calculate_annual_cost(age=70)
        ltc_result = engine.calculate_annual_cost(age=90)
        # LTC adds cost on top of Medicare
        assert ltc_result["total"] >= medicare_result["total"]

    def test_total_equals_sum_of_components(self):
        engine = _default_engine()
        result = engine.calculate_annual_cost(age=70)
        expected = (
            result["premiums"]
            + result["out_of_pocket"]
            + result["irmaa"]
            + result["ltc_component"]
        )
        assert result["total"] == pytest.approx(expected)


# ---------------------------------------------------------------------------
# project_lifetime_costs
# ---------------------------------------------------------------------------


def test_project_lifetime_costs_raises_when_start_ge_end():
    engine = _default_engine()
    with pytest.raises(ValueError, match="start_age"):
        engine.project_lifetime_costs(start_age=70, end_age=60)


def test_project_lifetime_costs_returns_expected_structure():
    engine = _default_engine()
    result = engine.project_lifetime_costs(start_age=60, end_age=65)
    assert "yearly_costs" in result
    assert len(result["yearly_costs"]) == 6  # 60–65 inclusive
    assert result["total_cost"] > 0
    assert result["average_annual"] > 0
