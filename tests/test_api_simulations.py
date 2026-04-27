"""Comprehensive API tests for simulation endpoints.

The run_simulation endpoint was refactored to enqueue a background job
(returning 202 + job_id) instead of running the simulation inline.
Tests are updated to match the current API contract.
"""

import uuid
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from retire.main import app

client = TestClient(app)


# ── Fixtures ─────────────────────────────────────────────────────────────────


@pytest.fixture
def mock_scenario_orm():
    """Create a mock scenario ORM object for simulation tests."""
    mock = MagicMock()
    mock.id = str(uuid.uuid4())
    mock.name = "Test Retirement Scenario"
    mock.description = "Test description for simulation"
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
def mock_simulation_result_orm():
    """Create a mock simulation result ORM object for get_latest endpoint."""
    mock = MagicMock()
    mock.run_at = datetime(2024, 6, 15, 14, 30, 0)
    mock.num_simulations = 1000
    mock.success_rate = 0.85
    mock.median_final_balance = 450000.0
    mock.percentile_5_balance = 50000.0
    mock.percentile_95_balance = 1000000.0
    mock.detailed_results = {
        "mean_final_balance": 520000.0,
        "median_legacy": 400000.0,
    }
    return mock


# ── POST /api/v1/simulations/{scenario_id}/run ──────────────────────────────
#
# The endpoint now enqueues a background job and returns 202 with:
#   { "job_id": "<uuid>", "status_url": "/jobs/<uuid>", "stream_url": "/jobs/<uuid>/stream" }


class TestRunSimulation:
    """Tests for POST /api/v1/simulations/{scenario_id}/run endpoint."""

    def test_run_simulation_returns_202_with_job_id(self, mock_scenario_orm):
        """Test that running a simulation enqueues a job and returns 202."""
        scenario_id = mock_scenario_orm.id
        fake_job_id = str(uuid.uuid4())

        with (
            patch("retire.adapters.inbound.http.simulations.ScenarioRepository") as MockScenarioRepo,
            patch("retire.adapters.inbound.http.simulations.enqueue_job", new_callable=AsyncMock, return_value=fake_job_id),
        ):
            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
            MockScenarioRepo.return_value = mock_scenario_repo

            response = client.post(f"/api/v1/simulations/{scenario_id}/run")

            assert response.status_code == 202
            data = response.json()
            assert data["job_id"] == fake_job_id
            assert data["status_url"] == f"/jobs/{fake_job_id}"
            assert data["stream_url"] == f"/jobs/{fake_job_id}/stream"

    def test_run_simulation_response_structure(self, mock_scenario_orm):
        """Test that the 202 response contains all required fields."""
        scenario_id = mock_scenario_orm.id
        fake_job_id = str(uuid.uuid4())

        with (
            patch("retire.adapters.inbound.http.simulations.ScenarioRepository") as MockScenarioRepo,
            patch("retire.adapters.inbound.http.simulations.enqueue_job", new_callable=AsyncMock, return_value=fake_job_id),
        ):
            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
            MockScenarioRepo.return_value = mock_scenario_repo

            response = client.post(f"/api/v1/simulations/{scenario_id}/run")

            assert response.status_code == 202
            data = response.json()
            assert set(data.keys()) == {"job_id", "status_url", "stream_url"}

    def test_run_simulation_passes_custom_num_simulations(self, mock_scenario_orm):
        """Test that custom num_simulations is forwarded to the job payload."""
        scenario_id = mock_scenario_orm.id
        fake_job_id = str(uuid.uuid4())

        with (
            patch("retire.adapters.inbound.http.simulations.ScenarioRepository") as MockScenarioRepo,
            patch("retire.adapters.inbound.http.simulations.enqueue_job", new_callable=AsyncMock, return_value=fake_job_id) as mock_enqueue,
        ):
            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
            MockScenarioRepo.return_value = mock_scenario_repo

            response = client.post(
                f"/api/v1/simulations/{scenario_id}/run",
                json={"num_simulations": 500},
            )

            assert response.status_code == 202
            # Verify enqueue_job was called with the custom num_simulations in payload
            call_kwargs = mock_enqueue.call_args
            payload = call_kwargs.kwargs.get("payload") or call_kwargs[1].get("payload")
            assert payload["num_simulations"] == 500

    def test_run_simulation_passes_random_seed(self, mock_scenario_orm):
        """Test that random_seed is forwarded to the job payload."""
        scenario_id = mock_scenario_orm.id
        fake_job_id = str(uuid.uuid4())

        with (
            patch("retire.adapters.inbound.http.simulations.ScenarioRepository") as MockScenarioRepo,
            patch("retire.adapters.inbound.http.simulations.enqueue_job", new_callable=AsyncMock, return_value=fake_job_id) as mock_enqueue,
        ):
            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
            MockScenarioRepo.return_value = mock_scenario_repo

            response = client.post(
                f"/api/v1/simulations/{scenario_id}/run",
                json={"random_seed": 42},
            )

            assert response.status_code == 202
            call_kwargs = mock_enqueue.call_args
            payload = call_kwargs.kwargs.get("payload") or call_kwargs[1].get("payload")
            assert payload["random_seed"] == 42

    def test_run_simulation_invalid_scenario_id_returns_404(self):
        """Test running simulation with invalid scenario ID returns 404."""
        invalid_scenario_id = str(uuid.uuid4())

        with patch("retire.adapters.inbound.http.simulations.ScenarioRepository") as MockScenarioRepo:
            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = None
            MockScenarioRepo.return_value = mock_scenario_repo

            response = client.post(f"/api/v1/simulations/{invalid_scenario_id}/run")

            assert response.status_code == 404
            data = response.json()
            assert data["detail"] == "Scenario not found"

    def test_run_simulation_nonexistent_scenario_returns_404(self):
        """Test running simulation with nonexistent scenario returns 404."""
        with patch("retire.adapters.inbound.http.simulations.ScenarioRepository") as MockScenarioRepo:
            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = None
            MockScenarioRepo.return_value = mock_scenario_repo

            response = client.post("/api/v1/simulations/nonexistent-id-12345/run")

            assert response.status_code == 404

    def test_run_simulation_enqueues_job(self, mock_scenario_orm):
        """Test that enqueue_job is called with correct arguments."""
        scenario_id = mock_scenario_orm.id
        fake_job_id = str(uuid.uuid4())

        with (
            patch("retire.adapters.inbound.http.simulations.ScenarioRepository") as MockScenarioRepo,
            patch("retire.adapters.inbound.http.simulations.enqueue_job", new_callable=AsyncMock, return_value=fake_job_id) as mock_enqueue,
        ):
            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
            MockScenarioRepo.return_value = mock_scenario_repo

            client.post(f"/api/v1/simulations/{scenario_id}/run")

            mock_enqueue.assert_called_once()
            call_kwargs = mock_enqueue.call_args
            payload = call_kwargs.kwargs.get("payload") or call_kwargs[1].get("payload")
            assert payload["scenario_id"] == scenario_id
            assert "num_simulations" in payload

    def test_run_simulation_default_parameters(self, mock_scenario_orm):
        """Test that default simulation parameters are used when none specified."""
        scenario_id = mock_scenario_orm.id
        fake_job_id = str(uuid.uuid4())

        with (
            patch("retire.adapters.inbound.http.simulations.ScenarioRepository") as MockScenarioRepo,
            patch("retire.adapters.inbound.http.simulations.enqueue_job", new_callable=AsyncMock, return_value=fake_job_id) as mock_enqueue,
        ):
            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
            MockScenarioRepo.return_value = mock_scenario_repo

            response = client.post(f"/api/v1/simulations/{scenario_id}/run")

            assert response.status_code == 202
            call_kwargs = mock_enqueue.call_args
            payload = call_kwargs.kwargs.get("payload") or call_kwargs[1].get("payload")
            assert payload["num_simulations"] == 1000  # default
            assert payload["sampling_method"] == "latin_hypercube"  # default
            assert payload["distribution_type"] == "log_normal"  # default


# ── GET /api/v1/simulations/{scenario_id}/latest ────────────────────────────


class TestGetLatestSimulation:
    """Tests for GET /api/v1/simulations/{scenario_id}/latest endpoint."""

    def test_get_latest_simulation_success(self, mock_simulation_result_orm):
        """Test getting latest simulation result returns correct data."""
        scenario_id = str(uuid.uuid4())

        with (
            patch("retire.adapters.inbound.http.simulations.ScenarioRepository") as MockScenarioRepo,
            patch("retire.adapters.inbound.http.simulations.SimulationResultRepository") as MockResultRepo,
        ):
            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = MagicMock()  # scenario exists
            MockScenarioRepo.return_value = mock_scenario_repo

            mock_result_repo = AsyncMock()
            mock_result_repo.get_latest.return_value = mock_simulation_result_orm
            MockResultRepo.return_value = mock_result_repo

            response = client.get(f"/api/v1/simulations/{scenario_id}/latest")

            assert response.status_code == 200
            data = response.json()
            assert data["scenario_id"] == scenario_id
            assert data["num_simulations"] == 1000
            assert data["success_rate"] == 0.85

    def test_get_latest_simulation_response_structure(self, mock_simulation_result_orm):
        """Test that latest simulation response contains all required fields."""
        scenario_id = str(uuid.uuid4())

        with (
            patch("retire.adapters.inbound.http.simulations.ScenarioRepository") as MockScenarioRepo,
            patch("retire.adapters.inbound.http.simulations.SimulationResultRepository") as MockResultRepo,
        ):
            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = MagicMock()
            MockScenarioRepo.return_value = mock_scenario_repo

            mock_result_repo = AsyncMock()
            mock_result_repo.get_latest.return_value = mock_simulation_result_orm
            MockResultRepo.return_value = mock_result_repo

            response = client.get(f"/api/v1/simulations/{scenario_id}/latest")

            assert response.status_code == 200
            data = response.json()

            required_fields = {
                "scenario_id", "run_at", "num_simulations", "success_rate",
                "median_final_balance", "percentile_5_balance",
                "percentile_95_balance", "detailed_results",
            }
            assert required_fields.issubset(set(data.keys()))

    def test_get_latest_simulation_no_results_returns_404(self):
        """Test getting latest simulation when none exist returns 404."""
        scenario_id = str(uuid.uuid4())

        with (
            patch("retire.adapters.inbound.http.simulations.ScenarioRepository") as MockScenarioRepo,
            patch("retire.adapters.inbound.http.simulations.SimulationResultRepository") as MockResultRepo,
        ):
            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = MagicMock()
            MockScenarioRepo.return_value = mock_scenario_repo

            mock_result_repo = AsyncMock()
            mock_result_repo.get_latest.return_value = None
            MockResultRepo.return_value = mock_result_repo

            response = client.get(f"/api/v1/simulations/{scenario_id}/latest")

            assert response.status_code == 404
            data = response.json()
            assert data["detail"] == "No simulation results found"

    def test_get_latest_simulation_nonexistent_scenario(self):
        """Test getting latest simulation for nonexistent scenario returns 404."""
        with (
            patch("retire.adapters.inbound.http.simulations.ScenarioRepository") as MockScenarioRepo,
        ):
            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = None
            MockScenarioRepo.return_value = mock_scenario_repo

            response = client.get("/api/v1/simulations/nonexistent-id/latest")

            assert response.status_code == 404

    def test_get_latest_simulation_run_at_is_iso_format(self, mock_simulation_result_orm):
        """Test that run_at is returned in ISO format."""
        scenario_id = str(uuid.uuid4())

        with (
            patch("retire.adapters.inbound.http.simulations.ScenarioRepository") as MockScenarioRepo,
            patch("retire.adapters.inbound.http.simulations.SimulationResultRepository") as MockResultRepo,
        ):
            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = MagicMock()
            MockScenarioRepo.return_value = mock_scenario_repo

            mock_result_repo = AsyncMock()
            mock_result_repo.get_latest.return_value = mock_simulation_result_orm
            MockResultRepo.return_value = mock_result_repo

            response = client.get(f"/api/v1/simulations/{scenario_id}/latest")

            assert response.status_code == 200
            data = response.json()
            assert "T" in data["run_at"]
            assert data["run_at"] == "2024-06-15T14:30:00"


# ── Integration Tests ────────────────────────────────────────────────────────


class TestSimulationIntegration:
    """Integration tests for simulation workflow."""

    def test_enqueue_then_get_latest(self, mock_simulation_result_orm):
        """Test enqueuing a simulation then getting latest result."""
        scenario_id = str(uuid.uuid4())
        fake_job_id = str(uuid.uuid4())

        # First, enqueue simulation
        with (
            patch("retire.adapters.inbound.http.simulations.ScenarioRepository") as MockScenarioRepo,
            patch("retire.adapters.inbound.http.simulations.enqueue_job", new_callable=AsyncMock, return_value=fake_job_id),
        ):
            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = MagicMock(id=scenario_id)
            MockScenarioRepo.return_value = mock_scenario_repo

            run_response = client.post(f"/api/v1/simulations/{scenario_id}/run")
            assert run_response.status_code == 202

        # Then, get latest (simulating that the job completed and stored a result)
        with (
            patch("retire.adapters.inbound.http.simulations.ScenarioRepository") as MockScenarioRepo,
            patch("retire.adapters.inbound.http.simulations.SimulationResultRepository") as MockResultRepo,
        ):
            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = MagicMock()
            MockScenarioRepo.return_value = mock_scenario_repo

            mock_result_repo = AsyncMock()
            mock_result_repo.get_latest.return_value = mock_simulation_result_orm
            MockResultRepo.return_value = mock_result_repo

            latest_response = client.get(f"/api/v1/simulations/{scenario_id}/latest")
            assert latest_response.status_code == 200


# ── Edge Cases ───────────────────────────────────────────────────────────────


class TestSimulationEdgeCases:
    """Tests for edge cases in simulation API."""

    def test_run_simulation_with_min_num_simulations(self, mock_scenario_orm):
        """Test enqueuing with minimum num_simulations."""
        scenario_id = mock_scenario_orm.id
        fake_job_id = str(uuid.uuid4())

        with (
            patch("retire.adapters.inbound.http.simulations.ScenarioRepository") as MockScenarioRepo,
            patch("retire.adapters.inbound.http.simulations.enqueue_job", new_callable=AsyncMock, return_value=fake_job_id) as mock_enqueue,
        ):
            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
            MockScenarioRepo.return_value = mock_scenario_repo

            response = client.post(
                f"/api/v1/simulations/{scenario_id}/run",
                json={"num_simulations": 1},
            )

            assert response.status_code == 202
            call_kwargs = mock_enqueue.call_args
            payload = call_kwargs.kwargs.get("payload") or call_kwargs[1].get("payload")
            assert payload["num_simulations"] == 1

    def test_run_simulation_with_large_num_simulations(self, mock_scenario_orm):
        """Test enqueuing with very large num_simulations."""
        scenario_id = mock_scenario_orm.id
        fake_job_id = str(uuid.uuid4())

        with (
            patch("retire.adapters.inbound.http.simulations.ScenarioRepository") as MockScenarioRepo,
            patch("retire.adapters.inbound.http.simulations.enqueue_job", new_callable=AsyncMock, return_value=fake_job_id) as mock_enqueue,
        ):
            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
            MockScenarioRepo.return_value = mock_scenario_repo

            response = client.post(
                f"/api/v1/simulations/{scenario_id}/run",
                json={"num_simulations": 10000},
            )

            assert response.status_code == 202
            call_kwargs = mock_enqueue.call_args
            payload = call_kwargs.kwargs.get("payload") or call_kwargs[1].get("payload")
            assert payload["num_simulations"] == 10000

    def test_run_simulation_with_all_sampling_methods(self, mock_scenario_orm):
        """Test enqueuing with each supported sampling method."""
        scenario_id = mock_scenario_orm.id
        fake_job_id = str(uuid.uuid4())

        for method in ["simple", "latin_hypercube", "median_latin_hypercube", "sobol"]:
            with (
                patch("retire.adapters.inbound.http.simulations.ScenarioRepository") as MockScenarioRepo,
                patch("retire.adapters.inbound.http.simulations.enqueue_job", new_callable=AsyncMock, return_value=fake_job_id) as mock_enqueue,
            ):
                mock_scenario_repo = AsyncMock()
                mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
                MockScenarioRepo.return_value = mock_scenario_repo

                response = client.post(
                    f"/api/v1/simulations/{scenario_id}/run",
                    json={"sampling_method": method},
                )

                assert response.status_code == 202, f"Failed for sampling_method={method}"
                call_kwargs = mock_enqueue.call_args
                payload = call_kwargs.kwargs.get("payload") or call_kwargs[1].get("payload")
                assert payload["sampling_method"] == method

    def test_run_simulation_with_distribution_types(self, mock_scenario_orm):
        """Test enqueuing with each supported distribution type."""
        scenario_id = mock_scenario_orm.id
        fake_job_id = str(uuid.uuid4())

        for dist in ["normal", "log_normal", "student_t", "historical"]:
            with (
                patch("retire.adapters.inbound.http.simulations.ScenarioRepository") as MockScenarioRepo,
                patch("retire.adapters.inbound.http.simulations.enqueue_job", new_callable=AsyncMock, return_value=fake_job_id) as mock_enqueue,
            ):
                mock_scenario_repo = AsyncMock()
                mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
                MockScenarioRepo.return_value = mock_scenario_repo

                response = client.post(
                    f"/api/v1/simulations/{scenario_id}/run",
                    json={"distribution_type": dist},
                )

                assert response.status_code == 202, f"Failed for distribution_type={dist}"
                call_kwargs = mock_enqueue.call_args
                payload = call_kwargs.kwargs.get("payload") or call_kwargs[1].get("payload")
                assert payload["distribution_type"] == dist
