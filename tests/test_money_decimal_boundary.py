"""Tests covering the Decimal boundary introduced in Phase 3.6.

Verifies:
- Pydantic models accept both Decimal and float inputs for financial fields
- SimulationResult Decimal balance fields serialize correctly
- money_round_half_up / money_round_banker naming and rounding behaviour
- Global Decimal context is NOT mutated by importing utils.money
"""

import importlib
import json
import warnings
from datetime import date
from decimal import Decimal, getcontext

import pytest
from pydantic import ValidationError

from retire.models.account import Account, AccountType, CostBasisLot
from retire.models.simulation import SimulationResult
from retire.utils import money as money_mod
from retire.utils.money import money_round, money_round_banker, money_round_half_up

# ── A) Pydantic field acceptance ──────────────────────────────────────────────


class TestPydanticAcceptsDecimal:
    """Pydantic model financial fields accept Decimal input directly."""

    def test_account_balance_decimal(self):
        account = Account(
            name="Test 401k",
            account_type=AccountType.TRADITIONAL_401K,
            balance=Decimal("100000.50"),
        )
        assert account.balance == Decimal("100000.50")
        assert isinstance(account.balance, Decimal)

    def test_account_cost_basis_decimal(self):
        account = Account(
            name="Brokerage",
            account_type=AccountType.TAXABLE_BROKERAGE,
            balance=Decimal("200000"),
            cost_basis=Decimal("120000"),
        )
        assert account.cost_basis == Decimal("120000")
        assert account.unrealized_gains == Decimal("80000")

    def test_account_annual_contribution_decimal(self):
        account = Account(
            name="Roth 401k",
            account_type=AccountType.ROTH_401K,
            balance=Decimal("50000"),
            annual_contribution=Decimal("23000"),
        )
        assert account.annual_contribution == Decimal("23000")
        assert isinstance(account.annual_contribution, Decimal)

    def test_account_employer_match_limit_decimal(self):
        account = Account(
            name="Trad 401k",
            account_type=AccountType.TRADITIONAL_401K,
            balance=Decimal("150000"),
            employer_match_limit=Decimal("5000"),
        )
        assert account.employer_match_limit == Decimal("5000")
        assert isinstance(account.employer_match_limit, Decimal)


class TestPydanticAcceptsFloat:
    """Pydantic model financial fields accept float input and coerce to Decimal."""

    def test_account_balance_float_coerced(self):
        account = Account(
            name="IRA",
            account_type=AccountType.TRADITIONAL_IRA,
            balance=50000.0,
        )
        assert isinstance(account.balance, Decimal)
        assert account.balance == Decimal("50000.0")

    def test_account_annual_contribution_float_coerced(self):
        account = Account(
            name="Roth",
            account_type=AccountType.ROTH_IRA,
            balance=10000,
            annual_contribution=7000.0,
        )
        assert isinstance(account.annual_contribution, Decimal)
        assert account.annual_contribution == Decimal("7000")

    def test_account_balance_int_coerced(self):
        account = Account(
            name="HSA",
            account_type=AccountType.HSA,
            balance=8000,
        )
        assert isinstance(account.balance, Decimal)
        assert account.balance == Decimal("8000")

    def test_scenario_annual_expenses_float_coerced(self):
        """Scenario.annual_expenses accepts float and coerces to Decimal."""
        from retire.models.person import Person
        from retire.models.scenario import Scenario

        person = Person(name="Alice", birth_date=date(1975, 1, 1))
        scenario = Scenario(name="Test", primary=person, annual_expenses=80000.0)
        assert isinstance(scenario.annual_expenses, Decimal)
        assert scenario.annual_expenses == Decimal("80000.0")

    def test_scenario_annual_expenses_negative_rejected(self):
        """Scenario.annual_expenses rejects negative values."""
        from retire.models.person import Person
        from retire.models.scenario import Scenario

        person = Person(name="Alice", birth_date=date(1975, 1, 1))
        with pytest.raises(ValidationError):
            Scenario(name="Test", primary=person, annual_expenses=-100.0)

    def test_income_stream_annual_amount_float_coerced(self):
        """IncomeStream.annual_amount accepts float and coerces to Decimal."""
        from retire.models.income import IncomeStream, IncomeType

        stream = IncomeStream(
            name="Pension",
            income_type=IncomeType.PENSION,
            annual_amount=24000.0,
            start_age=65,
        )
        assert isinstance(stream.annual_amount, Decimal)
        assert stream.annual_amount == Decimal("24000.0")


# ── B) SimulationResult Decimal serialization ─────────────────────────────────


class TestResponseSerializesDecimalAsString:
    """SimulationResult Decimal fields serialize as strings in JSON mode.

    Pydantic v2 serializes Decimal as string by default in model_dump_json() /
    model_dump(mode='json'). This prevents float precision loss over the wire.
    """

    def test_simulation_result_decimal_in_json_mode(self):
        result = SimulationResult(
            num_simulations=1000,
            simulation_years=30,
            success_rate=0.92,
            median_final_balance=Decimal("1234567.89"),
        )
        dumped = result.model_dump(mode="json")
        # In Pydantic v2, Decimal is serialized as a string in json mode
        assert isinstance(dumped["median_final_balance"], str)
        assert dumped["median_final_balance"] == "1234567.89"

    def test_simulation_result_float_balance_coerced_to_decimal(self):
        """Engine passes float64; SimulationResult coerces to Decimal via validator."""
        result = SimulationResult(
            num_simulations=500,
            simulation_years=25,
            success_rate=0.85,
            median_final_balance=987654.321,   # float from engine
        )
        assert isinstance(result.median_final_balance, Decimal)

    def test_simulation_result_json_has_string_balance(self):
        """Full JSON serialization produces string for balance fields."""
        result = SimulationResult(
            num_simulations=100,
            simulation_years=20,
            success_rate=0.75,
            median_final_balance=Decimal("500000"),
            percentile_5_balance=Decimal("100000"),
            percentile_95_balance=Decimal("900000"),
        )
        json_str = result.model_dump_json()
        data = json.loads(json_str)
        assert data["median_final_balance"] == "500000"
        assert data["percentile_5_balance"] == "100000"
        assert data["percentile_95_balance"] == "900000"

    def test_simulation_result_all_percentile_fields_are_decimal(self):
        """All balance percentile fields are stored as Decimal internally."""
        result = SimulationResult(
            num_simulations=200,
            simulation_years=30,
            success_rate=0.88,
            median_final_balance=800000.0,
            mean_final_balance=850000.0,
            percentile_5_balance=200000.0,
            percentile_10_balance=350000.0,
            percentile_25_balance=550000.0,
            percentile_75_balance=1100000.0,
            percentile_90_balance=1400000.0,
            percentile_95_balance=1600000.0,
        )
        for field in [
            "median_final_balance", "mean_final_balance",
            "percentile_5_balance", "percentile_10_balance",
            "percentile_25_balance", "percentile_75_balance",
            "percentile_90_balance", "percentile_95_balance",
        ]:
            assert isinstance(getattr(result, field), Decimal), f"{field} should be Decimal"


# ── C) Rounding function naming ────────────────────────────────────────────────


class TestMoneyRoundHalfUpRenamed:
    """money_round_half_up correctly rounds and deprecated alias warns."""

    def test_money_round_half_up_rounds_half_up(self):
        """0.5 cents rounds UP (away from zero)."""
        value = Decimal("1.005")
        assert money_round_half_up(value) == Decimal("1.01")

    def test_money_round_half_up_basic(self):
        """Standard cases for ROUND_HALF_UP."""
        assert money_round_half_up(Decimal("1.234")) == Decimal("1.23")
        assert money_round_half_up(Decimal("1.236")) == Decimal("1.24")
        assert money_round_half_up(Decimal("0")) == Decimal("0.00")

    def test_money_round_banker_rounds_half_even(self):
        """Canonical banker's rounding test: half rounds to even cent."""
        assert money_round_banker(Decimal("0.125")) == Decimal("0.12")  # 2 is even
        assert money_round_banker(Decimal("0.135")) == Decimal("0.14")  # 4 is even

    def test_money_round_banker_basic(self):
        """Non-half-cent cases produce same result as half-up."""
        assert money_round_banker(Decimal("1.234")) == Decimal("1.23")
        assert money_round_banker(Decimal("1.236")) == Decimal("1.24")

    def test_money_round_deprecated_alias_warns(self):
        """Calling money_round() fires a DeprecationWarning."""
        with pytest.warns(DeprecationWarning, match="deprecated"):
            result = money_round(Decimal("1.005"))
        # The deprecated alias delegates to money_round_half_up
        assert result == Decimal("1.01")

    def test_money_round_half_up_and_money_round_agree(self):
        """Deprecated alias and explicit function produce same result."""
        value = Decimal("3.456")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            assert money_round(value) == money_round_half_up(value)


# ── D) No global Decimal context mutation ─────────────────────────────────────


class TestNoGlobalDecimalContextMutation:
    """Importing or using utils.money must not mutate the global Decimal context."""

    def test_import_does_not_change_precision(self):
        prec_before = getcontext().prec
        # Reload to re-execute module-level code
        importlib.reload(money_mod)
        assert getcontext().prec == prec_before, (
            "utils.money must not set getcontext().prec at import time "
            "(process-global side-effect, bad for libraries)"
        )

    def test_rounding_calls_do_not_change_context(self):
        """Calling money_round_half_up must not alter global context precision."""
        prec_before = getcontext().prec
        money_round_half_up(Decimal("1234567890.12345678901234567890"))
        assert getcontext().prec == prec_before

    def test_money_round_banker_does_not_change_context(self):
        """Calling money_round_banker must not alter global context precision."""
        prec_before = getcontext().prec
        money_round_banker(Decimal("9876543210.98765432109876543210"))
        assert getcontext().prec == prec_before


# ── E) CostBasisLot preservation (Phase 3.4 regression) ──────────────────────


class TestCostBasisLotPreservedFromPhase34:
    """CostBasisLot from Phase 3.4 #56 must still be importable and functional."""

    def test_cost_basis_lot_importable(self):
        """CostBasisLot class must exist in account module."""
        from retire.models.account import CostBasisLot  # noqa: F401

    def test_cost_basis_lot_works_with_decimal_balance(self):
        """Account with Decimal balance and CostBasisLot lots is valid."""
        lot = CostBasisLot(
            acquired_date=date(2020, 1, 15),
            quantity=Decimal("10"),
            cost_per_share=Decimal("150.00"),
        )
        account = Account(
            name="Brokerage",
            account_type=AccountType.TAXABLE_BROKERAGE,
            balance=Decimal("2000"),
            cost_basis=Decimal("1500"),
            lots=[lot],
            cost_basis_method="FIFO",
        )
        assert account.lots[0].total_cost == Decimal("1500.00")
        # realized_gains_for_sale still works with Decimal balance
        gain = account.realized_gains_for_sale(Decimal("5"))
        assert isinstance(gain, Decimal)
