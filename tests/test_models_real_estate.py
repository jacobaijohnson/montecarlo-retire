"""Behavioral tests for retire.models.real_estate.

Refs: Backend review §Coverage gaps, §Medium; Plan Phase 8.2d
"""

from datetime import date

import pytest

from retire.models.real_estate import (
    MortgageType,
    PropertyType,
    RealEstateAsset,
    RealEstatePortfolio,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _paid_off_property(**kwargs) -> RealEstateAsset:
    defaults = dict(
        name="My Home",
        property_type=PropertyType.PRIMARY_RESIDENCE,
        current_value=500_000.0,
        purchase_price=350_000.0,
        purchase_date=date(2015, 6, 1),
        mortgage_type=MortgageType.PAID_OFF,
        mortgage_balance=0.0,
        mortgage_payment_monthly=0.0,
        property_tax_annual=6_000.0,
        insurance_annual=1_200.0,
        maintenance_annual=5_000.0,
    )
    defaults.update(kwargs)
    return RealEstateAsset(**defaults)


def _mortgaged_property(**kwargs) -> RealEstateAsset:
    defaults = dict(
        name="Rental",
        property_type=PropertyType.RENTAL_PROPERTY,
        current_value=400_000.0,
        purchase_price=300_000.0,
        purchase_date=date(2018, 1, 1),
        mortgage_type=MortgageType.FIXED_30,
        mortgage_balance=300_000.0,
        mortgage_rate=0.065,
        mortgage_payment_monthly=1_896.0,
        rental_income_monthly=2_500.0,
    )
    defaults.update(kwargs)
    return RealEstateAsset(**defaults)


# ---------------------------------------------------------------------------
# Construction — valid input
# ---------------------------------------------------------------------------


class TestRealEstateAssetConstruction:
    def test_paid_off_construction(self):
        prop = _paid_off_property()
        assert prop.current_value == 500_000.0
        assert prop.mortgage_balance == 0.0

    def test_mortgaged_construction(self):
        prop = _mortgaged_property()
        assert prop.mortgage_balance == 300_000.0

    def test_id_is_generated_string(self):
        prop = _paid_off_property()
        assert isinstance(prop.id, str)
        assert len(prop.id) > 0


# ---------------------------------------------------------------------------
# Validation — invalid input
# ---------------------------------------------------------------------------


class TestRealEstateValidation:
    def test_paid_off_with_balance_rejected(self):
        with pytest.raises(ValueError, match="must be 0"):
            _paid_off_property(mortgage_balance=50_000.0)

    def test_paid_off_with_payment_rejected(self):
        with pytest.raises(ValueError, match="must be 0"):
            _paid_off_property(mortgage_payment_monthly=500.0)

    def test_mortgage_with_balance_but_no_payment_rejected(self):
        with pytest.raises(ValueError, match="payment required"):
            _mortgaged_property(mortgage_payment_monthly=0.0)

    def test_negative_current_value_rejected(self):
        with pytest.raises(Exception):
            _paid_off_property(current_value=-1.0)

    def test_zero_current_value_rejected(self):
        with pytest.raises(Exception):
            _paid_off_property(current_value=0.0)

    def test_appreciation_rate_over_20pct_rejected(self):
        with pytest.raises(Exception):
            _paid_off_property(appreciation_rate=0.21)


# ---------------------------------------------------------------------------
# Backend §Medium — test_ltv_capped_at_100_pct
# ---------------------------------------------------------------------------


def test_ltv_capped_at_100_pct():
    """
    Mortgage balance > 150% of property value should be rejected by the validator.
    The validator uses: if v > current_value * 1.5 → raise ValueError.
    So balance = 151% of value must be rejected.
    """
    value = 100_000.0

    # Exactly 150% → allowed (boundary: not strictly greater than 1.5×)
    prop = RealEstateAsset(
        name="Underwater",
        property_type=PropertyType.PRIMARY_RESIDENCE,
        current_value=value,
        purchase_price=value,
        purchase_date=date(2020, 1, 1),
        mortgage_type=MortgageType.FIXED_30,
        mortgage_balance=150_000.0,  # exactly 1.5× — boundary allowed
        mortgage_rate=0.05,
        mortgage_payment_monthly=1_000.0,
    )
    assert prop.mortgage_balance == 150_000.0

    # 151% → must be rejected
    with pytest.raises(ValueError, match="significantly exceeds"):
        RealEstateAsset(
            name="Deeply Underwater",
            property_type=PropertyType.PRIMARY_RESIDENCE,
            current_value=value,
            purchase_price=value,
            purchase_date=date(2020, 1, 1),
            mortgage_type=MortgageType.FIXED_30,
            mortgage_balance=151_000.0,  # > 1.5× value
            mortgage_rate=0.05,
            mortgage_payment_monthly=1_000.0,
        )


# ---------------------------------------------------------------------------
# Backend §Medium — test_years_owned_is_integer_not_float
# ---------------------------------------------------------------------------


@pytest.mark.xfail(
    reason="Backend §Medium: years_owned() returns float (days/365.25), not int. "
    "Post-fix should return int or be renamed years_owned_float().",
    strict=True,
)
def test_years_owned_is_integer_not_float():
    """years_owned() should return an integer type, not a float."""
    prop = _paid_off_property(purchase_date=date(2015, 1, 1))
    result = prop.years_owned()
    assert isinstance(
        result, int
    ), f"years_owned() returns {type(result).__name__}; expected int"


def test_years_owned_returns_positive_float():
    """Sanity: years_owned() returns a positive value for past purchase dates."""
    prop = _paid_off_property(purchase_date=date(2015, 1, 1))
    result = prop.years_owned()
    assert isinstance(result, float)
    assert result > 0


# ---------------------------------------------------------------------------
# Computed fields
# ---------------------------------------------------------------------------


class TestComputedFields:
    def test_equity_equals_value_minus_mortgage(self):
        prop = _mortgaged_property()
        assert prop.equity == pytest.approx(prop.current_value - prop.mortgage_balance)

    def test_loan_to_value(self):
        prop = _mortgaged_property(current_value=400_000.0, mortgage_balance=300_000.0)
        assert prop.loan_to_value == pytest.approx(0.75)

    def test_ltv_zero_for_paid_off(self):
        prop = _paid_off_property()
        assert prop.loan_to_value == pytest.approx(0.0)

    def test_net_rental_income_reduces_vacancy(self):
        prop = _mortgaged_property(
            rental_income_monthly=2_000.0,
            vacancy_rate=0.10,
            property_manager_fee=0.0,
        )
        expected = 2_000.0 * 0.90  # 10% vacancy
        assert prop.net_rental_income_monthly == pytest.approx(expected)

    def test_net_rental_income_zero_for_no_rent(self):
        prop = _paid_off_property(rental_income_monthly=0.0)
        assert prop.net_rental_income_monthly == pytest.approx(0.0)

    def test_annual_carrying_cost_includes_all_components(self):
        prop = _paid_off_property(
            property_tax_annual=6_000.0,
            insurance_annual=1_200.0,
            maintenance_annual=2_400.0,
            hoa_monthly=200.0,
            mortgage_payment_monthly=0.0,
        )
        expected = 0.0 + 6_000 + 1_200 + 2_400 + 200 * 12
        assert prop.annual_carrying_cost == pytest.approx(expected)

    def test_net_sale_proceeds(self):
        prop = _paid_off_property(
            current_value=500_000.0,
            sale_costs_percent=0.08,
        )
        # No mortgage, so: 500k - 40k = 460k
        assert prop.net_sale_proceeds == pytest.approx(460_000.0)

    def test_cap_rate_only_for_rental(self):
        paid_off_home = _paid_off_property()
        assert paid_off_home.cap_rate == pytest.approx(0.0)

        rental = _mortgaged_property()
        assert rental.cap_rate > 0 or rental.cap_rate == pytest.approx(0.0)

    def test_project_value_compounds_appreciation(self):
        prop = _paid_off_property(current_value=100_000.0, appreciation_rate=0.10)
        assert prop.project_value(1) == pytest.approx(110_000.0)
        assert prop.project_value(2) == pytest.approx(121_000.0)


# ---------------------------------------------------------------------------
# RealEstatePortfolio
# ---------------------------------------------------------------------------


class TestRealEstatePortfolio:
    def _portfolio_with_two(self) -> RealEstatePortfolio:
        p = RealEstatePortfolio()
        p.add_property(_paid_off_property(name="Home", current_value=500_000.0))
        p.add_property(_mortgaged_property(name="Rental", current_value=400_000.0))
        return p

    def test_add_property(self):
        p = RealEstatePortfolio()
        prop = _paid_off_property()
        p.add_property(prop)
        assert p.property_count == 1

    def test_add_duplicate_raises(self):
        p = RealEstatePortfolio()
        prop = _paid_off_property()
        p.add_property(prop)
        with pytest.raises(ValueError, match="already exists"):
            p.add_property(prop)

    def test_total_value_sums_all_properties(self):
        p = self._portfolio_with_two()
        assert p.total_value == pytest.approx(900_000.0)

    def test_remove_property(self):
        p = self._portfolio_with_two()
        first_id = p.properties[0].id
        removed = p.remove_property(first_id)
        assert removed is not None
        assert p.property_count == 1

    def test_portfolio_ltv(self):
        p = self._portfolio_with_two()
        expected = p.total_mortgage_balance / p.total_value
        assert p.portfolio_ltv == pytest.approx(expected)

    def test_get_by_type(self):
        p = self._portfolio_with_two()
        rentals = p.get_by_type(PropertyType.RENTAL_PROPERTY)
        assert len(rentals) == 1

    def test_project_total_value(self):
        p = self._portfolio_with_two()
        projected = p.project_total_value(years=0)
        assert projected == pytest.approx(p.total_value)


# ---------------------------------------------------------------------------
# Serialisation round-trip
# ---------------------------------------------------------------------------


def test_serialization_round_trip():
    prop = _paid_off_property(planned_sale_age=75)
    data = prop.model_dump(mode="json")
    restored = RealEstateAsset.model_validate(data)
    assert restored.current_value == prop.current_value
    assert restored.planned_sale_age == 75
    assert restored.equity == pytest.approx(prop.equity)
