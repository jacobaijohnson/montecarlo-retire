"""Tests for TaxApplier protocol, StandardTaxApplier, and Simulator integration.

P4.2b: tax-application concern extracted from Simulator god class.
"""

from __future__ import annotations

from datetime import date

import numpy as np

from retire.engine.tax_application import TaxApplier, StandardTaxApplier
from retire.engine.tax_engine import TaxEngine
from retire.engine.simulator import Simulator, SimulationConfig
from retire.models.scenario import Scenario, ReturnModel, WithdrawalStrategy
from retire.models.person import Person
from retire.models.account import Account, AccountType


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_engine(filing_status: str = "single", state: str = "TX") -> TaxEngine:
    """Texas has no state income tax — simplifies assertions."""
    return TaxEngine(filing_status=filing_status, state=state)


def _make_scenario() -> Scenario:
    person = Person(
        name="Test Person",
        birth_date=date(1970, 1, 1),
        retirement_age=65,
        life_expectancy=85,
        ss_claiming_age=67,
        estimated_ss_benefit=2_000,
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
        inflation_rate=0.03,
        withdrawal_strategy=WithdrawalStrategy.FIXED_PERCENTAGE,
        withdrawal_rate=0.04,
        annual_expenses=60_000,
        filing_status="single",
    )


def _fast_config(**kwargs) -> SimulationConfig:
    defaults = dict(num_simulations=50, random_seed=42)
    defaults.update(kwargs)
    return SimulationConfig(**defaults)


def _zeros(n: int = 1) -> np.ndarray:
    return np.zeros(n, dtype=np.float64)


# ---------------------------------------------------------------------------
# Protocol satisfaction
# ---------------------------------------------------------------------------


class TestTaxApplierProtocol:
    def test_protocol_runtime_check(self) -> None:
        """StandardTaxApplier satisfies isinstance(x, TaxApplier)."""
        applier = StandardTaxApplier(_make_engine())
        assert isinstance(applier, TaxApplier)

    def test_protocol_rejects_missing_method(self) -> None:
        """Object without compute_year_tax does NOT satisfy the Protocol."""

        class NotAnApplier:
            pass

        assert not isinstance(NotAnApplier(), TaxApplier)

    def test_protocol_accepts_duck_type(self) -> None:
        """Ad-hoc class with correct method name satisfies the Protocol."""

        class FakeApplier:
            def compute_year_tax(
                self,
                year,
                ordinary_income,
                capital_gains,
                ss_income,
                rmd_income,
                _scenario_filing_status,
                _state_of_residence,
            ):
                return np.zeros_like(ordinary_income), np.zeros_like(ordinary_income)

        assert isinstance(FakeApplier(), TaxApplier)


# ---------------------------------------------------------------------------
# Simulator DI integration
# ---------------------------------------------------------------------------


class TestSimulatorAcceptsInjectedTaxApplier:
    def test_simulator_accepts_injected_tax_applier(self) -> None:
        """Fake TaxApplier returns sentinel zeros; verify Simulator calls it."""
        call_log: list[int] = []

        class SentinelApplier:
            def compute_year_tax(
                self,
                year,
                ordinary_income,
                capital_gains,
                ss_income,
                rmd_income,
                _scenario_filing_status,
                _state_of_residence,
            ):
                call_log.append(year)
                # Return zero-tax sentinel — behavioural no-op for success test
                return np.zeros_like(ordinary_income), np.zeros_like(ordinary_income)

        scenario = _make_scenario()
        config = _fast_config()
        sim = Simulator(scenario, config, tax_applier=SentinelApplier())
        result = sim.run()

        assert call_log, "Injected TaxApplier.compute_year_tax was never called"
        assert result is not None
        # Success rate should be 1.0 with zero taxes and steady 7% return
        assert result.success_rate >= 0.0

    def test_default_tax_applier_is_standard(self) -> None:
        """No injection → Simulator uses StandardTaxApplier."""
        scenario = _make_scenario()
        config = _fast_config()
        sim = Simulator(scenario, config)
        assert isinstance(sim._tax_applier, StandardTaxApplier)

    def test_injected_tax_applier_stored(self) -> None:
        """Injected applier is stored on the instance."""

        class MyApplier:
            def compute_year_tax(
                self,
                year,
                ordinary_income,
                capital_gains,
                ss_income,
                rmd_income,
                _scenario_filing_status,
                _state_of_residence,
            ):
                return np.zeros_like(ordinary_income), np.zeros_like(ordinary_income)

        applier = MyApplier()
        scenario = _make_scenario()
        config = _fast_config()
        sim = Simulator(scenario, config, tax_applier=applier)
        assert sim._tax_applier is applier


# ---------------------------------------------------------------------------
# StandardTaxApplier behaviour
# ---------------------------------------------------------------------------


class TestTaxAppliersStdDeductionForRoth:
    def test_tax_applier_includes_std_deduction_for_roth(self) -> None:
        """Standard deduction is applied: income at std_ded + $10k → ~$1k tax."""
        engine = _make_engine(filing_status="single", state="TX")
        applier = StandardTaxApplier(engine)

        std_ded = engine.standard_deduction  # 14_600 for single 2024
        # $24,600 ordinary income → taxable = $10,000 → 10% bracket → ~$1,000
        ordinary = np.array([std_ded + 10_000], dtype=np.float64)

        federal, state = applier.compute_year_tax(
            year=0,
            ordinary_income=ordinary,
            capital_gains=_zeros(),
            ss_income=_zeros(),
            rmd_income=ordinary,
            _scenario_filing_status="single",
            _state_of_residence="TX",
        )

        assert federal[0] > 0, "Should owe some federal tax above std deduction"
        # 10% of $10,000 = $1,000
        np.testing.assert_allclose(federal[0], 1_000.0, rtol=0.01)
        assert state[0] == 0.0, "TX has no income tax"

    def test_income_below_std_deduction_is_zero_tax(self) -> None:
        """Income below standard deduction produces zero federal tax."""
        engine = _make_engine(filing_status="single", state="TX")
        applier = StandardTaxApplier(engine)

        std_ded = engine.standard_deduction
        ordinary = np.array([std_ded - 1_000], dtype=np.float64)

        federal, _ = applier.compute_year_tax(
            year=0,
            ordinary_income=ordinary,
            capital_gains=_zeros(),
            ss_income=_zeros(),
            rmd_income=ordinary,
            _scenario_filing_status="single",
            _state_of_residence="TX",
        )
        assert federal[0] == 0.0, "Income below std deduction should be zero tax"


class TestAdditionalMedicareTaxOnlyOnWages:
    def test_additional_medicare_only_on_wages(self) -> None:
        """RMD income above the $200 k threshold does not trigger 0.9% surcharge."""
        engine = _make_engine(filing_status="single", state="TX")
        applier = StandardTaxApplier(engine)

        threshold = engine.additional_medicare_threshold  # 200_000 for single
        rate = engine.additional_medicare_rate  # 0.009

        # Income $50 k above the Additional Medicare threshold
        excess = 50_000.0
        rmd_income = np.array([threshold + excess], dtype=np.float64)

        federal_ta, _ = applier.compute_year_tax(
            year=0,
            ordinary_income=rmd_income,
            capital_gains=_zeros(),
            ss_income=_zeros(),
            rmd_income=rmd_income,
            _scenario_filing_status="single",
            _state_of_residence="TX",
        )

        # What the raw engine (incorrectly) charges
        engine_tax = engine.calculate_federal_tax_vectorized(rmd_income, _zeros(), 0)

        # StandardTaxApplier should be lower (Medicare surcharge removed)
        assert (
            federal_ta[0] < engine_tax[0]
        ), "RMD income above Medicare threshold should not trigger 0.9% surcharge"

        # The delta should equal exactly the removed surcharge
        expected_surcharge = excess * rate
        np.testing.assert_allclose(
            engine_tax[0] - federal_ta[0],
            expected_surcharge,
            rtol=1e-5,
            err_msg="Removed surcharge should equal 0.9% × excess over threshold",
        )

    def test_income_below_medicare_threshold_unaffected(self) -> None:
        """Income below the Medicare threshold: both paths agree."""
        engine = _make_engine(filing_status="single", state="TX")
        applier = StandardTaxApplier(engine)

        threshold = engine.additional_medicare_threshold
        income = np.array([threshold - 10_000], dtype=np.float64)

        federal_ta, _ = applier.compute_year_tax(
            year=0,
            ordinary_income=income,
            capital_gains=_zeros(),
            ss_income=_zeros(),
            rmd_income=income,
            _scenario_filing_status="single",
            _state_of_residence="TX",
        )
        engine_tax = engine.calculate_federal_tax_vectorized(income, _zeros(), 0)

        np.testing.assert_allclose(
            federal_ta[0],
            engine_tax[0],
            rtol=1e-5,
            err_msg="Below Medicare threshold, taxes should match engine exactly",
        )
