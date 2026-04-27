"""API routes package."""

from retire.adapters.inbound.http.advisor import router as advisor_router
from retire.adapters.inbound.http.auth import router as auth_router
from retire.adapters.inbound.http.comparisons import router as comparisons_router
from retire.adapters.inbound.http.jobs import router as jobs_router
from retire.adapters.inbound.http.scenarios import router as scenarios_router
from retire.adapters.inbound.http.simulations import router as simulations_router

__all__ = [
    "advisor_router",
    "auth_router",
    "comparisons_router",
    "jobs_router",
    "scenarios_router",
    "simulations_router",
]
