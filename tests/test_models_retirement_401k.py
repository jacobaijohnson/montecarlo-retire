"""Behavioral tests for retire.models.retirement_401k.

Refs: Backend review §Coverage gaps; Plan Phase 8.2d
"""

import pytest

from retire.models.retirement_401k import (
    CONTRIBUTION_LIMITS,
    OASDI_WAGE_BASE,
    EmployerMatchConfig,
    PayFrequency,
    PaycheckCalculator,
    PaycheckInput,
    TaxWithholdings,
    get_401k_limits,
    get_oasdi_wage_base,
)


# ---------------------------------------------------------------------------
# test_oasdi_wage_base_not_default_none (Backend §Medium)
# ---------------------------------------------------------------------------


def test_oasdi_wage_base_not_default_none():
    """
    TaxWithholdings.oasdi_wage_base is annotated float but defaults to None.
    After __post_init__, it must be resolved to a non-None float.
    """
    tw = TaxWithholdings()
    assert tw.oasdi_wage_base is not None, (
        "oasdi_wage_base is None after construction; "
        "__post_init__ must call get_oasdi_wage_base() when value is None"
    )
    assert isinstance(tw.oasdi_wage_base, (int, float))
    assert tw.oasdi_wage_base > 0


def test_oasdi_wage_base_explicit_value_preserved():
    """Explicitly set oasdi_wage_base must not be overwritten."""
    tw = TaxWithholdings(oasdi_wage_base=200_000.0)
    assert tw.oasdi_wage_base == 200_000.0


def test_oasdi_wage_base_grows_year_over_year():
    """Wage base for 2025 must be greater than 2024."""
    assert OASDI_WAGE_BASE[2025] > OASDI_WAGE_BASE[2024]


def test_get_oasdi_wage_base_known_year():
    assert get_oasdi_wage_base(2024) == OASDI_WAGE_BASE[2024]
    assert get_oasdi_wage_base(2025) == OASDI_WAGE_BASE[2025]


def test_get_oasdi_wage_base_future_year_estimates():
    """Future years not in the dict must return an estimated positive value."""
    base = get_oasdi_wage_base(2050)
    assert base > OASDI_WAGE_BASE[max(OASDI_WAGE_BASE.keys())]


# ---------------------------------------------------------------------------
# 401k limits
# ---------------------------------------------------------------------------


class TestGet401kLimits:
    def test_under_50_gets_base_limit(self):
        limits = get_401k_limits(2024, age=40)
        assert limits["employee_max"] == CONTRIBUTION_LIMITS[2024]["employee_deferral"]

    def test_50_plus_gets_catchup(self):
        limits = get_401k_limits(2024, age=55)
        expected = (
            CONTRIBUTION_LIMITS[2024]["employee_deferral"]
            + CONTRIBUTION_LIMITS[2024]["catch_up_50_plus"]
        )
        assert limits["employee_max"] == expected

    def test_60_to_64_gets_super_catchup_if_available(self):
        limits_2025 = get_401k_limits(2025, age=62)
        if "catch_up_60_64" in CONTRIBUTION_LIMITS[2025]:
            expected = (
                CONTRIBUTION_LIMITS[2025]["employee_deferral"]
                + CONTRIBUTION_LIMITS[2025]["catch_up_60_64"]
            )
            assert limits_2025["employee_max"] == expected

    def test_unknown_year_falls_back_to_max_known(self):
        future_limits = get_401k_limits(2099, age=40)
        max_known = max(CONTRIBUTION_LIMITS.keys())
        assert (
            future_limits["employee_max"]
            == get_401k_limits(max_known, age=40)["employee_max"]
        )


# ---------------------------------------------------------------------------
# test_employer_match_caps_at_safe_harbor (Backend §Medium)
# ---------------------------------------------------------------------------


def test_employer_match_caps_at_safe_harbor():
    """
    Employer match must be capped at max_annual_match when configured.
    Without a cap, the match accumulates beyond the intended safe-harbor limit.
    """
    # 50% match up to 6% of salary, capped at $3,000/yr
    cfg = EmployerMatchConfig(
        match_percent=0.50,
        match_up_to_percent=0.06,
        max_annual_match=3_000.0,
    )

    # Uncapped match: min(10000*0.06, contribution) * 0.5 = 300/paycheck
    # Simulate approaching cap: ytd_match = 2_900
    match = cfg.calculate_match(
        employee_contribution=600.0,
        gross_pay=10_000.0,
        ytd_match=2_900.0,
    )
    # Remaining cap = 3000 - 2900 = 100
    assert (
        match == pytest.approx(100.0)
    ), "Match must be capped at remaining max_annual_match ($100), not the full computed match"


def test_employer_match_no_cap():
    """Without max_annual_match, match is computed from rate and gross pay."""
    cfg = EmployerMatchConfig(
        match_percent=0.50,
        match_up_to_percent=0.06,
        max_annual_match=None,
    )
    # Employee contributes 6% of $5,000 = $300; match = $300 * 0.5 = $150
    match = cfg.calculate_match(
        employee_contribution=300.0,
        gross_pay=5_000.0,
        ytd_match=0.0,
    )
    assert match == pytest.approx(150.0)


def test_employer_match_does_not_exceed_qualifying_portion():
    """Match is capped at the qualifying contribution, not full employee contribution."""
    cfg = EmployerMatchConfig(match_percent=0.50, match_up_to_percent=0.06)
    # Employee contributes $1000 on a $5000 paycheck; max matchable = 5000*0.06=300
    match = cfg.calculate_match(
        employee_contribution=1_000.0,
        gross_pay=5_000.0,
        ytd_match=0.0,
    )
    # Match = min(1000, 300) * 0.5 = 150
    assert match == pytest.approx(150.0)


# ---------------------------------------------------------------------------
# TaxWithholdings
# ---------------------------------------------------------------------------


class TestTaxWithholdings:
    def test_for_state_ca_has_state_rate(self):
        tw = TaxWithholdings.for_state("CA")
        assert tw.state_rate > 0
        assert tw.state_name == "CA"

    def test_for_state_fl_has_zero_state_rate(self):
        tw = TaxWithholdings.for_state("FL")
        assert tw.state_rate == pytest.approx(0.0)

    def test_for_state_unknown_defaults_to_five_pct(self):
        tw = TaxWithholdings.for_state("XX")  # Unknown state
        assert tw.state_rate == pytest.approx(0.05)

    def test_invalid_oasdi_rate_raises(self):
        with pytest.raises(ValueError, match="OASDI rate"):
            TaxWithholdings(oasdi_rate=1.5)  # > 100%

    def test_invalid_state_rate_raises(self):
        with pytest.raises(ValueError, match="State rate"):
            TaxWithholdings(state_rate=0.25)  # > 20%

    def test_available_states_not_empty(self):
        states = TaxWithholdings.get_available_states()
        assert len(states) > 40


# ---------------------------------------------------------------------------
# PaycheckInput validation
# ---------------------------------------------------------------------------


class TestPaycheckInput:
    def test_valid_input(self):
        pi = PaycheckInput(gross_pay=5_000.0, traditional_401k_percent=0.10)
        assert pi.gross_pay == 5_000.0

    def test_contribution_percent_over_100_rejected(self):
        with pytest.raises(ValueError, match="cannot exceed 100%"):
            PaycheckInput(
                gross_pay=5_000.0,
                traditional_401k_percent=0.60,
                roth_401k_percent=0.60,
            )

    def test_negative_contribution_percent_rejected(self):
        with pytest.raises(ValueError):
            PaycheckInput(gross_pay=5_000.0, traditional_401k_percent=-0.01)

    def test_negative_gross_pay_rejected(self):
        with pytest.raises(ValueError, match="non-negative"):
            PaycheckInput(gross_pay=-1.0)


# ---------------------------------------------------------------------------
# PaycheckCalculator — single paycheck
# ---------------------------------------------------------------------------


class TestPaycheckCalculator:
    def _make_calculator(self, salary: float = 120_000.0) -> PaycheckCalculator:
        return PaycheckCalculator(
            annual_salary=salary,
            pay_frequency=PayFrequency.BIWEEKLY,
            tax_config=TaxWithholdings.for_state("CA", federal_rate=0.22),
            match_config=EmployerMatchConfig(),
            year=2024,
            age=40,
        )

    def test_net_pay_less_than_gross(self):
        calc = self._make_calculator()
        result = calc.calculate_paycheck(
            PaycheckInput(
                gross_pay=calc.regular_gross,
                pay_period=1,
                traditional_401k_percent=0.10,
            )
        )
        assert result.net_pay < result.gross_pay

    def test_traditional_401k_reduces_federal_tax(self):
        """Pre-tax 401k contribution reduces taxable income."""
        calc = self._make_calculator()
        no_contrib = calc.calculate_paycheck(
            PaycheckInput(gross_pay=5_000.0, pay_period=1)
        )
        calc.reset_ytd()
        with_contrib = calc.calculate_paycheck(
            PaycheckInput(
                gross_pay=5_000.0,
                pay_period=1,
                traditional_401k_percent=0.10,
            )
        )
        assert with_contrib.federal_tax < no_contrib.federal_tax

    def test_employer_match_positive(self):
        calc = self._make_calculator()
        result = calc.calculate_paycheck(
            PaycheckInput(
                gross_pay=calc.regular_gross,
                pay_period=1,
                traditional_401k_percent=0.10,
            )
        )
        assert result.employer_match > 0

    def test_ytd_gross_accumulates(self):
        calc = self._make_calculator()
        calc.calculate_paycheck(PaycheckInput(gross_pay=2_000.0, pay_period=1))
        r2 = calc.calculate_paycheck(PaycheckInput(gross_pay=3_000.0, pay_period=2))
        assert r2.ytd_gross == pytest.approx(5_000.0)
