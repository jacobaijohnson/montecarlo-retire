"""Comprehensive API tests for scenario endpoints."""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from retire.main import app

client = TestClient(app)


# Fixtures


@pytest.fixture
def valid_person_data():
    """Return valid person data for API requests."""
    return {
        "name": "John Doe",
        "birth_date": "1980-01-15",
        "retirement_age": 65,
        "life_expectancy": 95,
        "ss_claiming_age": 67,
        "estimated_ss_benefit": 2500.0,
        "state_of_residence": "CA",
    }


@pytest.fixture
def valid_spouse_data():
    """Return valid spouse data for API requests."""
    return {
        "name": "Jane Doe",
        "birth_date": "1982-06-20",
        "retirement_age": 65,
        "life_expectancy": 95,
        "ss_claiming_age": 67,
        "estimated_ss_benefit": 2000.0,
        "state_of_residence": "CA",
    }


@pytest.fixture
def valid_account_data():
    """Return valid account data for API requests."""
    return [
        {
            "name": "Primary 401k",
            "account_type": "traditional_401k",
            "owner": "primary",
            "balance": 500000.0,
            "cost_basis": 0,
            "annual_contribution": 22500.0,
            "employer_match_percent": 0.05,
            "employer_match_limit": 10000.0,
        },
        {
            "name": "Roth IRA",
            "account_type": "roth_ira",
            "owner": "primary",
            "balance": 150000.0,
            "cost_basis": 0,
            "annual_contribution": 7000.0,
            "employer_match_percent": 0,
            "employer_match_limit": 0,
        },
        {
            "name": "Taxable Brokerage",
            "account_type": "taxable_brokerage",
            "owner": "primary",
            "balance": 200000.0,
            "cost_basis": 150000.0,
            "annual_contribution": 10000.0,
            "employer_match_percent": 0,
            "employer_match_limit": 0,
        },
    ]


@pytest.fixture
def valid_scenario_data(valid_person_data, valid_account_data):
    """Return valid scenario data for API requests."""
    return {
        "name": "Test Retirement Scenario",
        "description": "A comprehensive test scenario for retirement planning",
        "primary": valid_person_data,
        "spouse": None,
        "accounts": valid_account_data,
        "return_model": "monte_carlo",
        "expected_return": 0.07,
        "return_std_dev": 0.15,
        "inflation_rate": 0.03,
        "withdrawal_strategy": "fixed_percentage",
        "withdrawal_rate": 0.04,
        "annual_expenses": 80000.0,
        "filing_status": "single",
        "include_state_tax": True,
        "roth_conversion_strategy": False,
        "roth_conversion_limit": 50000.0,
    }


@pytest.fixture
def valid_married_scenario_data(valid_person_data, valid_spouse_data, valid_account_data):
    """Return valid married scenario data for API requests."""
    return {
        "name": "Married Couple Retirement",
        "description": "Retirement scenario for married couple",
        "primary": valid_person_data,
        "spouse": valid_spouse_data,
        "accounts": valid_account_data,
        "return_model": "monte_carlo",
        "expected_return": 0.07,
        "return_std_dev": 0.15,
        "inflation_rate": 0.03,
        "withdrawal_strategy": "fixed_percentage",
        "withdrawal_rate": 0.04,
        "annual_expenses": 100000.0,
        "filing_status": "married_filing_jointly",
        "include_state_tax": True,
        "roth_conversion_strategy": False,
        "roth_conversion_limit": 50000.0,
    }


@pytest.fixture
def mock_scenario_orm():
    """Create a mock scenario ORM object."""
    from datetime import datetime

    mock = MagicMock()
    mock.id = str(uuid.uuid4())
    mock.name = "Test Scenario"
    mock.description = "Test description"
    mock.created_at = datetime(2024, 1, 15, 10, 30, 0)
    mock.updated_at = datetime(2024, 1, 15, 10, 30, 0)
    mock.primary_person = {
        "name": "John Doe",
        "birth_date": "1980-01-15",
        "retirement_age": 65,
        "life_expectancy": 95,
        "ss_claiming_age": 67,
        "estimated_ss_benefit": 2500.0,
        "state_of_residence": "CA",
        "earnings_history": [],
    }
    mock.spouse_person = None
    mock.accounts = []
    mock.return_model = "monte_carlo"
    mock.expected_return = 0.07
    mock.return_std_dev = 0.15
    mock.inflation_rate = 0.03
    mock.withdrawal_strategy = "fixed_percentage"
    mock.withdrawal_rate = 0.04
    mock.annual_expenses = 80000.0
    mock.filing_status = "single"
    mock.include_state_tax = True
    mock.roth_conversion_strategy = False
    mock.roth_conversion_limit = 50000.0
    return mock


@pytest.fixture
def mock_account_orm():
    """Create a mock account ORM object."""
    mock = MagicMock()
    mock.id = str(uuid.uuid4())
    mock.name = "Primary 401k"
    mock.account_type = "traditional_401k"
    mock.owner = "primary"
    mock.balance = 500000.0
    mock.cost_basis = 0
    mock.annual_contribution = 22500.0
    mock.employer_match_percent = 0.05
    mock.employer_match_limit = 10000.0
    return mock


# GET /api/scenarios/ - List Scenarios


class TestListScenarios:
    """Tests for GET /api/scenarios/ endpoint."""

    def test_list_scenarios_empty(self):
        """Test listing scenarios when database is empty."""
        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.get_all.return_value = []
            MockRepo.return_value = mock_repo

            response = client.get("/api/v1/scenarios/")

            assert response.status_code == 200
            assert response.json() == []

    def test_list_scenarios_with_data(self, mock_scenario_orm, mock_account_orm):
        """Test listing scenarios with existing data."""
        mock_scenario_orm.accounts = [mock_account_orm]

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.get_all.return_value = [mock_scenario_orm]
            MockRepo.return_value = mock_repo

            response = client.get("/api/v1/scenarios/")

            assert response.status_code == 200
            data = response.json()
            assert len(data) == 1
            assert data[0]["name"] == "Test Scenario"
            assert data[0]["description"] == "Test description"
            assert data[0]["total_balance"] == 500000.0
            assert "id" in data[0]
            assert "created_at" in data[0]
            assert "updated_at" in data[0]

    def test_list_scenarios_multiple(self, mock_scenario_orm, mock_account_orm):
        """Test listing multiple scenarios."""
        mock_scenario_orm.accounts = [mock_account_orm]

        # Create second mock scenario
        mock_scenario_2 = MagicMock()
        mock_scenario_2.id = str(uuid.uuid4())
        mock_scenario_2.name = "Second Scenario"
        mock_scenario_2.description = "Another test scenario"
        mock_scenario_2.created_at = mock_scenario_orm.created_at
        mock_scenario_2.updated_at = mock_scenario_orm.updated_at
        mock_scenario_2.accounts = []

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.get_all.return_value = [mock_scenario_orm, mock_scenario_2]
            MockRepo.return_value = mock_repo

            response = client.get("/api/v1/scenarios/")

            assert response.status_code == 200
            data = response.json()
            assert len(data) == 2
            assert data[0]["name"] == "Test Scenario"
            assert data[1]["name"] == "Second Scenario"

    def test_list_scenarios_calculates_total_balance(self, mock_scenario_orm):
        """Test that total balance is correctly calculated from all accounts."""
        # Create multiple account mocks
        account1 = MagicMock()
        account1.balance = 500000.0
        account2 = MagicMock()
        account2.balance = 150000.0
        account3 = MagicMock()
        account3.balance = 200000.0

        mock_scenario_orm.accounts = [account1, account2, account3]

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.get_all.return_value = [mock_scenario_orm]
            MockRepo.return_value = mock_repo

            response = client.get("/api/v1/scenarios/")

            assert response.status_code == 200
            data = response.json()
            assert data[0]["total_balance"] == 850000.0


# POST /api/scenarios/ - Create Scenario


class TestCreateScenario:
    """Tests for POST /api/scenarios/ endpoint."""

    def test_create_scenario_valid(self, valid_scenario_data, mock_scenario_orm, mock_account_orm):
        """Test creating a scenario with valid data."""
        mock_scenario_orm.accounts = [mock_account_orm]

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.create.return_value = mock_scenario_orm
            MockRepo.return_value = mock_repo

            response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

            assert response.status_code == 200
            data = response.json()
            assert data["name"] == "Test Scenario"
            assert "id" in data
            assert "created_at" in data
            assert "updated_at" in data
            assert "total_balance" in data

    def test_create_scenario_with_spouse(
        self, valid_married_scenario_data, mock_scenario_orm, mock_account_orm
    ):
        """Test creating a scenario with spouse."""
        mock_scenario_orm.accounts = [mock_account_orm]
        mock_scenario_orm.spouse_person = valid_married_scenario_data["spouse"]

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.create.return_value = mock_scenario_orm
            MockRepo.return_value = mock_repo

            response = client.post("/api/v1/scenarios/", json=valid_married_scenario_data)

            assert response.status_code == 200

    def test_create_scenario_missing_name(self, valid_scenario_data):
        """Test creating scenario without required name field returns 422."""
        del valid_scenario_data["name"]

        response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

        assert response.status_code == 422
        data = response.json()
        assert "detail" in data

    def test_create_scenario_missing_primary(self, valid_scenario_data):
        """Test creating scenario without required primary person returns 422."""
        del valid_scenario_data["primary"]

        response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

        assert response.status_code == 422

    def test_create_scenario_invalid_return_model(self, valid_scenario_data):
        """Test creating scenario with invalid return_model returns 422."""
        valid_scenario_data["return_model"] = "invalid_model"

        response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

        assert response.status_code == 422
        data = response.json()
        assert "detail" in data

    def test_create_scenario_invalid_withdrawal_strategy(self, valid_scenario_data):
        """Test creating scenario with invalid withdrawal_strategy returns 422."""
        valid_scenario_data["withdrawal_strategy"] = "invalid_strategy"

        response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

        assert response.status_code == 422

    def test_create_scenario_invalid_account_type(self, valid_scenario_data):
        """Test creating scenario with invalid account type returns 422."""
        valid_scenario_data["accounts"][0]["account_type"] = "invalid_type"

        response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

        assert response.status_code == 422

    def test_create_scenario_negative_balance(self, valid_scenario_data):
        """Test creating scenario with negative balance returns 422."""
        valid_scenario_data["accounts"][0]["balance"] = -50000

        # No mock needed - validation fails before repository is called
        response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

        # Pydantic model validation should catch negative balance
        assert response.status_code == 422

    def test_create_scenario_invalid_expected_return_too_high(self, valid_scenario_data):
        """Test creating scenario with expected_return > 0.5 returns 422."""
        valid_scenario_data["expected_return"] = 0.6

        # No mock needed - validation fails before repository is called
        response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

        assert response.status_code == 422

    def test_create_scenario_invalid_withdrawal_rate_too_high(self, valid_scenario_data):
        """Test creating scenario with withdrawal_rate > 0.15 returns 422."""
        valid_scenario_data["withdrawal_rate"] = 0.20

        # No mock needed - validation fails before repository is called
        response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

        assert response.status_code == 422

    def test_create_scenario_invalid_withdrawal_rate_too_low(self, valid_scenario_data):
        """Test creating scenario with withdrawal_rate < 0.01 returns 422."""
        valid_scenario_data["withdrawal_rate"] = 0.005

        # No mock needed - validation fails before repository is called
        response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

        assert response.status_code == 422

    def test_create_scenario_with_future_birth_date(self, valid_scenario_data, mock_scenario_orm):
        """Test creating scenario with future birth date.

        Note: Currently the API accepts future birth dates. If this needs to be
        validated, add a validator to PersonCreate model.
        """
        valid_scenario_data["primary"]["birth_date"] = "2030-01-01"

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.create.return_value = mock_scenario_orm
            MockRepo.return_value = mock_repo

            response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

            # Future birth dates are currently accepted (no validation)
            assert response.status_code == 200

    def test_create_scenario_invalid_ss_claiming_age_too_low(self, valid_scenario_data):
        """Test creating scenario with SS claiming age < 62 returns 422."""
        valid_scenario_data["primary"]["ss_claiming_age"] = 60

        # No mock needed - validation fails before repository is called
        response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

        assert response.status_code == 422

    def test_create_scenario_invalid_ss_claiming_age_too_high(self, valid_scenario_data):
        """Test creating scenario with SS claiming age > 70 returns 422."""
        valid_scenario_data["primary"]["ss_claiming_age"] = 75

        # No mock needed - validation fails before repository is called
        response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

        assert response.status_code == 422

    def test_create_scenario_empty_accounts(self, valid_scenario_data, mock_scenario_orm):
        """Test creating scenario with empty accounts list."""
        valid_scenario_data["accounts"] = []
        mock_scenario_orm.accounts = []

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.create.return_value = mock_scenario_orm
            MockRepo.return_value = mock_repo

            response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

            assert response.status_code == 200
            data = response.json()
            assert data["total_balance"] == 0

    def test_create_scenario_all_withdrawal_strategies(
        self, valid_scenario_data, mock_scenario_orm, mock_account_orm
    ):
        """Test creating scenarios with different withdrawal strategies."""
        mock_scenario_orm.accounts = [mock_account_orm]
        strategies = [
            "fixed_percentage",
            "fixed_dollar",
            "dynamic_percentage",
            "guardrails",
            "variable_percentage",
        ]

        for strategy in strategies:
            valid_scenario_data["withdrawal_strategy"] = strategy

            with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
                mock_repo = AsyncMock()
                mock_repo.create.return_value = mock_scenario_orm
                MockRepo.return_value = mock_repo

                response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

                assert response.status_code == 200, f"Failed for strategy: {strategy}"

    def test_create_scenario_all_return_models(
        self, valid_scenario_data, mock_scenario_orm, mock_account_orm
    ):
        """Test creating scenarios with different return models."""
        mock_scenario_orm.accounts = [mock_account_orm]
        return_models = [
            "monte_carlo",
            "historical_sequence",
            "provided_projections",
        ]

        for model in return_models:
            valid_scenario_data["return_model"] = model

            with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
                mock_repo = AsyncMock()
                mock_repo.create.return_value = mock_scenario_orm
                MockRepo.return_value = mock_repo

                response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

                assert response.status_code == 200, f"Failed for return model: {model}"

    def test_create_scenario_all_account_types(self, valid_scenario_data, mock_scenario_orm):
        """Test creating scenarios with all account types."""
        mock_scenario_orm.accounts = []
        account_types = [
            "traditional_401k",
            "roth_401k",
            "traditional_ira",
            "roth_ira",
            "taxable_brokerage",
            "hsa",
        ]

        for account_type in account_types:
            valid_scenario_data["accounts"] = [
                {
                    "name": f"Test {account_type}",
                    "account_type": account_type,
                    "owner": "primary",
                    "balance": 100000.0,
                    "cost_basis": 50000.0 if account_type == "taxable_brokerage" else 0,
                    "annual_contribution": 5000.0,
                    "employer_match_percent": 0,
                    "employer_match_limit": 0,
                }
            ]

            with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
                mock_repo = AsyncMock()
                mock_repo.create.return_value = mock_scenario_orm
                MockRepo.return_value = mock_repo

                response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

                assert response.status_code == 200, f"Failed for account type: {account_type}"


# GET /api/scenarios/{id} - Get Specific Scenario


class TestGetScenario:
    """Tests for GET /api/scenarios/{id} endpoint."""

    def test_get_scenario_valid_id(self, mock_scenario_orm, mock_account_orm):
        """Test getting a scenario with valid ID."""
        mock_scenario_orm.accounts = [mock_account_orm]
        scenario_id = mock_scenario_orm.id

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.get_by_id.return_value = mock_scenario_orm
            MockRepo.return_value = mock_repo

            response = client.get(f"/api/v1/scenarios/{scenario_id}")

            assert response.status_code == 200
            data = response.json()
            assert data["id"] == scenario_id
            assert data["name"] == "Test Scenario"
            assert data["description"] == "Test description"
            assert "primary" in data
            assert "accounts" in data
            assert len(data["accounts"]) == 1

    def test_get_scenario_invalid_id(self):
        """Test getting a scenario with invalid ID returns 404."""
        invalid_id = str(uuid.uuid4())

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.get_by_id.return_value = None
            MockRepo.return_value = mock_repo

            response = client.get(f"/api/v1/scenarios/{invalid_id}")

            assert response.status_code == 404
            data = response.json()
            assert data["detail"] == "Scenario not found"

    def test_get_scenario_nonexistent_id(self):
        """Test getting a scenario with nonexistent but valid UUID."""
        import uuid

        nonexistent_uuid = str(uuid.uuid4())

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.get_by_id.return_value = None
            MockRepo.return_value = mock_repo

            response = client.get(f"/api/v1/scenarios/{nonexistent_uuid}")

            assert response.status_code == 404

    def test_get_scenario_invalid_uuid_format(self):
        """Test getting a scenario with invalid UUID format returns 400."""
        response = client.get("/api/v1/scenarios/nonexistent-id-12345")
        assert response.status_code == 400
        assert "Invalid scenario ID format" in response.json()["detail"]

    def test_get_scenario_returns_detailed_response(self, mock_scenario_orm, mock_account_orm):
        """Test that get scenario returns all detailed fields."""
        mock_scenario_orm.accounts = [mock_account_orm]
        scenario_id = mock_scenario_orm.id

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.get_by_id.return_value = mock_scenario_orm
            MockRepo.return_value = mock_repo

            response = client.get(f"/api/v1/scenarios/{scenario_id}")

            assert response.status_code == 200
            data = response.json()

            # Verify all detailed fields are present
            assert "return_model" in data
            assert "expected_return" in data
            assert "return_std_dev" in data
            assert "inflation_rate" in data
            assert "withdrawal_strategy" in data
            assert "withdrawal_rate" in data
            assert "annual_expenses" in data
            assert "filing_status" in data
            assert "include_state_tax" in data
            assert "roth_conversion_strategy" in data
            assert "roth_conversion_limit" in data

    def test_get_scenario_with_spouse(self, mock_scenario_orm, mock_account_orm):
        """Test getting a scenario with spouse data."""
        mock_scenario_orm.accounts = [mock_account_orm]
        mock_scenario_orm.spouse_person = {
            "name": "Jane Doe",
            "birth_date": "1982-06-20",
            "retirement_age": 65,
            "life_expectancy": 95,
            "ss_claiming_age": 67,
            "estimated_ss_benefit": 2000.0,
            "state_of_residence": "CA",
            "earnings_history": [],
        }
        scenario_id = mock_scenario_orm.id

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.get_by_id.return_value = mock_scenario_orm
            MockRepo.return_value = mock_repo

            response = client.get(f"/api/v1/scenarios/{scenario_id}")

            assert response.status_code == 200
            data = response.json()
            assert data["spouse"] is not None
            assert data["spouse"]["name"] == "Jane Doe"


# PUT /api/scenarios/{id} - Update Scenario


class TestUpdateScenario:
    """Tests for PUT /api/scenarios/{id} endpoint."""

    def test_update_scenario_valid(self, valid_scenario_data, mock_scenario_orm, mock_account_orm):
        """Test updating a scenario with valid data."""
        mock_scenario_orm.accounts = [mock_account_orm]
        scenario_id = mock_scenario_orm.id

        valid_scenario_data["name"] = "Updated Scenario Name"
        valid_scenario_data["description"] = "Updated description"

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.get_by_id.return_value = mock_scenario_orm

            updated_mock = MagicMock()
            updated_mock.id = scenario_id
            updated_mock.name = "Updated Scenario Name"
            updated_mock.description = "Updated description"
            updated_mock.created_at = mock_scenario_orm.created_at
            updated_mock.updated_at = mock_scenario_orm.updated_at
            updated_mock.accounts = [mock_account_orm]

            mock_repo.update.return_value = updated_mock
            MockRepo.return_value = mock_repo

            response = client.put(f"/api/v1/scenarios/{scenario_id}", json=valid_scenario_data)

            assert response.status_code == 200
            data = response.json()
            assert data["name"] == "Updated Scenario Name"
            assert data["description"] == "Updated description"

    def test_update_scenario_invalid_id(self, valid_scenario_data):
        """Test updating a scenario with invalid ID returns 404."""
        invalid_id = str(uuid.uuid4())

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.get_by_id.return_value = None
            MockRepo.return_value = mock_repo

            response = client.put(f"/api/v1/scenarios/{invalid_id}", json=valid_scenario_data)

            assert response.status_code == 404
            data = response.json()
            assert data["detail"] == "Scenario not found"

    def test_update_scenario_invalid_data(self, mock_scenario_orm):
        """Test updating a scenario with invalid data returns 422."""
        scenario_id = mock_scenario_orm.id
        invalid_data = {
            "name": "Test",
            # Missing required primary field
        }

        response = client.put(f"/api/v1/scenarios/{scenario_id}", json=invalid_data)

        assert response.status_code == 422

    def test_update_scenario_invalid_withdrawal_rate(self, valid_scenario_data, mock_scenario_orm):
        """Test updating scenario with invalid withdrawal rate returns 422."""
        scenario_id = mock_scenario_orm.id
        valid_scenario_data["withdrawal_rate"] = 0.25  # Too high

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.get_by_id.return_value = mock_scenario_orm
            MockRepo.return_value = mock_repo

            response = client.put(f"/api/v1/scenarios/{scenario_id}", json=valid_scenario_data)

            assert response.status_code == 422

    def test_update_scenario_change_accounts(
        self, valid_scenario_data, mock_scenario_orm, mock_account_orm
    ):
        """Test updating scenario with different accounts."""
        mock_scenario_orm.accounts = [mock_account_orm]
        scenario_id = mock_scenario_orm.id

        # Add a new account
        valid_scenario_data["accounts"].append(
            {
                "name": "HSA Account",
                "account_type": "hsa",
                "owner": "primary",
                "balance": 25000.0,
                "cost_basis": 0,
                "annual_contribution": 4000.0,
                "employer_match_percent": 0,
                "employer_match_limit": 0,
            }
        )

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.get_by_id.return_value = mock_scenario_orm
            mock_repo.update.return_value = mock_scenario_orm
            MockRepo.return_value = mock_repo

            response = client.put(f"/api/v1/scenarios/{scenario_id}", json=valid_scenario_data)

            assert response.status_code == 200

    def test_update_scenario_add_spouse(
        self, valid_scenario_data, valid_spouse_data, mock_scenario_orm, mock_account_orm
    ):
        """Test adding spouse to existing scenario."""
        mock_scenario_orm.accounts = [mock_account_orm]
        scenario_id = mock_scenario_orm.id

        valid_scenario_data["spouse"] = valid_spouse_data
        valid_scenario_data["filing_status"] = "married_filing_jointly"

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.get_by_id.return_value = mock_scenario_orm
            mock_repo.update.return_value = mock_scenario_orm
            MockRepo.return_value = mock_repo

            response = client.put(f"/api/v1/scenarios/{scenario_id}", json=valid_scenario_data)

            assert response.status_code == 200


# DELETE /api/scenarios/{id} - Delete Scenario


class TestDeleteScenario:
    """Tests for DELETE /api/scenarios/{id} endpoint."""

    def test_delete_scenario_valid(self, mock_scenario_orm):
        """Test deleting a scenario with valid ID."""
        scenario_id = mock_scenario_orm.id

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.delete.return_value = True
            MockRepo.return_value = mock_repo

            response = client.delete(f"/api/v1/scenarios/{scenario_id}")

            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "deleted"

    def test_delete_scenario_invalid_id(self):
        """Test deleting a scenario with invalid ID returns 404."""
        invalid_id = str(uuid.uuid4())

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.delete.return_value = False
            MockRepo.return_value = mock_repo

            response = client.delete(f"/api/v1/scenarios/{invalid_id}")

            assert response.status_code == 404
            data = response.json()
            assert data["detail"] == "Scenario not found"

    def test_delete_scenario_nonexistent(self):
        """Test deleting a nonexistent scenario."""
        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.delete.return_value = False
            MockRepo.return_value = mock_repo

            response = client.delete("/api/v1/scenarios/does-not-exist")

            assert response.status_code == 404


# POST /api/scenarios/{id}/clone - Clone Scenario


class TestCloneScenario:
    """Tests for POST /api/scenarios/{id}/clone endpoint."""

    def test_clone_scenario_valid(self, mock_scenario_orm, mock_account_orm):
        """Test cloning a scenario with valid ID."""
        mock_scenario_orm.accounts = [mock_account_orm]
        original_id = mock_scenario_orm.id

        cloned_mock = MagicMock()
        cloned_mock.id = str(uuid.uuid4())
        cloned_mock.name = "Cloned Scenario"
        cloned_mock.description = mock_scenario_orm.description
        cloned_mock.created_at = mock_scenario_orm.created_at
        cloned_mock.updated_at = mock_scenario_orm.updated_at
        cloned_mock.accounts = [mock_account_orm]

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.clone.return_value = cloned_mock
            MockRepo.return_value = mock_repo

            response = client.post(
                f"/api/v1/scenarios/{original_id}/clone", json={"new_name": "Cloned Scenario"}
            )

            assert response.status_code == 200
            data = response.json()
            assert data["name"] == "Cloned Scenario"
            assert data["id"] != original_id

    def test_clone_scenario_invalid_id(self):
        """Test cloning a scenario with invalid ID returns 404."""
        invalid_id = str(uuid.uuid4())

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.clone.return_value = None
            MockRepo.return_value = mock_repo

            response = client.post(
                f"/api/v1/scenarios/{invalid_id}/clone", json={"new_name": "Cloned Test"}
            )

            assert response.status_code == 404
            data = response.json()
            assert data["detail"] == "Scenario not found"

    def test_clone_scenario_missing_new_name(self, mock_scenario_orm):
        """Test cloning a scenario without new_name parameter returns 422."""
        scenario_id = mock_scenario_orm.id

        response = client.post(f"/api/v1/scenarios/{scenario_id}/clone")

        assert response.status_code == 422

    def test_clone_scenario_preserves_data(self, mock_scenario_orm, mock_account_orm):
        """Test that cloned scenario preserves original data."""
        mock_scenario_orm.accounts = [mock_account_orm]
        original_id = mock_scenario_orm.id

        cloned_mock = MagicMock()
        cloned_mock.id = str(uuid.uuid4())
        cloned_mock.name = "Cloned Test"
        cloned_mock.description = mock_scenario_orm.description
        cloned_mock.created_at = mock_scenario_orm.created_at
        cloned_mock.updated_at = mock_scenario_orm.updated_at
        cloned_mock.accounts = [mock_account_orm]

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.clone.return_value = cloned_mock
            MockRepo.return_value = mock_repo

            response = client.post(
                f"/api/v1/scenarios/{original_id}/clone", json={"new_name": "Cloned Test"}
            )

            assert response.status_code == 200
            data = response.json()
            # Verify the cloned scenario has the expected total balance
            assert data["total_balance"] == mock_account_orm.balance


# Edge Cases and Error Handling


class TestEdgeCases:
    """Tests for edge cases and error handling."""

    def test_scenario_with_minimal_data(self, valid_person_data, mock_scenario_orm):
        """Test creating scenario with minimal required data."""
        mock_scenario_orm.accounts = []
        minimal_data = {
            "name": "Minimal Scenario",
            "primary": valid_person_data,
        }

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.create.return_value = mock_scenario_orm
            MockRepo.return_value = mock_repo

            response = client.post("/api/v1/scenarios/", json=minimal_data)

            assert response.status_code == 200

    def test_scenario_with_boundary_values(
        self, valid_scenario_data, mock_scenario_orm, mock_account_orm
    ):
        """Test scenario with boundary values."""
        mock_scenario_orm.accounts = [mock_account_orm]

        # Set boundary values
        valid_scenario_data["expected_return"] = 0.5  # Maximum
        valid_scenario_data["withdrawal_rate"] = 0.01  # Minimum
        valid_scenario_data["return_std_dev"] = 0.5  # Maximum
        valid_scenario_data["inflation_rate"] = 0.0  # Minimum

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.create.return_value = mock_scenario_orm
            MockRepo.return_value = mock_repo

            response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

            assert response.status_code == 200

    def test_scenario_with_long_strings(
        self, valid_scenario_data, mock_scenario_orm, mock_account_orm
    ):
        """Test scenario with very long name and description."""
        mock_scenario_orm.accounts = [mock_account_orm]

        valid_scenario_data["name"] = "A" * 500
        valid_scenario_data["description"] = "B" * 2000

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.create.return_value = mock_scenario_orm
            MockRepo.return_value = mock_repo

            response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

            assert response.status_code == 200

    def test_scenario_with_special_characters_in_name(
        self, valid_scenario_data, mock_scenario_orm, mock_account_orm
    ):
        """Test scenario with special characters in name."""
        mock_scenario_orm.accounts = [mock_account_orm]

        valid_scenario_data["name"] = "Test Scenario (2024) - 'Early Retirement'"

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.create.return_value = mock_scenario_orm
            MockRepo.return_value = mock_repo

            response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

            assert response.status_code == 200

    def test_scenario_with_zero_balance_accounts(self, valid_scenario_data, mock_scenario_orm):
        """Test scenario with zero balance accounts."""
        zero_balance_account = MagicMock()
        zero_balance_account.balance = 0
        mock_scenario_orm.accounts = [zero_balance_account]

        valid_scenario_data["accounts"] = [
            {
                "name": "Empty 401k",
                "account_type": "traditional_401k",
                "owner": "primary",
                "balance": 0,
                "cost_basis": 0,
                "annual_contribution": 1000.0,
                "employer_match_percent": 0,
                "employer_match_limit": 0,
            }
        ]

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.create.return_value = mock_scenario_orm
            MockRepo.return_value = mock_repo

            response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

            assert response.status_code == 200
            data = response.json()
            assert data["total_balance"] == 0

    def test_malformed_json_request(self):
        """Test handling of malformed JSON in request."""
        response = client.post(
            "/api/v1/scenarios/",
            content="{ invalid json }",
            headers={"Content-Type": "application/json"},
        )

        assert response.status_code == 422

    def test_wrong_content_type(self, valid_scenario_data):
        """Test handling of wrong content type."""
        response = client.post(
            "/api/v1/scenarios/",
            content=str(valid_scenario_data),
            headers={"Content-Type": "text/plain"},
        )

        assert response.status_code == 422

    def test_empty_request_body(self):
        """Test handling of empty request body."""
        response = client.post("/api/v1/scenarios/", json={})

        assert response.status_code == 422

    def test_cost_basis_exceeds_balance_validation(self, valid_scenario_data):
        """Test that cost basis cannot exceed account balance."""
        valid_scenario_data["accounts"] = [
            {
                "name": "Taxable Account",
                "account_type": "taxable_brokerage",
                "owner": "primary",
                "balance": 100000.0,
                "cost_basis": 150000.0,  # Exceeds balance
                "annual_contribution": 0,
                "employer_match_percent": 0,
                "employer_match_limit": 0,
            }
        ]

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            MockRepo.return_value = mock_repo

            response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

            assert response.status_code == 422


# Validation Error Details


class TestValidationErrorDetails:
    """Tests for detailed validation error responses."""

    def test_validation_error_contains_field_info(self, valid_scenario_data):
        """Test that validation errors contain field information."""
        valid_scenario_data["expected_return"] = 1.0  # Invalid value

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            MockRepo.return_value = mock_repo

            response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

            assert response.status_code == 422
            data = response.json()
            assert "detail" in data

    def test_multiple_validation_errors(self, valid_scenario_data):
        """Test handling of multiple validation errors."""
        # Introduce multiple invalid values
        valid_scenario_data["expected_return"] = 1.0  # Invalid
        valid_scenario_data["withdrawal_rate"] = 0.5  # Invalid
        valid_scenario_data["primary"]["ss_claiming_age"] = 50  # Invalid

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            MockRepo.return_value = mock_repo

            response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

            assert response.status_code == 422

    def test_nested_validation_error(self, valid_scenario_data):
        """Test validation errors in nested objects."""
        valid_scenario_data["primary"]["retirement_age"] = 30  # Invalid (below 50)

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            MockRepo.return_value = mock_repo

            response = client.post("/api/v1/scenarios/", json=valid_scenario_data)

            assert response.status_code == 422
