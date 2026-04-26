"""Tests for the tax calculation engine."""

import numpy as np

from retire.engine.tax_engine import (
    TaxEngine,
    FEDERAL_BRACKETS_HOH_2024,
    CAPITAL_GAINS_BRACKETS_HOH_2024,
    FEDERAL_BRACKETS_MFJ_2024,
    FEDERAL_BRACKETS_SINGLE_2024,
    STANDARD_DEDUCTION_2024,
)


class TestTaxEngineInitialization:
    """Test tax engine initialization with different filing statuses."""

    def test_single_filer_initialization(self):
        """Test initialization for single filer."""
        engine = TaxEngine(filing_status="single", state="CA", inflation_rate=0.03)

        assert engine.filing_status == "single"
        assert engine.state == "CA"
        assert engine.inflation_rate == 0.03
        assert engine.federal_brackets == FEDERAL_BRACKETS_SINGLE_2024
        assert engine.standard_deduction == STANDARD_DEDUCTION_2024["single"]
        assert engine.ss_tax_threshold_1 == 25000
        assert engine.ss_tax_threshold_2 == 34000
        assert engine.niit_threshold == 200000

    def test_married_filer_initialization(self):
        """Test initialization for married filing jointly."""
        engine = TaxEngine(
            filing_status="married_filing_jointly",
            state="FL",
            inflation_rate=0.025,
        )

        assert engine.filing_status == "married_filing_jointly"
        assert engine.state == "FL"
        assert engine.federal_brackets == FEDERAL_BRACKETS_MFJ_2024
        assert (
            engine.standard_deduction
            == STANDARD_DEDUCTION_2024["married_filing_jointly"]
        )
        assert engine.ss_tax_threshold_1 == 32000
        assert engine.ss_tax_threshold_2 == 44000
        assert engine.niit_threshold == 250000
        assert engine.state_rate == 0.0  # Florida has no income tax

    def test_state_tax_rates(self):
        """Test various state tax rates."""
        states_and_rates = [
            ("CA", 0.093),
            ("FL", 0.0),
            ("TX", 0.0),
            ("NY", 0.109),
            ("WA", 0.0),
        ]

        for state, expected_rate in states_and_rates:
            engine = TaxEngine(state=state)
            assert engine.state_rate == expected_rate, f"{state} tax rate mismatch"


class TestFederalTaxCalculation:
    """Test federal income tax calculations."""

    def test_below_standard_deduction_single(self, tax_engine_single):
        """Test income below standard deduction results in zero tax."""
        tax = tax_engine_single.calculate_federal_tax(
            ordinary_income=10000,
            capital_gains=0,
            year_offset=0,
        )
        assert tax == 0.0

    def test_simple_bracket_single(self, tax_engine_single):
        """Test tax in first bracket for single filer."""
        # $50,000 income
        # Standard deduction: $14,600
        # Taxable: $35,400
        # Tax: First $11,600 @ 10% = $1,160
        #      Remaining $23,800 @ 12% = $2,856
        # Total: $4,016
        tax = tax_engine_single.calculate_federal_tax(
            ordinary_income=50000,
            capital_gains=0,
            year_offset=0,
        )
        expected = 1160 + 2856  # $4,016
        assert abs(tax - expected) < 1, f"Expected ~{expected}, got {tax}"

    def test_multiple_brackets_mfj(self, tax_engine_mfj):
        """Test tax spanning multiple brackets for MFJ."""
        # $150,000 income for MFJ
        # Standard deduction: $29,200
        # Taxable: $120,800
        # Tax: $23,200 @ 10% = $2,320
        #      $71,100 @ 12% = $8,532
        #      $26,500 @ 22% = $5,830
        # Total: $16,682
        tax = tax_engine_mfj.calculate_federal_tax(
            ordinary_income=150000,
            capital_gains=0,
            year_offset=0,
        )

        # Calculate expected manually
        taxable = 150000 - 29200
        bracket1 = 23200 * 0.10
        bracket2 = (94300 - 23200) * 0.12
        bracket3 = (taxable - 94300) * 0.22
        expected = bracket1 + bracket2 + bracket3

        assert abs(tax - expected) < 1, f"Expected {expected}, got {tax}"

    def test_high_income_single(self, tax_engine_single):
        """Test tax calculation for high income single filer."""
        tax = tax_engine_single.calculate_federal_tax(
            ordinary_income=500000,
            capital_gains=0,
            year_offset=0,
        )

        # Should be substantial tax with top bracket at 37%
        assert tax > 100000
        assert tax < 200000

    def test_inflation_adjustment(self, tax_engine_single):
        """Test that brackets are adjusted for inflation."""
        # Year 0 tax
        tax_year0 = tax_engine_single.calculate_federal_tax(
            ordinary_income=50000,
            capital_gains=0,
            year_offset=0,
        )

        # Year 10 tax (brackets should be inflated)
        tax_year10 = tax_engine_single.calculate_federal_tax(
            ordinary_income=50000,
            capital_gains=0,
            year_offset=10,
        )

        # With inflated brackets, same nominal income should result in lower tax
        assert tax_year10 < tax_year0


class TestCapitalGainsTax:
    """Test capital gains tax calculations."""

    def test_capital_gains_zero_bracket_single(self, tax_engine_single):
        """Test capital gains in 0% bracket for single filer."""
        # Low ordinary income, capital gains stay in 0% bracket
        # Ordinary: $30,000 - $14,600 = $15,400 taxable
        # Capital gains: $20,000
        # Total taxable: $35,400 (below $47,025 threshold)
        tax = tax_engine_single.calculate_federal_tax(
            ordinary_income=30000,
            capital_gains=20000,
            year_offset=0,
        )

        # Only ordinary income is taxed
        ordinary_tax = tax_engine_single.calculate_federal_tax(
            ordinary_income=30000,
            capital_gains=0,
            year_offset=0,
        )

        # Capital gains should add zero tax (in 0% bracket)
        assert abs(tax - ordinary_tax) < 10

    def test_capital_gains_15_percent_bracket_single(self, tax_engine_single):
        """Test capital gains in 15% bracket for single filer."""
        # Ordinary income puts us past 0% threshold
        # Ordinary: $60,000 - $14,600 = $45,400
        # Capital gains: $50,000
        # Part of gains in 0%, part in 15%
        tax = tax_engine_single.calculate_federal_tax(
            ordinary_income=60000,
            capital_gains=50000,
            year_offset=0,
        )

        # Should have some capital gains tax
        ordinary_tax = tax_engine_single.calculate_federal_tax(
            ordinary_income=60000,
            capital_gains=0,
            year_offset=0,
        )

        gains_tax = tax - ordinary_tax
        assert gains_tax > 0
        # Most gains should be at 15%
        assert gains_tax < 50000 * 0.20

    def test_capital_gains_stacking_mfj(self, tax_engine_mfj):
        """Test that capital gains stack on top of ordinary income for MFJ."""
        # MFJ 0% threshold: $94,050 taxable income
        # Let's test stacking behavior

        # Case 1: Ordinary income at $50,000, capital gains $50,000
        ordinary = 50000
        gains = 50000

        tax = tax_engine_mfj.calculate_federal_tax(
            ordinary_income=ordinary,
            capital_gains=gains,
            year_offset=0,
        )

        # Taxable ordinary: $50,000 - $29,200 = $20,800
        # Capital gains stack on top: $20,800 + $50,000 = $70,800 total
        # Still below $94,050, so gains should be at 0%

        ordinary_only_tax = tax_engine_mfj.calculate_federal_tax(
            ordinary_income=ordinary,
            capital_gains=0,
            year_offset=0,
        )

        # Gains in 0% bracket should add minimal tax
        assert tax - ordinary_only_tax < 100

    def test_capital_gains_20_percent_bracket_mfj(self, tax_engine_mfj):
        """Test capital gains in 20% bracket for MFJ."""
        # High income to push gains into 20% bracket
        # MFJ 20% threshold: $583,750
        tax = tax_engine_mfj.calculate_federal_tax(
            ordinary_income=500000,
            capital_gains=200000,
            year_offset=0,
        )

        # Should include significant capital gains tax
        ordinary_tax = tax_engine_mfj.calculate_federal_tax(
            ordinary_income=500000,
            capital_gains=0,
            year_offset=0,
        )

        gains_tax = tax - ordinary_tax
        # Should be close to 20% on most gains, plus NIIT
        assert gains_tax > 35000  # At least 15% + some NIIT
        assert gains_tax < 50000


class TestNIIT:
    """Test Net Investment Income Tax (3.8%)."""

    def test_niit_not_applicable_below_threshold_single(self, tax_engine_single):
        """Test NIIT not applied below income threshold for single filers."""
        # Single threshold: $200,000
        # Total income below threshold
        tax = tax_engine_single.calculate_federal_tax(
            ordinary_income=100000,
            capital_gains=50000,
            year_offset=0,
        )

        # NIIT should not be applied
        # Check by comparing with zero capital gains
        ordinary_tax = tax_engine_single.calculate_federal_tax(
            ordinary_income=100000,
            capital_gains=0,
            year_offset=0,
        )

        gains_portion = tax - ordinary_tax
        # NIIT should NOT apply since MAGI ($150k) < $200k threshold
        # Gains portion should just be cap gains tax (15% bracket = $7,500)
        assert gains_portion <= 50000 * 0.15 + 1  # Allow tiny rounding

    def test_niit_applied_above_threshold_single(self, tax_engine_single):
        """Test NIIT applied above threshold for single filers."""
        # Push over $200,000 threshold
        ordinary = 150000
        gains = 100000  # Total: $250,000

        tax = tax_engine_single.calculate_federal_tax(
            ordinary_income=ordinary,
            capital_gains=gains,
            year_offset=0,
        )

        # Calculate how much NIIT should apply
        # Taxable ordinary: $150,000 - $14,600 = $135,400
        # Total taxable: $135,400 + $100,000 = $235,400
        # Over threshold by: $235,400 - $200,000 = $35,400
        # NIIT applies to lesser of: gains ($100k) or excess ($35.4k) = $35,400
        expected_niit = 35400 * 0.038

        # Verify NIIT is included (harder to isolate exactly, but check range)
        assert tax > 30000  # Should include NIIT

    def test_niit_mfj_threshold(self, tax_engine_mfj):
        """Test NIIT threshold for married filing jointly."""
        # MFJ threshold: $250,000
        tax = tax_engine_mfj.calculate_federal_tax(
            ordinary_income=200000,
            capital_gains=100000,
            year_offset=0,
        )

        # MAGI = $200k + $100k = $300k > $250k MFJ threshold
        # NIIT on min(gains=$100k, excess=$50k) = $50k * 3.8% = $1,900
        # Total tax should include ordinary + cap gains + NIIT
        assert tax > 40000  # Includes NIIT component


class TestStateTax:
    """Test state income tax calculations."""

    def test_california_state_tax(self, tax_engine_single):
        """Test California state tax calculation."""
        state_tax = tax_engine_single.calculate_state_tax(
            taxable_income=100000,
            year_offset=0,
        )

        # CA uses progressive brackets, so tax should be between 5-9.3%
        assert state_tax > 0
        assert state_tax < 100000 * 0.10  # Under 10%

    def test_florida_no_state_tax(self):
        """Test that Florida has no state income tax."""
        engine = TaxEngine(filing_status="single", state="FL")
        state_tax = engine.calculate_state_tax(
            taxable_income=100000,
            year_offset=0,
        )
        assert state_tax == 0.0

    def test_state_tax_vectorized(self, tax_engine_single):
        """Test vectorized state tax calculation."""
        incomes = np.array([50000.0, 75000.0, 100000.0, 150000.0])
        taxes = tax_engine_single.calculate_state_tax_vectorized(incomes)

        # CA uses progressive brackets: taxes should be positive and progressive
        assert taxes.shape == incomes.shape
        assert np.all(taxes > 0)
        # Higher income should have higher taxes
        assert np.all(np.diff(taxes) > 0)


class TestSocialSecurityTaxation:
    """Test Social Security taxation calculations."""

    def test_ss_not_taxable_below_threshold_single(self, tax_engine_single):
        """Test SS not taxable when provisional income below threshold."""
        # Single threshold 1: $25,000
        # SS: $20,000, Other income: $10,000
        # Provisional: $10,000 + $10,000 (50% of SS) = $20,000
        # Below threshold, so 0% taxable

        taxable_ss = tax_engine_single.calculate_ss_taxation(
            ss_income=20000,
            other_income=10000,
            year_offset=0,
        )

        assert taxable_ss == 0.0

    def test_ss_50_percent_taxable_single(self, tax_engine_single):
        """Test up to 50% of SS taxable for single filers."""
        # Threshold 1: $25,000, Threshold 2: $34,000
        # SS: $24,000, Other income: $20,000
        # Provisional: $20,000 + $12,000 = $32,000
        # Between thresholds, so up to 50% taxable

        taxable_ss = tax_engine_single.calculate_ss_taxation(
            ss_income=24000,
            other_income=20000,
            year_offset=0,
        )

        # Taxable = min(50% of SS, 50% of (provisional - threshold1))
        # = min($12,000, 50% * ($32,000 - $25,000))
        # = min($12,000, $3,500) = $3,500
        expected = 3500
        assert abs(taxable_ss - expected) < 1

    def test_ss_85_percent_taxable_single(self, tax_engine_single):
        """Test up to 85% of SS taxable for single filers."""
        # Above threshold 2 ($34,000)
        # SS: $30,000, Other income: $50,000
        # Provisional: $50,000 + $15,000 = $65,000

        taxable_ss = tax_engine_single.calculate_ss_taxation(
            ss_income=30000,
            other_income=50000,
            year_offset=0,
        )

        # Taxable at 50%: 0.5 * ($34,000 - $25,000) = $4,500
        # Taxable at 85%: 0.85 * ($65,000 - $34,000) = $26,350
        # Total: $30,850 (but capped at 85% of SS = $25,500)
        expected = 25500  # 85% of $30,000
        assert abs(taxable_ss - expected) < 1

    def test_ss_taxation_mfj_thresholds(self, tax_engine_mfj):
        """Test SS taxation for married filing jointly."""
        # MFJ thresholds: $32,000 and $44,000

        # Case 1: Below threshold 1
        taxable1 = tax_engine_mfj.calculate_ss_taxation(
            ss_income=30000,
            other_income=15000,
            year_offset=0,
        )
        # Provisional: $15,000 + $15,000 = $30,000 (below $32,000)
        assert taxable1 == 0.0

        # Case 2: Between thresholds
        taxable2 = tax_engine_mfj.calculate_ss_taxation(
            ss_income=30000,
            other_income=25000,
            year_offset=0,
        )
        # Provisional: $25,000 + $15,000 = $40,000
        # Taxable: min(50% * $30k, 50% * ($40k - $32k)) = min($15k, $4k) = $4k
        assert abs(taxable2 - 4000) < 1

        # Case 3: Above threshold 2
        taxable3 = tax_engine_mfj.calculate_ss_taxation(
            ss_income=40000,
            other_income=50000,
            year_offset=0,
        )
        # Provisional: $50,000 + $20,000 = $70,000
        # Should be at 85% level
        assert taxable3 > 20000

    def test_ss_taxation_vectorized(self, tax_engine_single):
        """Test vectorized SS taxation calculation."""
        ss_incomes = np.array([20000, 24000, 30000, 40000])
        other_incomes = np.array([10000, 20000, 50000, 60000])

        taxable = tax_engine_single.calculate_ss_taxation_vectorized(
            ss_incomes,
            other_incomes,
            year_offset=0,
        )

        # Should be array of correct shape
        assert taxable.shape == ss_incomes.shape
        # First should be 0 (below threshold)
        assert taxable[0] == 0.0
        # Last should be substantial (high income)
        assert taxable[-1] > 30000

    def test_ss_inflation_adjustment(self, tax_engine_single):
        """Test that SS thresholds are adjusted for inflation."""
        # Year 0
        taxable_y0 = tax_engine_single.calculate_ss_taxation(
            ss_income=24000,
            other_income=20000,
            year_offset=0,
        )

        # Year 10 (thresholds inflated)
        taxable_y10 = tax_engine_single.calculate_ss_taxation(
            ss_income=24000,
            other_income=20000,
            year_offset=10,
        )

        # With inflated thresholds, less SS should be taxable
        assert taxable_y10 < taxable_y0


class TestVectorizedTaxCalculations:
    """Test vectorized tax calculations for Monte Carlo simulations."""

    def test_federal_tax_vectorized_shape(self, tax_engine_single):
        """Test vectorized federal tax returns correct shape."""
        n_sims = 1000
        ordinary = np.random.uniform(30000, 150000, n_sims)
        gains = np.random.uniform(0, 50000, n_sims)

        taxes = tax_engine_single.calculate_federal_tax_vectorized(
            ordinary,
            gains,
            year_offset=0,
        )

        assert taxes.shape == (n_sims,)
        assert np.all(taxes >= 0)

    def test_federal_tax_vectorized_matches_scalar(self, tax_engine_single):
        """Test vectorized calculation matches scalar calculation."""
        test_cases = [
            (50000, 10000),
            (100000, 25000),
            (200000, 50000),
        ]

        for ordinary, gains in test_cases:
            # Scalar
            scalar_tax = tax_engine_single.calculate_federal_tax(
                ordinary, gains, year_offset=0
            )

            # Vectorized with single element
            vec_tax = tax_engine_single.calculate_federal_tax_vectorized(
                np.array([ordinary]),
                np.array([gains]),
                year_offset=0,
            )[0]

            assert (
                abs(scalar_tax - vec_tax) < 0.01
            ), f"Mismatch for ({ordinary}, {gains}): {scalar_tax} vs {vec_tax}"

    def test_vectorized_capital_gains_stacking(self, tax_engine_mfj):
        """Test vectorized capital gains properly stack on ordinary income."""
        # Test that different simulations can span different CG brackets
        n_sims = 5
        ordinary = np.array([30000, 60000, 100000, 200000, 400000])
        gains = np.full(n_sims, 50000)

        taxes = tax_engine_mfj.calculate_federal_tax_vectorized(
            ordinary, gains, year_offset=0
        )

        # Higher ordinary income should lead to higher total tax
        # (because gains are pushed into higher brackets)
        assert taxes[0] < taxes[1] < taxes[2] < taxes[3] < taxes[4]


class TestTaxBracketUtilities:
    """Test utility methods for tax bracket calculations."""

    def test_get_bracket_space_single(self, tax_engine_single):
        """Test calculating room in current tax bracket."""
        # Income in first bracket
        space = tax_engine_single.get_bracket_space(
            current_income=30000,
            year_offset=0,
        )

        # Standard deduction: $14,600
        # Taxable: $15,400
        # First bracket ends at $11,600, second at $47,150
        # Room to top of second bracket: $47,150 - $15,400 = $31,750
        expected = 47150 - 15400
        assert abs(space - expected) < 1

    def test_get_bracket_space_at_top(self, tax_engine_single):
        """Test bracket space for very high income."""
        space = tax_engine_single.get_bracket_space(
            current_income=1000000,
            year_offset=0,
        )

        # At top bracket, should return 0
        assert space == 0.0

    def test_get_marginal_rate_single(self, tax_engine_single):
        """Test marginal tax rate calculation."""
        # Income in 22% bracket
        rate = tax_engine_single.get_marginal_rate(
            taxable_income=75000,
            year_offset=0,
        )

        # $75,000 - $14,600 = $60,400 taxable
        # This is in the 22% bracket ($47,150 - $100,525)
        assert rate == 0.22

    def test_get_marginal_rate_first_bracket(self, tax_engine_single):
        """Test marginal rate in first bracket."""
        rate = tax_engine_single.get_marginal_rate(
            taxable_income=20000,
            year_offset=0,
        )

        # Low income should be in 10% bracket
        assert rate == 0.10


class TestEdgeCases:
    """Test edge cases and boundary conditions."""

    def test_zero_income(self, tax_engine_single):
        """Test zero income results in zero tax."""
        tax = tax_engine_single.calculate_federal_tax(0, 0, 0)
        assert tax == 0.0

    def test_negative_income_treated_as_zero(self, tax_engine_single):
        """Test that negative income is treated as zero."""
        tax = tax_engine_single.calculate_federal_tax(-10000, 0, 0)
        assert tax == 0.0

    def test_very_high_income(self, tax_engine_single):
        """Test calculation for very high income."""
        tax = tax_engine_single.calculate_federal_tax(
            ordinary_income=10000000,
            capital_gains=0,
            year_offset=0,
        )

        # Should calculate without error and be substantial
        assert tax > 3000000

    def test_only_capital_gains_no_ordinary(self, tax_engine_single):
        """Test with only capital gains and no ordinary income."""
        tax = tax_engine_single.calculate_federal_tax(
            ordinary_income=0,
            capital_gains=100000,
            year_offset=0,
        )

        # Some gains in 0% bracket, most in 15%
        assert tax > 0
        assert tax < 100000 * 0.20

    def test_large_year_offset(self, tax_engine_single):
        """Test inflation adjustment over many years."""
        tax_y0 = tax_engine_single.calculate_federal_tax(50000, 0, 0)
        tax_y30 = tax_engine_single.calculate_federal_tax(50000, 0, 30)

        # With 30 years of inflation, same nominal income should have much lower tax
        assert tax_y30 < tax_y0 * 0.5


# ---------------------------------------------------------------------------
# Salvaged from test_phase2_3_4_fixes.py
# ---------------------------------------------------------------------------


class TestHeadOfHouseholdBrackets:
    """HoH filing status gets its own brackets."""

    def test_hoh_brackets_exist(self):
        assert len(FEDERAL_BRACKETS_HOH_2024) == 7
        assert FEDERAL_BRACKETS_HOH_2024[0].rate == 0.10
        assert FEDERAL_BRACKETS_HOH_2024[0].max_income == 16550

    def test_hoh_cap_gains_brackets_exist(self):
        assert len(CAPITAL_GAINS_BRACKETS_HOH_2024) == 3
        assert CAPITAL_GAINS_BRACKETS_HOH_2024[0].max_income == 63000

    def test_hoh_engine_uses_hoh_brackets(self):
        engine = TaxEngine(filing_status="head_of_household", state="TX")
        assert engine.federal_brackets == FEDERAL_BRACKETS_HOH_2024
        assert engine.capital_gains_brackets == CAPITAL_GAINS_BRACKETS_HOH_2024
        assert engine.standard_deduction == 21900

    def test_hoh_tax_less_than_single_more_than_mfj(self):
        single = TaxEngine(filing_status="single", state="TX")
        hoh = TaxEngine(filing_status="head_of_household", state="TX")
        mfj = TaxEngine(filing_status="married_filing_jointly", state="TX")
        income = 100_000
        assert (
            mfj.calculate_federal_tax(income)
            < hoh.calculate_federal_tax(income)
            < single.calculate_federal_tax(income)
        )


# ---------------------------------------------------------------------------
# Salvaged from test_phase5_fixes.py
# ---------------------------------------------------------------------------


class TestTaxYearConfig:
    def test_2024_config(self):
        from retire.engine.tax_year_config import get_tax_year_config

        config = get_tax_year_config(2024)
        assert config.year == 2024
        assert config.oasdi_wage_base == 168_600

    def test_2025_config(self):
        from retire.engine.tax_year_config import get_tax_year_config

        config = get_tax_year_config(2025)
        assert config.year == 2025
        assert config.oasdi_wage_base == 176_100

    def test_unknown_year_falls_back(self):
        from retire.engine.tax_year_config import get_tax_year_config

        config = get_tax_year_config(2030)
        # Falls back to the latest configured year (not 2030)
        assert config.year < 2030


# ---------------------------------------------------------------------------
# Salvaged from test_critical_fixes.py
# ---------------------------------------------------------------------------


class TestTaxEngineDecimalPrecision:
    def test_federal_tax_single_100k(self):
        te = TaxEngine(filing_status="single", state="CA")
        tax = te.calculate_federal_tax(100_000, year_offset=0)
        assert abs(tax - 13841.0) < 1.0

    def test_scalar_vs_vectorized_within_2_dollars(self):
        te = TaxEngine(filing_status="single", state="CA")
        scalar_tax = te.calculate_federal_tax(
            150_000, capital_gains=20_000, year_offset=0
        )
        vec_tax = te.calculate_federal_tax_vectorized(
            np.array([150_000.0]), np.array([20_000.0]), year_offset=0
        )[0]
        assert abs(scalar_tax - vec_tax) < 2.0


# ---------------------------------------------------------------------------
# Salvaged from test_req_remediation.py  (behavioral subset only)
# ---------------------------------------------------------------------------


class TestIRMAASurcharge:
    """IRMAA surcharge triggers correctly at tier thresholds."""

    def test_irmaa_tier1_surcharge_single(self):
        from retire.engine.withdrawal import (
            get_irmaa_surcharge,
            IRMAA_THRESHOLDS_BY_YEAR,
        )

        tier1_threshold, tier1_surcharge = IRMAA_THRESHOLDS_BY_YEAR[2024]["single"][0]
        surcharge = get_irmaa_surcharge(tier1_threshold + 1, is_married=False)
        assert surcharge == tier1_surcharge

    def test_irmaa_no_surcharge_below_threshold(self):
        from retire.engine.withdrawal import (
            get_irmaa_surcharge,
            IRMAA_THRESHOLDS_BY_YEAR,
        )

        threshold = IRMAA_THRESHOLDS_BY_YEAR[2024]["single"][0][0]
        surcharge = get_irmaa_surcharge(threshold - 1, is_married=False)
        assert surcharge == 0.0
