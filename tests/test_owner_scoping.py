"""Security tests: per-user data isolation (IDOR prevention).

Test strategy:
- Run with RETIRE_AUTH_MODE=local, which makes require_auth() return the
  "local-user" mock (id="local-user") without needing real JWTs.
- Mock ScenarioRepository so we can control what the scoped queries return,
  and inspect that user_id= is passed in every call.
- Simulate "wrong owner" by having the repo return None — the API must
  respond with HTTP 404 (not 403) to avoid leaking existence information.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

# Set LOCAL auth mode BEFORE importing the app so that require_auth()
# returns a predictable mock user for every request.
os.environ.setdefault("RETIRE_AUTH_SECRET_KEY", "test-secret-key-for-testing-only-32chars!")
os.environ["RETIRE_AUTH_MODE"] = "local"

import pytest
from fastapi.testclient import TestClient


LOCAL_USER_ID = "local-user"  # The ID returned by LOCAL-mode auth


def _make_scenario_orm(scenario_id: str, owner_id: str) -> MagicMock:
    """Build a minimal mock ScenarioORM."""
    mock = MagicMock()
    mock.id = scenario_id
    mock.owner_id = owner_id
    mock.name = f"Scenario {scenario_id}"
    mock.description = "test"
    mock.created_at = datetime(2024, 1, 1)
    mock.updated_at = datetime(2024, 1, 1)
    mock.primary_person = {
        "name": "Test Person",
        "birth_date": "1980-01-01",
        "retirement_age": 65,
        "life_expectancy": 90,
        "ss_claiming_age": 67,
        "estimated_ss_benefit": 2000.0,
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


_SCENARIO_PAYLOAD = {
    "name": "Test Retirement",
    "description": "",
    "primary": {
        "name": "Alice",
        "birth_date": "1980-06-01",
        "retirement_age": 65,
        "life_expectancy": 90,
        "ss_claiming_age": 67,
        "estimated_ss_benefit": 2500.0,
        "state_of_residence": "CA",
    },
    "accounts": [],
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


@pytest.fixture(scope="module")
def client():
    from retire.main import app
    return TestClient(app, raise_server_exceptions=True)


class TestCrossUserScenarioAccess:
    """User A must never be able to access scenarios owned by User B.

    With LOCAL auth mode every request is "User A" (local-user).
    We simulate "wrong owner" by making the repo return None —
    as if the WHERE owner_id = :user_id clause filtered the row out.
    """

    def test_user_a_cannot_read_user_b_scenario(self, client):
        """GET /{scenario_id} returns 404 when repo returns None (wrong owner)."""
        scenario_id = str(uuid.uuid4())

        with patch("retire.api.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            # Repo returns None — simulates owner_id filter excluding the row
            mock_repo.get_by_id = AsyncMock(return_value=None)
            MockRepo.return_value = mock_repo

            response = client.get(f"/api/v1/scenarios/{scenario_id}")

        assert response.status_code == 404, (
            f"Expected 404 when repo returns None (wrong owner), "
            f"got {response.status_code}: {response.text}"
        )
        # Verify user_id was passed to get_by_id
        call_kwargs = mock_repo.get_by_id.call_args
        assert call_kwargs is not None
        kwargs = call_kwargs.kwargs if call_kwargs.kwargs else {}
        assert kwargs.get("user_id") == LOCAL_USER_ID, (
            f"get_by_id must receive user_id={LOCAL_USER_ID!r}, got {kwargs}"
        )

    def test_user_a_cannot_delete_user_b_scenario(self, client):
        """DELETE /{scenario_id} returns 404 when repo returns False (wrong owner)."""
        scenario_id = str(uuid.uuid4())

        with patch("retire.api.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            # delete returns False when get_by_id (scoped) returned None
            mock_repo.delete = AsyncMock(return_value=False)
            MockRepo.return_value = mock_repo

            response = client.delete(f"/api/v1/scenarios/{scenario_id}")

        assert response.status_code == 404, (
            f"Expected 404 when delete returns False (wrong owner), "
            f"got {response.status_code}: {response.text}"
        )
        # Verify user_id was passed to delete
        call_kwargs = mock_repo.delete.call_args
        assert call_kwargs is not None
        kwargs = call_kwargs.kwargs if call_kwargs.kwargs else {}
        assert kwargs.get("user_id") == LOCAL_USER_ID, (
            f"delete must receive user_id={LOCAL_USER_ID!r}, got {kwargs}"
        )

    def test_user_a_list_returns_only_user_a_scenarios(self, client):
        """GET / passes user_id= to repo so only the caller's scenarios are returned."""
        user_a_scenario = _make_scenario_orm(str(uuid.uuid4()), LOCAL_USER_ID)
        user_a_scenario.accounts = []

        with patch("retire.api.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.get_all = AsyncMock(return_value=[user_a_scenario])
            MockRepo.return_value = mock_repo

            response = client.get("/api/v1/scenarios/")

        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1, "Should return exactly one (mocked) scenario"

        # Verify get_all was called with user_id=LOCAL_USER_ID
        call_kwargs = mock_repo.get_all.call_args
        assert call_kwargs is not None
        kwargs = call_kwargs.kwargs if call_kwargs.kwargs else {}
        assert kwargs.get("user_id") == LOCAL_USER_ID, (
            f"get_all must be called with user_id={LOCAL_USER_ID!r}, got {kwargs}"
        )

    def test_clone_re_owners_to_caller(self, client):
        """POST /{scenario_id}/clone passes user_id to repo so clone is re-owned to caller."""
        source_id = str(uuid.uuid4())
        cloned_id = str(uuid.uuid4())

        cloned_orm = _make_scenario_orm(cloned_id, LOCAL_USER_ID)
        cloned_orm.accounts = []

        with patch("retire.api.scenarios.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            mock_repo.clone = AsyncMock(return_value=cloned_orm)
            MockRepo.return_value = mock_repo

            response = client.post(
                f"/api/v1/scenarios/{source_id}/clone",
                json={"new_name": "Cloned Scenario"},
            )

        assert response.status_code == 200, f"Clone failed: {response.text}"

        # Verify clone was called with user_id=LOCAL_USER_ID
        call_kwargs = mock_repo.clone.call_args
        assert call_kwargs is not None
        kwargs = call_kwargs.kwargs if call_kwargs.kwargs else {}
        assert kwargs.get("user_id") == LOCAL_USER_ID, (
            f"clone must be called with user_id={LOCAL_USER_ID!r}, got {kwargs}"
        )

    def test_simulation_run_404s_for_other_users_scenario(self, client):
        """POST /{scenario_id}/run returns 404 when repo returns None (wrong owner)."""
        scenario_id = str(uuid.uuid4())

        with patch("retire.api.simulations.ScenarioRepository") as MockRepo:
            mock_repo = AsyncMock()
            # Scoped query returns None → scenario not found for this user
            mock_repo.get_by_id = AsyncMock(return_value=None)
            MockRepo.return_value = mock_repo

            response = client.post(
                f"/api/v1/simulations/{scenario_id}/run",
                json={"num_simulations": 100},
            )

        assert response.status_code == 404, (
            f"Expected 404 when simulation repo returns None (wrong owner), "
            f"got {response.status_code}: {response.text}"
        )
        # Verify user_id was passed to get_by_id
        call_kwargs = mock_repo.get_by_id.call_args
        assert call_kwargs is not None
        kwargs = call_kwargs.kwargs if call_kwargs.kwargs else {}
        assert kwargs.get("user_id") == LOCAL_USER_ID, (
            f"get_by_id must receive user_id={LOCAL_USER_ID!r}, got {kwargs}"
        )
