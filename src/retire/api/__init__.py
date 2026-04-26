"""API routes package."""

from retire.api.scenarios import router as scenarios_router
from retire.api.simulations import router as simulations_router
from retire.api.comparisons import router as comparisons_router
from retire.api.advisor import router as advisor_router
from retire.api.auth import router as auth_router
from retire.api.jobs import router as jobs_router

__all__ = [
    "scenarios_router",
    "simulations_router",
    "comparisons_router",
    "advisor_router",
    "auth_router",
    "jobs_router",
]
