"""Tests for IncomeStreamCalculator protocol and StandardIncomeStreamCalculator.

P4.2d: income-stream concern extracted from Simulator god class.
"""

from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock

import pytest

from retire.engine.income_streams import (
    IncomeStreamCalculator,
    StandardIncomeStreamCalculator,
)
from retire.engine.simulator import Simulator, SimulationConfig
from retire.models.account import Account, AccountType
from retire.models.income import (
    COLAType,
    IncomeTaxTreatment,
    IncomeStream,
    IncomeType,
)
from retire.models.person import Person
from retire.models.real_estate import MortgageType, PropertyType, RealEstateAsset
from retire.models.scenario import Scenario, ReturnModel


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_ss_calc(benefit_at_age: float = 2000.0):
    """Stub SS calculator that returns a fixed monthly amount."""
    calc = MagicMock()
    calc.calculate_benefit_at_age.return_value = benefit_at_age
    calc.calculate_aime.return_value = 5000.0
    calc.calculate_pia.return_value = benefit_at_age
    return calc


def _make_scenario(
    ss_benefit: float = 2000.0,
    ss_claiming_age: int = 67,
    income_streams: list | None = None,
    real_estate: list | None = None,
    inflation_rate: float = 0.02,
) -> Scenario:
    """Minimal scenario for Simulator construction."""
    person = Person(
        name="Test",
        birth_date=date(1960, 1, 1),
        retirement_age=65,
        life_expectancy=90,
        ss_claiming_age=ss_claiming_age,
        estimated_ss_benefit=ss_benefit,
        state_of_residence="TX",
    )
    account = Account(
        name="IRA",
        account_type=AccountType.TRADITIONAL_IRA,
        owner="primary",
        balance=500_000,
    )
    return Scenario(
        name="Test",
        primary=person,
        accounts=[account],
        return_model=ReturnModel.MONTE_CARLO,
        expected_return=0.07,
        return_std_dev=0.15,
        withdrawal_rate=0.04,
        income_streams=income_streams or [],
        real_estate=real_estate or [],
        inflation_rate=inflation_rate,
    )


def _make_stream(
    name: str = "Pension",
    annual_amount: float = 12_000.0,
    start_age: int = 65,
    end_age: int | None = None,
    cola_type: COLAType = COLAType.NONE,
    cola_rate: float = 0.0,
    tax_treatment: IncomeTaxTreatment = IncomeTaxTreatment.ORDINARY,
) -> IncomeStream:
    return IncomeStream(
        name=name,
        income_type=IncomeType.PENSION,
        annual_amount=annual_amount,
        start_age=start_age,
        end_age=end_age,
        cola_type=cola_type,
        cola_rate=cola_rate,
        tax_treatment=tax_treatment,
    )


# ---------------------------------------------------------------------------
# Protocol satisfaction
# ---------------------------------------------------------------------------


class TestProtocolSatisfaction:
    def test_standard_satisfies_protocol(self):
        calc = StandardIncomeStreamCalculator(ss_calc_primary=_make_ss_calc())
        assert isinstance(calc, IncomeStreamCalculator)

    def test_custom_impl_satisfies_protocol(self):
        class MyCalc:
            def compute_year_income(self, age, scenario, cumulative_inflation):
                return {
                    "ordinary": 0.0,
                    "capital_gains": 0.0,
                    "tax_free": 0.0,
                    "social_security": 0.0,
                    "real_estate": 0.0,
                }

        assert isinstance(MyCalc(), IncomeStreamCalculator)

    def test_return_dict_has_required_keys(self):
        calc = StandardIncomeStreamCalculator(ss_calc_primary=_make_ss_calc())
        scenario = _make_scenario()
        result = calc.compute_year_income(
            age=67, scenario=scenario, cumulative_inflation=0.0
        )
        assert set(result.keys()) >= {
            "ordinary",
            "capital_gains",
            "tax_free",
            "social_security",
            "real_estate",
        }


# ---------------------------------------------------------------------------
# Dependency injection
# ---------------------------------------------------------------------------


class TestDependencyInjection:
    def test_default_calculator_constructed(self):
        """Simulator builds StandardIncomeStreamCalculator when none injected."""
        scenario = _make_scenario()
        config = SimulationConfig(num_simulations=10, random_seed=1)
        sim = Simulator(scenario=scenario, config=config)
        assert isinstance(sim._income_calculator, IncomeStreamCalculator)
        assert isinstance(sim._income_calculator, StandardIncomeStreamCalculator)

    def test_custom_calculator_injected(self):
        """Simulator stores injected calculator without wrapping."""

        class ConstCalc:
            def compute_year_income(self, age, scenario, cumulative_inflation):
                return {
                    k: 0.0
                    for k in (
                        "ordinary",
                        "capital_gains",
                        "tax_free",
                        "social_security",
                        "real_estate",
                    )
                }

        calc = ConstCalc()
        scenario = _make_scenario()
        config = SimulationConfig(num_simulations=10, random_seed=1)
        sim = Simulator(scenario=scenario, config=config, income_calculator=calc)
        assert sim._income_calculator is calc


# ---------------------------------------------------------------------------
# Social Security COLA
# ---------------------------------------------------------------------------


class TestSocialSecurityCola:
    def test_ss_at_claiming_age_no_cola(self):
        """At claiming age, benefit equals monthly * 12 with no COLA."""
        monthly = 2000.0
        ss_calc = _make_ss_calc(monthly)
        calc = StandardIncomeStreamCalculator(ss_calc_primary=ss_calc)
        scenario = _make_scenario(ss_benefit=monthly * 12, ss_claiming_age=67)
        result = calc.compute_year_income(
            age=67, scenario=scenario, cumulative_inflation=0.0
        )
        assert result["social_security"] == pytest.approx(monthly * 12, rel=1e-9)

    def test_ss_grows_with_cola(self):
        """Benefit compounds at inflation_rate for years_since_claiming."""
        monthly = 2000.0
        ss_calc = _make_ss_calc(monthly)
        calc = StandardIncomeStreamCalculator(ss_calc_primary=ss_calc)
        inflation = 0.03
        scenario = _make_scenario(
            ss_benefit=monthly * 12, ss_claiming_age=67, inflation_rate=inflation
        )
        # 5 years after claiming
        result = calc.compute_year_income(
            age=72, scenario=scenario, cumulative_inflation=0.0
        )
        expected = monthly * 12 * (1 + inflation) ** 5
        assert result["social_security"] == pytest.approx(expected, rel=1e-9)

    def test_ss_zero_before_claiming_age(self):
        """No SS benefit before reaching claiming age."""
        ss_calc = _make_ss_calc(2000.0)
        calc = StandardIncomeStreamCalculator(ss_calc_primary=ss_calc)
        scenario = _make_scenario(ss_claiming_age=67)
        result = calc.compute_year_income(
            age=65, scenario=scenario, cumulative_inflation=0.0
        )
        assert result["social_security"] == 0.0


# ---------------------------------------------------------------------------
# Pension / stream start age
# ---------------------------------------------------------------------------


class TestPensionStartAge:
    def test_pension_active_at_start_age(self):
        stream = _make_stream(annual_amount=12_000, start_age=65)
        calc = StandardIncomeStreamCalculator(ss_calc_primary=_make_ss_calc())
        scenario = _make_scenario(income_streams=[stream])
        result = calc.compute_year_income(
            age=65, scenario=scenario, cumulative_inflation=0.0
        )
        assert result["ordinary"] == pytest.approx(12_000.0)

    def test_pension_zero_before_start_age(self):
        stream = _make_stream(annual_amount=12_000, start_age=70)
        calc = StandardIncomeStreamCalculator(ss_calc_primary=_make_ss_calc())
        scenario = _make_scenario(income_streams=[stream])
        result = calc.compute_year_income(
            age=65, scenario=scenario, cumulative_inflation=0.0
        )
        assert result["ordinary"] == 0.0

    def test_pension_zero_after_end_age(self):
        stream = _make_stream(annual_amount=12_000, start_age=65, end_age=70)
        calc = StandardIncomeStreamCalculator(ss_calc_primary=_make_ss_calc())
        scenario = _make_scenario(income_streams=[stream])
        result = calc.compute_year_income(
            age=71, scenario=scenario, cumulative_inflation=0.0
        )
        assert result["ordinary"] == 0.0

    def test_tax_treatment_bucketing(self):
        """Streams go into correct tax buckets."""
        ordinary = _make_stream(
            "Pension", 6_000, tax_treatment=IncomeTaxTreatment.ORDINARY
        )
        cap_gains = _make_stream(
            "RoyaltyFund", 3_000, tax_treatment=IncomeTaxTreatment.CAPITAL_GAINS
        )
        tax_free = _make_stream(
            "MuniBond", 2_000, tax_treatment=IncomeTaxTreatment.TAX_FREE
        )
        calc = StandardIncomeStreamCalculator(ss_calc_primary=_make_ss_calc())
        scenario = _make_scenario(income_streams=[ordinary, cap_gains, tax_free])
        result = calc.compute_year_income(
            age=65, scenario=scenario, cumulative_inflation=0.0
        )
        assert result["ordinary"] == pytest.approx(6_000.0)
        assert result["capital_gains"] == pytest.approx(3_000.0)
        assert result["tax_free"] == pytest.approx(2_000.0)


# ---------------------------------------------------------------------------
# Real-estate cash flow
# ---------------------------------------------------------------------------


def _make_rental(annual_cash_flow_override: float = 0.0) -> RealEstateAsset:
    """Minimal rental property with a deterministic annual_cash_flow."""
    # Use current_value and zero expenses so annual_cash_flow = net_rental_income_annual
    # net_rental_income_annual = rental_income_monthly * (1-vacancy) * 12
    monthly = (
        annual_cash_flow_override / 12 / (1 - 0.05) / (1 - 0.0)
        if annual_cash_flow_override
        else 0.0
    )
    return RealEstateAsset(
        name="Rental",
        property_type=PropertyType.RENTAL_PROPERTY,
        current_value=200_000,
        purchase_price=150_000,
        purchase_date=date(2000, 1, 1),
        mortgage_type=MortgageType.PAID_OFF,
        rental_income_monthly=monthly,
        vacancy_rate=0.05,
    )


class TestRealEstateCashFlow:
    def test_real_estate_cash_flow_included(self):
        """annual_cash_flow is aggregated across all properties."""
        prop = _make_rental(8_000.0)
        calc = StandardIncomeStreamCalculator(ss_calc_primary=_make_ss_calc())
        scenario = _make_scenario(real_estate=[prop])
        result = calc.compute_year_income(
            age=70, scenario=scenario, cumulative_inflation=0.0
        )
        assert result["real_estate"] == pytest.approx(prop.annual_cash_flow, rel=1e-6)

    def test_multiple_properties_summed(self):
        p1 = _make_rental(5_000.0)
        p2 = _make_rental(3_000.0)
        calc = StandardIncomeStreamCalculator(ss_calc_primary=_make_ss_calc())
        scenario = _make_scenario(real_estate=[p1, p2])
        result = calc.compute_year_income(
            age=70, scenario=scenario, cumulative_inflation=0.0
        )
        expected = p1.annual_cash_flow + p2.annual_cash_flow
        assert result["real_estate"] == pytest.approx(expected, rel=1e-6)

    def test_no_real_estate_returns_zero(self):
        calc = StandardIncomeStreamCalculator(ss_calc_primary=_make_ss_calc())
        scenario = _make_scenario(real_estate=[])
        result = calc.compute_year_income(
            age=70, scenario=scenario, cumulative_inflation=0.0
        )
        assert result["real_estate"] == 0.0
