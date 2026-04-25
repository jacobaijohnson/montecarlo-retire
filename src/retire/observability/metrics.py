"""Prometheus metrics definitions and the ``/metrics`` exposition endpoint.

Metrics
-------
``retire_request_duration_seconds``
    Histogram of HTTP request durations, labelled by ``method``, ``path``, and
    ``status``.  Populated by ``RequestIDMiddleware`` (see ``logging.py``).

``retire_simulation_count_total``
    Counter incremented once per completed simulation, labelled by
    ``return_model``.  Call ``simulation_count_total.labels(return_model=…).inc()``
    from the simulation engine.

``retire_job_queue_depth``
    Gauge reflecting the current number of pending simulation jobs in the
    database queue.  Updated by the job worker (``db/jobs.py``).

``retire_ollama_request_duration_seconds``
    Histogram of Ollama API call durations, labelled by ``operation``.

Authentication
--------------
If ``RETIRE_METRICS_TOKEN`` is set, the ``/metrics`` endpoint requires a
``Bearer <token>`` header matching that value.  In development (token unset)
the endpoint is open so local Prometheus scrapes work without configuration.
"""

from __future__ import annotations

import os
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    REGISTRY,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

# ---------------------------------------------------------------------------
# Metric definitions
# ---------------------------------------------------------------------------

request_duration_seconds = Histogram(
    "retire_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "path", "status"],
)

simulation_count_total = Counter(
    "retire_simulation_count_total",
    "Total number of Monte Carlo simulations completed",
    ["return_model"],
)

job_queue_depth = Gauge(
    "retire_job_queue_depth",
    "Current number of pending simulation jobs in the queue",
)

ollama_request_duration_seconds = Histogram(
    "retire_ollama_request_duration_seconds",
    "Ollama API request duration in seconds",
    ["operation"],
)

# ---------------------------------------------------------------------------
# /metrics endpoint
# ---------------------------------------------------------------------------

metrics_router = APIRouter()

_bearer_scheme = HTTPBearer(auto_error=False)


def _verify_metrics_token(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
) -> None:
    """Check ``RETIRE_METRICS_TOKEN`` when configured.

    Raises ``401`` if the token is set but the request does not present the
    correct ``Bearer`` value.  When the env var is absent (dev mode) the
    endpoint is unrestricted.
    """
    expected: Optional[str] = os.getenv("RETIRE_METRICS_TOKEN")
    if not expected:
        return  # No token required in dev
    if credentials is None or credentials.credentials != expected:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing metrics token",
            headers={"WWW-Authenticate": "Bearer"},
        )


@metrics_router.get("/metrics", include_in_schema=False)
async def metrics_endpoint(
    _: None = Depends(_verify_metrics_token),
) -> Response:
    """Expose Prometheus metrics in text exposition format.

    Requires ``Authorization: Bearer <RETIRE_METRICS_TOKEN>`` when that env
    var is set.  Returns ``Content-Type: text/plain; version=0.0.4``.
    """
    return Response(
        content=generate_latest(REGISTRY),
        media_type=CONTENT_TYPE_LATEST,
    )
