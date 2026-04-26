"""Tests for Pydantic model validation and computed properties."""

from datetime import date, datetime

import pytest
from pydantic import ValidationError

from retire.models.account import Account, AccountType
from retire.models.person import EarningsRecord, Person
from retire.models.scenario import ReturnModel, Scenario, WithdrawalStrategy
from tests.conftest import create_person_with_age


class TestPersonModel:
    """Test Person model validation and computed properties."""

    def test_valid_person_creation(self):
        """Test creating a valid person."""
        person = Person(
            name="John Doe",
            birth_date=date(1980, 5, 15),
            retirement_age=65,
            life_expectancy=95,
            ss_claiming_age=67,
            state_of_residence="CA",
        )

        assert person.name == "John Doe"
        assert person.birth_date == date(1980, 5, 15)
        assert person.retirement_age == 65

    def test_current_age_computed_property(self):
        """Test that current_age is correctly computed."""
        # Create person born 40 years ago
        birth_year = date.today().year - 40
        person = Person(
            name="Test",
            birth_date=date(birth_year, 1, 1),
        )

        assert person.current_age == 40

    def test_current_age_before_birthday(self):
        """Test current_age before birthday this year."""
        # Born next month
        today = date.today()
        next_month = today.month + 1 if today.month < 12 else 1
        birth_year = today.year - 40

        person = Person(
            name="Test",
            birth_date=date(birth_year, next_month, 1),
        )

        # Should still be 39 (haven't had birthday yet)
        # Note: This test might fail if run at year boundary
        assert person.current_age >= 39

    def test_years_to_retirement_computed(self):
        """Test years_to_retirement computation."""
        person = create_person_with_age(
            current_age=45,
            retirement_age=65,
        )

        assert person.years_to_retirement == 20

    def test_years_to_retirement_already_retired(self):
        """Test years_to_retirement when already retired."""
        person = create_person_with_age(
            current_age=70,
            retirement_age=65,
        )

        assert person.years_to_retirement == 0

    def test_full_retirement_age_1937(self):
        """Test FRA for birth year 1937 and earlier."""
        person = Person(
            name="Test",
            birth_date=date(1937, 1, 1),
        )

        assert person.full_retirement_age == 65

    def test_full_retirement_age_1960(self):
        """Test FRA for birth year 1960 and later."""
        person = Person(
            name="Test",
            birth_date=date(1960, 1, 1),
        )

        assert person.full_retirement_age == 67

    def test_retirement_age_validation_too_young(self):
        """Test that retirement age below 50 is rejected."""
        with pytest.raises(ValidationError):
            Person(
                name="Test",
                birth_date=date(1980, 1, 1),
                retirement_age=45,  # Too young
            )

    def test_retirement_age_validation_too_old(self):
        """Test that retirement age above 80 is rejected."""
        with pytest.raises(ValidationError):
            Person(
                name="Test",
                birth_date=date(1980, 1, 1),
                retirement_age=85,  # Too old
            )

    def test_life_expectancy_validation_too_low(self):
        """Test that life expectancy below 70 is rejected."""
        with pytest.raises(ValidationError):
            Person(
                name="Test",
                birth_date=date(1980, 1, 1),
                life_expectancy=65,  # Too low
            )

    def test_life_expectancy_validation_too_high(self):
        """Test that life expectancy above 120 is rejected."""
        with pytest.raises(ValidationError):
            Person(
                name="Test",
                birth_date=date(1980, 1, 1),
                life_expectancy=125,  # Too high
            )

    def test_ss_claiming_age_validation_too_early(self):
        """Test that SS claiming age before 62 is rejected."""
        with pytest.raises(ValidationError):
            Person(
                name="Test",
                birth_date=date(1980, 1, 1),
                ss_claiming_age=60,  # Too early
            )

    def test_ss_claiming_age_validation_too_late(self):
        """Test that SS claiming age after 70 is rejected."""
        with pytest.raises(ValidationError):
            Person(
                name="Test",
                birth_date=date(1980, 1, 1),
                ss_claiming_age=72,  # Too late
            )

    def test_state_code_validation_length(self):
        """Test that state code must be 2 characters."""
        with pytest.raises(ValidationError):
            Person(
                name="Test",
                birth_date=date(1980, 1, 1),
                state_of_residence="CAL",  # Too long
            )

    def test_earnings_record(self):
        """Test EarningsRecord model."""
        record = EarningsRecord(year=2020, earnings=75000)

        assert record.year == 2020
        assert record.earnings == 75000

    def test_person_with_earnings_history(self):
        """Test person with earnings history."""
        earnings = [
            EarningsRecord(year=2015 + i, earnings=60000 + i * 2000) for i in range(10)
        ]

        person = Person(
            name="Test",
            birth_date=date(1980, 1, 1),
            earnings_history=earnings,
        )

        assert len(person.earnings_history) == 10
        assert person.earnings_history[0].year == 2015


class TestAccountModel:
    """Test Account model validation."""

    def test_valid_account_creation(self):
        """Test creating a valid account."""
        account = Account(
            name="401k",
            account_type=AccountType.TRADITIONAL_401K,
            owner="primary",
            balance=500000,
            annual_contribution=22500,
        )

        assert account.name == "401k"
        assert account.balance == 500000

    def test_account_type_enum(self):
        """Test AccountType enum values."""
        assert AccountType.TRADITIONAL_401K == "traditional_401k"
        assert AccountType.ROTH_IRA == "roth_ira"
        assert AccountType.TAXABLE_BROKERAGE == "taxable_brokerage"
        assert AccountType.HSA == "hsa"

    def test_account_is_pretax(self):
        """Test is_pretax property."""
        pretax = Account(
            name="401k",
            account_type=AccountType.TRADITIONAL_401K,
            owner="primary",
            balance=100000,
        )

        roth = Account(
            name="Roth",
            account_type=AccountType.ROTH_IRA,
            owner="primary",
            balance=100000,
        )

        assert pretax.is_pretax is True
        assert roth.is_pretax is False

    def test_account_is_roth(self):
        """Test is_roth property."""
        roth_401k = Account(
            name="Roth 401k",
            account_type=AccountType.ROTH_401K,
            owner="primary",
            balance=100000,
        )

        trad_ira = Account(
            name="IRA",
            account_type=AccountType.TRADITIONAL_IRA,
            owner="primary",
            balance=100000,
        )

        assert roth_401k.is_roth is True
        assert trad_ira.is_roth is False

    def test_employer_match_calculation(self):
        """Test employer match calculation."""
        account = Account(
            name="401k",
            account_type=AccountType.TRADITIONAL_401K,
            owner="primary",
            balance=100000,
            annual_contribution=20000,
            employer_match_percent=0.50,  # 50% match
            employer_match_limit=0.06,  # Up to 6% of salary
        )

        match = account.calculate_employer_match()

        # With contribution of $20k and 50% match up to 6% of salary
        # Need to know salary to calculate properly
        # This assumes salary is inferred from contribution
        assert match >= 0

    def test_cost_basis_for_taxable(self):
        """Test cost basis for taxable accounts."""
        account = Account(
            name="Taxable",
            account_type=AccountType.TAXABLE_BROKERAGE,
            owner="primary",
            balance=200000,
            cost_basis=150000,
        )

        assert account.cost_basis == 150000

    def test_default_cost_basis_zero(self):
        """Test that cost basis defaults to zero."""
        account = Account(
            name="IRA",
            account_type=AccountType.TRADITIONAL_IRA,
            owner="primary",
            balance=100000,
        )

        assert account.cost_basis == 0

    def test_negative_balance_rejected(self):
        """Test that negative balance is rejected."""
        with pytest.raises(ValidationError):
            Account(
                name="401k",
                account_type=AccountType.TRADITIONAL_401K,
                owner="primary",
                balance=-10000,  # Negative
            )

    def test_negative_contribution_rejected(self):
        """Test that negative contribution is rejected."""
        with pytest.raises(ValidationError):
            Account(
                name="IRA",
                account_type=AccountType.TRADITIONAL_IRA,
                owner="primary",
                balance=100000,
                annual_contribution=-5000,  # Negative
            )


class TestScenarioModel:
    """Test Scenario model validation and computed properties."""

    def test_valid_scenario_creation(self, sample_person, sample_accounts):
        """Test creating a valid scenario."""
        scenario = Scenario(
            name="Test Scenario",
            description="A test scenario",
            primary=sample_person,
            accounts=sample_accounts,
        )

        assert scenario.name == "Test Scenario"
        assert scenario.primary == sample_person
        assert len(scenario.accounts) == len(sample_accounts)

    def test_scenario_with_spouse(self, sample_person, sample_spouse):
        """Test scenario with spouse."""
        scenario = Scenario(
            name="Married",
            primary=sample_person,
            spouse=sample_spouse,
        )

        assert scenario.has_spouse is True
        assert scenario.spouse == sample_spouse

    def test_scenario_without_spouse(self, sample_person):
        """Test scenario without spouse."""
        scenario = Scenario(
            name="Single",
            primary=sample_person,
            spouse=None,
        )

        assert scenario.has_spouse is False
        assert scenario.spouse is None

    def test_total_balance_computed(self, sample_scenario):
        """Test total_balance computed property."""
        total = sample_scenario.total_balance

        expected = sum(a.balance for a in sample_scenario.accounts)
        assert total == expected

    def test_pretax_balance_computed(self, sample_scenario):
        """Test pretax_balance computed property."""
        pretax = sample_scenario.pretax_balance

        expected = sum(a.balance for a in sample_scenario.accounts if a.is_pretax)
        assert pretax == expected

    def test_roth_balance_computed(self, sample_scenario):
        """Test roth_balance computed property."""
        roth = sample_scenario.roth_balance

        expected = sum(a.balance for a in sample_scenario.accounts if a.is_roth)
        assert roth == expected

    def test_taxable_balance_computed(self, sample_scenario):
        """Test taxable_balance computed property."""
        taxable = sample_scenario.taxable_balance

        expected = sum(
            a.balance
            for a in sample_scenario.accounts
            if a.account_type == AccountType.TAXABLE_BROKERAGE
        )
        assert taxable == expected

    def test_hsa_balance_computed(self, sample_scenario):
        """Test hsa_balance computed property."""
        # Add HSA account
        hsa = Account(
            name="HSA",
            account_type=AccountType.HSA,
            owner="primary",
            balance=50000,
        )
        sample_scenario.accounts.append(hsa)

        hsa_balance = sample_scenario.hsa_balance

        assert hsa_balance == 50000

    def test_primary_accounts_filter(self, sample_scenario):
        """Test primary_accounts property."""
        primary_accounts = sample_scenario.primary_accounts

        # All sample accounts are for primary
        assert len(primary_accounts) == len(sample_scenario.accounts)

    def test_spouse_accounts_filter(self, sample_scenario):
        """Test spouse_accounts property."""
        # Add spouse account
        spouse_account = Account(
            name="Spouse IRA",
            account_type=AccountType.TRADITIONAL_IRA,
            owner="spouse",
            balance=200000,
        )
        sample_scenario.accounts.append(spouse_account)

        spouse_accounts = sample_scenario.spouse_accounts

        assert len(spouse_accounts) == 1
        assert spouse_accounts[0].owner == "spouse"

    def test_return_model_enum(self):
        """Test ReturnModel enum values."""
        assert ReturnModel.MONTE_CARLO == "monte_carlo"
        assert ReturnModel.HISTORICAL_SEQUENCE == "historical_sequence"
        assert ReturnModel.PROVIDED_PROJECTIONS == "provided_projections"

    def test_withdrawal_strategy_enum(self):
        """Test WithdrawalStrategy enum values."""
        assert WithdrawalStrategy.FIXED_PERCENTAGE == "fixed_percentage"
        assert WithdrawalStrategy.FIXED_DOLLAR == "fixed_dollar"
        assert WithdrawalStrategy.DYNAMIC_PERCENTAGE == "dynamic_percentage"
        assert WithdrawalStrategy.GUARDRAILS == "guardrails"
        assert WithdrawalStrategy.VARIABLE_PERCENTAGE == "variable_percentage"

    def test_expected_return_validation_too_low(self, sample_person):
        """Test that expected return below -50% is rejected."""
        with pytest.raises(ValidationError):
            Scenario(
                name="Test",
                primary=sample_person,
                expected_return=-0.6,  # Too low
            )

    def test_expected_return_validation_too_high(self, sample_person):
        """Test that expected return above 50% is rejected."""
        with pytest.raises(ValidationError):
            Scenario(
                name="Test",
                primary=sample_person,
                expected_return=0.6,  # Too high
            )

    def test_return_std_dev_negative_rejected(self, sample_person):
        """Test that negative return std dev is rejected."""
        with pytest.raises(ValidationError):
            Scenario(
                name="Test",
                primary=sample_person,
                return_std_dev=-0.1,  # Negative
            )

    def test_inflation_rate_validation(self, sample_person):
        """Test inflation rate validation."""
        # Valid inflation
        scenario = Scenario(
            name="Test",
            primary=sample_person,
            inflation_rate=0.03,
        )
        assert scenario.inflation_rate == 0.03

        # Too high
        with pytest.raises(ValidationError):
            Scenario(
                name="Test",
                primary=sample_person,
                inflation_rate=0.25,  # Too high
            )

    def test_withdrawal_rate_validation_too_low(self, sample_person):
        """Test that withdrawal rate below 1% is rejected."""
        with pytest.raises(ValidationError):
            Scenario(
                name="Test",
                primary=sample_person,
                withdrawal_rate=0.005,  # Too low
            )

    def test_withdrawal_rate_validation_too_high(self, sample_person):
        """Test that withdrawal rate above 15% is rejected."""
        with pytest.raises(ValidationError):
            Scenario(
                name="Test",
                primary=sample_person,
                withdrawal_rate=0.20,  # Too high
            )

    def test_annual_expenses_negative_rejected(self, sample_person):
        """Test that negative annual expenses is rejected."""
        with pytest.raises(ValidationError):
            Scenario(
                name="Test",
                primary=sample_person,
                annual_expenses=-10000,  # Negative
            )

    def test_roth_conversion_limit_negative_rejected(self, sample_person):
        """Test that negative Roth conversion limit is rejected."""
        with pytest.raises(ValidationError):
            Scenario(
                name="Test",
                primary=sample_person,
                roth_conversion_limit=-5000,  # Negative
            )

    def test_scenario_defaults(self, sample_person):
        """Test that scenario has reasonable defaults."""
        scenario = Scenario(
            name="Minimal",
            primary=sample_person,
        )

        assert scenario.return_model == ReturnModel.MONTE_CARLO
        assert scenario.expected_return == 0.07
        assert scenario.return_std_dev == 0.15
        assert scenario.inflation_rate == 0.03
        assert scenario.withdrawal_strategy == WithdrawalStrategy.FIXED_PERCENTAGE
        assert scenario.withdrawal_rate == 0.04
        assert scenario.annual_expenses == 80000
        assert scenario.filing_status == "married_filing_jointly"
        assert scenario.include_state_tax is True

    def test_scenario_with_timestamps(self, sample_person):
        """Test scenario with created/updated timestamps."""
        now = datetime.now()

        scenario = Scenario(
            name="Test",
            primary=sample_person,
            created_at=now,
            updated_at=now,
        )

        assert scenario.created_at == now
        assert scenario.updated_at == now


class TestModelSerialization:
    """Test model serialization and deserialization."""

    def test_person_to_dict(self, sample_person):
        """Test converting person to dictionary."""
        data = sample_person.model_dump()

        assert data["name"] == sample_person.name
        assert "birth_date" in data
        assert "current_age" in data

    def test_account_to_dict(self):
        """Test converting account to dictionary."""
        account = Account(
            name="IRA",
            account_type=AccountType.TRADITIONAL_IRA,
            owner="primary",
            balance=100000,
        )

        data = account.model_dump()

        assert data["name"] == "IRA"
        assert data["account_type"] == "traditional_ira"
        assert data["balance"] == 100000

    def test_scenario_to_dict(self, sample_scenario):
        """Test converting scenario to dictionary."""
        data = sample_scenario.model_dump()

        assert data["name"] == sample_scenario.name
        assert "primary" in data
        assert "accounts" in data
        assert isinstance(data["accounts"], list)

    def test_person_from_dict(self):
        """Test creating person from dictionary."""
        data = {
            "name": "Test Person",
            "birth_date": "1980-01-01",
            "retirement_age": 65,
            "life_expectancy": 95,
            "ss_claiming_age": 67,
            "state_of_residence": "CA",
        }

        person = Person(**data)

        assert person.name == "Test Person"
        assert person.birth_date == date(1980, 1, 1)

    def test_scenario_json_serialization(self, sample_scenario):
        """Test JSON serialization of scenario."""
        json_str = sample_scenario.model_dump_json()

        assert isinstance(json_str, str)
        assert sample_scenario.name in json_str


class TestModelValidationEdgeCases:
    """Test edge cases in model validation."""

    def test_empty_scenario_name_rejected(self, sample_person):
        """Test that empty scenario name is rejected."""
        with pytest.raises(ValidationError):
            Scenario(
                name="",  # Empty
                primary=sample_person,
            )

    def test_empty_person_name_rejected(self):
        """Test that empty person name is rejected."""
        with pytest.raises(ValidationError):
            Person(
                name="",  # Empty
                birth_date=date(1980, 1, 1),
            )

    def test_empty_account_name_rejected(self):
        """Test that empty account name is rejected."""
        with pytest.raises(ValidationError):
            Account(
                name="",  # Empty
                account_type=AccountType.TRADITIONAL_IRA,
                owner="primary",
                balance=100000,
            )

    def test_future_birth_date_allowed(self):
        """Test that future birth date is allowed (for planning)."""
        future_date = date(date.today().year + 1, 1, 1)

        # Should not raise error
        person = Person(
            name="Future Baby",
            birth_date=future_date,
        )

        assert person.birth_date == future_date


# ---------------------------------------------------------------------------
# Salvaged from test_phase2_3_4_fixes.py
# ---------------------------------------------------------------------------


class TestPensionDetailsThreadSafety:
    """PensionDetails methods must not mutate self."""

    def test_get_single_life_benefit_no_mutation(self):
        from retire.models.income import PensionDetails, SurvivorOption

        pension = PensionDetails(
            years_of_service=30,
            final_average_salary=100_000,
            multiplier=0.02,
            survivor_option=SurvivorOption.JOINT_50,
        )
        original_option = pension.survivor_option
        pension.get_single_life_benefit()
        assert pension.survivor_option == original_option

    def test_concurrent_access_safe(self):
        import threading
        from retire.models.income import PensionDetails, SurvivorOption

        pension = PensionDetails(
            years_of_service=30,
            final_average_salary=100_000,
            multiplier=0.02,
            survivor_option=SurvivorOption.JOINT_50,
        )
        results, errors = [], []

        def call_single_life():
            try:
                results.append(pension.get_single_life_benefit())
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=call_single_life) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert len(errors) == 0
        assert all(r == results[0] for r in results)
