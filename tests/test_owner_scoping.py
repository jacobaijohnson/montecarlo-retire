"""Security tests: cross-user scenario access denial (Phase 2.1).

All tests use LOCAL auth mode so the TestClient has a known user
(id="local-user") without needing real JWT tokens.  Cross-user isolation
is tested by having the mocked repository return None for the caller's
user_id — exactly what the real repo does when owner_id mismatches.

NOTE: These tests require a clean venv pointing only to this worktree's
source (no other retire editable installs on sys.path).  If the mock
assertions fail, run `uv venv .venv && uv sync --all-extras` first.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from retire.config import AuthMode, settings
from retire.main import app

# The ID assigned to every TestClient request when auth_mode == LOCAL.
LOCAL_USER_ID = "local-user"

SCENARIO_ID = str(uuid.uuid4())


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_scenario_orm(scenario_id: str = SCENARIO_ID) -> MagicMock:
    """Minimal ScenarioORM mock that satisfies the API response serialisers."""
    mock = MagicMock()
    mock.id = scenario_id
    mock.name = "User A Scenario"
    mock.description = "Belongs to user A"
    mock.created_at = datetime(2024, 1, 1, 0, 0, 0)
    mock.updated_at = datetime(2024, 1, 1, 0, 0, 0)
    mock.accounts = []
    mock.primary_person = {
        "name": "Alice",
        "birth_date": "1975-01-01",
        "retirement_age": 65,
        "life_expectancy": 90,
        "ss_claiming_age": 67,
        "estimated_ss_benefit": None,
        "state_of_residence": "CA",
    }
    mock.spouse_person = None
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


class LocalAuthMode:
    """Context manager that temporarily switches auth to LOCAL mode."""

    def __enter__(self):
        self._orig = settings.auth_mode
        object.__setattr__(settings, "auth_mode", AuthMode.LOCAL)
        return self

    def __exit__(self, *_):
        object.__setattr__(settings, "auth_mode", self._orig)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestCrossUserDenial:
    """User A cannot access User B's scenarios."""

    def test_user_a_cannot_read_user_b_scenario(self):
        """GET /{scenario_id} returns 404 when the scenario belongs to a different user."""
        with LocalAuthMode():
            # Repository returns None for LOCAL_USER_ID → scenario owned by someone else.
            with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
                mock_repo = AsyncMock()
                mock_repo.get_by_id.return_value = None
                MockRepo.return_value = mock_repo

                client = TestClient(app, raise_server_exceptions=False)
                response = client.get(f"/api/v1/scenarios/{SCENARIO_ID}")

                # Must NOT leak 403 — that would reveal the scenario exists.
                assert response.status_code == 404, (
                    f"Expected 404 for foreign scenario, got {response.status_code}: {response.text}"
                )
                assert response.status_code != 403

                # Verify the repo was called with the caller's user_id, not bypassed.
                mock_repo.get_by_id.assert_called_once()
                call_kwargs = mock_repo.get_by_id.call_args
                assert call_kwargs.kwargs.get("user_id") == LOCAL_USER_ID, (
                    f"get_by_id not called with user_id={LOCAL_USER_ID!r}; call={call_kwargs}"
                )

    def test_user_a_cannot_delete_user_b_scenario(self):
        """DELETE /{scenario_id} returns 404 when the scenario belongs to a different user."""
        with LocalAuthMode():
            with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
                mock_repo = AsyncMock()
                # delete() returns False when the scenario isn't found for this user.
                mock_repo.delete.return_value = False
                MockRepo.return_value = mock_repo

                client = TestClient(app, raise_server_exceptions=False)
                response = client.delete(f"/api/v1/scenarios/{SCENARIO_ID}")

                assert response.status_code == 404, (
                    f"Expected 404 for foreign scenario delete, got {response.status_code}"
                )

    def test_user_a_list_returns_only_user_a_scenarios(self):
        """GET / forwards user_id= to the repository so results are always owner-scoped."""
        user_a_scenario = _make_scenario_orm()

        with LocalAuthMode():
            with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
                mock_repo = AsyncMock()
                mock_repo.get_all.return_value = [user_a_scenario]
                MockRepo.return_value = mock_repo

                client = TestClient(app, raise_server_exceptions=False)
                response = client.get("/api/v1/scenarios/")

                assert response.status_code == 200
                data = response.json()
                assert len(data) == 1
                assert data[0]["id"] == SCENARIO_ID

                # Critical: verify the repo was called with the caller's user_id.
                mock_repo.get_all.assert_called_once()
                call_kwargs = mock_repo.get_all.call_args
                assert call_kwargs.kwargs.get("user_id") == LOCAL_USER_ID, (
                    f"get_all not called with user_id={LOCAL_USER_ID!r}; kwargs={call_kwargs.kwargs}"
                )

    def test_clone_re_owners_to_caller(self):
        """POST /{scenario_id}/clone creates a scenario owned by the caller, not the original owner."""
        cloned = _make_scenario_orm(str(uuid.uuid4()))

        with LocalAuthMode():
            with patch("retire.adapters.inbound.http.scenarios.ScenarioRepository") as MockRepo:
                mock_repo = AsyncMock()
                mock_repo.clone.return_value = cloned
                MockRepo.return_value = mock_repo

                client = TestClient(app, raise_server_exceptions=False)
                response = client.post(
                    f"/api/v1/scenarios/{SCENARIO_ID}/clone",
                    json={"new_name": "My Clone"},
                )

                assert response.status_code == 200

                # clone() must have been called with user_id= so the copy is re-owned.
                mock_repo.clone.assert_called_once()
                call_kwargs = mock_repo.clone.call_args
                assert call_kwargs.kwargs.get("user_id") == LOCAL_USER_ID, (
                    f"clone() not called with user_id={LOCAL_USER_ID!r}; kwargs={call_kwargs.kwargs}"
                )

    def test_simulation_run_404s_for_other_users_scenario(self):
        """POST /{scenario_id}/run returns 404 when caller does not own the scenario."""
        with LocalAuthMode():
            with patch("retire.adapters.inbound.http.simulations.ScenarioRepository") as MockRepo:
                mock_repo = AsyncMock()
                # Simulate the repo returning None because the caller doesn't own it.
                mock_repo.get_by_id.return_value = None
                MockRepo.return_value = mock_repo

                client = TestClient(app, raise_server_exceptions=False)
                response = client.post(
                    f"/api/v1/scenarios/{SCENARIO_ID}/run",
                    json={},
                )

                assert response.status_code == 404, (
                    f"Expected 404 for simulation on foreign scenario, got {response.status_code}"
                )
                assert response.status_code != 403
