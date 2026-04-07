"""
Property-Based Tests for Tax Calculations (TEST-001)

Uses hypothesis library for property-based testing of tax engine.
These tests verify fundamental properties that should always hold:
- Monotonicity: Tax should never decrease when income increases
- Non-negativity: Tax should never be negative
- Bounded: Tax should never exceed income
- Progressive: Effective rate should increase with income (mostly)
"""

import pytest
from hypothesis import given, strategies as st, settings, assume

from retire.engine.tax_engine import TaxEngine


# PROPERTY-BASED TESTS FOR FEDERAL TAX

class TestTaxEngineProperties:
    """Property-based tests for TaxEngine."""

    @given(
        income=st.floats(min_value=0, max_value=10_000_000, allow_nan=False, allow_infinity=False),
        capital_gains=st.floats(min_value=0, max_value=5_000_000, allow_nan=False, allow_infinity=False),
    )
    @settings(max_examples=100)
    def test_federal_tax_non_negative(self, income: float, capital_gains: float):
        """Federal tax should never be negative."""
        engine = TaxEngine(filing_status="married_filing_jointly", state="CA")
        tax = engine.calculate_federal_tax(income, capital_gains)
        assert tax >= 0, f"Tax {tax} is negative for income={income}, cap_gains={capital_gains}"

    @given(
        income=st.floats(min_value=0, max_value=10_000_000, allow_nan=False, allow_infinity=False),
        capital_gains=st.floats(min_value=0, max_value=5_000_000, allow_nan=False, allow_infinity=False),
    )
    @settings(max_examples=100)
    def test_federal_tax_bounded_by_income(self, income: float, capital_gains: float):
        """Federal tax should never exceed total income."""
        engine = TaxEngine(filing_status="married_filing_jointly", state="CA")
        tax = engine.calculate_federal_tax(income, capital_gains)
        total_income = income + capital_gains
        # Allow small epsilon for floating point errors
        assert tax <= total_income + 0.01, f"Tax {tax} exceeds income {total_income}"

    @given(
        income=st.floats(min_value=0, max_value=5_000_000, allow_nan=False, allow_infinity=False),
        increment=st.floats(min_value=100, max_value=100_000, allow_nan=False, allow_infinity=False),
    )
    @settings(max_examples=100)
    def test_federal_tax_monotonic_increasing(self, income: float, increment: float):
        """Federal tax should never decrease when income increases."""
        engine = TaxEngine(filing_status="married_filing_jointly", state="CA")

        tax1 = engine.calculate_federal_tax(income, 0)
        tax2 = engine.calculate_federal_tax(income + increment, 0)

        # Tax should either increase or stay the same (never decrease)
        assert tax2 >= tax1 - 0.01, f"Tax decreased from {tax1} to {tax2} when income increased by {increment}"

    @given(
        income=st.floats(min_value=50_000, max_value=5_000_000, allow_nan=False, allow_infinity=False),
    )
    @settings(max_examples=50)
    def test_effective_rate_bounded(self, income: float):
        """Effective tax rate should be between 0% and top marginal rate."""
        engine = TaxEngine(filing_status="married_filing_jointly", state="CA")
        tax = engine.calculate_federal_tax(income, 0)

        # Effective rate is tax / income
        effective_rate = tax / income if income > 0 else 0

        # Rate should be non-negative and less than top marginal (37% + 3.8% NIIT + 0.9% Medicare = 41.7%)
        assert 0 <= effective_rate <= 0.45, f"Effective rate {effective_rate:.2%} out of bounds for income={income}"

    @given(
        income=st.floats(min_value=10_000, max_value=1_000_000, allow_nan=False, allow_infinity=False),
    )
    @settings(max_examples=50)
    def test_different_filing_statuses(self, income: float):
        """Single filers should pay more than MFJ on same income (above deduction)."""
        assume(income > 30000)  # Must be above standard deductions

        engine_mfj = TaxEngine(filing_status="married_filing_jointly", state="CA")
        engine_single = TaxEngine(filing_status="single", state="CA")

        tax_mfj = engine_mfj.calculate_federal_tax(income, 0)
        tax_single = engine_single.calculate_federal_tax(income, 0)

        # Single filer should pay at least as much (usually more due to narrower brackets)
        assert tax_single >= tax_mfj - 1.0, f"MFJ paid more ({tax_mfj}) than Single ({tax_single}) at income={income}"


# PROPERTY-BASED TESTS FOR CAPITAL GAINS

class TestCapitalGainsProperties:
    """Property-based tests for capital gains taxation."""

    @given(
        ordinary_income=st.floats(min_value=0, max_value=500_000, allow_nan=False, allow_infinity=False),
        capital_gains=st.floats(min_value=0, max_value=500_000, allow_nan=False, allow_infinity=False),
    )
    @settings(max_examples=100)
    def test_capital_gains_preferential_treatment(self, ordinary_income: float, capital_gains: float):
        """Capital gains should be taxed at preferential rates compared to ordinary income."""
        assume(capital_gains > 10000)  # Need substantial gains
        assume(ordinary_income > 50000)  # Above standard deduction

        engine = TaxEngine(filing_status="married_filing_jointly", state="CA")

        # Tax with capital gains
        tax_with_cg = engine.calculate_federal_tax(ordinary_income, capital_gains)

        # Tax if same amount were all ordinary income
        tax_all_ordinary = engine.calculate_federal_tax(ordinary_income + capital_gains, 0)

        # Capital gains should result in same or lower tax
        assert tax_with_cg <= tax_all_ordinary + 1.0, (
            f"Cap gains treatment worse: with_cg={tax_with_cg}, all_ordinary={tax_all_ordinary}"
        )

    @given(
        capital_gains=st.floats(min_value=0, max_value=50_000, allow_nan=False, allow_infinity=False),
    )
    @settings(max_examples=50)
    def test_zero_bracket_capital_gains(self, capital_gains: float):
        """Capital gains in 0% bracket should incur no CG tax (but may have NIIT)."""
        engine = TaxEngine(filing_status="married_filing_jointly", state="CA")

        # Below 0% CG threshold ($94,050 for MFJ 2024)
        ordinary_income = 30000

        tax = engine.calculate_federal_tax(ordinary_income, capital_gains)

        # Tax should only be from ordinary income portion (plus possible NIIT)
        tax_ordinary_only = engine.calculate_federal_tax(ordinary_income, 0)

        # Cap gains in 0% bracket, so total tax should be close to ordinary-only tax
        # Allow for NIIT on cap gains if MAGI > 250k
        magi = ordinary_income + capital_gains
        if magi < 250000:
            assert tax <= tax_ordinary_only + 1.0, (
                f"Unexpected tax on 0% cap gains: {tax} vs {tax_ordinary_only}"
            )


# PROPERTY-BASED TESTS FOR STATE TAX

class TestStateTaxProperties:
    """Property-based tests for state tax calculations."""

    @given(
        income=st.floats(min_value=0, max_value=5_000_000, allow_nan=False, allow_infinity=False),
    )
    @settings(max_examples=50)
    def test_state_tax_non_negative(self, income: float):
        """State tax should never be negative."""
        engine = TaxEngine(filing_status="married_filing_jointly", state="CA")
        tax = engine.calculate_state_tax(income)
        assert tax >= 0, f"State tax {tax} is negative for income={income}"

    @given(
        income=st.floats(min_value=100_000, max_value=1_000_000, allow_nan=False, allow_infinity=False),
    )
    @settings(max_examples=50)
    def test_no_income_tax_states(self, income: float):
        """States with no income tax should return zero tax."""
        no_tax_states = ["TX", "FL", "WA", "NV", "SD", "WY", "AK"]

        for state in no_tax_states:
            engine = TaxEngine(filing_status="married_filing_jointly", state=state)
            tax = engine.calculate_state_tax(income)
            assert tax == 0, f"State {state} should have no income tax, got {tax}"

    @given(
        income=st.floats(min_value=100_000, max_value=1_000_000, allow_nan=False, allow_infinity=False),
    )
    @settings(max_examples=30)
    def test_high_tax_states_higher_than_low_tax(self, income: float):
        """High-tax states should have higher taxes than low-tax states."""
        engine_ca = TaxEngine(filing_status="married_filing_jointly", state="CA")
        engine_tx = TaxEngine(filing_status="married_filing_jointly", state="TX")  # No income tax

        tax_ca = engine_ca.calculate_state_tax(income)
        tax_tx = engine_tx.calculate_state_tax(income)

        assert tax_ca > tax_tx, f"CA tax ({tax_ca}) should be > TX tax ({tax_tx})"


# PROPERTY-BASED TESTS FOR SOCIAL SECURITY TAXATION

class TestSocialSecurityTaxProperties:
    """Property-based tests for Social Security taxation."""

    @given(
        ss_income=st.floats(min_value=0, max_value=50_000, allow_nan=False, allow_infinity=False),
        other_income=st.floats(min_value=0, max_value=200_000, allow_nan=False, allow_infinity=False),
    )
    @settings(max_examples=100)
    def test_ss_taxable_bounded(self, ss_income: float, other_income: float):
        """Taxable SS should be between 0% and 85% of benefits."""
        engine = TaxEngine(filing_status="married_filing_jointly", state="CA")
        taxable_ss = engine.calculate_ss_taxation(ss_income, other_income)

        # Taxable portion should be [0%, 85%] of total SS
        assert 0 <= taxable_ss <= ss_income * 0.85 + 0.01, (
            f"Taxable SS {taxable_ss} out of bounds for SS={ss_income}"
        )

    @given(
        ss_income=st.floats(min_value=10_000, max_value=40_000, allow_nan=False, allow_infinity=False),
    )
    @settings(max_examples=50)
    def test_ss_taxation_increases_with_other_income(self, ss_income: float):
        """Taxable SS should increase as other income increases."""
        engine = TaxEngine(filing_status="married_filing_jointly", state="CA")

        taxable_low = engine.calculate_ss_taxation(ss_income, other_income=20000)
        taxable_high = engine.calculate_ss_taxation(ss_income, other_income=100000)

        # Higher other income should mean more SS is taxable
        assert taxable_high >= taxable_low, (
            f"Taxable SS decreased: {taxable_low} -> {taxable_high}"
        )


# VECTORIZED VS SCALAR CONSISTENCY TESTS

class TestVectorizedConsistency:
    """Verify vectorized calculations match scalar versions."""

    @given(
        income=st.floats(min_value=10_000, max_value=500_000, allow_nan=False, allow_infinity=False),
        capital_gains=st.floats(min_value=0, max_value=100_000, allow_nan=False, allow_infinity=False),
    )
    @settings(max_examples=50)
    def test_vectorized_matches_scalar(self, income: float, capital_gains: float):
        """Vectorized federal tax should match scalar calculation."""
        import numpy as np

        engine = TaxEngine(filing_status="married_filing_jointly", state="CA")

        # Scalar calculation
        scalar_tax = engine.calculate_federal_tax(income, capital_gains)

        # Vectorized calculation (single element)
        incomes = np.array([income])
        gains = np.array([capital_gains])
        vectorized_tax = engine.calculate_federal_tax_vectorized(incomes, gains)

        # Should match within floating point tolerance (allow 1% difference for
        # Decimal vs float precision in different code paths)
        assert abs(scalar_tax - vectorized_tax[0]) < max(1.0, scalar_tax * 0.01), (
            f"Scalar ({scalar_tax}) != Vectorized ({vectorized_tax[0]})"
        )


# EDGE CASES

class TestEdgeCases:
    """Test edge cases and boundary conditions."""

    def test_zero_income(self):
        """Zero income should result in zero tax."""
        engine = TaxEngine(filing_status="married_filing_jointly", state="CA")
        tax = engine.calculate_federal_tax(0, 0)
        assert tax == 0

    def test_very_high_income(self):
        """Very high income should be taxable at top rates."""
        engine = TaxEngine(filing_status="married_filing_jointly", state="CA")
        tax = engine.calculate_federal_tax(10_000_000, 0)

        # Effective rate should be close to top marginal rate
        effective_rate = tax / 10_000_000

        # Should be at least 30% at this income level
        assert effective_rate > 0.30, f"Effective rate {effective_rate:.2%} too low for $10M income"

    def test_exactly_at_bracket_boundary(self):
        """Test income exactly at bracket boundaries."""
        engine = TaxEngine(filing_status="married_filing_jointly", state="CA")

        # Test at 22% bracket boundary ($94,300 + standard deduction)
        bracket_boundary = 94300 + 29200  # Taxable income just enters 22% bracket

        tax1 = engine.calculate_federal_tax(bracket_boundary - 1, 0)
        tax2 = engine.calculate_federal_tax(bracket_boundary + 1, 0)

        # Tax should increase across boundary
        assert tax2 > tax1

    def test_inflation_adjustment(self):
        """Tax should be lower in future years due to bracket inflation."""
        engine = TaxEngine(filing_status="married_filing_jointly", state="CA")

        income = 200_000
        tax_year_0 = engine.calculate_federal_tax(income, 0, year_offset=0)
        tax_year_10 = engine.calculate_federal_tax(income, 0, year_offset=10)

        # Same nominal income should have lower tax in future (brackets inflate)
        assert tax_year_10 < tax_year_0, (
            f"Tax should decrease with inflation: year 0={tax_year_0}, year 10={tax_year_10}"
        )
