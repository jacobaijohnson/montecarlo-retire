"""Job status and SSE streaming endpoints."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Optional, AsyncGenerator

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from retire.auth.dependencies import require_auth
from retire.auth.models import User
from retire.adapters.outbound.postgres.engine import get_db
from retire.adapters.outbound.postgres.jobs import JobORM, JobStatus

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


# ---------------------------------------------------------------------------
# GET /jobs/{job_id}/stream  — SSE via Postgres LISTEN/NOTIFY (primary path)
# with 250ms-poll fallback when asyncpg is not available or not PG
# ---------------------------------------------------------------------------


async def _stream_via_listen_notify(
    job_id: str,
    db_url: str,
) -> AsyncGenerator[str, None]:
    """Primary SSE path: asyncpg LISTEN/NOTIFY on channel 'job_progress'."""
    import asyncpg  # noqa: PLC0415

    # Strip SQLAlchemy driver prefix so asyncpg accepts the DSN
    dsn = db_url.replace("postgresql+asyncpg://", "postgresql://")

    q: asyncio.Queue = asyncio.Queue()

    async def _notify_handler(_conn, _pid, _channel, payload):
        try:
            data = json.loads(payload)
            if data.get("job_id") == job_id:
                await q.put(data)
        except Exception:
            pass

    conn = await asyncpg.connect(dsn=dsn)
    try:
        await conn.add_listener("job_progress", _notify_handler)
        yield f"event: subscribed\ndata: {json.dumps({'job_id': job_id})}\n\n"

        while True:
            try:
                data = await asyncio.wait_for(q.get(), timeout=30.0)
            except asyncio.TimeoutError:
                yield ": heartbeat\n\n"
                continue

            yield f"event: progress\ndata: {json.dumps(data)}\n\n"

            if data.get("pct", 0) >= 100:
                break
    finally:
        try:
            await conn.remove_listener("job_progress", _notify_handler)
        except Exception:
            pass
        await conn.close()


async def _stream_via_poll(
    job_id: str,
    user_id: str,
    session: AsyncSession,
) -> AsyncGenerator[str, None]:
    """Fallback SSE path: poll the jobs table every 250 ms."""
    last_pct: float = -1.0
    yield f"event: subscribed\ndata: {json.dumps({'job_id': job_id})}\n\n"

    while True:
        await asyncio.sleep(0.25)

        result = await session.execute(
            select(
                JobORM.status, JobORM.progress_pct, JobORM.result, JobORM.error_message
            ).where(JobORM.id == job_id, JobORM.user_id == user_id)
        )
        row = result.one_or_none()
        if row is None:
            break

        status, pct, job_result, error_msg = row

        if pct != last_pct:
            last_pct = pct
            yield f"event: progress\ndata: {json.dumps({'job_id': job_id, 'pct': pct, 'status': status})}\n\n"

        if status in (
            JobStatus.COMPLETED.value,
            JobStatus.FAILED.value,
            JobStatus.CANCELLED.value,
        ):
            final = {
                "job_id": job_id,
                "status": status,
                "result": job_result,
                "error": error_msg,
            }
            yield f"event: done\ndata: {json.dumps(final)}\n\n"
            break


@router.get("/{job_id}/stream")
async def stream_job_progress(
    job_id: str,
    user: User = Depends(require_auth()),
    session: AsyncSession = Depends(get_db),
):
    """SSE endpoint that streams job progress.

    Primary path: Postgres LISTEN/NOTIFY on channel ``job_progress``.
    Fallback: 250 ms polling when asyncpg is not importable or not PostgreSQL.
    """
    # Verify ownership first
    result = await session.execute(
        select(JobORM.id).where(JobORM.id == job_id, JobORM.user_id == user.id)
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Job not found")

    from retire.config import settings  # noqa: PLC0415

    db_url: str = settings.database_url

    if db_url.startswith("postgresql"):
        try:
            gen = _stream_via_listen_notify(job_id, db_url)
        except Exception:
            gen = _stream_via_poll(job_id, user.id, session)
    else:
        gen = _stream_via_poll(job_id, user.id, session)

    return StreamingResponse(
        gen,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
