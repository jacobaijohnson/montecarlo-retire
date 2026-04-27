"""Tests for the job-queue feature (Phase 4.4).

Refs: Architecture review C4, R5; Backend review §High Auth/API; Plan Phase 4.4

Coverage:
  1. test_enqueue_returns_202_and_job_id         — POST /simulations/{id}/run → 202 + job_id
  2. test_get_job_status_owner_scoped             — GET /jobs/{id} 404 for different user
  3. test_worker_processes_simulation_end_to_end  — real PG, real worker, result row exists
  4. test_recover_interrupted_jobs_re_queues      — stuck running → pending
  5. test_listen_notify_streams_progress          — 5 notifies → SSE client receives all 5

Tests 2-5 require PostgreSQL and are gated by @requires_postgres.
"""

from __future__ import annotations

import asyncio
import json
import os
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio

# ---------------------------------------------------------------------------
# Env setup (before app imports)
# ---------------------------------------------------------------------------
os.environ.setdefault("RETIRE_ENV", "testing")
os.environ.setdefault("RETIRE_AUTH_MODE", "optional")
os.environ.setdefault(
    "RETIRE_AUTH_SECRET_KEY", "test-secret-key-for-testing-only-32chars!"
)
os.environ.setdefault(
    "RETIRE_DATABASE_URL",
    "postgresql+asyncpg://retire:test_password@localhost:5432/retire_test",
)

from fastapi.testclient import TestClient  # noqa: E402
from httpx import AsyncClient  # noqa: E402
from sqlalchemy.ext.asyncio import (  # noqa: E402
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from retire.adapters.outbound.postgres.models import Base  # noqa: E402
from retire.main import app  # noqa: E402

# ---------------------------------------------------------------------------
# @requires_postgres skip marker (matches conftest_auth.py convention)
# ---------------------------------------------------------------------------

requires_postgres = pytest.mark.skipif(
    os.environ.get("RUN_DB_TESTS", "").lower() not in ("true", "1", "yes"),
    reason=(
        "PostgreSQL required. Set RUN_DB_TESTS=true and start docker-compose up -d postgres"
    ),
)


# ---------------------------------------------------------------------------
# Helper: build a minimal JWT for a given user_id
# ---------------------------------------------------------------------------


def _make_token(user_id: str, email: str = "test@example.com") -> str:
    import jwt  # PyJWT
    from datetime import datetime, timezone, timedelta

    secret = os.environ["RETIRE_AUTH_SECRET_KEY"]
    payload = {
        "sub": user_id,
        "email": email,
        "role": "user",
        "type": "access",
        "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


# ===========================================================================
# TEST 1 — POST /simulations/{id}/run returns 202 + job_id  (no real PG needed)
# ===========================================================================


class _FakeMockUserORM:
    """Minimal UserORM-like object sufficient for `require_auth()` to build a User."""

    def __init__(self, uid: str, email: str):
        self.id = uid
        self.email = email
        self.display_name = "Unit Test User"
        self.role = "user"
        self.provider = "local"
        self.is_active = True
        self.is_verified = True
        self.created_at = datetime.now(timezone.utc)


def _mock_db_session() -> AsyncMock:
    """Return an AsyncSession mock that doesn't touch any DB."""
    s = AsyncMock(spec=AsyncSession)
    s.flush = AsyncMock()
    s.commit = AsyncMock()
    s.rollback = AsyncMock()
    s.refresh = AsyncMock()
    s.execute = AsyncMock(
        return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=None))
    )
    s.add = MagicMock()
    return s


def test_enqueue_returns_202_and_job_id():
    """POST /api/v1/simulations/{id}/run should enqueue a job and return 202."""
    user_id = "user-unit-test-" + uuid.uuid4().hex[:8]
    scenario_id = "scen-unit-" + uuid.uuid4().hex[:8]
    token = _make_token(user_id)

    mock_scenario = MagicMock()
    mock_scenario.id = scenario_id

    # Override get_db to avoid real DB connections
    from retire.adapters.outbound.postgres.engine import get_db

    async def _mock_get_db():
        yield _mock_db_session()

    app.dependency_overrides[get_db] = _mock_get_db

    try:
        with (
            patch(
                "retire.adapters.inbound.http.simulations.ScenarioRepository.get_by_id",
                new_callable=AsyncMock,
                return_value=mock_scenario,
            ),
            patch(
                "retire.adapters.inbound.http.simulations.enqueue_job",
                new_callable=AsyncMock,
                return_value="fake-job-id-1234",
            ) as mock_enqueue,
            patch(
                "retire.auth.service.AuthService.get_user_by_id",
                new_callable=AsyncMock,
                return_value=_FakeMockUserORM(user_id, "test@example.com"),
            ),
        ):
            client = TestClient(app, raise_server_exceptions=True)
            resp = client.post(
                f"/api/v1/simulations/{scenario_id}/run",
                headers={"Authorization": f"Bearer {token}"},
            )
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert resp.status_code == 202, resp.text
    body = resp.json()
    assert "job_id" in body
    assert body["job_id"] == "fake-job-id-1234"
    assert "status_url" in body
    assert "stream_url" in body
    mock_enqueue.assert_awaited_once()


# ===========================================================================
# PG fixtures (scope=function — fresh DB per test)
# ===========================================================================


@pytest.fixture(scope="module")
def event_loop():
    import asyncio

    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def pg_engine():
    """PostgreSQL engine with all tables created."""
    db_url = os.environ["RETIRE_DATABASE_URL"]
    engine = create_async_engine(db_url, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def pg_session_factory(pg_engine):
    """Return a session factory backed by the test PG engine."""
    return async_sessionmaker(pg_engine, class_=AsyncSession, expire_on_commit=False)


@pytest_asyncio.fixture(scope="function")
async def pg_session(pg_session_factory):
    """Single session for simple read/write tests."""
    async with pg_session_factory() as session:
        yield session
        await session.rollback()


# ===========================================================================
# TEST 2 — GET /jobs/{id} is owner-scoped (other user gets 404)
# ===========================================================================


@requires_postgres
@pytest.mark.asyncio
async def test_get_job_status_owner_scoped(pg_session_factory):
    """A job owned by user A must return 404 when queried by user B."""
    from retire.adapters.outbound.postgres.jobs import enqueue_job

    user_a = "user-owner-" + uuid.uuid4().hex[:8]
    user_b = "user-other-" + uuid.uuid4().hex[:8]

    async with pg_session_factory() as session:
        job_id = await enqueue_job(
            session,
            kind="monte_carlo_simulation",
            payload={"scenario_id": "scen-123", "num_simulations": 10},
            user_id=user_a,
        )
        await session.commit()

    token_a = _make_token(user_a, "usera@test.com")
    token_b = _make_token(user_b, "userb@test.com")

    # Wire the test PG engine into the app's get_db dependency
    from retire.adapters.outbound.postgres.engine import get_db

    async with pg_session_factory() as session:
        app.dependency_overrides[get_db] = lambda: _override_get_db(pg_session_factory)

    try:
        async with AsyncClient(app=app, base_url="http://test") as client:
            # Owner can see the job
            resp_a = await client.get(
                f"/api/v1/jobs/{job_id}",
                headers={"Authorization": f"Bearer {token_a}"},
            )
            # Other user gets 404
            resp_b = await client.get(
                f"/api/v1/jobs/{job_id}",
                headers={"Authorization": f"Bearer {token_b}"},
            )
    finally:
        app.dependency_overrides.clear()

    assert resp_a.status_code == 200, resp_a.text
    assert resp_a.json()["job_id"] == job_id
    assert resp_b.status_code == 404


async def _override_get_db(session_factory):
    """Context-manager-style dependency override for get_db."""
    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        else:
            await session.commit()


# ===========================================================================
# TEST 3 — Worker processes a simulation end-to-end (real PG, real worker)
# ===========================================================================


@requires_postgres
@pytest.mark.asyncio
async def test_worker_processes_simulation_end_to_end(pg_session_factory, pg_engine):
    """Enqueue a real MC job, run the worker, verify result is stored."""
    from retire.adapters.outbound.postgres.jobs import enqueue_job, JobORM, JobStatus
    from retire.adapters.outbound.postgres.models import ScenarioORM, AccountORM

    user_id = "worker-test-user-" + uuid.uuid4().hex[:8]
    scenario_id = str(uuid.uuid4())

    # Create a minimal scenario in the DB
    async with pg_session_factory() as session:
        scenario = ScenarioORM(
            id=scenario_id,
            owner_id=None,
            name="Worker Test Scenario",
            description="",
            primary_person={
                "name": "Test Person",
                "birth_date": "1970-01-01",
                "retirement_age": 65,
                "life_expectancy": 85,
                "ss_claiming_age": 67,
                "estimated_ss_benefit": 2000.0,
                "state_of_residence": "CA",
                "earnings_history": [],
            },
            expected_return=0.07,
            return_std_dev=0.15,
            inflation_rate=0.03,
            withdrawal_strategy="fixed_percentage",
            withdrawal_rate=0.04,
            annual_expenses=60000.0,
            filing_status="single",
            include_state_tax=False,
            return_model="monte_carlo",
        )
        session.add(scenario)
        await session.flush()
        account = AccountORM(
            id=str(uuid.uuid4()),
            scenario_id=scenario_id,
            name="401k",
            account_type="traditional_401k",
            owner="primary",
            balance=500000.0,
            annual_contribution=10000.0,
            employer_match_percent=0.0,
            employer_match_limit=0.0,
        )
        session.add(account)
        await session.commit()

    # Enqueue a small simulation job
    async with pg_session_factory() as session:
        job_id = await enqueue_job(
            session,
            kind="monte_carlo_simulation",
            payload={
                "scenario_id": scenario_id,
                "num_simulations": 50,
                "random_seed": 42,
            },
            user_id=user_id,
        )
        await session.commit()

    # Run the worker for one iteration (max_jobs=1)
    from retire.workers.simulation_worker import _process_one_job

    processed = await _process_one_job(pg_session_factory, "test-worker")
    assert processed is True

    # Verify the job is now completed
    from sqlalchemy import select

    async with pg_session_factory() as session:
        result = await session.execute(select(JobORM).where(JobORM.id == job_id))
        job = result.scalar_one()
    assert job.status == JobStatus.COMPLETED.value
    assert job.result is not None
    assert "success_rate" in job.result


# ===========================================================================
# TEST 4 — recover_interrupted_jobs re-queues stuck running jobs
# ===========================================================================


@requires_postgres
@pytest.mark.asyncio
async def test_recover_interrupted_jobs_re_queues(pg_session_factory):
    """Jobs stuck in 'running' with stale heartbeat should become 'pending'."""
    from sqlalchemy import select
    from retire.adapters.outbound.postgres.jobs import enqueue_job, JobORM, JobStatus, recover_interrupted_jobs

    user_id = "recovery-user-" + uuid.uuid4().hex[:8]

    async with pg_session_factory() as session:
        job_id = await enqueue_job(
            session,
            kind="monte_carlo_simulation",
            payload={"scenario_id": "scen-recovery", "num_simulations": 10},
            user_id=user_id,
        )
        # Force the job into a stale running state
        job = await session.get(JobORM, job_id)
        job.status = JobStatus.RUNNING.value
        job.started_at = datetime.now(timezone.utc) - timedelta(minutes=10)
        job.last_heartbeat = datetime.now(timezone.utc) - timedelta(minutes=10)
        await session.commit()

    # Run recovery
    recovered = await recover_interrupted_jobs(pg_session_factory)
    assert recovered >= 1

    # Verify the job is now pending
    async with pg_session_factory() as session:
        result = await session.execute(select(JobORM).where(JobORM.id == job_id))
        job = result.scalar_one()
    assert job.status == JobStatus.PENDING.value
    assert job.worker_id is None


# ===========================================================================
# TEST 5 — LISTEN/NOTIFY: 5 notifies → SSE receives all 5
# ===========================================================================


@requires_postgres
@pytest.mark.asyncio
async def test_listen_notify_streams_progress(pg_session_factory):
    """A job emitting 5 pg_notify updates should be received by the SSE stream."""
    from retire.adapters.outbound.postgres.jobs import enqueue_job, update_progress

    user_id = "sse-user-" + uuid.uuid4().hex[:8]

    async with pg_session_factory() as session:
        job_id = await enqueue_job(
            session,
            kind="monte_carlo_simulation",
            payload={"scenario_id": "scen-sse", "num_simulations": 10},
            user_id=user_id,
        )
        await session.commit()

    db_url = os.environ["RETIRE_DATABASE_URL"]
    received: list[dict] = []

    from retire.adapters.inbound.http.jobs import _stream_via_listen_notify

    async def _emit_progress():
        """Emit 5 progress notifies after a short delay."""
        await asyncio.sleep(0.2)
        for pct in [20.0, 40.0, 60.0, 80.0, 100.0]:
            async with pg_session_factory() as session:
                await update_progress(session, job_id, pct)
                await session.commit()
            await asyncio.sleep(0.05)

    async def _collect_sse():
        async for chunk in _stream_via_listen_notify(job_id, db_url):
            if chunk.startswith("event: progress"):
                # next line has the data
                pass
            if '"pct"' in chunk:
                try:
                    # Extract JSON from SSE "data: {...}" line
                    data_line = [
                        line for line in chunk.split("\n") if line.startswith("data:")
                    ][0]
                    received.append(json.loads(data_line[len("data:") :].strip()))
                except Exception:
                    pass
            if len(received) >= 5:
                break

    emitter = asyncio.create_task(_emit_progress())
    collector = asyncio.create_task(_collect_sse())

    try:
        await asyncio.wait_for(asyncio.gather(emitter, collector), timeout=15.0)
    except asyncio.TimeoutError:
        pass
    finally:
        emitter.cancel()
        collector.cancel()

    assert (
        len(received) == 5
    ), f"Expected 5 progress events, got {len(received)}: {received}"
    pcts = [r["pct"] for r in received]
    assert pcts == [20.0, 40.0, 60.0, 80.0, 100.0]
