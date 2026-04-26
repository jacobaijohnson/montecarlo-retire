"""Property-based tests for tax engine invariants."""

import pytest
from hypothesis import given, settings, assume
from hypothesis import strategies as st

from retire.engine.tax_engine import TaxEngine

FILING_STATUSES = ["single", "married_filing_jointly", "head_of_household"]


@settings(max_examples=200, deadline=None)
@given(
    income=st.floats(min_value=0, max_value=2_000_000, allow_nan=False, allow_infinity=False),
    filing_status=st.sampled_from(FILING_STATUSES),
)
def test_tax_non_negative(income, filing_status):
    """compute_federal_tax >= 0 for any income and filing status."""
    engine = TaxEngine(filing_status=filing_status, state="TX")
    tax = engine.calculate_federal_tax(income, year_offset=0)
    assert tax >= 0.0


@settings(max_examples=150, deadline=None)
@given(
    income_low=st.floats(min_value=0, max_value=999_999, allow_nan=False, allow_infinity=False),
    delta=st.floats(min_value=1, max_value=1_000_000, allow_nan=False, allow_infinity=False),
    filing_status=st.sampled_from(FILING_STATUSES),
)
def test_tax_monotonically_non_decreasing(income_low, delta, filing_status):
    """Higher income never produces lower tax (monotonicity)."""
    income_high = income_low + delta
    engine = TaxEngine(filing_status=filing_status, state="TX")
    tax_low = engine.calculate_federal_tax(income_low, year_offset=0)
    tax_high = engine.calculate_federal_tax(income_high, year_offset=0)
    assert tax_high >= tax_low - 0.01  # small float tolerance


@settings(max_examples=150, deadline=None)
@given(
    income=st.floats(min_value=50_000, max_value=2_000_000, allow_nan=False, allow_infinity=False),
)
def test_mfj_tax_lte_single_above_50k(income):
    """MFJ tax <= Single tax for income above $50K (marriage bonus territory)."""
    single = TaxEngine(filing_status="single", state="TX")
    mfj = TaxEngine(filing_status="married_filing_jointly", state="TX")
    tax_single = single.calculate_federal_tax(income, year_offset=0)
    tax_mfj = mfj.calculate_federal_tax(income, year_offset=0)
    assert tax_mfj <= tax_single + 0.01  # small float tolerance


@settings(max_examples=100, deadline=None)
@given(
    base_income=st.floats(min_value=0, max_value=500_000, allow_nan=False, allow_infinity=False),
    conversion=st.floats(min_value=1_000, max_value=100_000, allow_nan=False, allow_infinity=False),
)
def test_roth_conversion_marginal_rate_within_bracket(base_income, conversion):
    """
    Tax delta from a Roth conversion should be <= conversion * top_marginal_rate.
    The incremental tax never exceeds the top bracket rate (37%).
    """
    engine = TaxEngine(filing_status="single", state="TX")
    tax_without = engine.calculate_federal_tax(base_income, year_offset=0)
    tax_with = engine.calculate_federal_tax(base_income + conversion, year_offset=0)
    delta = tax_with - tax_without
    assert 0 <= delta <= conversion * 0.37 + 0.01
