"""
Background Job Queue with FOR UPDATE SKIP LOCKED

PostgreSQL-native job queue implementation using:
- FOR UPDATE SKIP LOCKED: Enables concurrent workers without blocking
- Advisory locks: For distributed locking across workers
- LISTEN/NOTIFY: For real-time job notifications

Use cases:
- Monte Carlo simulation runs
- Report generation
- Data exports
- Scheduled tasks (RMD calculations, rebalancing alerts)
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from enum import Enum

from sqlalchemy import JSON, Column, DateTime, Index, Integer, String, Text, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from retire.adapters.outbound.postgres.models import Base

logger = logging.getLogger(__name__)


class JobStatus(str, Enum):
    """Job execution status."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    RETRY = "retry"


class JobPriority(int, Enum):
    """Job priority levels (lower = higher priority)."""

    CRITICAL = 0
    HIGH = 10
    NORMAL = 50
    LOW = 100
    BACKGROUND = 200


class JobORM(Base):
    """Database model for background jobs."""

    __tablename__ = "jobs"

    id: str = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))

    # Job identification
    queue: str = Column(String(50), default="default", nullable=False, index=True)
    job_type: str = Column(String(100), nullable=False, index=True)

    # Payload
    payload: dict = Column(JSON, nullable=False, default=dict)
    result: dict = Column(JSON, nullable=True)
    error_message: str | None = Column(Text, nullable=True)

    # Status tracking
    status: str = Column(
        String(20), default=JobStatus.PENDING.value, nullable=False, index=True
    )
    priority: int = Column(
        Integer, default=JobPriority.NORMAL.value, nullable=False, index=True
    )

    # Progress (0–100)
    progress_pct: float = Column(Integer, default=0, nullable=False)

    # Timing
    created_at: datetime = Column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    scheduled_at: datetime = Column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False, index=True
    )
    started_at: datetime | None = Column(DateTime(timezone=True), nullable=True)
    completed_at: datetime | None = Column(DateTime(timezone=True), nullable=True)
    last_heartbeat: datetime | None = Column(DateTime(timezone=True), nullable=True)

    # Retry handling
    attempts: int = Column(Integer, default=0, nullable=False)
    max_attempts: int = Column(Integer, default=3, nullable=False)
    retry_delay_seconds: int = Column(Integer, default=60, nullable=False)

    # Worker tracking
    worker_id: str | None = Column(String(100), nullable=True)
    locked_until: datetime | None = Column(DateTime(timezone=True), nullable=True)

    # User context
    user_id: str | None = Column(String(36), nullable=True, index=True)

    # Composite indexes for efficient job fetching
    __table_args__ = (
        Index("ix_jobs_pending", "queue", "status", "priority", "scheduled_at"),
        Index("ix_jobs_user_status", "user_id", "status"),
    )


class JobQueue:
    """
    PostgreSQL-native job queue using FOR UPDATE SKIP LOCKED.

    This allows multiple workers to process jobs concurrently without
    conflicts - each worker skips locked jobs and picks up the next available.

    Example:
        queue = JobQueue(db)

        # Enqueue a job
        job = await queue.enqueue(
            job_type="monte_carlo_simulation",
            payload={"scenario_id": "...", "iterations": 10000},
            priority=JobPriority.HIGH,
        )

        # Process jobs (run in worker process)
        async def handler(job):
            # Do the work
            return {"success_rate": 0.95}

        await queue.process_jobs("default", handler)
    """

    def __init__(self, db: AsyncSession):
        self.db = db
        self.lock_duration_seconds = 300  # 5 minute lock

    async def enqueue(
        self,
        job_type: str,
        payload: dict,
        *,
        queue: str = "default",
        priority: JobPriority = JobPriority.NORMAL,
        scheduled_at: datetime | None = None,
        user_id: str | None = None,
        max_attempts: int = 3,
        retry_delay_seconds: int = 60,
    ) -> JobORM:
        """
        Add a job to the queue.

        Args:
            job_type: Type of job (maps to handler)
            payload: Job data/parameters
            queue: Queue name (for routing to specific workers)
            priority: Job priority (lower = higher priority)
            scheduled_at: When to run (None = immediately)
            user_id: Associated user ID
            max_attempts: Maximum retry attempts
            retry_delay_seconds: Delay between retries

        Returns:
            The created job
        """
        job = JobORM(
            job_type=job_type,
            payload=payload,
            queue=queue,
            priority=priority.value if isinstance(priority, JobPriority) else priority,
            scheduled_at=scheduled_at or datetime.now(UTC),
            user_id=user_id,
            max_attempts=max_attempts,
            retry_delay_seconds=retry_delay_seconds,
        )

        self.db.add(job)
        await self.db.flush()
        await self.db.refresh(job)

        logger.info(f"Enqueued job {job.id} ({job_type}) in queue {queue}")

        return job

    async def fetch_job(
        self,
        queue: str = "default",
        worker_id: str | None = None,
    ) -> JobORM | None:
        """
        Fetch the next available job using FOR UPDATE SKIP LOCKED.

        This is the key PostgreSQL feature that enables concurrent workers:
        - FOR UPDATE: Locks the selected row
        - SKIP LOCKED: If row is already locked, skip it and get the next one

        Args:
            queue: Queue to fetch from
            worker_id: ID of the worker (for tracking)

        Returns:
            A job to process, or None if no jobs available
        """
        now = datetime.now(UTC)
        lock_until = now + timedelta(seconds=self.lock_duration_seconds)

        # Detect SQLite vs PostgreSQL to use appropriate locking strategy
        dialect = self.db.bind.dialect.name if self.db.bind else "sqlite"

        if dialect == "sqlite":
            # SQLite doesn't support FOR UPDATE SKIP LOCKED or RETURNING.
            # Use a two-step SELECT + UPDATE with the implicit write lock.
            select_result = await self.db.execute(
                text("""
                SELECT id FROM jobs
                WHERE queue = :queue
                AND status IN (:pending, :retry)
                AND scheduled_at <= :now
                AND (locked_until IS NULL OR locked_until < :now)
                ORDER BY priority ASC, scheduled_at ASC
                LIMIT 1
                """),
                {
                    "pending": JobStatus.PENDING.value,
                    "retry": JobStatus.RETRY.value,
                    "now": now,
                    "queue": queue,
                },
            )
            row = select_result.fetchone()
            if row is None:
                return None

            await self.db.execute(
                text("""
                UPDATE jobs
                SET
                    status = :running,
                    started_at = :now,
                    worker_id = :worker_id,
                    locked_until = :lock_until,
                    attempts = attempts + 1
                WHERE id = :job_id
                """),
                {
                    "running": JobStatus.RUNNING.value,
                    "now": now,
                    "worker_id": worker_id or "unknown",
                    "lock_until": lock_until,
                    "job_id": row.id,
                },
            )
            result_id = row.id
        else:
            # PostgreSQL: Use FOR UPDATE SKIP LOCKED for concurrent workers
            result = await self.db.execute(
                text("""
                UPDATE jobs
                SET
                    status = :running,
                    started_at = :now,
                    worker_id = :worker_id,
                    locked_until = :lock_until,
                    attempts = attempts + 1
                WHERE id = (
                    SELECT id FROM jobs
                    WHERE queue = :queue
                    AND status IN (:pending, :retry)
                    AND scheduled_at <= :now
                    AND (locked_until IS NULL OR locked_until < :now)
                    ORDER BY priority ASC, scheduled_at ASC
                    LIMIT 1
                    FOR UPDATE SKIP LOCKED
                )
                RETURNING *
                """),
                {
                    "running": JobStatus.RUNNING.value,
                    "pending": JobStatus.PENDING.value,
                    "retry": JobStatus.RETRY.value,
                    "now": now,
                    "worker_id": worker_id or "unknown",
                    "lock_until": lock_until,
                    "queue": queue,
                },
            )
            pg_row = result.fetchone()
            if pg_row is None:
                return None
            result_id = pg_row.id

        # Convert to JobORM using the fetched ID
        job = await self.db.get(JobORM, result_id)
        if job is None:
            return None
        logger.debug(f"Fetched job {job.id} ({job.job_type}) for worker {worker_id}")

        return job

    async def complete_job(
        self,
        job: JobORM,
        result: dict | None = None,
    ) -> None:
        """Mark a job as completed successfully."""
        job.status = JobStatus.COMPLETED.value
        job.completed_at = datetime.now(UTC)
        job.result = result or {}
        job.locked_until = None
        job.error_message = None

        await self.db.flush()
        logger.info(f"Completed job {job.id} ({job.job_type})")

    async def fail_job(
        self,
        job: JobORM,
        error: str,
        retry: bool = True,
    ) -> None:
        """Mark a job as failed, optionally scheduling retry."""
        job.error_message = error
        job.locked_until = None

        if retry and job.attempts < job.max_attempts:
            job.status = JobStatus.RETRY.value
            job.scheduled_at = datetime.now(UTC) + timedelta(
                seconds=job.retry_delay_seconds * job.attempts  # Exponential backoff
            )
            logger.warning(
                f"Job {job.id} failed (attempt {job.attempts}/{job.max_attempts}), "
                f"retrying at {job.scheduled_at}: {error}"
            )
        else:
            job.status = JobStatus.FAILED.value
            job.completed_at = datetime.now(UTC)
            logger.error(f"Job {job.id} failed permanently: {error}")

        await self.db.flush()

    async def cancel_job(self, job_id: str) -> bool:
        """Cancel a pending job."""
        job = await self.db.get(JobORM, job_id)

        if job is None:
            return False

        if job.status not in (JobStatus.PENDING.value, JobStatus.RETRY.value):
            return False

        job.status = JobStatus.CANCELLED.value
        job.completed_at = datetime.now(UTC)

        await self.db.flush()
        logger.info(f"Cancelled job {job.id}")

        return True

    async def get_job_status(self, job_id: str) -> dict | None:
        """Get the current status of a job."""
        job = await self.db.get(JobORM, job_id)

        if job is None:
            return None

        return {
            "id": job.id,
            "job_type": job.job_type,
            "status": job.status,
            "attempts": job.attempts,
            "created_at": job.created_at.isoformat(),
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "completed_at": job.completed_at.isoformat() if job.completed_at else None,
            "result": job.result,
            "error_message": job.error_message,
        }

    async def get_user_jobs(
        self,
        user_id: str,
        status: JobStatus | None = None,
        limit: int = 50,
    ) -> list[JobORM]:
        """Get jobs for a specific user."""
        query = select(JobORM).where(JobORM.user_id == user_id)

        if status:
            query = query.where(JobORM.status == status.value)

        query = query.order_by(JobORM.created_at.desc()).limit(limit)

        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def cleanup_old_jobs(self, days: int = 30) -> int:
        """Remove completed/failed jobs older than specified days."""
        cutoff = datetime.now(UTC) - timedelta(days=days)

        result = await self.db.execute(
            text("""
            DELETE FROM jobs
            WHERE status IN (:completed, :failed, :cancelled)
            AND completed_at < :cutoff
        """),
            {
                "completed": JobStatus.COMPLETED.value,
                "failed": JobStatus.FAILED.value,
                "cancelled": JobStatus.CANCELLED.value,
                "cutoff": cutoff,
            },
        )

        deleted_count = result.rowcount
        logger.info(f"Cleaned up {deleted_count} old jobs")

        return deleted_count


# Type alias for job handlers
JobHandler = Callable[[JobORM], Awaitable[dict | None]]


class JobWorker:
    """
    Background worker that processes jobs from the queue.

    Example:
        worker = JobWorker(session_factory, worker_id="worker-1")

        @worker.register("monte_carlo_simulation")
        async def handle_simulation(job: JobORM) -> dict:
            scenario_id = job.payload["scenario_id"]
            iterations = job.payload.get("iterations", 1000)
            # Run simulation...
            return {"success_rate": 0.95}

        # Run the worker
        await worker.run(queue="simulations")
    """

    def __init__(
        self,
        session_factory,
        worker_id: str | None = None,
        poll_interval_seconds: float = 1.0,
    ):
        self.session_factory = session_factory
        self.worker_id = worker_id or f"worker-{uuid.uuid4().hex[:8]}"
        self.poll_interval = poll_interval_seconds
        self.handlers: dict[str, JobHandler] = {}
        self._running = False

    def register(self, job_type: str):
        """Decorator to register a job handler."""

        def decorator(func: JobHandler) -> JobHandler:
            self.handlers[job_type] = func
            logger.info(f"Registered handler for job type: {job_type}")
            return func

        return decorator

    async def process_one(self, queue: str = "default") -> bool:
        """
        Process a single job from the queue.

        Returns:
            True if a job was processed, False if no jobs available
        """
        async with self.session_factory() as db:
            job_queue = JobQueue(db)

            job = await job_queue.fetch_job(queue, self.worker_id)

            if job is None:
                return False

            handler = self.handlers.get(job.job_type)

            if handler is None:
                await job_queue.fail_job(
                    job,
                    f"No handler registered for job type: {job.job_type}",
                    retry=False,
                )
                await db.commit()
                return True

            try:
                result = await handler(job)
                await job_queue.complete_job(job, result)
                await db.commit()
            except Exception as e:
                logger.exception(f"Job {job.id} failed with exception")
                await job_queue.fail_job(job, str(e))
                await db.commit()

            return True

    async def run(
        self,
        queue: str = "default",
        max_jobs: int | None = None,
    ) -> None:
        """
        Run the worker continuously.

        Args:
            queue: Queue to process
            max_jobs: Maximum jobs to process (None = run forever)
        """
        self._running = True
        jobs_processed = 0

        logger.info(f"Worker {self.worker_id} starting on queue {queue}")

        while self._running:
            if max_jobs and jobs_processed >= max_jobs:
                break

            try:
                processed = await self.process_one(queue)

                if processed:
                    jobs_processed += 1
                else:
                    # No jobs available, wait before polling again
                    await asyncio.sleep(self.poll_interval)

            except Exception as e:
                logger.exception(f"Worker error: {e}")
                await asyncio.sleep(self.poll_interval)

        logger.info(f"Worker {self.worker_id} stopped after {jobs_processed} jobs")

    def stop(self) -> None:
        """Stop the worker gracefully."""
        self._running = False


# Pre-defined job types for the retirement app
class RetirementJobTypes:
    """Standard job types for the retirement planning application."""

    MONTE_CARLO_SIMULATION = "monte_carlo_simulation"
    SCENARIO_COMPARISON = "scenario_comparison"
    REPORT_GENERATION = "report_generation"
    DATA_EXPORT = "data_export"
    RMD_CALCULATION = "rmd_calculation"
    REBALANCING_ALERT = "rebalancing_alert"
    TAX_PROJECTION = "tax_projection"


# Factory functions
def create_job_queue(db: AsyncSession) -> JobQueue:
    """Create a job queue instance."""
    return JobQueue(db)


def create_job_worker(
    session_factory,
    worker_id: str | None = None,
) -> JobWorker:
    """Create a job worker instance."""
    return JobWorker(session_factory, worker_id)


# ---------------------------------------------------------------------------
# Module-level convenience helpers (used by API routes and worker process)
# ---------------------------------------------------------------------------


async def enqueue_job(
    session: AsyncSession,
    *,
    kind: str,
    payload: dict,
    user_id: Optional[str] = None,
    queue: str = "default",
    priority: JobPriority = JobPriority.NORMAL,
) -> str:
    """Enqueue a job and return its ID string."""
    jq = JobQueue(session)
    job = await jq.enqueue(
        job_type=kind,
        payload=payload,
        queue=queue,
        priority=priority,
        user_id=user_id,
    )
    return job.id


async def fetch_next_job(
    session: AsyncSession,
    queue: str = "default",
    worker_id: Optional[str] = None,
) -> Optional[JobORM]:
    """Fetch the next available job using FOR UPDATE SKIP LOCKED."""
    jq = JobQueue(session)
    return await jq.fetch_job(queue=queue, worker_id=worker_id)


async def update_progress(
    session: AsyncSession,
    job_id: str,
    pct: float,
) -> None:
    """Update job progress and emit a pg_notify on 'job_progress' channel.

    The notify payload is ``{"job_id": "<id>", "pct": <float>}`` serialised as
    text so the SSE handler can parse it without extra decoding.
    """
    await session.execute(
        update(JobORM)
        .where(JobORM.id == job_id)
        .values(
            progress_pct=pct,
            last_heartbeat=datetime.now(timezone.utc),
        )
    )
    # Emit LISTEN/NOTIFY — only works on PostgreSQL; silently skip on SQLite
    try:
        notify_payload = json.dumps({"job_id": job_id, "pct": pct})
        await session.execute(
            text("SELECT pg_notify('job_progress', :payload)"),
            {"payload": notify_payload},
        )
    except Exception:
        pass  # SQLite or PG unavailable — SSE falls back to polling


async def recover_interrupted_jobs(session_factory: Any) -> int:
    """Re-queue jobs that were left in 'running' state from a crashed worker.

    Finds all jobs where status='running' and last_heartbeat is more than
    5 minutes ago (or NULL), and resets them to 'pending' so the next worker
    picks them up.

    Returns:
        Number of jobs re-queued.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=5)

    async with session_factory() as session:
        result = await session.execute(
            update(JobORM)
            .where(
                JobORM.status == JobStatus.RUNNING.value,
            )
            .where(
                (JobORM.last_heartbeat == None) | (JobORM.last_heartbeat < cutoff)  # noqa: E711
            )
            .values(
                status=JobStatus.PENDING.value,
                worker_id=None,
                locked_until=None,
                started_at=None,
            )
            .returning(JobORM.id)
        )
        recovered = len(result.fetchall())
        await session.commit()

    if recovered:
        logger.info(f"Recovered {recovered} interrupted job(s) → re-queued as pending")
    return recovered
