"""Background simulation runner for Streamlit.

This module provides a way to run simulations in a background thread
so they survive Streamlit reruns (tab switches, button clicks, etc.).

Job state is persisted to PostgreSQL via SimulationJobORM so that:
- Running simulations are tracked across server restarts
- Jobs that were in-flight when the server crashed show as "interrupted"
- Completed results survive indefinitely (cleaned up after 7 days)

The key insight is that module-level variables persist across Streamlit reruns,
while session_state is reset. We use a module-level dict to track *active*
simulations and their live progress, and PostgreSQL for durable state.
"""

import asyncio
import atexit
import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Optional
from concurrent.futures import ThreadPoolExecutor, Future

logger = logging.getLogger(__name__)

# Module-level storage — persists across Streamlit reruns.
# This tracks only *active* in-process jobs.  Completed / historical
# state lives in the database.
_running_simulations: dict[str, "SimulationJob"] = {}
_simulations_lock = threading.RLock()
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="sim_")
_shutdown_requested = False

# How often (in %) we flush progress to the database.  Writing every
# single callback would be too noisy; instead we persist at meaningful
# milestones.
_DB_PROGRESS_FLUSH_INTERVAL = 10.0  # percent

# Maximum age (in days) before completed jobs are purged from the DB.
COMPLETED_JOB_MAX_AGE_DAYS = 7


def _cleanup_executor():
    """Gracefully shutdown executor on exit."""
    global _shutdown_requested
    _shutdown_requested = True
    try:
        _executor.shutdown(wait=False, cancel_futures=True)
    except Exception:
        pass


atexit.register(_cleanup_executor)


# ---------------------------------------------------------------------------
# Database helpers (sync wrappers around async DB calls)
# ---------------------------------------------------------------------------

def _get_event_loop() -> asyncio.AbstractEventLoop:
    """Get or create an event loop for DB operations from worker threads."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError("closed")
        return loop
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        return loop


def _run_async(coro):
    """Run an async coroutine from a synchronous context (worker thread)."""
    loop = _get_event_loop()
    if loop.is_running():
        # We're inside an already-running loop (e.g. Streamlit's).
        # Schedule the coroutine and return a concurrent.futures.Future.
        import concurrent.futures
        fut = concurrent.futures.Future()

        async def _wrapper():
            try:
                result = await coro
                fut.set_result(result)
            except Exception as exc:
                fut.set_exception(exc)

        asyncio.run_coroutine_threadsafe(_wrapper(), loop)
        return fut.result(timeout=10)
    else:
        return loop.run_until_complete(coro)


async def _db_persist_job(job_id: str, **fields) -> None:
    """Upsert simulation job fields into the database.

    Uses a short-lived session so we don't hold connections open.
    """
    try:
        from retire.db.engine import async_session
        from retire.db.models import SimulationJobORM

        async with async_session() as session:
            orm_job = await session.get(SimulationJobORM, job_id)
            if orm_job is None:
                orm_job = SimulationJobORM(id=job_id, **fields)
                session.add(orm_job)
            else:
                for k, v in fields.items():
                    setattr(orm_job, k, v)
            await session.commit()
    except Exception:
        logger.debug("DB persist failed for job %s (DB may not be available)", job_id, exc_info=True)


def _db_persist_job_sync(job_id: str, **fields) -> None:
    """Sync wrapper: persist job fields to DB from any thread."""
    try:
        _run_async(_db_persist_job(job_id, **fields))
    except Exception:
        logger.debug("Sync DB persist failed for job %s", job_id, exc_info=True)


async def _db_get_job(job_id: str) -> Optional[dict]:
    """Fetch a simulation job from the database, return as dict or None."""
    try:
        from retire.db.engine import async_session
        from retire.db.models import SimulationJobORM

        async with async_session() as session:
            orm_job = await session.get(SimulationJobORM, job_id)
            if orm_job is None:
                return None
            return {
                "job_id": orm_job.id,
                "scenario_id": orm_job.scenario_id,
                "num_simulations": orm_job.num_simulations,
                "status": orm_job.status,
                "progress_pct": orm_job.progress_pct,
                "progress_phase": orm_job.progress_phase,
                "progress_message": orm_job.progress_message,
                "result": orm_job.result,
                "error": orm_job.error,
                "start_time": orm_job.start_time,
                "end_time": orm_job.end_time,
                "created_at": orm_job.created_at,
            }
    except Exception:
        logger.debug("DB get failed for job %s", job_id, exc_info=True)
        return None


async def recover_interrupted_jobs() -> int:
    """Mark any PENDING/RUNNING jobs in the DB as INTERRUPTED.

    Should be called once at application startup so that jobs which were
    in-flight when the server stopped are correctly reflected.

    Returns:
        Number of jobs marked as interrupted.
    """
    try:
        from sqlalchemy import update
        from retire.db.engine import async_session
        from retire.db.models import SimulationJobORM, SimulationJobStatus

        count = 0
        async with async_session() as session:
            stmt = (
                update(SimulationJobORM)
                .where(
                    SimulationJobORM.status.in_([
                        SimulationJobStatus.PENDING.value,
                        SimulationJobStatus.RUNNING.value,
                    ])
                )
                .values(
                    status=SimulationJobStatus.INTERRUPTED.value,
                    error="Server restarted while job was in progress",
                    end_time=datetime.now(timezone.utc),
                )
            )
            result = await session.execute(stmt)
            count = result.rowcount
            await session.commit()

        if count:
            logger.info("Recovered %d interrupted simulation job(s)", count)
        return count
    except Exception:
        logger.debug("Could not recover interrupted jobs (DB may not be available)", exc_info=True)
        return 0


async def cleanup_old_jobs(max_age_days: int = COMPLETED_JOB_MAX_AGE_DAYS) -> int:
    """Delete completed/failed/cancelled/interrupted jobs older than *max_age_days*.

    Returns:
        Number of rows deleted.
    """
    try:
        from sqlalchemy import delete
        from retire.db.engine import async_session
        from retire.db.models import SimulationJobORM, SimulationJobStatus

        cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)
        terminal_statuses = [
            SimulationJobStatus.COMPLETED.value,
            SimulationJobStatus.FAILED.value,
            SimulationJobStatus.CANCELLED.value,
            SimulationJobStatus.INTERRUPTED.value,
        ]

        async with async_session() as session:
            stmt = (
                delete(SimulationJobORM)
                .where(
                    SimulationJobORM.status.in_(terminal_statuses),
                    SimulationJobORM.created_at < cutoff,
                )
            )
            result = await session.execute(stmt)
            deleted = result.rowcount
            await session.commit()

        if deleted:
            logger.info("Cleaned up %d old simulation job(s) (older than %d days)", deleted, max_age_days)
        return deleted
    except Exception:
        logger.debug("Could not clean up old jobs (DB may not be available)", exc_info=True)
        return 0


# ---------------------------------------------------------------------------
# Dataclasses (unchanged public surface)
# ---------------------------------------------------------------------------

class SimulationStatus(str, Enum):
    """Status of a background simulation."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    INTERRUPTED = "interrupted"


@dataclass
class SimulationProgress:
    """Progress information for a running simulation."""
    phase: str = "initializing"
    current_year: int = 0
    total_years: int = 0
    percent: float = 0.0
    chunk_current: int = 0
    chunk_total: int = 1
    eta_seconds: Optional[float] = None
    message: str = ""


@dataclass
class SimulationJob:
    """Represents a background simulation job."""
    job_id: str
    scenario_id: str
    num_simulations: int
    status: SimulationStatus = SimulationStatus.PENDING
    progress: SimulationProgress = field(default_factory=SimulationProgress)
    result: Optional[Any] = None
    error: Optional[str] = None
    start_time: Optional[float] = None
    end_time: Optional[float] = None
    future: Optional[Future] = None
    _cancel_requested: bool = False
    _last_db_progress: float = 0.0  # last progress % flushed to DB

    @property
    def elapsed_seconds(self) -> float:
        if self.start_time is None:
            return 0.0
        end = self.end_time or time.time()
        return end - self.start_time

    @property
    def is_running(self) -> bool:
        return self.status == SimulationStatus.RUNNING

    @property
    def is_complete(self) -> bool:
        return self.status in (
            SimulationStatus.COMPLETED,
            SimulationStatus.FAILED,
            SimulationStatus.CANCELLED,
            SimulationStatus.INTERRUPTED,
        )

    def request_cancel(self) -> None:
        with _simulations_lock:
            self._cancel_requested = True

    @property
    def cancel_requested(self) -> bool:
        with _simulations_lock:
            return self._cancel_requested


# ---------------------------------------------------------------------------
# Worker
# ---------------------------------------------------------------------------

def _run_simulation_worker(
    job_id: str,
    scenario_dict: dict,
    num_simulations: int,
    random_seed: int = 42,
    run_sensitivity: bool = False,
    dynamics_model: str = "none",
    use_evt: bool = False,
    use_historical: bool = False,
) -> None:
    """Worker function that runs in a background thread."""
    from datetime import datetime as _dt
    from retire.models.scenario import Scenario
    from retire.engine.simulator import Simulator, SimulationConfig
    from retire.engine.advanced_monte_carlo import SensitivityAnalyzer
    from utils.persistence import save_simulation_with_key

    with _simulations_lock:
        job = _running_simulations.get(job_id)

    if not job:
        return

    with _simulations_lock:
        if job.cancel_requested:
            job.status = SimulationStatus.CANCELLED
            job.end_time = time.time()
            job.error = "Cancelled before start"
            _db_persist_job_sync(
                job_id,
                status=SimulationStatus.CANCELLED.value,
                error=job.error,
                end_time=datetime.now(timezone.utc),
            )
            return

    job.status = SimulationStatus.RUNNING
    job.start_time = time.time()
    run_timestamp = _dt.now().isoformat()

    _db_persist_job_sync(
        job_id,
        status=SimulationStatus.RUNNING.value,
        start_time=datetime.now(timezone.utc),
    )

    try:
        scenario = Scenario(**scenario_dict)

        def progress_callback(phase: str, current: int, total: int, percent: float, **kwargs):
            with _simulations_lock:
                if job.cancel_requested:
                    raise InterruptedError("Simulation cancelled")

            elapsed = time.time() - job.start_time
            eta = None
            if percent > 5:
                eta = (elapsed / percent) * (100 - percent)

            job.progress = SimulationProgress(
                phase=phase,
                current_year=current,
                total_years=total,
                percent=percent,
                chunk_current=kwargs.get('chunk_current', 0),
                chunk_total=kwargs.get('chunk_total', 1),
                eta_seconds=eta,
                message=f"{phase}: {percent:.0f}%"
            )

            # Flush to DB at meaningful intervals
            if percent - job._last_db_progress >= _DB_PROGRESS_FLUSH_INTERVAL:
                job._last_db_progress = percent
                _db_persist_job_sync(
                    job_id,
                    progress_pct=percent,
                    progress_phase=phase,
                    progress_message=f"{phase}: {percent:.0f}%",
                )

        config = SimulationConfig(
            num_simulations=num_simulations,
            random_seed=random_seed,
            progress_callback=progress_callback,
            dynamics_model=dynamics_model,
            use_evt=use_evt,
            use_historical=use_historical,
        )

        simulator = Simulator(scenario, config)
        result = simulator.run()

        with _simulations_lock:
            if job.cancel_requested:
                raise InterruptedError("Simulation cancelled")

        job.progress.phase = "saving"
        job.progress.message = "Saving result to cache..."

        try:
            save_simulation_with_key(
                scenario_id=scenario.id,
                scenario_data=scenario_dict,
                result=result.model_dump(),
                num_simulations=num_simulations,
                timestamp=run_timestamp,
            )
        except Exception as e:
            logger.warning("Failed to save simulation result: %s", e)

        job.result = {
            'simulation_result': result.model_dump(),
            'sensitivity_result': None,
            'run_timestamp': run_timestamp,
        }

        with _simulations_lock:
            run_sens = run_sensitivity and not job.cancel_requested
        if run_sens:
            job.progress.phase = "sensitivity"
            job.progress.message = "Running sensitivity analysis..."
            try:
                from retire.engine.simulator import Simulator as _Sim, SimulationConfig as _Cfg

                def run_sim_for_sensitivity(params: dict, n_sims: int = 1000) -> float:
                    modified_scenario_dict = scenario_dict.copy()
                    for key, value in params.items():
                        if key in modified_scenario_dict:
                            modified_scenario_dict[key] = value
                    try:
                        mod_scenario = Scenario(**modified_scenario_dict)
                        cfg = _Cfg(num_simulations=n_sims, random_seed=42)
                        sim = _Sim(mod_scenario, cfg)
                        res = sim.run()
                        return res.success_rate
                    except Exception:
                        return 0.5

                analyzer = SensitivityAnalyzer(run_sim_for_sensitivity)

                base_params = {
                    'expected_return': scenario.expected_return,
                    'return_std_dev': scenario.return_std_dev,
                    'withdrawal_rate': scenario.withdrawal_rate,
                    'inflation_rate': scenario.inflation_rate,
                    'annual_expenses': scenario.annual_expenses,
                }

                variable_ranges = {
                    'expected_return': (0.04, 0.10, 'Expected Return'),
                    'return_std_dev': (0.10, 0.22, 'Volatility'),
                    'withdrawal_rate': (0.03, 0.05, 'Withdrawal Rate'),
                    'inflation_rate': (0.02, 0.04, 'Inflation Rate'),
                    'annual_expenses': (
                        scenario.annual_expenses * 0.8,
                        scenario.annual_expenses * 1.2,
                        'Annual Expenses'
                    ),
                }

                sens_result = analyzer.run_tornado_analysis(
                    base_params=base_params,
                    variable_ranges=variable_ranges,
                    n_simulations=1000,
                )
                job.result['sensitivity_result'] = {
                    'tornado_data': {
                        'variables': sens_result.variables,
                        'base_success_rate': sens_result.base_success_rate,
                        'low_impacts': sens_result.low_impacts,
                        'high_impacts': sens_result.high_impacts,
                        'sorted_indices': sens_result.sorted_indices,
                    }
                }
            except Exception as e:
                logger.error("Sensitivity analysis failed: %s", e)

        job.status = SimulationStatus.COMPLETED
        job.end_time = time.time()
        job.progress.percent = 100
        job.progress.message = "Complete!"

        _db_persist_job_sync(
            job_id,
            status=SimulationStatus.COMPLETED.value,
            progress_pct=100.0,
            progress_phase="complete",
            progress_message="Complete!",
            result=job.result,
            end_time=datetime.now(timezone.utc),
        )

    except InterruptedError:
        job.status = SimulationStatus.CANCELLED
        job.end_time = time.time()
        job.error = "Cancelled by user"
        _db_persist_job_sync(
            job_id,
            status=SimulationStatus.CANCELLED.value,
            error=job.error,
            end_time=datetime.now(timezone.utc),
        )
    except Exception as e:
        job.status = SimulationStatus.FAILED
        job.end_time = time.time()
        job.error = str(e)
        _db_persist_job_sync(
            job_id,
            status=SimulationStatus.FAILED.value,
            error=job.error,
            end_time=datetime.now(timezone.utc),
        )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def start_simulation(
    scenario_dict: dict,
    num_simulations: int,
    random_seed: int = 42,
    run_sensitivity: bool = False,
    dynamics_model: str = "none",
    use_evt: bool = False,
    use_historical: bool = False,
) -> str:
    """Start a simulation in a background thread.

    Args:
        scenario_dict: Scenario configuration as dictionary
        num_simulations: Number of Monte Carlo simulations
        random_seed: Random seed for reproducibility
        run_sensitivity: Whether to run sensitivity analysis
        dynamics_model: Market dynamics model
        use_evt: Whether to use Extreme Value Theory for tail modeling
        use_historical: Whether to use historical bootstrap returns

    Returns:
        job_id: Unique identifier for this simulation job
    """
    scenario_id = scenario_dict.get('id', 'unknown')
    _cancel_scenario_jobs(scenario_id)

    job_id = f"sim_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}"

    job = SimulationJob(
        job_id=job_id,
        scenario_id=scenario_id,
        num_simulations=num_simulations,
    )

    # Clean up old completed jobs in memory to prevent unbounded growth
    MAX_COMPLETED_JOBS = 10
    with _simulations_lock:
        completed = [(k, v) for k, v in _running_simulations.items() if v.is_complete]
        if len(completed) > MAX_COMPLETED_JOBS:
            for k, _ in completed[:-MAX_COMPLETED_JOBS]:
                del _running_simulations[k]
        _running_simulations[job_id] = job

    # Persist initial state to DB
    _db_persist_job_sync(
        job_id,
        scenario_id=scenario_id,
        num_simulations=num_simulations,
        status=SimulationStatus.PENDING.value,
    )

    future = _executor.submit(
        _run_simulation_worker,
        job_id,
        scenario_dict,
        num_simulations,
        random_seed,
        run_sensitivity,
        dynamics_model,
        use_evt,
        use_historical,
    )
    job.future = future

    return job_id


def _cancel_scenario_jobs(scenario_id: str) -> int:
    """Cancel all running jobs for a scenario. Returns count cancelled."""
    cancelled = 0
    with _simulations_lock:
        for job in _running_simulations.values():
            if job.scenario_id == scenario_id and job.is_running:
                job.request_cancel()
                cancelled += 1
    return cancelled


def get_job(job_id: str) -> Optional[SimulationJob]:
    """Get a simulation job by ID (in-memory only for active jobs)."""
    with _simulations_lock:
        return _running_simulations.get(job_id)


def get_job_progress(job_id: str) -> Optional[dict]:
    """Get progress info for a job as a dict.

    Checks in-memory state first (for live progress), then falls back to
    the database for historical / recovered jobs.
    """
    with _simulations_lock:
        job = _running_simulations.get(job_id)

    if job:
        return {
            'job_id': job.job_id,
            'status': job.status.value,
            'percent': job.progress.percent,
            'phase': job.progress.phase,
            'current_year': job.progress.current_year,
            'total_years': job.progress.total_years,
            'chunk_current': job.progress.chunk_current,
            'chunk_total': job.progress.chunk_total,
            'eta_seconds': job.progress.eta_seconds,
            'message': job.progress.message,
            'elapsed_seconds': job.elapsed_seconds,
            'num_simulations': job.num_simulations,
            'is_complete': job.is_complete,
            'error': job.error,
        }

    # Fallback: try the database
    try:
        db_job = _run_async(_db_get_job(job_id))
    except Exception:
        db_job = None

    if db_job is None:
        return None

    elapsed = 0.0
    if db_job.get("start_time") and db_job.get("end_time"):
        elapsed = (db_job["end_time"] - db_job["start_time"]).total_seconds()

    return {
        'job_id': db_job["job_id"],
        'status': db_job["status"],
        'percent': db_job.get("progress_pct", 0.0),
        'phase': db_job.get("progress_phase", ""),
        'current_year': 0,
        'total_years': 0,
        'chunk_current': 0,
        'chunk_total': 1,
        'eta_seconds': None,
        'message': db_job.get("progress_message", ""),
        'elapsed_seconds': elapsed,
        'num_simulations': db_job.get("num_simulations", 0),
        'is_complete': db_job["status"] in ("completed", "failed", "cancelled", "interrupted"),
        'error': db_job.get("error"),
    }


def get_job_result(job_id: str) -> Optional[dict]:
    """Get the result of a completed job (in-memory, then DB fallback)."""
    with _simulations_lock:
        job = _running_simulations.get(job_id)

    if job:
        if job.status != SimulationStatus.COMPLETED:
            return None
        return job.result

    # Fallback: database
    try:
        db_job = _run_async(_db_get_job(job_id))
    except Exception:
        db_job = None

    if db_job and db_job["status"] == SimulationStatus.COMPLETED.value:
        return db_job.get("result")
    return None


def cancel_job(job_id: str) -> bool:
    """Cancel a running job."""
    with _simulations_lock:
        job = _running_simulations.get(job_id)
        if not job or job.is_complete:
            return False

        job.request_cancel()

        future = job.future
        if future and not future.done():
            future.cancel()
            try:
                future.result(timeout=2.0)
            except (TimeoutError, Exception):
                pass

    return True


def cleanup_old_in_memory_jobs(max_age_seconds: float = 3600) -> int:
    """Remove completed/cancelled jobs older than max_age_seconds from memory."""
    now = time.time()
    to_remove = []

    with _simulations_lock:
        for job_id, job in _running_simulations.items():
            if job.is_complete and job.end_time:
                if now - job.end_time > max_age_seconds:
                    to_remove.append(job_id)

        for job_id in to_remove:
            del _running_simulations[job_id]

    return len(to_remove)


def get_active_job_for_scenario(scenario_id: str) -> Optional[str]:
    """Get the job_id of any running (non-cancelled) simulation for a scenario."""
    with _simulations_lock:
        for job_id, job in _running_simulations.items():
            if job.scenario_id == scenario_id and job.is_running and not job.cancel_requested:
                return job_id
    return None


def has_running_simulation() -> bool:
    """Check if any simulation is currently running."""
    with _simulations_lock:
        return any(job.is_running and not job.cancel_requested for job in _running_simulations.values())
