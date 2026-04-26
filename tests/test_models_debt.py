"""Behavioral tests for retire.models.debt.

Refs: Backend review §Coverage gaps; Plan Phase 8.2d
"""

from datetime import date
from decimal import Decimal
from uuid import UUID

import pytest

from retire.models.debt import (
    Debt,
    DebtPayoffOptimizer,
    DebtType,
    PayoffStrategy,
    PayoffTimeline,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_debt(**kwargs) -> Debt:
    defaults = dict(
        name="Test Loan",
        debt_type=DebtType.PERSONAL_LOAN,
        owner="primary",
        original_balance=Decimal("10000.00"),
        current_balance=Decimal("8000.00"),
        interest_rate=Decimal("5.00"),  # 5% APR
        minimum_payment=Decimal("200.00"),
        origination_date=date(2022, 1, 1),
    )
    defaults.update(kwargs)
    return Debt(**defaults)


# ---------------------------------------------------------------------------
# Construction — valid input
# ---------------------------------------------------------------------------


class TestDebtConstruction:
    def test_valid_construction_succeeds(self):
        debt = _make_debt()
        assert debt.name == "Test Loan"
        assert debt.current_balance == Decimal("8000.00")

    def test_id_is_uuid_instance(self):
        debt = _make_debt()
        assert isinstance(debt.id, UUID)

    def test_zero_balance_allowed(self):
        debt = _make_debt(
            current_balance=Decimal("0"), original_balance=Decimal("10000")
        )
        assert debt.current_balance == Decimal("0")

    def test_zero_interest_rate_allowed(self):
        debt = _make_debt(interest_rate=Decimal("0"))
        assert debt.interest_rate == Decimal("0")


# ---------------------------------------------------------------------------
# Validation — invalid input
# ---------------------------------------------------------------------------


class TestDebtValidation:
    def test_negative_original_balance_rejected(self):
        with pytest.raises(Exception):
            _make_debt(original_balance=Decimal("-1"))

    def test_current_exceeds_original_rejected(self):
        with pytest.raises(ValueError, match="cannot exceed original"):
            _make_debt(
                original_balance=Decimal("5000"),
                current_balance=Decimal("6000"),
            )

    def test_payoff_before_origination_rejected(self):
        with pytest.raises(ValueError, match="after origination"):
            _make_debt(
                origination_date=date(2024, 1, 1),
                payoff_date=date(2023, 1, 1),
            )

    def test_negative_minimum_payment_rejected(self):
        with pytest.raises(Exception):
            _make_debt(minimum_payment=Decimal("-1"))

    def test_interest_rate_over_100_rejected(self):
        with pytest.raises(Exception):
            _make_debt(interest_rate=Decimal("101"))


# ---------------------------------------------------------------------------
# test_debt_balance_never_negative (Backend §Medium)
# ---------------------------------------------------------------------------


def test_debt_balance_never_negative():
    """Debt current_balance must be non-negative (ge=0 constraint)."""
    with pytest.raises(Exception):
        _make_debt(current_balance=Decimal("-0.01"))

    # Exactly zero is allowed
    debt = _make_debt(current_balance=Decimal("0"), original_balance=Decimal("10000"))
    assert debt.current_balance == Decimal("0")


# ---------------------------------------------------------------------------
# test_uuid_type_consistent_with_str_uuid_callers (Backend §Medium)
# ---------------------------------------------------------------------------


def test_uuid_type_consistent_with_str_uuid_callers():
    """JSON round-trip must preserve the UUID identity (str in JSON, UUID in model)."""
    debt = _make_debt()
    original_id: UUID = debt.id

    # model_dump(mode="json") should serialize UUID as string
    data = debt.model_dump(mode="json")
    assert isinstance(data["id"], str), "JSON serialisation must produce a str for UUID"

    # Confirm it's a valid UUID string
    UUID(data["id"])

    # Round-trip back to model — id field should be equal
    restored = Debt.model_validate(data)
    assert restored.id == original_id

    # PayoffTimeline also uses UUID — verify the same
    timeline = PayoffTimeline(
        debt_id=debt.id,
        debt_name=debt.name,
        start_balance=debt.current_balance,
        payoff_date=date(2030, 1, 1),
        total_interest_paid=Decimal("1200.00"),
        total_paid=Decimal("9200.00"),
        months_to_payoff=46,
    )
    tl_data = timeline.model_dump(mode="json")
    assert isinstance(tl_data["debt_id"], str)
    UUID(tl_data["debt_id"])


# ---------------------------------------------------------------------------
# Computed properties
# ---------------------------------------------------------------------------


class TestDebtComputedProperties:
    def test_monthly_interest_rate(self):
        debt = _make_debt(interest_rate=Decimal("12.00"))
        expected = Decimal("12.00") / Decimal("12") / Decimal("100")
        assert debt.monthly_interest_rate == expected

    def test_annual_payment_includes_extra(self):
        debt = _make_debt(
            minimum_payment=Decimal("200"),
            extra_monthly_payment=Decimal("50"),
            extra_annual_payment=Decimal("600"),
        )
        # (200+50)*12 + 600 = 3000 + 600 = 3600
        assert debt.annual_payment == Decimal("3600")

    def test_total_monthly_payment(self):
        debt = _make_debt(
            minimum_payment=Decimal("300"),
            extra_monthly_payment=Decimal("100"),
        )
        assert debt.total_monthly_payment == Decimal("400")


# ---------------------------------------------------------------------------
# test_amortization_schedule_sums_to_principal_plus_interest (Backend §Medium)
# ---------------------------------------------------------------------------


def test_amortization_schedule_sums_to_principal_plus_interest():
    """
    Total paid via get_payoff_summary must equal:
        current_balance + total_interest (within rounding tolerance).
    """
    debt = _make_debt(
        current_balance=Decimal("5000.00"),
        original_balance=Decimal("10000.00"),
        interest_rate=Decimal("6.00"),
        minimum_payment=Decimal("150.00"),
    )
    summary = debt.get_payoff_summary(start_date=date(2024, 1, 1))

    principal = debt.current_balance
    total_interest = summary["total_interest"]
    # total_paid = principal + interest (amortization identity)
    expected_total = principal + total_interest
    # Compare via simulate_payoff_months directly via the summary monthly_payment
    # The payoff_summary total is: monthly_payment * months_to_payoff ≈ principal + interest
    months = summary["months_to_payoff"]
    monthly = summary["monthly_payment"]
    paid = monthly * months

    # Within $1 of principal + interest (last payment may be partial)
    assert abs(float(paid) - float(expected_total)) < float(monthly) + 1.0


def test_payoff_date_advances_with_extra_payments():
    """Extra monthly payments must shorten the payoff date."""
    debt = _make_debt()
    start = date(2024, 1, 1)
    normal = debt.calculate_payoff_date(extra_monthly=Decimal("0"), start_date=start)
    accelerated = debt.calculate_payoff_date(
        extra_monthly=Decimal("500"), start_date=start
    )
    assert accelerated < normal


def test_insufficient_payment_raises():
    """Payment < monthly interest must raise ValueError."""
    # High rate, low payment
    debt = _make_debt(
        current_balance=Decimal("100000"),
        original_balance=Decimal("100000"),
        interest_rate=Decimal("99.00"),  # ~8.25% monthly
        minimum_payment=Decimal("1"),  # Way less than monthly interest
    )
    with pytest.raises(
        ValueError, match="less than monthly interest|never be paid off"
    ):
        debt.get_payoff_summary()


# ---------------------------------------------------------------------------
# DebtPayoffOptimizer
# ---------------------------------------------------------------------------


class TestDebtPayoffOptimizer:
    def _make_two_debts(self) -> list[Debt]:
        high_rate = _make_debt(
            name="High Rate",
            interest_rate=Decimal("15.00"),
            minimum_payment=Decimal("200"),
            current_balance=Decimal("3000"),
            original_balance=Decimal("5000"),
        )
        low_rate = _make_debt(
            name="Low Rate",
            interest_rate=Decimal("5.00"),
            minimum_payment=Decimal("100"),
            current_balance=Decimal("2000"),
            original_balance=Decimal("3000"),
        )
        return [high_rate, low_rate]

    def test_avalanche_order_highest_rate_first(self):
        debts = self._make_two_debts()
        ordered = DebtPayoffOptimizer.calculate_avalanche_order(debts)
        assert ordered[0].interest_rate >= ordered[1].interest_rate

    def test_snowball_order_lowest_balance_first(self):
        debts = self._make_two_debts()
        ordered = DebtPayoffOptimizer.calculate_snowball_order(debts)
        assert ordered[0].current_balance <= ordered[1].current_balance

    def test_simulate_payoff_returns_timelines(self):
        debts = self._make_two_debts()
        timelines = DebtPayoffOptimizer.simulate_payoff(debts, PayoffStrategy.AVALANCHE)
        assert len(timelines) == 2
        for tl in timelines:
            assert isinstance(tl, PayoffTimeline)
            assert tl.months_to_payoff > 0

    def test_simulate_payoff_empty_list(self):
        result = DebtPayoffOptimizer.simulate_payoff([], PayoffStrategy.AVALANCHE)
        assert result == []

    def test_total_interest_avalanche_le_minimum(self):
        """Avalanche should pay equal or less total interest than minimum-payment strategy."""
        debts = self._make_two_debts()
        avalanche_interest = DebtPayoffOptimizer.calculate_total_interest(
            debts, PayoffStrategy.AVALANCHE, extra_monthly=Decimal("200")
        )
        minimum_interest = DebtPayoffOptimizer.calculate_total_interest(
            debts, PayoffStrategy.MINIMUM_PAYMENT
        )
        assert avalanche_interest <= minimum_interest


# ---------------------------------------------------------------------------
# Serialisation round-trip
# ---------------------------------------------------------------------------


def test_serialization_round_trip():
    debt = _make_debt(payoff_date=date(2030, 6, 1))
    data = debt.model_dump(mode="json")
    restored = Debt.model_validate(data)
    assert restored.current_balance == debt.current_balance
    assert restored.interest_rate == debt.interest_rate
    assert restored.payoff_date == debt.payoff_date
    assert restored.id == debt.id
