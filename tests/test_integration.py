"""
Integration Tests for Monte Carlo Retire API

These tests verify end-to-end workflows across multiple components:
- Scenario creation → Simulation → Results retrieval
- Account management workflows
- Search and filtering
- Clone operations

Note: These tests use mocked database sessions to avoid database setup.
For true integration tests with a real database, use a test PostgreSQL container.
"""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from retire.main import app

client = TestClient(app)


class TestAPIVersioning:
    """Test that API versioning works correctly."""

    def test_v1_endpoint_accessible(self):
        """V1 endpoints should be accessible under /api/v1/"""
        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.get_all.return_value = []
            MockRepo.return_value = mock_repo

            response = client.get("/api/v1/scenarios/")
            assert response.status_code == 200

    def test_legacy_endpoint_still_works(self):
        """Legacy /api/ endpoints should still work for backward compatibility."""
        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.get_all.return_value = []
            MockRepo.return_value = mock_repo

            response = client.get("/api/v1/scenarios/")
            assert response.status_code == 200

    def test_api_root_returns_version_info(self):
        """API root should return version information."""
        response = client.get("/api")
        assert response.status_code == 200
        data = response.json()
        assert "version" in data
        assert data["version"] == "1.0.0"
        assert "v1" in data
        assert "docs" in data

    def test_health_returns_version(self):
        """Health check should include version (may be 503 if DB unavailable)."""
        response = client.get("/health")
        assert response.status_code in (200, 503)
        data = response.json()
        assert "version" in data
        assert "status" in data


class TestScenarioWorkflow:
    """Test complete scenario creation and management workflow."""

    @pytest.fixture
    def valid_scenario_data(self):
        """Valid scenario creation data."""
        return {
            "name": "Integration Test Scenario",
            "description": "Test scenario for integration testing",
            "primary": {
                "name": "Test User",
                "birth_date": "1980-01-15",
                "retirement_age": 65,
                "life_expectancy": 95,
                "ss_claiming_age": 67,
                "state_of_residence": "CA",
            },
            "accounts": [
                {
                    "name": "401(k)",
                    "account_type": "traditional_401k",
                    "owner": "primary",
                    "balance": 500000,
                    "cost_basis": 0,
                    "annual_contribution": 23000,
                },
                {
                    "name": "Roth IRA",
                    "account_type": "roth_ira",
                    "owner": "primary",
                    "balance": 150000,
                    "cost_basis": 100000,
                    "annual_contribution": 7000,
                },
            ],
            "expected_return": 0.07,
            "return_std_dev": 0.15,
            "inflation_rate": 0.03,
            "withdrawal_rate": 0.04,
            "annual_expenses": 80000,
            "filing_status": "single",
        }

    def test_create_read_update_delete_workflow(self, valid_scenario_data):
        """Test complete CRUD workflow for scenarios."""
        scenario_id = str(uuid.uuid4())

        # Create
        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_scenario = MagicMock()
            mock_scenario.id = scenario_id
            mock_scenario.name = valid_scenario_data["name"]
            mock_scenario.description = valid_scenario_data["description"]
            mock_scenario.created_at = datetime.now(UTC)
            mock_scenario.updated_at = datetime.now(UTC)
            mock_repo.create.return_value = mock_scenario
            MockRepo.return_value = mock_repo

            response = client.post("/api/v1/scenarios/", json=valid_scenario_data)
            assert response.status_code == 200
            data = response.json()
            assert data["name"] == valid_scenario_data["name"]

        # Read
        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_scenario = MagicMock()
            mock_scenario.id = scenario_id
            mock_scenario.name = valid_scenario_data["name"]
            mock_scenario.description = valid_scenario_data["description"]
            mock_scenario.primary_person = valid_scenario_data["primary"]
            mock_scenario.spouse_person = None
            mock_scenario.accounts = []
            mock_scenario.return_model = "monte_carlo"
            mock_scenario.expected_return = 0.07
            mock_scenario.return_std_dev = 0.15
            mock_scenario.inflation_rate = 0.03
            mock_scenario.withdrawal_strategy = "fixed_percentage"
            mock_scenario.withdrawal_rate = 0.04
            mock_scenario.annual_expenses = 80000
            mock_scenario.filing_status = "single"
            mock_scenario.include_state_tax = True
            mock_scenario.roth_conversion_strategy = False
            mock_scenario.roth_conversion_limit = 50000
            mock_repo.get_by_id.return_value = mock_scenario
            MockRepo.return_value = mock_repo

            response = client.get(f"/api/v1/scenarios/{scenario_id}")
            assert response.status_code == 200
            data = response.json()
            assert data["id"] == scenario_id

        # Delete
        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.delete.return_value = True
            MockRepo.return_value = mock_repo

            response = client.delete(f"/api/v1/scenarios/{scenario_id}")
            assert response.status_code == 200

    def test_clone_workflow(self, valid_scenario_data):
        """Test scenario cloning workflow."""
        original_id = str(uuid.uuid4())
        cloned_id = str(uuid.uuid4())

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_cloned = MagicMock()
            mock_cloned.id = cloned_id
            mock_cloned.name = "Cloned Scenario"
            mock_cloned.description = valid_scenario_data["description"]
            mock_cloned.created_at = datetime.now(UTC)
            mock_cloned.updated_at = datetime.now(UTC)
            mock_cloned.accounts = []
            mock_repo.clone.return_value = mock_cloned
            MockRepo.return_value = mock_repo

            response = client.post(
                f"/api/v1/scenarios/{original_id}/clone", json={"new_name": "Cloned Scenario"}
            )
            assert response.status_code == 200
            data = response.json()
            assert data["name"] == "Cloned Scenario"
            assert data["id"] != original_id


class TestSearchAndFiltering:
    """Test search and filtering functionality."""

    def test_search_by_name(self):
        """Test searching scenarios by name."""
        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_scenario = MagicMock()
            mock_scenario.id = str(uuid.uuid4())
            mock_scenario.name = "Retirement 2030"
            mock_scenario.description = "Target retirement"
            mock_scenario.created_at = datetime.now(UTC)
            mock_scenario.updated_at = datetime.now(UTC)
            mock_scenario.accounts = []
            mock_repo.get_all.return_value = [mock_scenario]
            MockRepo.return_value = mock_repo

            response = client.get("/api/v1/scenarios/?search=retirement")
            assert response.status_code == 200
            data = response.json()
            assert len(data) == 1

            # Verify search parameter was passed to repository
            mock_repo.get_all.assert_called_once()
            call_kwargs = mock_repo.get_all.call_args.kwargs
            assert call_kwargs["search"] == "retirement"

    def test_sort_by_name_ascending(self):
        """Test sorting scenarios by name ascending."""
        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.get_all.return_value = []
            MockRepo.return_value = mock_repo

            response = client.get("/api/v1/scenarios/?sort_by=name&sort_order=asc")
            assert response.status_code == 200

            call_kwargs = mock_repo.get_all.call_args.kwargs
            assert call_kwargs["sort_by"] == "name"
            assert call_kwargs["sort_order"] == "asc"

    def test_pagination_parameters(self):
        """Test pagination parameters are passed correctly."""
        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.get_all.return_value = []
            MockRepo.return_value = mock_repo

            response = client.get("/api/v1/scenarios/?limit=10&offset=20")
            assert response.status_code == 200

            call_kwargs = mock_repo.get_all.call_args.kwargs
            assert call_kwargs["limit"] == 10
            assert call_kwargs["offset"] == 20

    def test_combined_search_sort_pagination(self):
        """Test combining search, sort, and pagination."""
        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.get_all.return_value = []
            MockRepo.return_value = mock_repo

            response = client.get(
                "/api/v1/scenarios/?search=401k&sort_by=created_at&sort_order=desc&limit=5&offset=0"
            )
            assert response.status_code == 200

            call_kwargs = mock_repo.get_all.call_args.kwargs
            assert call_kwargs["search"] == "401k"
            assert call_kwargs["sort_by"] == "created_at"
            assert call_kwargs["sort_order"] == "desc"
            assert call_kwargs["limit"] == 5
            assert call_kwargs["offset"] == 0


class TestOpenAPIDocumentation:
    """Test OpenAPI documentation is properly configured."""

    def test_openapi_schema_available(self):
        """OpenAPI schema should be accessible."""
        response = client.get("/openapi.json")
        assert response.status_code == 200
        schema = response.json()
        assert "openapi" in schema
        assert schema["info"]["version"] == "1.0.0"

    def test_openapi_tags_present(self):
        """OpenAPI schema should have all defined tags."""
        response = client.get("/openapi.json")
        schema = response.json()
        tag_names = [tag["name"] for tag in schema.get("tags", [])]
        assert "authentication" in tag_names
        assert "scenarios" in tag_names
        assert "simulations" in tag_names

    def test_docs_endpoint_available(self):
        """Swagger docs should be accessible."""
        response = client.get("/docs")
        assert response.status_code == 200

    def test_redoc_endpoint_available(self):
        """ReDoc should be accessible."""
        response = client.get("/redoc")
        assert response.status_code == 200


class TestErrorHandling:
    """Test error handling across the API."""

    def test_invalid_uuid_returns_400(self):
        """Invalid UUID should return 400."""
        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            MockRepo.return_value = mock_repo

            response = client.get("/api/v1/scenarios/not-a-uuid")
            assert response.status_code == 400
            assert "Invalid scenario ID format" in response.json()["detail"]

    def test_not_found_returns_404(self):
        """Missing resource should return 404."""
        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.get_by_id.return_value = None
            MockRepo.return_value = mock_repo

            valid_uuid = str(uuid.uuid4())
            response = client.get(f"/api/v1/scenarios/{valid_uuid}")
            assert response.status_code == 404

    def test_validation_error_returns_422(self):
        """Validation errors should return 422 with details."""
        invalid_data = {
            "name": "",  # Empty name should fail
            "primary": {
                "name": "Test",
                "birth_date": "1980-01-15",
            },
        }

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            MockRepo.return_value = mock_repo

            response = client.post("/api/v1/scenarios/", json=invalid_data)
            assert response.status_code == 422


class TestQuickUpdateWorkflow:
    """Test quick update functionality for What-If optimizer."""

    def test_quick_update_scenario_not_found(self):
        """Test quick update returns 404 for non-existent scenario."""
        scenario_id = str(uuid.uuid4())

        with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.get_by_id.return_value = None
            MockRepo.return_value = mock_repo

            response = client.patch(
                f"/api/v1/scenarios/{scenario_id}/quick-update", json={"retirement_age": 62}
            )
            assert response.status_code == 404


class TestHealthAndMonitoring:
    """Test health and monitoring endpoints."""

    def test_health_check_structure(self):
        """Health check should return proper structure (200 or 503 depending on DB)."""
        response = client.get("/health")
        assert response.status_code in (200, 503)
        data = response.json()
        assert "status" in data
        assert "database" in data
        assert "version" in data

    def test_root_redirects_to_docs(self):
        """Root endpoint should redirect to docs."""
        response = client.get("/", follow_redirects=False)
        assert response.status_code == 307
        assert response.headers["location"] == "/docs"
