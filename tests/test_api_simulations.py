"""Comprehensive API tests for simulation endpoints."""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
import uuid

import pytest
from fastapi.testclient import TestClient

from retire.main import app
from retire.models.simulation import SimulationResult, SimulationRun, YearlySnapshot


client = TestClient(app)


# Fixtures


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
def mock_yearly_snapshot():
    """Create a mock yearly snapshot."""
    return YearlySnapshot(
        year=2024,
        age=65,
        pretax_balance=500000.0,
        roth_balance=150000.0,
        taxable_balance=200000.0,
        hsa_balance=50000.0,
        contributions=0,
        withdrawals=40000.0,
        social_security_primary=25000.0,
        federal_tax=8000.0,
        state_tax=2000.0,
        investment_return_rate=0.07,
        inflation_rate=0.03,
        real_balance=850000.0,
        spending_power=55000.0,
    )


@pytest.fixture
def mock_simulation_run(mock_yearly_snapshot):
    """Create a mock simulation run."""
    snapshots = []
    for year_offset in range(30):
        snapshot = YearlySnapshot(
            year=2024 + year_offset,
            age=65 + year_offset,
            pretax_balance=max(0, 500000.0 - year_offset * 15000),
            roth_balance=max(0, 150000.0 - year_offset * 5000),
            taxable_balance=max(0, 200000.0 - year_offset * 6000),
            hsa_balance=max(0, 50000.0 - year_offset * 1500),
            withdrawals=40000.0,
            social_security_primary=25000.0,
            investment_return_rate=0.07,
            inflation_rate=0.03,
        )
        snapshots.append(snapshot)

    return SimulationRun(
        run_id=1,
        yearly_snapshots=snapshots,
        success=True,
        years_lasted=30,
        final_balance=250000.0,
        legacy_amount=250000.0,
    )


@pytest.fixture
def mock_simulation_result(mock_simulation_run):
    """Create a mock simulation result with realistic data."""
    years = list(range(30))
    base_balance = 900000.0

    return SimulationResult(
        scenario_id="test-scenario-id",
        scenario_name="Test Retirement Scenario",
        num_simulations=1000,
        simulation_years=30,
        success_rate=0.85,
        median_years_lasted=28.5,
        median_final_balance=450000.0,
        mean_final_balance=520000.0,
        percentile_5_balance=50000.0,
        percentile_10_balance=100000.0,
        percentile_25_balance=250000.0,
        percentile_75_balance=650000.0,
        percentile_90_balance=850000.0,
        percentile_95_balance=1000000.0,
        median_legacy=400000.0,
        mean_legacy=480000.0,
        years=years,
        balance_p5=[base_balance * (0.9 ** i) * 0.3 for i in years],
        balance_p10=[base_balance * (0.92 ** i) * 0.4 for i in years],
        balance_p25=[base_balance * (0.95 ** i) * 0.6 for i in years],
        balance_p50=[base_balance * (0.97 ** i) * 0.8 for i in years],
        balance_p75=[base_balance * (0.99 ** i) for i in years],
        balance_p90=[base_balance * (1.01 ** i) * 1.1 for i in years],
        balance_p95=[base_balance * (1.03 ** i) * 1.2 for i in years],
        withdrawal_p25=[35000.0 * (1.03 ** i) for i in years],
        withdrawal_p50=[40000.0 * (1.03 ** i) for i in years],
        withdrawal_p75=[45000.0 * (1.03 ** i) for i in years],
        sample_runs=[mock_simulation_run],
        average_withdrawal=42000.0,
        average_effective_tax_rate=0.18,
        rmd_stress_years=[],
    )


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


@pytest.fixture
def mock_pydantic_scenario():
    """Create a mock Pydantic scenario model."""
    mock = MagicMock()
    mock.name = "Test Retirement Scenario"
    # Numeric attributes required by memory_guardrails.check_memory_budget
    mock.primary.life_expectancy = 95
    mock.primary.current_age = 45
    mock.primary.retirement_age = 65
    return mock


# POST /api/simulations/{scenario_id}/run - Run Simulation


class TestRunSimulation:
    """Tests for POST /api/simulations/{scenario_id}/run endpoint."""

    def test_run_simulation_valid_scenario(
        self, mock_scenario_orm, mock_simulation_result, mock_pydantic_scenario
    ):
        """Test running simulation with valid scenario returns correct response."""
        scenario_id = mock_scenario_orm.id

        with patch("retire.api.simulations.ScenarioRepository") as MockScenarioRepo, \
             patch("retire.api.simulations.SimulationResultRepository") as MockResultRepo, \
             patch("retire.api.simulations.Simulator") as MockSimulator:

            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
            mock_scenario_repo.orm_to_pydantic = MagicMock(return_value=mock_pydantic_scenario)
            MockScenarioRepo.return_value = mock_scenario_repo

            mock_result_repo = AsyncMock()
            MockResultRepo.return_value = mock_result_repo

            mock_simulator_instance = MagicMock()
            mock_simulator_instance.run.return_value = mock_simulation_result
            MockSimulator.return_value = mock_simulator_instance

            response = client.post(f"/api/v1/simulations/{scenario_id}/run")

            assert response.status_code == 200
            data = response.json()
            assert data["scenario_id"] == scenario_id
            assert data["scenario_name"] == "Test Retirement Scenario"
            assert data["num_simulations"] == 1000
            assert data["success_rate"] == 0.85

    def test_run_simulation_response_structure(
        self, mock_scenario_orm, mock_simulation_result, mock_pydantic_scenario
    ):
        """Test that simulation response contains all required fields."""
        scenario_id = mock_scenario_orm.id

        with patch("retire.api.simulations.ScenarioRepository") as MockScenarioRepo, \
             patch("retire.api.simulations.SimulationResultRepository") as MockResultRepo, \
             patch("retire.api.simulations.Simulator") as MockSimulator:

            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
            mock_scenario_repo.orm_to_pydantic = MagicMock(return_value=mock_pydantic_scenario)
            MockScenarioRepo.return_value = mock_scenario_repo

            mock_result_repo = AsyncMock()
            MockResultRepo.return_value = mock_result_repo

            mock_simulator_instance = MagicMock()
            mock_simulator_instance.run.return_value = mock_simulation_result
            MockSimulator.return_value = mock_simulator_instance

            response = client.post(f"/api/v1/simulations/{scenario_id}/run")

            assert response.status_code == 200
            data = response.json()

            # Verify all required fields in response
            assert "scenario_id" in data
            assert "scenario_name" in data
            assert "num_simulations" in data
            assert "success_rate" in data
            assert "median_final_balance" in data
            assert "percentile_5_balance" in data
            assert "percentile_95_balance" in data
            assert "average_withdrawal" in data
            assert "average_tax_rate" in data
            assert "charts" in data

            # Verify charts structure
            charts = data["charts"]
            assert "balance_projection" in charts
            assert "success_gauge" in charts
            assert "withdrawal_chart" in charts

    def test_run_simulation_custom_num_simulations(
        self, mock_scenario_orm, mock_simulation_result, mock_pydantic_scenario
    ):
        """Test running simulation with custom num_simulations parameter."""
        scenario_id = mock_scenario_orm.id
        custom_num_simulations = 500

        with patch("retire.api.simulations.ScenarioRepository") as MockScenarioRepo, \
             patch("retire.api.simulations.SimulationResultRepository") as MockResultRepo, \
             patch("retire.api.simulations.Simulator") as MockSimulator, \
             patch("retire.api.simulations.SimulationConfig") as MockConfig:

            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
            mock_scenario_repo.orm_to_pydantic = MagicMock(return_value=mock_pydantic_scenario)
            MockScenarioRepo.return_value = mock_scenario_repo

            mock_result_repo = AsyncMock()
            MockResultRepo.return_value = mock_result_repo

            mock_simulation_result.num_simulations = custom_num_simulations
            mock_simulator_instance = MagicMock()
            mock_simulator_instance.run.return_value = mock_simulation_result
            MockSimulator.return_value = mock_simulator_instance

            response = client.post(
                f"/api/v1/simulations/{scenario_id}/run",
                json={"num_simulations": custom_num_simulations}
            )

            assert response.status_code == 200
            data = response.json()
            assert data["num_simulations"] == custom_num_simulations

            # Verify SimulationConfig was created with custom num_simulations
            MockConfig.assert_called_once()
            call_kwargs = MockConfig.call_args.kwargs
            assert call_kwargs["num_simulations"] == custom_num_simulations

    def test_run_simulation_with_random_seed(
        self, mock_scenario_orm, mock_simulation_result, mock_pydantic_scenario
    ):
        """Test running simulation with random seed for reproducibility."""
        scenario_id = mock_scenario_orm.id
        random_seed = 42

        with patch("retire.api.simulations.ScenarioRepository") as MockScenarioRepo, \
             patch("retire.api.simulations.SimulationResultRepository") as MockResultRepo, \
             patch("retire.api.simulations.Simulator") as MockSimulator, \
             patch("retire.api.simulations.SimulationConfig") as MockConfig:

            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
            mock_scenario_repo.orm_to_pydantic = MagicMock(return_value=mock_pydantic_scenario)
            MockScenarioRepo.return_value = mock_scenario_repo

            mock_result_repo = AsyncMock()
            MockResultRepo.return_value = mock_result_repo

            mock_simulator_instance = MagicMock()
            mock_simulator_instance.run.return_value = mock_simulation_result
            MockSimulator.return_value = mock_simulator_instance

            response = client.post(
                f"/api/v1/simulations/{scenario_id}/run",
                json={"random_seed": random_seed}
            )

            assert response.status_code == 200

            # Verify SimulationConfig was created with random_seed
            MockConfig.assert_called_once()
            call_kwargs = MockConfig.call_args.kwargs
            assert call_kwargs["random_seed"] == random_seed

    def test_run_simulation_invalid_scenario_id_returns_404(self):
        """Test running simulation with invalid scenario ID returns 404."""
        invalid_scenario_id = str(uuid.uuid4())

        with patch("retire.api.simulations.ScenarioRepository") as MockScenarioRepo:
            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = None
            MockScenarioRepo.return_value = mock_scenario_repo

            response = client.post(f"/api/v1/simulations/{invalid_scenario_id}/run")

            assert response.status_code == 404
            data = response.json()
            assert data["detail"] == "Scenario not found"

    def test_run_simulation_nonexistent_scenario_returns_404(self):
        """Test running simulation with nonexistent scenario returns 404."""
        with patch("retire.api.simulations.ScenarioRepository") as MockScenarioRepo:
            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = None
            MockScenarioRepo.return_value = mock_scenario_repo

            response = client.post("/api/v1/simulations/nonexistent-id-12345/run")

            assert response.status_code == 404

    def test_run_simulation_saves_result(
        self, mock_scenario_orm, mock_simulation_result, mock_pydantic_scenario
    ):
        """Test that simulation result is saved to repository."""
        scenario_id = mock_scenario_orm.id

        with patch("retire.api.simulations.ScenarioRepository") as MockScenarioRepo, \
             patch("retire.api.simulations.SimulationResultRepository") as MockResultRepo, \
             patch("retire.api.simulations.Simulator") as MockSimulator:

            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
            mock_scenario_repo.orm_to_pydantic = MagicMock(return_value=mock_pydantic_scenario)
            MockScenarioRepo.return_value = mock_scenario_repo

            mock_result_repo = AsyncMock()
            MockResultRepo.return_value = mock_result_repo

            mock_simulator_instance = MagicMock()
            mock_simulator_instance.run.return_value = mock_simulation_result
            MockSimulator.return_value = mock_simulator_instance

            response = client.post(f"/api/v1/simulations/{scenario_id}/run")

            assert response.status_code == 200
            # Verify save was called with correct arguments
            mock_result_repo.save.assert_called_once_with(scenario_id, mock_simulation_result)

    def test_run_simulation_success_rate_values(
        self, mock_scenario_orm, mock_simulation_result, mock_pydantic_scenario
    ):
        """Test simulation with different success rate scenarios."""
        scenario_id = mock_scenario_orm.id

        for success_rate in [0.0, 0.5, 0.75, 0.9, 1.0]:
            mock_simulation_result.success_rate = success_rate

            with patch("retire.api.simulations.ScenarioRepository") as MockScenarioRepo, \
                 patch("retire.api.simulations.SimulationResultRepository") as MockResultRepo, \
                 patch("retire.api.simulations.Simulator") as MockSimulator:

                mock_scenario_repo = AsyncMock()
                mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
                mock_scenario_repo.orm_to_pydantic = MagicMock(return_value=mock_pydantic_scenario)
                MockScenarioRepo.return_value = mock_scenario_repo

                mock_result_repo = AsyncMock()
                MockResultRepo.return_value = mock_result_repo

                mock_simulator_instance = MagicMock()
                mock_simulator_instance.run.return_value = mock_simulation_result
                MockSimulator.return_value = mock_simulator_instance

                response = client.post(f"/api/v1/simulations/{scenario_id}/run")

                assert response.status_code == 200
                data = response.json()
                assert data["success_rate"] == success_rate


# GET /api/simulations/{scenario_id}/latest - Get Latest Simulation


class TestGetLatestSimulation:
    """Tests for GET /api/simulations/{scenario_id}/latest endpoint."""

    def test_get_latest_simulation_success(self, mock_simulation_result_orm):
        """Test getting latest simulation result returns correct response."""
        scenario_id = str(uuid.uuid4())

        with patch("retire.api.simulations.SimulationResultRepository") as MockResultRepo:
            mock_result_repo = AsyncMock()
            mock_result_repo.get_latest.return_value = mock_simulation_result_orm
            MockResultRepo.return_value = mock_result_repo

            response = client.get(f"/api/v1/simulations/{scenario_id}/latest")

            assert response.status_code == 200
            data = response.json()
            assert data["scenario_id"] == scenario_id
            assert data["num_simulations"] == 1000
            assert data["success_rate"] == 0.85
            assert data["median_final_balance"] == 450000.0
            assert "run_at" in data
            assert "detailed_results" in data

    def test_get_latest_simulation_response_structure(self, mock_simulation_result_orm):
        """Test that latest simulation response has correct structure."""
        scenario_id = str(uuid.uuid4())

        with patch("retire.api.simulations.SimulationResultRepository") as MockResultRepo:
            mock_result_repo = AsyncMock()
            mock_result_repo.get_latest.return_value = mock_simulation_result_orm
            MockResultRepo.return_value = mock_result_repo

            response = client.get(f"/api/v1/simulations/{scenario_id}/latest")

            assert response.status_code == 200
            data = response.json()

            # Verify all expected fields are present
            assert "scenario_id" in data
            assert "run_at" in data
            assert "num_simulations" in data
            assert "success_rate" in data
            assert "median_final_balance" in data
            assert "percentile_5_balance" in data
            assert "percentile_95_balance" in data
            assert "detailed_results" in data

    def test_get_latest_simulation_no_results_returns_404(self):
        """Test getting latest simulation when no results exist returns 404."""
        scenario_id = str(uuid.uuid4())

        with patch("retire.api.simulations.SimulationResultRepository") as MockResultRepo:
            mock_result_repo = AsyncMock()
            mock_result_repo.get_latest.return_value = None
            MockResultRepo.return_value = mock_result_repo

            response = client.get(f"/api/v1/simulations/{scenario_id}/latest")

            assert response.status_code == 404
            data = response.json()
            assert data["detail"] == "No simulation results found"

    def test_get_latest_simulation_nonexistent_scenario(self):
        """Test getting latest simulation for nonexistent scenario returns 404."""
        with patch("retire.api.simulations.SimulationResultRepository") as MockResultRepo:
            mock_result_repo = AsyncMock()
            mock_result_repo.get_latest.return_value = None
            MockResultRepo.return_value = mock_result_repo

            response = client.get("/api/v1/simulations/nonexistent-scenario/latest")

            assert response.status_code == 404

    def test_get_latest_simulation_run_at_is_iso_format(self, mock_simulation_result_orm):
        """Test that run_at is returned in ISO format."""
        scenario_id = str(uuid.uuid4())

        with patch("retire.api.simulations.SimulationResultRepository") as MockResultRepo:
            mock_result_repo = AsyncMock()
            mock_result_repo.get_latest.return_value = mock_simulation_result_orm
            MockResultRepo.return_value = mock_result_repo

            response = client.get(f"/api/v1/simulations/{scenario_id}/latest")

            assert response.status_code == 200
            data = response.json()
            # Verify run_at is in ISO format
            assert "T" in data["run_at"]
            assert data["run_at"] == "2024-06-15T14:30:00"


# Chart Generation Helper Functions


class TestCreateBalanceChart:
    """Tests for create_balance_chart helper function."""

    def test_create_balance_chart_returns_valid_dict(self, mock_simulation_result):
        """Test that create_balance_chart returns a valid Plotly dict."""
        from retire.api.simulations import create_balance_chart

        chart = create_balance_chart(mock_simulation_result)

        assert isinstance(chart, dict)
        assert "data" in chart
        assert "layout" in chart

    def test_create_balance_chart_has_required_traces(self, mock_simulation_result):
        """Test that balance chart contains required traces."""
        from retire.api.simulations import create_balance_chart

        chart = create_balance_chart(mock_simulation_result)

        # Should have multiple traces: confidence bands, median line, sample runs
        assert len(chart["data"]) >= 3

    def test_create_balance_chart_layout_properties(self, mock_simulation_result):
        """Test that balance chart has correct layout properties."""
        from retire.api.simulations import create_balance_chart

        chart = create_balance_chart(mock_simulation_result)
        layout = chart["layout"]

        title = layout["title"]
        if isinstance(title, dict):
            assert title["text"] == "Portfolio Balance Projection"
        else:
            assert title == "Portfolio Balance Projection"
        assert layout["xaxis"]["title"]["text"] == "Years from Now"
        assert layout["yaxis"]["title"]["text"] == "Balance ($)"

    def test_create_balance_chart_with_empty_sample_runs(self, mock_simulation_result):
        """Test balance chart creation with no sample runs."""
        from retire.api.simulations import create_balance_chart

        mock_simulation_result.sample_runs = []
        chart = create_balance_chart(mock_simulation_result)

        assert isinstance(chart, dict)
        # Should still have confidence bands and median line
        assert len(chart["data"]) >= 3


class TestCreateSuccessGauge:
    """Tests for create_success_gauge helper function."""

    def test_create_success_gauge_returns_valid_dict(self, mock_simulation_result):
        """Test that create_success_gauge returns a valid Plotly dict."""
        from retire.api.simulations import create_success_gauge

        chart = create_success_gauge(mock_simulation_result)

        assert isinstance(chart, dict)
        assert "data" in chart
        assert "layout" in chart

    def test_create_success_gauge_contains_indicator(self, mock_simulation_result):
        """Test that success gauge contains an indicator trace."""
        from retire.api.simulations import create_success_gauge

        chart = create_success_gauge(mock_simulation_result)

        assert len(chart["data"]) == 1
        assert chart["data"][0]["type"] == "indicator"

    def test_create_success_gauge_high_success_rate_green(self, mock_simulation_result):
        """Test that high success rate (>=90%) shows green color."""
        from retire.api.simulations import create_success_gauge

        mock_simulation_result.success_rate = 0.95
        chart = create_success_gauge(mock_simulation_result)

        gauge_bar_color = chart["data"][0]["gauge"]["bar"]["color"]
        assert gauge_bar_color == "rgb(34, 197, 94)"  # Green

    def test_create_success_gauge_medium_success_rate_yellow(self, mock_simulation_result):
        """Test that medium success rate (75-89%) shows yellow color."""
        from retire.api.simulations import create_success_gauge

        mock_simulation_result.success_rate = 0.80
        chart = create_success_gauge(mock_simulation_result)

        gauge_bar_color = chart["data"][0]["gauge"]["bar"]["color"]
        assert gauge_bar_color == "rgb(234, 179, 8)"  # Yellow

    def test_create_success_gauge_low_success_rate_red(self, mock_simulation_result):
        """Test that low success rate (<75%) shows red color."""
        from retire.api.simulations import create_success_gauge

        mock_simulation_result.success_rate = 0.60
        chart = create_success_gauge(mock_simulation_result)

        gauge_bar_color = chart["data"][0]["gauge"]["bar"]["color"]
        assert gauge_bar_color == "rgb(239, 68, 68)"  # Red

    def test_create_success_gauge_value_matches_success_rate(self, mock_simulation_result):
        """Test that gauge value matches success rate percentage."""
        from retire.api.simulations import create_success_gauge

        mock_simulation_result.success_rate = 0.85
        chart = create_success_gauge(mock_simulation_result)

        assert chart["data"][0]["value"] == 85.0

    def test_create_success_gauge_boundary_values(self, mock_simulation_result):
        """Test success gauge with boundary success rate values."""
        from retire.api.simulations import create_success_gauge

        for rate in [0.0, 0.75, 0.90, 1.0]:
            mock_simulation_result.success_rate = rate
            chart = create_success_gauge(mock_simulation_result)

            assert isinstance(chart, dict)
            assert chart["data"][0]["value"] == rate * 100


class TestCreateWithdrawalChart:
    """Tests for create_withdrawal_chart helper function."""

    def test_create_withdrawal_chart_returns_valid_dict(self, mock_simulation_result):
        """Test that create_withdrawal_chart returns a valid Plotly dict."""
        from retire.api.simulations import create_withdrawal_chart

        chart = create_withdrawal_chart(mock_simulation_result)

        assert isinstance(chart, dict)
        assert "data" in chart
        assert "layout" in chart

    def test_create_withdrawal_chart_has_required_traces(self, mock_simulation_result):
        """Test that withdrawal chart contains required traces."""
        from retire.api.simulations import create_withdrawal_chart

        chart = create_withdrawal_chart(mock_simulation_result)

        # Should have confidence band and median line
        assert len(chart["data"]) >= 2

    def test_create_withdrawal_chart_layout_properties(self, mock_simulation_result):
        """Test that withdrawal chart has correct layout properties."""
        from retire.api.simulations import create_withdrawal_chart

        chart = create_withdrawal_chart(mock_simulation_result)
        layout = chart["layout"]

        title = layout["title"]
        if isinstance(title, dict):
            assert title["text"] == "Annual Withdrawals"
        else:
            assert title == "Annual Withdrawals"
        assert layout["xaxis"]["title"]["text"] == "Years from Now"
        assert layout["yaxis"]["title"]["text"] == "Withdrawal ($)"

    def test_create_withdrawal_chart_template(self, mock_simulation_result):
        """Test that withdrawal chart uses correct template."""
        from retire.api.simulations import create_withdrawal_chart

        chart = create_withdrawal_chart(mock_simulation_result)

        template = chart["layout"]["template"]
        if isinstance(template, dict):
            assert "layout" in template
        else:
            assert template == "plotly_white"


# Integration Tests


class TestSimulationIntegration:
    """Integration tests for simulation workflow."""

    def test_run_then_get_latest(
        self, mock_scenario_orm, mock_simulation_result, mock_pydantic_scenario, mock_simulation_result_orm
    ):
        """Test running simulation then getting latest result."""
        scenario_id = mock_scenario_orm.id

        # First, run simulation
        with patch("retire.api.simulations.ScenarioRepository") as MockScenarioRepo, \
             patch("retire.api.simulations.SimulationResultRepository") as MockResultRepo, \
             patch("retire.api.simulations.Simulator") as MockSimulator:

            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
            mock_scenario_repo.orm_to_pydantic = MagicMock(return_value=mock_pydantic_scenario)
            MockScenarioRepo.return_value = mock_scenario_repo

            mock_result_repo = AsyncMock()
            MockResultRepo.return_value = mock_result_repo

            mock_simulator_instance = MagicMock()
            mock_simulator_instance.run.return_value = mock_simulation_result
            MockSimulator.return_value = mock_simulator_instance

            run_response = client.post(f"/api/v1/simulations/{scenario_id}/run")
            assert run_response.status_code == 200

        # Then, get latest
        with patch("retire.api.simulations.SimulationResultRepository") as MockResultRepo:
            mock_result_repo = AsyncMock()
            mock_result_repo.get_latest.return_value = mock_simulation_result_orm
            MockResultRepo.return_value = mock_result_repo

            latest_response = client.get(f"/api/v1/simulations/{scenario_id}/latest")
            assert latest_response.status_code == 200

    def test_charts_are_json_serializable(
        self, mock_scenario_orm, mock_simulation_result, mock_pydantic_scenario
    ):
        """Test that all charts returned are JSON serializable."""
        import json
        scenario_id = mock_scenario_orm.id

        with patch("retire.api.simulations.ScenarioRepository") as MockScenarioRepo, \
             patch("retire.api.simulations.SimulationResultRepository") as MockResultRepo, \
             patch("retire.api.simulations.Simulator") as MockSimulator:

            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
            mock_scenario_repo.orm_to_pydantic = MagicMock(return_value=mock_pydantic_scenario)
            MockScenarioRepo.return_value = mock_scenario_repo

            mock_result_repo = AsyncMock()
            MockResultRepo.return_value = mock_result_repo

            mock_simulator_instance = MagicMock()
            mock_simulator_instance.run.return_value = mock_simulation_result
            MockSimulator.return_value = mock_simulator_instance

            response = client.post(f"/api/v1/simulations/{scenario_id}/run")

            assert response.status_code == 200
            data = response.json()

            # Verify each chart can be serialized/deserialized
            for chart_name, chart_data in data["charts"].items():
                try:
                    json.dumps(chart_data)
                except (TypeError, ValueError) as e:
                    pytest.fail(f"Chart {chart_name} is not JSON serializable: {e}")


# Edge Cases


class TestSimulationEdgeCases:
    """Tests for edge cases in simulation API."""

    def test_run_simulation_with_zero_num_simulations(
        self, mock_scenario_orm, mock_simulation_result, mock_pydantic_scenario
    ):
        """Test behavior when num_simulations is set to minimum."""
        scenario_id = mock_scenario_orm.id

        with patch("retire.api.simulations.ScenarioRepository") as MockScenarioRepo, \
             patch("retire.api.simulations.SimulationResultRepository") as MockResultRepo, \
             patch("retire.api.simulations.Simulator") as MockSimulator:

            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
            mock_scenario_repo.orm_to_pydantic = MagicMock(return_value=mock_pydantic_scenario)
            MockScenarioRepo.return_value = mock_scenario_repo

            mock_result_repo = AsyncMock()
            MockResultRepo.return_value = mock_result_repo

            mock_simulation_result.num_simulations = 1
            mock_simulator_instance = MagicMock()
            mock_simulator_instance.run.return_value = mock_simulation_result
            MockSimulator.return_value = mock_simulator_instance

            response = client.post(
                f"/api/v1/simulations/{scenario_id}/run",
                json={"num_simulations": 1}
            )

            assert response.status_code == 200

    def test_run_simulation_with_large_num_simulations(
        self, mock_scenario_orm, mock_simulation_result, mock_pydantic_scenario
    ):
        """Test behavior when num_simulations is very large."""
        scenario_id = mock_scenario_orm.id

        with patch("retire.api.simulations.ScenarioRepository") as MockScenarioRepo, \
             patch("retire.api.simulations.SimulationResultRepository") as MockResultRepo, \
             patch("retire.api.simulations.Simulator") as MockSimulator:

            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
            mock_scenario_repo.orm_to_pydantic = MagicMock(return_value=mock_pydantic_scenario)
            MockScenarioRepo.return_value = mock_scenario_repo

            mock_result_repo = AsyncMock()
            MockResultRepo.return_value = mock_result_repo

            mock_simulation_result.num_simulations = 10000
            mock_simulator_instance = MagicMock()
            mock_simulator_instance.run.return_value = mock_simulation_result
            MockSimulator.return_value = mock_simulator_instance

            response = client.post(
                f"/api/v1/simulations/{scenario_id}/run",
                json={"num_simulations": 10000}
            )

            assert response.status_code == 200

    def test_simulation_with_zero_balances(
        self, mock_scenario_orm, mock_simulation_result, mock_pydantic_scenario
    ):
        """Test simulation with result showing zero balances."""
        scenario_id = mock_scenario_orm.id

        with patch("retire.api.simulations.ScenarioRepository") as MockScenarioRepo, \
             patch("retire.api.simulations.SimulationResultRepository") as MockResultRepo, \
             patch("retire.api.simulations.Simulator") as MockSimulator:

            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
            mock_scenario_repo.orm_to_pydantic = MagicMock(return_value=mock_pydantic_scenario)
            MockScenarioRepo.return_value = mock_scenario_repo

            mock_result_repo = AsyncMock()
            MockResultRepo.return_value = mock_result_repo

            mock_simulation_result.median_final_balance = 0
            mock_simulation_result.percentile_5_balance = 0
            mock_simulation_result.percentile_95_balance = 0
            mock_simulator_instance = MagicMock()
            mock_simulator_instance.run.return_value = mock_simulation_result
            MockSimulator.return_value = mock_simulator_instance

            response = client.post(f"/api/v1/simulations/{scenario_id}/run")

            assert response.status_code == 200
            data = response.json()
            assert data["median_final_balance"] == 0

    def test_simulation_with_100_percent_success_rate(
        self, mock_scenario_orm, mock_simulation_result, mock_pydantic_scenario
    ):
        """Test simulation with 100% success rate."""
        scenario_id = mock_scenario_orm.id

        with patch("retire.api.simulations.ScenarioRepository") as MockScenarioRepo, \
             patch("retire.api.simulations.SimulationResultRepository") as MockResultRepo, \
             patch("retire.api.simulations.Simulator") as MockSimulator:

            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
            mock_scenario_repo.orm_to_pydantic = MagicMock(return_value=mock_pydantic_scenario)
            MockScenarioRepo.return_value = mock_scenario_repo

            mock_result_repo = AsyncMock()
            MockResultRepo.return_value = mock_result_repo

            mock_simulation_result.success_rate = 1.0
            mock_simulator_instance = MagicMock()
            mock_simulator_instance.run.return_value = mock_simulation_result
            MockSimulator.return_value = mock_simulator_instance

            response = client.post(f"/api/v1/simulations/{scenario_id}/run")

            assert response.status_code == 200
            data = response.json()
            assert data["success_rate"] == 1.0

    def test_simulation_with_zero_percent_success_rate(
        self, mock_scenario_orm, mock_simulation_result, mock_pydantic_scenario
    ):
        """Test simulation with 0% success rate."""
        scenario_id = mock_scenario_orm.id

        with patch("retire.api.simulations.ScenarioRepository") as MockScenarioRepo, \
             patch("retire.api.simulations.SimulationResultRepository") as MockResultRepo, \
             patch("retire.api.simulations.Simulator") as MockSimulator:

            mock_scenario_repo = AsyncMock()
            mock_scenario_repo.get_by_id.return_value = mock_scenario_orm
            mock_scenario_repo.orm_to_pydantic = MagicMock(return_value=mock_pydantic_scenario)
            MockScenarioRepo.return_value = mock_scenario_repo

            mock_result_repo = AsyncMock()
            MockResultRepo.return_value = mock_result_repo

            mock_simulation_result.success_rate = 0.0
            mock_simulator_instance = MagicMock()
            mock_simulator_instance.run.return_value = mock_simulation_result
            MockSimulator.return_value = mock_simulator_instance

            response = client.post(f"/api/v1/simulations/{scenario_id}/run")

            assert response.status_code == 200
            data = response.json()
            assert data["success_rate"] == 0.0
