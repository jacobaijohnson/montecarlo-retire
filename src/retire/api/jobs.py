"""Job status endpoint."""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from retire.auth.dependencies import require_auth
from retire.auth.models import User
from retire.db.engine import get_db
from retire.db.jobs import JobORM

logger = logging.getLogger(__name__)

router = APIRouter()


# ---------------------------------------------------------------------------
# GET /jobs/{job_id}  — owner-scoped status
# ---------------------------------------------------------------------------


@router.get("/{job_id}")
async def get_job_status(
    job_id: str,
    user: User = Depends(require_auth()),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Return current status and progress for a job owned by the caller."""
    result = await session.execute(
        select(JobORM).where(JobORM.id == job_id, JobORM.user_id == user.id)
    )
    job: Optional[JobORM] = result.scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    return {
        "job_id": job.id,
        "status": job.status,
        "progress_pct": job.progress_pct,
        "job_type": job.job_type,
        "created_at": job.created_at.isoformat(),
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        "result": job.result,
        "error_message": job.error_message,
    }
