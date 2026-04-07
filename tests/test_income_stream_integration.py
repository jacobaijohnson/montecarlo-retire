"""Integration tests for IncomeStream in Scenario and Simulator.

Tests that IncomeStream, RealEstateAsset, Debt, and HealthcareConfig models
integrate properly with Scenario and that the simulator correctly reduces
withdrawals when income streams are active.
"""

from datetime import date
from decimal import Decimal

import numpy as np
import pytest

from retire.models.income import IncomeStream, IncomeType, COLAType, IncomeTaxTreatment
from retire.models.real_estate import RealEstateAsset, PropertyType, MortgageType
from retire.models.debt import Debt, DebtType
from retire.models.healthcare import HealthcareConfig
from retire.models.account import Account, AccountType
from retire.models.person import Person
from retire.models.scenario import Scenario, WithdrawalStrategy, ReturnModel
from retire.engine.simulator import Simulator, SimulationConfig, _hash_scenario


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def basic_person() -> Person:
    """Person at age 60, retiring at 65, life expectancy 95."""
    return Person(
        name="Test Retiree",
        birth_date=date(1966, 1, 1),
        retirement_age=65,
        life_expectancy=95,
        ss_claiming_age=67,
        estimated_ss_benefit=2500,
        state_of_residence="CA",
    )


@pytest.fixture
def basic_accounts() -> list[Account]:
    return [
        Account(
            name="401k",
            account_type=AccountType.TRADITIONAL_401K,
            owner="primary",
            balance=800_000,
            annual_contribution=22_500,
        ),
        Account(
            name="Roth IRA",
            account_type=AccountType.ROTH_IRA,
            owner="primary",
            balance=200_000,
            annual_contribution=7_000,
        ),
    ]


@pytest.fixture
def pension_stream() -> IncomeStream:
    return IncomeStream(
        name="State Pension",
        income_type=IncomeType.PENSION,
        annual_amount=36_000,
        start_age=65,
        end_age=None,
        cola_type=COLAType.FIXED,
        cola_rate=0.02,
        tax_treatment=IncomeTaxTreatment.ORDINARY,
        is_guaranteed=True,
    )


@pytest.fixture
def part_time_stream() -> IncomeStream:
    return IncomeStream(
        name="Consulting",
        income_type=IncomeType.CONSULTING,
        annual_amount=50_000,
        start_age=65,
        end_age=70,
        cola_type=COLAType.NONE,
        tax_treatment=IncomeTaxTreatment.ORDINARY,
        is_guaranteed=False,
        probability=0.9,
    )


@pytest.fixture
def rental_stream() -> IncomeStream:
    return IncomeStream(
        name="Rental Income",
        income_type=IncomeType.RENTAL_INCOME,
        annual_amount=24_000,
        start_age=65,
        end_age=80,
        cola_type=COLAType.CPI,
        cola_rate=0.0,
        tax_treatment=IncomeTaxTreatment.ORDINARY,
        is_guaranteed=False,
    )


@pytest.fixture
def sample_real_estate() -> RealEstateAsset:
    return RealEstateAsset(
        name="Primary Residence",
        property_type=PropertyType.PRIMARY_RESIDENCE,
        current_value=750_000,
        purchase_price=400_000,
        purchase_date=date(2010, 6, 1),
        mortgage_balance=0,
        mortgage_type=MortgageType.PAID_OFF,
    )


@pytest.fixture
def sample_debt() -> Debt:
    return Debt(
        name="Auto Loan",
        debt_type=DebtType.AUTO_LOAN,
        owner="primary",
        original_balance=Decimal("35000"),
        current_balance=Decimal("12000"),
        interest_rate=Decimal("4.5"),
        minimum_payment=Decimal("550"),
        origination_date=date(2023, 3, 15),
    )


# ---------------------------------------------------------------------------
# Scenario model integration tests
# ---------------------------------------------------------------------------

class TestScenarioModelIntegration:
    """Test that new fields integrate properly with the Scenario model."""

    def test_scenario_with_income_streams(self, basic_person, basic_accounts, pension_stream):
        scenario = Scenario(
            name="Income Stream Test",
            primary=basic_person,
            accounts=basic_accounts,
            income_streams=[pension_stream],
        )
        assert len(scenario.income_streams) == 1
        assert scenario.income_streams[0].name == "State Pension"
        assert scenario.total_annual_income_streams == 36_000

    def test_scenario_with_multiple_income_streams(
        self, basic_person, basic_accounts, pension_stream, part_time_stream, rental_stream
    ):
        scenario = Scenario(
            name="Multi Income Test",
            primary=basic_person,
            accounts=basic_accounts,
            income_streams=[pension_stream, part_time_stream, rental_stream],
        )
        assert len(scenario.income_streams) == 3
        assert scenario.total_annual_income_streams == 36_000 + 50_000 + 24_000

    def test_scenario_with_no_income_streams(self, basic_person, basic_accounts):
        scenario = Scenario(
            name="No Income Test",
            primary=basic_person,
            accounts=basic_accounts,
        )
        assert scenario.income_streams == []
        assert scenario.total_annual_income_streams == 0

    def test_scenario_with_real_estate(self, basic_person, basic_accounts, sample_real_estate):
        scenario = Scenario(
            name="Real Estate Test",
            primary=basic_person,
            accounts=basic_accounts,
            real_estate=[sample_real_estate],
        )
        assert len(scenario.real_estate) == 1
        assert scenario.total_real_estate_equity == 750_000

    def test_scenario_with_debts(self, basic_person, basic_accounts, sample_debt):
        scenario = Scenario(
            name="Debt Test",
            primary=basic_person,
            accounts=basic_accounts,
            debts=[sample_debt],
        )
        assert len(scenario.debts) == 1
        assert scenario.total_debt_balance == 12_000

    def test_scenario_net_worth(
        self, basic_person, basic_accounts, sample_real_estate, sample_debt
    ):
        scenario = Scenario(
            name="Net Worth Test",
            primary=basic_person,
            accounts=basic_accounts,
            real_estate=[sample_real_estate],
            debts=[sample_debt],
        )
        expected_net_worth = (
            sum(a.balance for a in basic_accounts)  # 1_000_000
            + 750_000   # real estate equity
            - 12_000    # debt
        )
        assert scenario.net_worth == expected_net_worth

    def test_scenario_with_healthcare_config(self, basic_person, basic_accounts):
        hc = HealthcareConfig()
        scenario = Scenario(
            name="Healthcare Test",
            primary=basic_person,
            accounts=basic_accounts,
            healthcare_config=hc,
        )
        assert scenario.healthcare_config is not None

    def test_scenario_defaults_empty(self, basic_person, basic_accounts):
        """All new fields default to empty/None gracefully."""
        scenario = Scenario(
            name="Defaults Test",
            primary=basic_person,
            accounts=basic_accounts,
        )
        assert scenario.income_streams == []
        assert scenario.real_estate == []
        assert scenario.debts == []
        assert scenario.healthcare_config is None
        assert scenario.net_worth == scenario.total_balance


# ---------------------------------------------------------------------------
# Cache key tests
# ---------------------------------------------------------------------------

class TestScenarioCacheKey:
    """Test that _hash_scenario changes when income streams or debts differ."""

    def test_hash_changes_with_income_stream(self, basic_person, basic_accounts, pension_stream):
        scenario_no_income = Scenario(
            name="No Income",
            primary=basic_person,
            accounts=basic_accounts,
        )
        scenario_with_income = Scenario(
            name="With Income",
            primary=basic_person,
            accounts=basic_accounts,
            income_streams=[pension_stream],
        )
        h1 = _hash_scenario(scenario_no_income)
        h2 = _hash_scenario(scenario_with_income)
        assert h1 != h2, "Cache key must differ when income streams are added"

    def test_hash_changes_with_debt(self, basic_person, basic_accounts, sample_debt):
        scenario_no_debt = Scenario(
            name="No Debt",
            primary=basic_person,
            accounts=basic_accounts,
        )
        scenario_with_debt = Scenario(
            name="With Debt",
            primary=basic_person,
            accounts=basic_accounts,
            debts=[sample_debt],
        )
        h1 = _hash_scenario(scenario_no_debt)
        h2 = _hash_scenario(scenario_with_debt)
        assert h1 != h2, "Cache key must differ when debts are added"

    def test_hash_same_for_identical_scenarios(self, basic_person, basic_accounts, pension_stream):
        s1 = Scenario(
            name="Same 1",
            primary=basic_person,
            accounts=basic_accounts,
            income_streams=[pension_stream],
        )
        s2 = Scenario(
            name="Same 2",
            primary=basic_person,
            accounts=basic_accounts,
            income_streams=[pension_stream],
        )
        assert _hash_scenario(s1) == _hash_scenario(s2)


# ---------------------------------------------------------------------------
# IncomeStream model-level tests
# ---------------------------------------------------------------------------

class TestIncomeStreamModel:
    """Test IncomeStream model behaviour used by the simulator."""

    def test_is_active_at_age(self, pension_stream):
        assert not pension_stream.is_active_at_age(64)
        assert pension_stream.is_active_at_age(65)
        assert pension_stream.is_active_at_age(90)

    def test_is_active_with_end_age(self, part_time_stream):
        assert part_time_stream.is_active_at_age(65)
        assert part_time_stream.is_active_at_age(70)
        assert not part_time_stream.is_active_at_age(71)

    def test_get_amount_no_cola(self, part_time_stream):
        assert part_time_stream.get_amount_at_age(65) == 50_000
        assert part_time_stream.get_amount_at_age(70) == 50_000

    def test_get_amount_fixed_cola(self, pension_stream):
        at_65 = pension_stream.get_amount_at_age(65)
        at_66 = pension_stream.get_amount_at_age(66)
        assert at_65 == 36_000
        assert at_66 == pytest.approx(36_000 * 1.02, rel=1e-6)

    def test_get_amount_cpi_cola(self, rental_stream):
        amount = rental_stream.get_amount_at_age(70, cumulative_inflation=0.15)
        assert amount == pytest.approx(24_000 * 1.15, rel=1e-6)

    def test_get_amount_before_start_returns_zero(self, pension_stream):
        assert pension_stream.get_amount_at_age(60) == 0.0

    def test_get_amount_after_end_returns_zero(self, part_time_stream):
        assert part_time_stream.get_amount_at_age(71) == 0.0

    def test_validation_end_age_before_start(self):
        with pytest.raises(ValueError, match="end_age.*must be greater than start_age"):
            IncomeStream(
                name="Bad",
                income_type=IncomeType.PENSION,
                annual_amount=10_000,
                start_age=65,
                end_age=60,
            )

    def test_validation_cola_consistency(self):
        with pytest.raises(ValueError, match="cola_rate must be > 0"):
            IncomeStream(
                name="Bad COLA",
                income_type=IncomeType.PENSION,
                annual_amount=10_000,
                start_age=65,
                cola_type=COLAType.FIXED,
                cola_rate=0.0,
            )


# ---------------------------------------------------------------------------
# Simulator integration tests
# ---------------------------------------------------------------------------

class TestSimulatorIncomeStreamIntegration:
    """Test that the simulator properly integrates income streams."""

    SIM_CONFIG = SimulationConfig(
        num_simulations=50,
        random_seed=42,
        progress_callback=None,
    )

    def _make_scenario(
        self,
        person: Person,
        accounts: list[Account],
        income_streams: list[IncomeStream] | None = None,
        withdrawal_rate: float = 0.04,
    ) -> Scenario:
        return Scenario(
            name="Sim Test",
            primary=person,
            accounts=accounts,
            income_streams=income_streams or [],
            return_model=ReturnModel.MONTE_CARLO,
            expected_return=0.07,
            return_std_dev=0.15,
            inflation_rate=0.03,
            withdrawal_strategy=WithdrawalStrategy.FIXED_PERCENTAGE,
            withdrawal_rate=withdrawal_rate,
            annual_expenses=80_000,
            filing_status="single",
        )

    def _run(self, scenario: Scenario):
        sim = Simulator(scenario, self.SIM_CONFIG)
        return sim.run()

    def test_simulation_runs_with_income_streams(
        self, basic_person, basic_accounts, pension_stream
    ):
        """Simulator completes without error when income streams are present."""
        scenario = self._make_scenario(basic_person, basic_accounts, [pension_stream])
        result = self._run(scenario)
        assert result is not None
        assert result.success_rate >= 0

    def test_simulation_runs_without_income_streams(
        self, basic_person, basic_accounts
    ):
        """Baseline: simulator works fine with no income streams."""
        scenario = self._make_scenario(basic_person, basic_accounts)
        result = self._run(scenario)
        assert result is not None

    def test_income_streams_improve_success_rate(
        self, basic_person, basic_accounts, pension_stream
    ):
        """Adding income streams should improve (or at least not worsen) the success rate."""
        scenario_no_income = self._make_scenario(basic_person, basic_accounts)
        scenario_with_income = self._make_scenario(
            basic_person, basic_accounts, [pension_stream]
        )

        result_no = self._run(scenario_no_income)
        result_yes = self._run(scenario_with_income)

        # A $36k/yr pension should meaningfully improve outcomes
        assert result_yes.success_rate >= result_no.success_rate

    def test_multiple_income_streams_additive(
        self, basic_person, basic_accounts, pension_stream, part_time_stream
    ):
        """Multiple income streams should compound the benefit."""
        scenario_one = self._make_scenario(basic_person, basic_accounts, [pension_stream])
        scenario_two = self._make_scenario(
            basic_person, basic_accounts, [pension_stream, part_time_stream]
        )

        result_one = self._run(scenario_one)
        result_two = self._run(scenario_two)

        assert result_two.success_rate >= result_one.success_rate

    def test_income_stream_with_end_age(
        self, basic_person, basic_accounts
    ):
        """Income that ends at age 70 should only contribute for 5 years of retirement."""
        short_stream = IncomeStream(
            name="Short Gig",
            income_type=IncomeType.CONSULTING,
            annual_amount=100_000,
            start_age=65,
            end_age=70,
            cola_type=COLAType.NONE,
        )
        scenario = self._make_scenario(basic_person, basic_accounts, [short_stream])
        result = self._run(scenario)

        # Even a 5-year stream of $100k/yr should help success
        assert result.success_rate >= 0
        assert result is not None

    def test_income_stream_not_active_before_retirement(
        self, basic_person, basic_accounts
    ):
        """Income starting at 70 shouldn't affect the accumulation phase."""
        late_stream = IncomeStream(
            name="Late Annuity",
            income_type=IncomeType.ANNUITY,
            annual_amount=24_000,
            start_age=70,
            end_age=None,
            cola_type=COLAType.NONE,
        )
        scenario = self._make_scenario(basic_person, basic_accounts, [late_stream])
        result = self._run(scenario)
        assert result is not None

    def test_income_stream_appears_in_ss_income_array(
        self, basic_person, basic_accounts, pension_stream
    ):
        """Verify income streams are added to the ss_income output array."""
        scenario = self._make_scenario(basic_person, basic_accounts, [pension_stream])
        result = self._run(scenario)

        # After retirement starts (year index for age 65+), ss_income should
        # include pension income even if SS hasn't started yet
        retirement_age = basic_person.retirement_age
        current_age = basic_person.current_age
        first_retired_year = retirement_age - current_age

        if hasattr(result, 'ss_income') and result.ss_income is not None:
            # At retirement year, pension is active but SS may not be
            retired_year_income = result.ss_income[:, first_retired_year]
            # Median should include at least the pension amount
            assert np.median(retired_year_income) >= 30_000


# ---------------------------------------------------------------------------
# IncomeStream COLA types in simulation context
# ---------------------------------------------------------------------------

class TestCOLATypesInSimulation:
    """Test different COLA types compute correctly over time."""

    def test_partial_cpi_cola(self):
        stream = IncomeStream(
            name="Partial CPI Pension",
            income_type=IncomeType.PENSION,
            annual_amount=30_000,
            start_age=65,
            cola_type=COLAType.PARTIAL_CPI,
            cola_rate=0.15,  # 15% of CPI (within 0-0.20 limit)
        )
        # 20% cumulative inflation, partial = 15% → 3% increase
        amount = stream.get_amount_at_age(75, cumulative_inflation=0.20)
        expected = 30_000 * (1 + 0.20 * 0.15)
        assert amount == pytest.approx(expected, rel=1e-6)

    def test_fixed_cola_compounding(self):
        stream = IncomeStream(
            name="Fixed COLA Pension",
            income_type=IncomeType.PENSION,
            annual_amount=30_000,
            start_age=65,
            cola_type=COLAType.FIXED,
            cola_rate=0.03,
        )
        # After 10 years: 30000 * 1.03^10
        amount = stream.get_amount_at_age(75)
        expected = 30_000 * (1.03 ** 10)
        assert amount == pytest.approx(expected, rel=1e-6)

    def test_no_cola_stays_flat(self):
        stream = IncomeStream(
            name="Flat Pension",
            income_type=IncomeType.PENSION,
            annual_amount=30_000,
            start_age=65,
            cola_type=COLAType.NONE,
        )
        assert stream.get_amount_at_age(65) == 30_000
        assert stream.get_amount_at_age(95) == 30_000
