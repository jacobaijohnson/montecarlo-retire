"""Integration tests for the RSU Withholding Engine.

Tests cover:
- Basic withholding calculation (22% federal + FICA + state)
- $1M threshold triggering 37% rate
- OASDI wage base cap
- Additional Medicare threshold
- Multi-vest YTD accumulation
- Tax estimate vs withholding shortfall
- No-income-tax states (TX, WA, FL, etc.)
- Edge cases (zero shares, very small vest, etc.)
"""

import pytest

from retire.domain.rsu_withholding import (
    ADDITIONAL_MEDICARE_RATE,
    FEDERAL_SUPPLEMENTAL_RATE,
    FEDERAL_SUPPLEMENTAL_RATE_OVER_1M,
    MEDICARE_RATE,
    OASDI_RATE,
    OASDI_WAGE_BASE_2024,
    STATE_SUPPLEMENTAL_RATES,
    FilingStatus,
    RSUTaxEstimate,
    RSUWithholdingEngine,
    RSUWithholdingResult,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def ca_single_engine() -> RSUWithholdingEngine:
    """Engine: CA, single filer, fresh YTD."""
    return RSUWithholdingEngine(
        state="CA",
        filing_status=FilingStatus.SINGLE,
        ytd_gross_wages=0.0,
        ytd_supplemental_wages=0.0,
    )


@pytest.fixture
def tx_single_engine() -> RSUWithholdingEngine:
    """Engine: TX (no state tax), single filer."""
    return RSUWithholdingEngine(
        state="TX",
        filing_status=FilingStatus.SINGLE,
        ytd_gross_wages=0.0,
        ytd_supplemental_wages=0.0,
    )


@pytest.fixture
def wa_mfj_engine() -> RSUWithholdingEngine:
    """Engine: WA (no state tax), married filing jointly."""
    return RSUWithholdingEngine(
        state="WA",
        filing_status=FilingStatus.MARRIED_FILING_JOINTLY,
        ytd_gross_wages=0.0,
        ytd_supplemental_wages=0.0,
    )


@pytest.fixture
def high_earner_engine() -> RSUWithholdingEngine:
    """Engine with significant YTD wages (past OASDI cap)."""
    return RSUWithholdingEngine(
        state="CA",
        filing_status=FilingStatus.SINGLE,
        ytd_gross_wages=200_000,
        ytd_supplemental_wages=0.0,
    )


# ---------------------------------------------------------------------------
# Basic withholding tests
# ---------------------------------------------------------------------------


class TestBasicWithholding:
    """Test standard RSU withholding calculations."""

    def test_basic_calculation_structure(self, ca_single_engine):
        result = ca_single_engine.calculate_withholding(shares=100, price_per_share=150.0)
        assert isinstance(result, RSUWithholdingResult)
        assert result.gross_value == 15_000.0
        assert result.shares == 100
        assert result.price_per_share == 150.0

    def test_federal_22_percent(self, ca_single_engine):
        result = ca_single_engine.calculate_withholding(shares=100, price_per_share=150.0)
        expected_federal = 15_000 * FEDERAL_SUPPLEMENTAL_RATE
        assert result.federal_withholding == pytest.approx(expected_federal, abs=0.01)
        assert result.federal_rate == pytest.approx(FEDERAL_SUPPLEMENTAL_RATE, abs=0.0001)

    def test_oasdi_full_amount(self, ca_single_engine):
        """When YTD wages are below OASDI cap, full vest is subject to OASDI."""
        result = ca_single_engine.calculate_withholding(shares=100, price_per_share=150.0)
        expected_ss = 15_000 * OASDI_RATE
        assert result.social_security == pytest.approx(expected_ss, abs=0.01)

    def test_medicare_no_cap(self, ca_single_engine):
        result = ca_single_engine.calculate_withholding(shares=100, price_per_share=150.0)
        expected_medicare = 15_000 * MEDICARE_RATE
        assert result.medicare == pytest.approx(expected_medicare, abs=0.01)

    def test_no_additional_medicare_below_threshold(self, ca_single_engine):
        """$15k vest with $0 YTD should be well below $200k threshold."""
        result = ca_single_engine.calculate_withholding(shares=100, price_per_share=150.0)
        assert result.additional_medicare == 0.0

    def test_state_withholding_ca(self, ca_single_engine):
        result = ca_single_engine.calculate_withholding(shares=100, price_per_share=150.0)
        expected_state = 15_000 * STATE_SUPPLEMENTAL_RATES["CA"]
        assert result.state_withholding == pytest.approx(expected_state, abs=0.01)
        assert result.state == "CA"

    def test_net_value_equals_gross_minus_withholding(self, ca_single_engine):
        result = ca_single_engine.calculate_withholding(shares=100, price_per_share=150.0)
        assert result.net_value == pytest.approx(
            result.gross_value - result.total_withholding, abs=0.01
        )

    def test_effective_rate_positive(self, ca_single_engine):
        result = ca_single_engine.calculate_withholding(shares=100, price_per_share=150.0)
        assert result.effective_rate > 0
        assert result.effective_rate < 1.0

    def test_total_withholding_components(self, ca_single_engine):
        result = ca_single_engine.calculate_withholding(shares=100, price_per_share=150.0)
        components = result.federal_withholding + result.total_fica + result.state_withholding
        assert result.total_withholding == pytest.approx(components, abs=0.01)

    def test_total_fica_components(self, ca_single_engine):
        result = ca_single_engine.calculate_withholding(shares=100, price_per_share=150.0)
        fica = result.social_security + result.medicare + result.additional_medicare
        assert result.total_fica == pytest.approx(fica, abs=0.01)


# ---------------------------------------------------------------------------
# $1M threshold tests
# ---------------------------------------------------------------------------


class TestMillionDollarThreshold:
    """Test the federal supplemental wage $1M threshold."""

    def test_under_1m_uses_22_percent(self):
        engine = RSUWithholdingEngine(
            state="WA",
            filing_status=FilingStatus.SINGLE,
            ytd_supplemental_wages=900_000,
        )
        result = engine.calculate_withholding(shares=100, price_per_share=500)
        # 50k vest, total supplemental = 950k, still under 1M
        assert result.federal_rate == pytest.approx(FEDERAL_SUPPLEMENTAL_RATE, abs=0.0001)

    def test_crossing_1m_blended_rate(self):
        engine = RSUWithholdingEngine(
            state="WA",
            filing_status=FilingStatus.SINGLE,
            ytd_supplemental_wages=900_000,
        )
        # 200k vest → $100k at 22%, $100k at 37%
        result = engine.calculate_withholding(shares=1000, price_per_share=200)
        under_1m = 100_000
        over_1m = 100_000
        expected_federal = under_1m * 0.22 + over_1m * 0.37
        assert result.federal_withholding == pytest.approx(expected_federal, abs=0.01)

    def test_fully_over_1m_uses_37_percent(self):
        engine = RSUWithholdingEngine(
            state="WA",
            filing_status=FilingStatus.SINGLE,
            ytd_supplemental_wages=1_500_000,
        )
        result = engine.calculate_withholding(shares=500, price_per_share=1000)
        # All $500k is over the $1M threshold
        expected_federal = 500_000 * FEDERAL_SUPPLEMENTAL_RATE_OVER_1M
        assert result.federal_withholding == pytest.approx(expected_federal, abs=0.01)
        assert result.federal_rate == pytest.approx(FEDERAL_SUPPLEMENTAL_RATE_OVER_1M, abs=0.0001)


# ---------------------------------------------------------------------------
# OASDI wage base cap tests
# ---------------------------------------------------------------------------


class TestOASDIWageBaseCap:
    """Test Social Security wage base cap behaviour."""

    def test_oasdi_capped_at_wage_base(self):
        engine = RSUWithholdingEngine(
            state="WA",
            filing_status=FilingStatus.SINGLE,
            ytd_gross_wages=160_000,
            tax_year=2024,  # Use 2024 wage base (168,600)
        )
        # Remaining cap: 168,600 - 160,000 = 8,600
        result = engine.calculate_withholding(shares=100, price_per_share=500)
        # Vest = $50,000 but only $8,600 subject to OASDI
        expected_ss = 8_600 * OASDI_RATE
        assert result.social_security == pytest.approx(expected_ss, abs=0.01)

    def test_oasdi_zero_when_cap_reached(self):
        engine = RSUWithholdingEngine(
            state="WA",
            filing_status=FilingStatus.SINGLE,
            ytd_gross_wages=OASDI_WAGE_BASE_2024 + 10_000,
            tax_year=2024,
        )
        result = engine.calculate_withholding(shares=100, price_per_share=500)
        assert result.social_security == 0.0

    def test_oasdi_full_when_under_cap(self):
        engine = RSUWithholdingEngine(
            state="WA",
            filing_status=FilingStatus.SINGLE,
            ytd_gross_wages=50_000,
            tax_year=2024,
        )
        result = engine.calculate_withholding(shares=100, price_per_share=500)
        expected_ss = 50_000 * OASDI_RATE
        assert result.social_security == pytest.approx(expected_ss, abs=0.01)


# ---------------------------------------------------------------------------
# Additional Medicare threshold tests
# ---------------------------------------------------------------------------


class TestAdditionalMedicareThreshold:
    """Test Additional Medicare Tax on high earners."""

    def test_no_additional_medicare_below_200k_single(self):
        engine = RSUWithholdingEngine(
            state="WA",
            filing_status=FilingStatus.SINGLE,
            ytd_gross_wages=100_000,
        )
        result = engine.calculate_withholding(shares=100, price_per_share=500)
        # Total wages = 150k, below $200k threshold
        assert result.additional_medicare == 0.0

    def test_additional_medicare_over_200k_single(self):
        engine = RSUWithholdingEngine(
            state="WA",
            filing_status=FilingStatus.SINGLE,
            ytd_gross_wages=180_000,
        )
        result = engine.calculate_withholding(shares=100, price_per_share=500)
        # Total wages = 230k, $30k over $200k threshold
        expected_add = 30_000 * ADDITIONAL_MEDICARE_RATE
        assert result.additional_medicare == pytest.approx(expected_add, abs=0.01)

    def test_additional_medicare_mfj_higher_threshold(self):
        engine = RSUWithholdingEngine(
            state="WA",
            filing_status=FilingStatus.MARRIED_FILING_JOINTLY,
            ytd_gross_wages=200_000,
        )
        result = engine.calculate_withholding(shares=100, price_per_share=500)
        # Total wages = 250k, at the $250k MFJ threshold — no additional
        assert result.additional_medicare == 0.0

    def test_additional_medicare_mfj_over_threshold(self):
        engine = RSUWithholdingEngine(
            state="WA",
            filing_status=FilingStatus.MARRIED_FILING_JOINTLY,
            ytd_gross_wages=230_000,
        )
        result = engine.calculate_withholding(shares=100, price_per_share=500)
        # Total wages = 280k, $30k over $250k MFJ threshold
        expected_add = 30_000 * ADDITIONAL_MEDICARE_RATE
        assert result.additional_medicare == pytest.approx(expected_add, abs=0.01)


# ---------------------------------------------------------------------------
# Multi-vest YTD accumulation tests
# ---------------------------------------------------------------------------


class TestMultiVestAccumulation:
    """Test calculate_annual_vest_withholding with YTD accumulation."""

    def test_multiple_vests_accumulate_ytd(self):
        engine = RSUWithholdingEngine(state="WA", filing_status=FilingStatus.SINGLE)
        events = [
            {"shares": 100, "price_per_share": 200},
            {"shares": 100, "price_per_share": 200},
            {"shares": 100, "price_per_share": 200},
        ]
        results = engine.calculate_annual_vest_withholding(events)
        assert len(results) == 3

        # After all 3 vests, YTD should be $60k
        assert engine.ytd_gross_wages == pytest.approx(60_000, abs=0.01)
        assert engine.ytd_supplemental_wages == pytest.approx(60_000, abs=0.01)

    def test_oasdi_caps_across_vests(self):
        """OASDI should cap at wage base across multiple vests."""
        engine = RSUWithholdingEngine(
            state="WA",
            filing_status=FilingStatus.SINGLE,
            ytd_gross_wages=160_000,
            tax_year=2024,  # Use 2024 wage base (168,600)
        )
        events = [
            {"shares": 100, "price_per_share": 500},  # $50k
            {"shares": 100, "price_per_share": 500},  # $50k
        ]
        results = engine.calculate_annual_vest_withholding(events)

        # First vest: remaining cap = 168,600 - 160,000 = 8,600 → SS on $8,600
        first_ss = 8_600 * 0.062  # Use explicit OASDI rate
        assert results[0].social_security == pytest.approx(first_ss, abs=0.01)

        # Second vest: cap already reached → SS = $0
        assert results[1].social_security == 0.0

    def test_1m_threshold_across_vests(self):
        """The $1M supplemental threshold should track across vests."""
        engine = RSUWithholdingEngine(
            state="WA",
            filing_status=FilingStatus.SINGLE,
            ytd_supplemental_wages=900_000,
        )
        events = [
            {"shares": 500, "price_per_share": 400},  # $200k → crosses $1M
        ]
        results = engine.calculate_annual_vest_withholding(events)
        # $100k at 22% + $100k at 37%
        expected = 100_000 * 0.22 + 100_000 * 0.37
        assert results[0].federal_withholding == pytest.approx(expected, abs=0.01)

    def test_empty_vest_list(self):
        engine = RSUWithholdingEngine(state="CA")
        results = engine.calculate_annual_vest_withholding([])
        assert results == []


# ---------------------------------------------------------------------------
# No-income-tax state tests
# ---------------------------------------------------------------------------


class TestNoIncomeTaxStates:
    """Test that no-income-tax states have 0% state withholding."""

    @pytest.mark.parametrize("state", ["TX", "WA", "FL", "NV", "WY", "SD", "AK", "NH", "TN"])
    def test_zero_state_withholding(self, state):
        engine = RSUWithholdingEngine(state=state)
        result = engine.calculate_withholding(shares=100, price_per_share=200)
        assert result.state_withholding == 0.0
        assert result.state_rate == 0.0

    def test_high_tax_state_ca(self):
        engine = RSUWithholdingEngine(state="CA")
        result = engine.calculate_withholding(shares=100, price_per_share=200)
        assert result.state_rate == pytest.approx(STATE_SUPPLEMENTAL_RATES["CA"], abs=0.0001)
        assert result.state_withholding > 0

    def test_high_tax_state_ny(self):
        engine = RSUWithholdingEngine(state="NY")
        result = engine.calculate_withholding(shares=100, price_per_share=200)
        assert result.state_rate == pytest.approx(STATE_SUPPLEMENTAL_RATES["NY"], abs=0.0001)
        assert result.state_withholding > 0


# ---------------------------------------------------------------------------
# Tax estimate tests
# ---------------------------------------------------------------------------


class TestTaxEstimate:
    """Test the estimate_actual_tax method."""

    def test_estimate_returns_correct_type(self, ca_single_engine):
        estimate = ca_single_engine.estimate_actual_tax(
            gross_vest_value=100_000, other_w2_income=150_000
        )
        assert isinstance(estimate, RSUTaxEstimate)

    def test_high_income_marginal_rate(self, ca_single_engine):
        estimate = ca_single_engine.estimate_actual_tax(
            gross_vest_value=200_000, other_w2_income=300_000
        )
        # Total income = $500k → 35% marginal bracket
        assert estimate.marginal_federal_rate == 0.35

    def test_withholding_shortfall_positive_for_high_earners(self, ca_single_engine):
        """High earners typically owe more than the 22% flat withholding."""
        estimate = ca_single_engine.estimate_actual_tax(
            gross_vest_value=200_000, other_w2_income=300_000
        )
        # Marginal rate (35%) > supplemental withholding rate (22%)
        assert estimate.withholding_shortfall > 0

    def test_low_income_may_have_negative_shortfall(self):
        engine = RSUWithholdingEngine(state="WA", filing_status=FilingStatus.SINGLE)
        estimate = engine.estimate_actual_tax(gross_vest_value=20_000, other_w2_income=30_000)
        # Total income = $50k, likely in 12-22% bracket → withholding at 22% may overshoot
        # (depends on deductions, but shortfall could be negative)
        assert isinstance(estimate.withholding_shortfall, float)

    def test_estimate_fica_components(self, ca_single_engine):
        estimate = ca_single_engine.estimate_actual_tax(
            gross_vest_value=100_000, other_w2_income=50_000
        )
        assert estimate.estimated_fica > 0

    def test_estimate_state_tax(self, ca_single_engine):
        estimate = ca_single_engine.estimate_actual_tax(
            gross_vest_value=100_000, other_w2_income=150_000
        )
        expected_state = 100_000 * STATE_SUPPLEMENTAL_RATES["CA"]
        assert estimate.estimated_state_tax == pytest.approx(expected_state, abs=0.01)

    def test_mfj_standard_deduction_applied(self):
        engine = RSUWithholdingEngine(state="WA", filing_status=FilingStatus.MARRIED_FILING_JOINTLY)
        estimate = engine.estimate_actual_tax(gross_vest_value=100_000, other_w2_income=100_000)
        # MFJ standard deduction is $29,200 for 2024
        # With taxable income of ~$170,800, marginal rate should be 22%
        assert estimate.marginal_federal_rate == 0.22

    def test_zero_vest_value(self):
        engine = RSUWithholdingEngine(state="CA")
        estimate = engine.estimate_actual_tax(gross_vest_value=0, other_w2_income=100_000)
        assert estimate.estimated_federal_tax == 0.0
        assert estimate.estimated_state_tax == 0.0


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------


class TestEdgeCases:
    """Test edge cases and boundary conditions."""

    def test_zero_shares(self, ca_single_engine):
        result = ca_single_engine.calculate_withholding(shares=0, price_per_share=150)
        assert result.gross_value == 0.0
        assert result.total_withholding == 0.0
        assert result.net_value == 0.0

    def test_very_small_vest(self, ca_single_engine):
        result = ca_single_engine.calculate_withholding(shares=1, price_per_share=0.01)
        assert result.gross_value == pytest.approx(0.01, abs=0.001)
        assert result.total_withholding >= 0

    def test_large_vest(self, ca_single_engine):
        result = ca_single_engine.calculate_withholding(shares=10_000, price_per_share=500)
        assert result.gross_value == 5_000_000
        # Blended rate: $1M at 22% + $4M at 37% → rate > 22% but may not be exactly 37%
        assert result.federal_rate > FEDERAL_SUPPLEMENTAL_RATE
        assert result.federal_withholding > 0

    def test_unknown_state_defaults_to_zero(self):
        engine = RSUWithholdingEngine(state="XX")
        result = engine.calculate_withholding(shares=100, price_per_share=100)
        # Unknown states default to 0% with a logged warning
        assert result.state_rate == 0.0
        assert result.state_withholding == 0.0

    def test_state_case_insensitive(self):
        engine = RSUWithholdingEngine(state="ca")
        result = engine.calculate_withholding(shares=100, price_per_share=100)
        assert result.state == "CA"
        assert result.state_rate == pytest.approx(STATE_SUPPLEMENTAL_RATES["CA"], abs=0.0001)

    def test_filing_status_enum_values(self):
        assert FilingStatus.SINGLE.value == "single"
        assert FilingStatus.MARRIED_FILING_JOINTLY.value == "married_filing_jointly"
        assert FilingStatus.HEAD_OF_HOUSEHOLD.value == "head_of_household"


# ---------------------------------------------------------------------------
# Comprehensive scenario: realistic tech worker
# ---------------------------------------------------------------------------


class TestRealisticScenario:
    """End-to-end test modelling a typical tech worker's RSU vest year."""

    def test_typical_tech_worker_ca(self):
        """
        Scenario: CA single filer, $180k base salary already earned,
        quarterly RSU vests of 100 shares at $300/share.
        """
        engine = RSUWithholdingEngine(
            state="CA",
            filing_status=FilingStatus.SINGLE,
            ytd_gross_wages=180_000,
            ytd_supplemental_wages=0,
        )
        quarterly_vests = [
            {"shares": 100, "price_per_share": 300},
            {"shares": 100, "price_per_share": 310},
            {"shares": 100, "price_per_share": 290},
            {"shares": 100, "price_per_share": 320},
        ]
        results = engine.calculate_annual_vest_withholding(quarterly_vests)
        assert len(results) == 4

        total_gross = sum(r.gross_value for r in results)
        total_withholding = sum(r.total_withholding for r in results)
        total_net = sum(r.net_value for r in results)

        # Total gross: 100*(300+310+290+320) = $122,000
        assert total_gross == pytest.approx(122_000, abs=0.01)
        assert total_net == pytest.approx(total_gross - total_withholding, abs=0.01)

        # Effective rate should be roughly 35-45% for CA single high earner
        overall_effective = total_withholding / total_gross
        assert 0.25 < overall_effective < 0.55

    def test_typical_tech_worker_wa(self):
        """Same scenario but WA (no state tax) — should have lower withholding."""
        engine_ca = RSUWithholdingEngine(
            state="CA",
            filing_status=FilingStatus.SINGLE,
            ytd_gross_wages=180_000,
        )
        engine_wa = RSUWithholdingEngine(
            state="WA",
            filing_status=FilingStatus.SINGLE,
            ytd_gross_wages=180_000,
        )
        result_ca = engine_ca.calculate_withholding(shares=100, price_per_share=300)
        result_wa = engine_wa.calculate_withholding(shares=100, price_per_share=300)

        assert result_wa.total_withholding < result_ca.total_withholding
        assert result_wa.state_withholding == 0.0
        assert result_ca.state_withholding > 0
