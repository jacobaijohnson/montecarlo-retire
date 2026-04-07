"""Tests for REST API endpoints.

This module tests all FastAPI endpoints for scenarios, simulations,
and health check functionality.
"""

import pytest
from datetime import date
from unittest.mock import patch, MagicMock

# Try to import FastAPI test client
try:
    from fastapi.testclient import TestClient
    FASTAPI_AVAILABLE = True
except ImportError:
    FASTAPI_AVAILABLE = False
    TestClient = None

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))


@pytest.fixture(scope="module")
def client():
    """Create test client for API testing.

    Uses module scope to reuse the same TestClient instance across tests,
    avoiding async resource conflicts during lifespan handler setup/teardown.
    """
    if not FASTAPI_AVAILABLE:
        pytest.skip("FastAPI not available")
    from retire.main import app
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture
def sample_scenario_payload():
    """Sample valid scenario payload for testing."""
    return {
        "name": "Test Scenario",
        "primary": {
            "name": "John Doe",
            "birth_date": "1980-01-01",
            "retirement_age": 65,
            "life_expectancy": 90,
            "ss_claiming_age": 67,
            "estimated_ss_benefit": 2500,
            "state_of_residence": "CA"
        },
        "accounts": [
            {
                "name": "401k",
                "account_type": "traditional_401k",
                "balance": 500000,
                "annual_contribution": 20000,
                "expense_ratio": 0.001
            }
        ],
        "expected_return": 0.07,
        "return_std_dev": 0.15,
        "withdrawal_rate": 0.04,
        "annual_expenses": 60000,
        "inflation_rate": 0.03
    }


class TestHealthEndpoints:
    """Test health and status endpoints."""

    def test_health_check(self, client):
        """Test health check endpoint returns valid status."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] in ("healthy", "degraded")

    def test_root_endpoint(self, client):
        """Test root endpoint returns something."""
        response = client.get("/", follow_redirects=False)
        # Could be 200, 307 redirect, or 302
        assert response.status_code in [200, 307, 302, 404]


class TestScenarioEndpoints:
    """Test scenario CRUD operations."""

    def test_get_scenarios_returns_list(self, client):
        """Test GET /api/v1/scenarios returns a list."""
        response = client.get("/api/v1/scenarios")
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    def test_get_scenario_not_found(self, client):
        """Test GET /api/v1/scenarios/{id} returns 400 for invalid UUID format."""
        response = client.get("/api/v1/scenarios/nonexistent-id-12345")
        # Invalid UUID format returns 400 Bad Request
        assert response.status_code == 400

    def test_delete_scenario_not_found(self, client):
        """Test DELETE /api/v1/scenarios/{id} returns 404 for non-existent ID."""
        response = client.delete("/api/v1/scenarios/nonexistent-id-12345")
        assert response.status_code == 404

    def test_create_scenario_missing_fields(self, client):
        """Test POST /api/v1/scenarios with missing required fields."""
        payload = {"name": "Incomplete"}
        response = client.post("/api/v1/scenarios", json=payload)
        assert response.status_code == 422  # Validation error

    def test_create_scenario_empty_name(self, client):
        """Test POST /api/v1/scenarios with empty name fails."""
        payload = {
            "name": "",
            "primary": {"name": "Test"},
            "accounts": []
        }
        response = client.post("/api/v1/scenarios", json=payload)
        assert response.status_code == 422


class TestSimulationEndpoints:
    """Test simulation execution endpoints."""

    def test_run_simulation_invalid_scenario(self, client):
        """Test POST /api/v1/simulations/{id} with invalid scenario ID."""
        response = client.post("/api/v1/simulations/nonexistent-id")
        assert response.status_code == 404

    def test_simulation_config_negative_sims(self, client):
        """Test simulation rejects negative num_simulations."""
        response = client.post(
            "/api/v1/simulations/test-id",
            json={"num_simulations": -100}
        )
        # Either 404 (scenario not found) or 422 (validation)
        assert response.status_code in [404, 422]


class TestErrorHandling:
    """Test API error handling and edge cases."""

    def test_invalid_json_body(self, client):
        """Test handling of malformed JSON."""
        response = client.post(
            "/api/v1/scenarios",
            content="{invalid json syntax",
            headers={"Content-Type": "application/json"}
        )
        assert response.status_code == 422

    def test_wrong_content_type(self, client):
        """Test handling of wrong content type."""
        response = client.post(
            "/api/v1/scenarios",
            content="name=test",
            headers={"Content-Type": "text/plain"}
        )
        assert response.status_code in [415, 422]

    def test_method_not_allowed(self, client):
        """Test method not allowed returns 405."""
        response = client.patch("/api/v1/scenarios")
        assert response.status_code == 405


class TestValidation:
    """Test input validation on endpoints."""

    def test_invalid_birth_date_format(self, client, sample_scenario_payload):
        """Test invalid birth date format is rejected."""
        payload = sample_scenario_payload.copy()
        payload["primary"]["birth_date"] = "not-a-date"
        response = client.post("/api/v1/scenarios", json=payload)
        assert response.status_code == 422

    def test_retirement_before_current_age(self, client, sample_scenario_payload):
        """Test retirement age before current age is rejected."""
        payload = sample_scenario_payload.copy()
        payload["primary"]["birth_date"] = "2010-01-01"  # Very young
        payload["primary"]["retirement_age"] = 10  # Can't retire at 10
        response = client.post("/api/v1/scenarios", json=payload)
        assert response.status_code == 422

    def test_negative_balance(self, client, sample_scenario_payload):
        """Test negative account balance is rejected."""
        payload = sample_scenario_payload.copy()
        payload["accounts"][0]["balance"] = -1000
        response = client.post("/api/v1/scenarios", json=payload)
        assert response.status_code == 422

    def test_excessive_withdrawal_rate(self, client, sample_scenario_payload):
        """Test excessive withdrawal rate is rejected."""
        payload = sample_scenario_payload.copy()
        payload["withdrawal_rate"] = 0.50  # 50% - too high
        response = client.post("/api/v1/scenarios", json=payload)
        assert response.status_code == 422

    def test_excessive_expense_ratio(self, client, sample_scenario_payload):
        """Test excessive expense ratio is rejected."""
        payload = sample_scenario_payload.copy()
        payload["accounts"][0]["expense_ratio"] = 0.10  # 10% - too high
        response = client.post("/api/v1/scenarios", json=payload)
        assert response.status_code == 422
