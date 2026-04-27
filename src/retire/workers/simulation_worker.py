"""Simulation background worker.

Runs as a standalone process (``python -m retire.workers.simulation_worker``).

Environment variables:
- ``RETIRE_WORKER_CONCURRENCY`` — number of concurrent worker slots (default 2)
- ``RETIRE_DATABASE_URL`` — passed through to the app settings

Lifecycle:
- On SIGTERM, sets a shared shutdown flag and lets in-flight jobs finish.
- Each job is executed via ``asyncio.to_thread`` (CPU-bound simulation).
- Progress is reported via ``update_progress`` which also emits pg_notify.
"""

from __future__ import annotations

import asyncio
import logging
import os
import signal
from typing import Optional


logger = logging.getLogger(__name__)

# -----------------------------------------------------------------------
# Shutdown flag
# -----------------------------------------------------------------------

_shutdown = asyncio.Event()


def _handle_sigterm(*_):
    logger.info("SIGTERM received — draining worker and shutting down…")
    _shutdown.set()


signal.signal(signal.SIGTERM, _handle_sigterm)
signal.signal(signal.SIGINT, _handle_sigterm)


# -----------------------------------------------------------------------
# Core worker coroutine
# -----------------------------------------------------------------------


async def _process_one_job(session_factory, worker_id: str) -> bool:
    """Fetch and execute one job.  Returns True if a job was processed."""
    from retire.adapters.outbound.postgres.jobs import fetch_next_job, update_progress, JobORM, JobQueue
    from retire.adapters.outbound.postgres.repository import ScenarioRepository, SimulationResultRepository
    from retire.domain.simulator import Simulator, SimulationConfig

    async with session_factory() as session:
        job = await fetch_next_job(session, queue="default", worker_id=worker_id)
        if job is None:
            return False

        await session.commit()  # release the row lock / flush started_at
        job_id = job.id
        logger.info(f"[{worker_id}] Processing job {job_id} ({job.job_type})")

    if job.job_type != "monte_carlo_simulation":
        async with session_factory() as session:
            jq = JobQueue(session)
            db_job = await session.get(JobORM, job_id)
            if db_job:
                await jq.fail_job(
                    db_job, f"Unknown job type: {job.job_type}", retry=False
                )
                await session.commit()
        return True

    payload = job.payload
    scenario_id: str = payload["scenario_id"]
    num_simulations: int = payload.get("num_simulations", 1000)
    random_seed: Optional[int] = payload.get("random_seed")

    try:
        # Load scenario
        async with session_factory() as session:
            scenario_repo = ScenarioRepository(session)
            scenario_orm = await scenario_repo.get_by_id(scenario_id)
            if scenario_orm is None:
                raise ValueError(f"Scenario {scenario_id!r} not found")
            scenario = scenario_repo.orm_to_pydantic(scenario_orm)

        # Track progress via a shared dict (written from thread, read from coroutine)
        progress_state = {"pct": 0.0}

        def progress_callback(current_year: int, total_years: int, pct: float):
            progress_state["pct"] = pct

        config = SimulationConfig(
            num_simulations=num_simulations,
            random_seed=random_seed,
            progress_callback=progress_callback,
        )
        simulator = Simulator(scenario, config)

        # Run CPU-bound work in thread pool; report progress in parallel
        loop = asyncio.get_running_loop()

        async def report_progress_loop():
            """Emit progress updates every second while the simulation runs."""
            reported = -1.0
            while True:
                await asyncio.sleep(1.0)
                pct = progress_state["pct"]
                if pct != reported:
                    reported = pct
                    async with session_factory() as s:
                        await update_progress(s, job_id, pct)
                        await s.commit()

        sim_coro = asyncio.to_thread(simulator.run)
        sim_task = loop.create_task(sim_coro)
        progress_task = loop.create_task(report_progress_loop())

        try:
            result = await sim_task
        finally:
            progress_task.cancel()
            try:
                await progress_task
            except asyncio.CancelledError:
                pass

        # Save result and complete job
        async with session_factory() as session:
            # Save simulation result
            result_repo = SimulationResultRepository(session)
            await result_repo.save(scenario_id, result)

            # Mark job complete
            db_job = await session.get(JobORM, job_id)
            if db_job:
                jq = JobQueue(session)
                await jq.complete_job(
                    db_job,
                    {
                        "success_rate": result.success_rate,
                        "median_final_balance": result.median_final_balance,
                        "percentile_5_balance": result.percentile_5_balance,
                        "percentile_95_balance": result.percentile_95_balance,
                        "num_simulations": result.num_simulations,
                    },
                )
                # Final 100% progress + notify
                await update_progress(session, job_id, 100.0)
            await session.commit()

        logger.info(
            f"[{worker_id}] Job {job_id} completed — success_rate={result.success_rate:.1%}"
        )

    except Exception as exc:
        logger.exception(f"[{worker_id}] Job {job_id} failed: {exc}")
        async with session_factory() as session:
            db_job = await session.get(JobORM, job_id)
            if db_job:
                jq = JobQueue(session)
                await jq.fail_job(db_job, str(exc))
                await session.commit()

    return True


# -----------------------------------------------------------------------
# Worker runner
# -----------------------------------------------------------------------


async def run_worker(worker_id: str, session_factory) -> None:
    """Run a single worker slot until shutdown."""
    logger.info(f"Worker slot {worker_id} started")
    poll_interval = 1.0

    while not _shutdown.is_set():
        try:
            processed = await _process_one_job(session_factory, worker_id)
            if not processed:
                try:
                    await asyncio.wait_for(_shutdown.wait(), timeout=poll_interval)
                except asyncio.TimeoutError:
                    pass
        except Exception as exc:
            logger.exception(f"[{worker_id}] Unexpected error in worker loop: {exc}")
            await asyncio.sleep(poll_interval)

    logger.info(f"Worker slot {worker_id} exiting")


async def main() -> None:
    """Entry point: spin up RETIRE_WORKER_CONCURRENCY parallel worker slots."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s — %(message)s",
    )

    concurrency = int(os.environ.get("RETIRE_WORKER_CONCURRENCY", "2"))
    logger.info(f"Starting simulation worker with concurrency={concurrency}")

    # Bootstrap DB session factory via the app's engine
    from retire.adapters.outbound.postgres.engine import get_async_session_factory, init_db

    await init_db()
    session_factory = get_async_session_factory()

    tasks = [
        asyncio.create_task(run_worker(f"worker-{i}", session_factory))
        for i in range(concurrency)
    ]

    # Wait until shutdown signal, then join
    await _shutdown.wait()
    logger.info("Shutdown signal received — waiting for in-flight jobs…")
    await asyncio.gather(*tasks, return_exceptions=True)
    logger.info("All worker slots exited cleanly")


if __name__ == "__main__":
    asyncio.run(main())
