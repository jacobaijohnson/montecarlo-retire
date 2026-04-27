"""Behavioral tests for /api/v1/compare endpoints.

Phase 8.2b — coverage gap fill (API module).

Refs: Backend review §Coverage gaps; Plan Phase 8.2b
"""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from httpx import ASGITransport

pytestmark = pytest.mark.asyncio

from retire.config import settings, AuthMode
from retire.adapters.outbound.postgres.engine import get_db
from retire.main import app

BASE_URL = "http://test"


# ── Fixtures ─────────────────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _local_auth_mode(monkeypatch):
    """Run all tests in LOCAL auth mode so require_auth() bypasses token checks."""
    monkeypatch.setattr(settings, "auth_mode", AuthMode.LOCAL)


@pytest.fixture(autouse=True)
def _disable_rate_limit(monkeypatch):
    """Disable rate limiting so it doesn't interfere with comparison tests."""
    monkeypatch.setattr(settings, "rate_limit_enabled", False)


@pytest.fixture(autouse=True)
def _override_get_db():
    """Inject a mock DB session so endpoints don't need a real database."""

    async def _mock_get_db():
        session = AsyncMock()
        yield session

    app.dependency_overrides[get_db] = _mock_get_db
    yield
    app.dependency_overrides.pop(get_db, None)


# ── Helpers ───────────────────────────────────────────────────────────────────


def _scenario(sid: str, name: str = "Scenario") -> MagicMock:
    s = MagicMock()
    s.id = sid
    s.name = name
    s.accounts = []
    s.withdrawal_rate = 0.04
    s.expected_return = 0.07
    return s


def _result(
    success_rate: float = 0.85,
    median: float = 1_000_000.0,
) -> MagicMock:
    r = MagicMock()
    r.success_rate = success_rate
    r.median_final_balance = median
    r.percentile_5_balance = 200_000.0
    r.percentile_95_balance = 2_500_000.0
    r.detailed_results = {"average_withdrawal": 50_000.0, "average_tax_rate": 0.18}
    return r


# ── GET /api/v1/compare/ ──────────────────────────────────────────────────────


class TestCompareTwoScenarios:
    """Tests for GET /api/v1/compare/ (side-by-side comparison)."""

    async def test_compare_two_scenarios_returns_metrics(self):
        """POST two valid scenario IDs → 200 with a metrics dict per scenario."""
        sid1, sid2 = str(uuid.uuid4()), str(uuid.uuid4())
        scenario_map = {sid1: _scenario(sid1, "A"), sid2: _scenario(sid2, "B")}

        with (
            patch("retire.adapters.inbound.http.comparisons.ScenarioRepository") as MockSR,
            patch("retire.adapters.inbound.http.comparisons.SimulationResultRepository") as MockRR,
        ):
            repo_s = AsyncMock()
            repo_s.get_by_id.side_effect = lambda sid, **kw: scenario_map.get(sid)
            MockSR.return_value = repo_s

            repo_r = AsyncMock()
            repo_r.get_latest.return_value = _result()
            MockRR.return_value = repo_r

            async with httpx.AsyncClient(
                transport=ASGITransport(app=app), base_url=BASE_URL
            ) as client:
                resp = await client.get(
                    "/api/v1/compare/",
                    params=[("scenario_ids", sid1), ("scenario_ids", sid2)],
                )

        assert resp.status_code == 200
        data = resp.json()
        assert "scenarios" in data
        assert len(data["scenarios"]) == 2
        for s in data["scenarios"]:
            assert "success_rate" in s
            assert "median_final_balance" in s
            assert "percentile_5_balance" in s
            assert "percentile_95_balance" in s

    async def test_compare_includes_winner_per_metric(self):
        """Response contains per-metric values that reveal a winner per metric."""
        sid1, sid2 = str(uuid.uuid4()), str(uuid.uuid4())
        scenario_map = {
            sid1: _scenario(sid1, "Conservative"),
            sid2: _scenario(sid2, "Aggressive"),
        }

        with (
            patch("retire.adapters.inbound.http.comparisons.ScenarioRepository") as MockSR,
            patch("retire.adapters.inbound.http.comparisons.SimulationResultRepository") as MockRR,
        ):
            repo_s = AsyncMock()
            repo_s.get_by_id.side_effect = lambda sid, **kw: scenario_map.get(sid)
            MockSR.return_value = repo_s

            # sid1 wins on success_rate; sid2 wins on median_final_balance
            result_map = {
                sid1: _result(success_rate=0.92, median=900_000.0),
                sid2: _result(success_rate=0.75, median=1_500_000.0),
            }
            repo_r = AsyncMock()
            repo_r.get_latest.side_effect = lambda sid, **kw: result_map.get(sid)
            MockRR.return_value = repo_r

            async with httpx.AsyncClient(
                transport=ASGITransport(app=app), base_url=BASE_URL
            ) as client:
                resp = await client.get(
                    "/api/v1/compare/",
                    params=[("scenario_ids", sid1), ("scenario_ids", sid2)],
                )

        assert resp.status_code == 200
        by_id = {s["id"]: s for s in resp.json()["scenarios"]}
        # Confirm each metric can be ranked to find a winner
        assert by_id[sid1]["success_rate"] > by_id[sid2]["success_rate"]
        assert by_id[sid2]["median_final_balance"] > by_id[sid1]["median_final_balance"]

    async def test_compare_owner_scoped(self):
        """User A cannot compare User B's scenario — repository returns 404."""
        user_a_sid = str(uuid.uuid4())
        user_b_sid = str(uuid.uuid4())  # owned by another user — invisible

        with (
            patch("retire.adapters.inbound.http.comparisons.ScenarioRepository") as MockSR,
            patch("retire.adapters.inbound.http.comparisons.SimulationResultRepository"),
        ):
            repo_s = AsyncMock()
            # Owner-scoped get_by_id returns None for user B's scenario
            repo_s.get_by_id.side_effect = (
                lambda sid, **kw: _scenario(user_a_sid) if sid == user_a_sid else None
            )
            MockSR.return_value = repo_s

            async with httpx.AsyncClient(
                transport=ASGITransport(app=app), base_url=BASE_URL
            ) as client:
                # user_b_sid listed first → 404 fires before any get_latest call
                resp = await client.get(
                    "/api/v1/compare/",
                    params=[("scenario_ids", user_b_sid), ("scenario_ids", user_a_sid)],
                )

        assert resp.status_code == 404
        assert "not found" in resp.json()["detail"].lower()

    async def test_compare_handles_simulation_failures_gracefully(self):
        """When a scenario has no simulation result, the endpoint returns 404."""
        sid1, sid2 = str(uuid.uuid4()), str(uuid.uuid4())

        with (
            patch("retire.adapters.inbound.http.comparisons.ScenarioRepository") as MockSR,
            patch("retire.adapters.inbound.http.comparisons.SimulationResultRepository") as MockRR,
        ):
            repo_s = AsyncMock()
            repo_s.get_by_id.return_value = _scenario(sid1)
            MockSR.return_value = repo_s

            repo_r = AsyncMock()
            repo_r.get_latest.return_value = None  # simulation not yet run / failed
            MockRR.return_value = repo_r

            async with httpx.AsyncClient(
                transport=ASGITransport(app=app), base_url=BASE_URL
            ) as client:
                resp = await client.get(
                    "/api/v1/compare/",
                    params=[("scenario_ids", sid1), ("scenario_ids", sid2)],
                )

        assert resp.status_code == 404
        assert "No simulation results" in resp.json()["detail"]


# ── GET /api/v1/compare/metrics ───────────────────────────────────────────────


class TestCompareMetrics:
    """Tests for GET /api/v1/compare/metrics."""

    async def test_compare_metrics_owner_scoped(self):
        """Inaccessible scenarios are silently excluded from the metrics table."""
        user_b_sid = str(uuid.uuid4())

        with (
            patch("retire.adapters.inbound.http.comparisons.ScenarioRepository") as MockSR,
            patch("retire.adapters.inbound.http.comparisons.SimulationResultRepository"),
        ):
            repo_s = AsyncMock()
            # Owner-scoped: another user's scenario is invisible
            repo_s.get_by_id.return_value = None
            MockSR.return_value = repo_s

            async with httpx.AsyncClient(
                transport=ASGITransport(app=app), base_url=BASE_URL
            ) as client:
                resp = await client.get(
                    "/api/v1/compare/metrics",
                    params=[("scenario_ids", user_b_sid)],
                )

        # metrics endpoint skips missing scenarios rather than 404ing
        assert resp.status_code == 200
        assert resp.json()["metrics"] == []


# ── POST /api/v1/compare/batch-run ───────────────────────────────────────────


class TestBatchRunScenarios:
    """Tests for POST /api/v1/compare/batch-run."""

    async def test_batch_run_scenarios_owner_scoped(self):
        """Batch run returns 404 when a scenario ID doesn't belong to the caller."""
        user_b_sid = str(uuid.uuid4())

        with patch("retire.adapters.inbound.http.comparisons.ScenarioRepository") as MockSR:
            repo_s = AsyncMock()
            repo_s.get_by_id.return_value = None  # not found / wrong owner
            MockSR.return_value = repo_s

            async with httpx.AsyncClient(
                transport=ASGITransport(app=app), base_url=BASE_URL
            ) as client:
                resp = await client.post(
                    "/api/v1/compare/batch-run",
                    json={"scenario_ids": [user_b_sid], "num_simulations": 10},
                )

        assert resp.status_code == 404
        assert "not found" in resp.json()["detail"].lower()
