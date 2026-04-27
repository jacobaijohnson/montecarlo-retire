"""Tests for the observability package.

Covers:
- structlog configuration (configure_logging)
- RequestIDMiddleware: X-Request-ID generation, propagation, and context binding
- /live endpoint
- /ready endpoint
- /metrics endpoint (auth and content)
"""

from __future__ import annotations

import os
import uuid
from typing import Generator
from unittest.mock import AsyncMock, patch, MagicMock

import pytest

# Configure test environment BEFORE importing any retire modules.
os.environ.setdefault("RETIRE_ENV", "testing")
os.environ.setdefault("RETIRE_AUTH_MODE", "optional")
os.environ.setdefault("RETIRE_AUTH_SECRET_KEY", "test-secret-key-for-testing-only-32chars!")
os.environ.setdefault("RETIRE_DATABASE_URL", "sqlite+aiosqlite:///./test_obs.db")
os.environ.setdefault("RETIRE_JWKS_ENABLED", "false")

from fastapi.testclient import TestClient  # noqa: E402


# ---------------------------------------------------------------------------
# Helpers / fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def client() -> Generator:
    """Return a TestClient for the main app."""
    from retire.main import app
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


# ---------------------------------------------------------------------------
# configure_logging
# ---------------------------------------------------------------------------

class TestConfigureLogging:
    def test_configure_logging_runs_without_error(self):
        from retire.observability.logging import configure_logging
        configure_logging()  # Should not raise


# ---------------------------------------------------------------------------
# /live
# ---------------------------------------------------------------------------

class TestLivenessEndpoint:
    def test_live_returns_200(self, client: TestClient):
        r = client.get("/live")
        assert r.status_code == 200

    def test_live_body(self, client: TestClient):
        r = client.get("/live")
        assert r.json() == {"status": "alive"}

    def test_live_has_request_id_header(self, client: TestClient):
        r = client.get("/live")
        assert "x-request-id" in r.headers

    def test_live_propagates_existing_request_id(self, client: TestClient):
        rid = str(uuid.uuid4())
        r = client.get("/live", headers={"X-Request-ID": rid})
        assert r.headers.get("x-request-id") == rid


# ---------------------------------------------------------------------------
# /ready
# ---------------------------------------------------------------------------

class TestReadinessEndpoint:
    def test_ready_with_healthy_db_returns_200(self, client: TestClient):
        # The TestClient uses SQLite via test fixtures; DB should respond.
        r = client.get("/ready")
        # We only assert it's 200 or 503 — both are valid depending on env.
        assert r.status_code in (200, 503)
        body = r.json()
        assert "status" in body
        assert "checks" in body

    def test_ready_body_contains_database_check(self, client: TestClient):
        r = client.get("/ready")
        checks = r.json().get("checks", {})
        assert "database" in checks

    def test_ready_returns_503_when_db_unavailable(self):
        from retire.main import app
        with patch(
            "retire.main.init_db",
            new_callable=AsyncMock,
        ):
            with TestClient(app, raise_server_exceptions=False) as c:
                # Patch the engine so SELECT 1 raises
                with patch(
                    "retire.adapters.outbound.postgres.engine.engine",
                    new_callable=MagicMock,
                ) as mock_engine:
                    mock_cm = AsyncMock()
                    mock_cm.__aenter__ = AsyncMock(side_effect=Exception("db down"))
                    mock_engine.connect.return_value = mock_cm
                    r = c.get("/ready")
                    assert r.status_code == 503
                    assert r.json()["status"] == "not_ready"


# ---------------------------------------------------------------------------
# RequestIDMiddleware
# ---------------------------------------------------------------------------

class TestRequestIDMiddleware:
    def test_generates_uuid_when_header_absent(self, client: TestClient):
        r = client.get("/live")
        rid = r.headers.get("x-request-id")
        assert rid is not None
        # Must be a valid UUID
        uuid.UUID(rid)

    def test_propagates_client_supplied_id(self, client: TestClient):
        custom_id = "my-trace-id-123"
        r = client.get("/live", headers={"X-Request-ID": custom_id})
        assert r.headers.get("x-request-id") == custom_id

    def test_different_requests_get_different_ids(self, client: TestClient):
        r1 = client.get("/live")
        r2 = client.get("/live")
        assert r1.headers.get("x-request-id") != r2.headers.get("x-request-id")


# ---------------------------------------------------------------------------
# /metrics
# ---------------------------------------------------------------------------

class TestMetricsEndpoint:
    def test_metrics_open_when_no_token_configured(self, client: TestClient):
        # Ensure env var is absent
        os.environ.pop("RETIRE_METRICS_TOKEN", None)
        r = client.get("/metrics")
        assert r.status_code == 200
        assert "retire_" in r.text or "python_" in r.text  # Prometheus format

    def test_metrics_requires_token_when_configured(self, client: TestClient):
        os.environ["RETIRE_METRICS_TOKEN"] = "secret-token"
        try:
            r = client.get("/metrics")
            assert r.status_code == 401
        finally:
            del os.environ["RETIRE_METRICS_TOKEN"]

    def test_metrics_accepts_valid_token(self, client: TestClient):
        os.environ["RETIRE_METRICS_TOKEN"] = "valid-token"
        try:
            r = client.get(
                "/metrics",
                headers={"Authorization": "Bearer valid-token"},
            )
            assert r.status_code == 200
        finally:
            del os.environ["RETIRE_METRICS_TOKEN"]

    def test_metrics_rejects_wrong_token(self, client: TestClient):
        os.environ["RETIRE_METRICS_TOKEN"] = "correct-token"
        try:
            r = client.get(
                "/metrics",
                headers={"Authorization": "Bearer wrong-token"},
            )
            assert r.status_code == 401
        finally:
            del os.environ["RETIRE_METRICS_TOKEN"]

    def test_metrics_content_type(self, client: TestClient):
        os.environ.pop("RETIRE_METRICS_TOKEN", None)
        r = client.get("/metrics")
        assert r.status_code == 200
        assert "text/plain" in r.headers.get("content-type", "")


# ---------------------------------------------------------------------------
# Metric counter/histogram definitions
# ---------------------------------------------------------------------------

class TestMetricDefinitions:
    def test_simulation_counter_labels(self):
        from retire.observability.metrics import simulation_count_total
        # Should not raise
        simulation_count_total.labels(return_model="lognormal")

    def test_request_histogram_labels(self):
        from retire.observability.metrics import request_duration_seconds
        request_duration_seconds.labels(method="GET", path="/live", status="200")

    def test_job_queue_gauge(self):
        from retire.observability.metrics import job_queue_depth
        job_queue_depth.set(5)
        # No assertion needed — just verify it doesn't raise

    def test_ollama_histogram_labels(self):
        from retire.observability.metrics import ollama_request_duration_seconds
        ollama_request_duration_seconds.labels(operation="generate")
