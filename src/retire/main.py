"""FastAPI application entry point."""

import structlog
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, APIRouter
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from retire.config import settings
from retire.adapters.outbound.postgres.engine import init_db
from retire.guards import startup_security_check
from retire.observability import configure_logging, RequestIDMiddleware
from retire.observability.metrics import metrics_router
from retire.adapters.inbound.http import (
    scenarios_router,
    simulations_router,
    comparisons_router,
    advisor_router,
    auth_router,
    jobs_router,
)

# Configure structlog early so that all downstream imports log in the right
# format.  This must run before any logger is created.
configure_logging()

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    # Startup
    logger.info("starting", app=settings.app_name, env=settings.env.value, auth_mode=settings.auth_mode.value)

    # Safely log database info (mask credentials)
    db_url = settings.database_url
    try:
        from urllib.parse import urlparse

        parsed = urlparse(db_url)
        safe_url = f"{parsed.scheme}://{parsed.hostname}:{parsed.port or 5432}/{parsed.path.lstrip('/')}"
        logger.info("database configured", url=safe_url)
    except Exception:
        logger.info("database configured")

    # Production security checks
    if settings.is_production:
        if settings.auth_secret_key_is_auto_generated:
            raise RuntimeError(
                "CRITICAL: RETIRE_AUTH_SECRET_KEY must be set in production. "
                "Auto-generated keys invalidate all JWTs on restart. "
                'Generate a key with: python -c "import secrets; print(secrets.token_urlsafe(32))"'
            )
        if "localhost" in settings.cors_origins:
            logger.warning("cors_origins contains localhost in production")
    else:
        if settings.auth_secret_key_is_auto_generated:
            logger.warning(
                "auth_secret_key is auto-generated — JWTs invalidated on restart; "
                "set RETIRE_AUTH_SECRET_KEY for persistent sessions"
            )

    await init_db()

    # Enable SQLite WAL mode for better concurrent read performance
    try:
        db_url = settings.database_url
        if db_url.startswith("sqlite"):
            from retire.adapters.outbound.postgres.engine import engine as db_engine

            async with db_engine.connect() as conn:
                await conn.execute(text("PRAGMA journal_mode=WAL"))
                await conn.execute(text("PRAGMA synchronous=NORMAL"))
                await conn.execute(text("PRAGMA busy_timeout=5000"))
                result = await conn.execute(text("PRAGMA journal_mode"))
                mode = result.scalar()
                logger.info("sqlite wal enabled", journal_mode=mode)
    except Exception as e:
        logger.warning("sqlite wal setup failed", error=str(e))

    # Seed admin account from ADMIN_EMAIL / ADMIN_PASSWORD env vars
    try:
        from retire.auth.seed import seed_admin
        from retire.adapters.outbound.postgres.engine import get_async_session_factory

        factory = get_async_session_factory()
        async with factory() as session:
            await seed_admin(session)
            await session.commit()
    except Exception as e:
        logger.error("admin seed failed", error=str(e))

    # Initialize JWKS verifier for Better Auth JWT bridge
    if settings.jwks_enabled:
        try:
            from retire.adapters.outbound.better_auth.jwks_verifier import init_jwks_verifier

            init_jwks_verifier(
                frontend_url=settings.frontend_url,
                issuer=settings.frontend_url,
            )
            logger.info("jwks verifier initialized", frontend_url=settings.frontend_url)
        except Exception as e:
            logger.warning("jwks verifier init failed", error=str(e))

    # Runtime security guards
    try:
        startup_security_check(app, fail_on_violation=settings.is_production)
    except RuntimeError:
        if settings.is_production:
            raise
        logger.warning("security guard check failed — continuing in dev mode")
    except Exception as e:
        logger.warning("security guard check error", error=str(e))

    # Recover any simulation jobs that were in-flight during the last shutdown
    try:
        from retire.adapters.outbound.postgres.jobs import recover_interrupted_jobs
        from retire.adapters.outbound.postgres.engine import get_async_session_factory

        _sf = get_async_session_factory()
        interrupted = await recover_interrupted_jobs(_sf)
        if interrupted:
            logger.info("orphaned jobs recovered", count=interrupted)
    except Exception as e:
        logger.debug("simulation job recovery skipped", reason=str(e))

    yield

    # ---- Graceful Shutdown ----
    logger.info("shutting down")
    try:
        from retire.adapters.outbound.postgres.engine import engine as db_engine

        await db_engine.dispose()
        logger.info("database connections closed")
    except Exception as e:
        logger.warning("error during shutdown", error=str(e))


# OpenAPI Configuration

OPENAPI_TAGS = [
    {
        "name": "authentication",
        "description": "User authentication, registration, JWT tokens, API keys, and OAuth flows.",
    },
    {
        "name": "scenarios",
        "description": "Retirement scenarios CRUD operations. Create, read, update, delete, and clone scenarios.",
    },
    {
        "name": "simulations",
        "description": "Monte Carlo simulations for retirement planning. Run projections and analyze outcomes.",
    },
    {
        "name": "compare",
        "description": "Compare multiple scenarios side-by-side to evaluate different retirement strategies.",
    },
    {
        "name": "advisor",
        "description": "AI-powered retirement advice and recommendations based on your scenarios.",
    },
    {
        "name": "health",
        "description": "Liveness and readiness probes for container orchestration and load balancers.",
    },
]

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="""
# Monte Carlo Retire API

A comprehensive retirement planning API with Monte Carlo simulations, tax optimization,
and multi-user support.

## Features

- **Monte Carlo Simulations**: Run thousands of market scenarios to estimate retirement success probability
- **Tax Optimization**: Federal and state tax calculations with Roth conversion strategies
- **Multiple Withdrawal Strategies**: Fixed percentage, VPW, guardrails, CAPE-adjusted, and floor-ceiling
- **Account Support**: 401(k), IRA, Roth IRA, HSA, and taxable brokerage accounts
- **Social Security**: Benefit estimation with taxation calculations

## Authentication

The API supports multiple authentication methods:
- **Better Auth (JWKS)**: Primary authentication via the Next.js frontend
- **JWT Tokens**: Short-lived access tokens with refresh capability (HS256 fallback)

## Versioning

This API uses URL versioning. Current version: **v1**

All endpoints are prefixed with `/api/v1/`
    """,
    lifespan=lifespan,
    openapi_tags=OPENAPI_TAGS,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

# CORS wildcard-origin guard: prevent wildcard + credentials (a common misconfiguration)
def _validate_cors_origins(
    origins: list[str], *, allow_credentials: bool = True
) -> list[str]:
    """Reject wildcard or 'null' origins when credentials are enabled."""
    if allow_credentials:
        dangerous = {"*", "null"}
        if dangerous & set(origins):
            raise ValueError(
                f"Origins {dangerous & set(origins)} cannot be combined with "
                "allow_credentials=True \u2014 browsers will reject the response."
            )
    return origins


# CORS middleware — must come before RequestIDMiddleware so that preflight
# responses also carry the X-Request-ID header.
_validated_origins = _validate_cors_origins(
    settings.cors_origins_list, allow_credentials=True
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_validated_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
    max_age=3600,
)

# Request-ID middleware: generates / propagates X-Request-ID and binds
# structured logging context for the duration of every request.
app.add_middleware(RequestIDMiddleware)

# API Version 1 Router

api_v1 = APIRouter(prefix="/api/v1")

# Include all routers under /api/v1
api_v1.include_router(auth_router, prefix="/auth", tags=["authentication"])
api_v1.include_router(scenarios_router, prefix="/scenarios", tags=["scenarios"])
api_v1.include_router(simulations_router, prefix="/simulations", tags=["simulations"])
api_v1.include_router(comparisons_router, prefix="/compare", tags=["compare"])
api_v1.include_router(advisor_router, prefix="/advisor", tags=["advisor"])
api_v1.include_router(jobs_router, prefix="/jobs", tags=["jobs"])

# Mount versioned API
app.include_router(api_v1)

# Prometheus /metrics endpoint (auth-gated via RETIRE_METRICS_TOKEN)
app.include_router(metrics_router)


# ---------------------------------------------------------------------------
# Health endpoints
# ---------------------------------------------------------------------------

@app.get("/live", tags=["health"])
async def liveness():
    """Liveness probe — returns 200 immediately if the process is alive.

    Use this for container liveness checks that should restart the pod only
    when the process itself is dead or deadlocked.  No external dependency
    checks are performed here.
    """
    return {"status": "alive"}


@app.get("/ready", tags=["health"])
async def readiness():
    """Readiness probe — verifies external dependencies before accepting traffic.

    Checks performed:

    * **Database** — executes ``SELECT 1`` via the async engine.
    * **JWKS** — fetches ``<frontend_url>/api/auth/jwks`` (only when
      ``RETIRE_JWKS_ENABLED=true``).
    * **Alembic** — reports whether the DB schema is at the migration head
      (non-fatal when Alembic is not yet bootstrapped).
    * **Ollama** — pings the Ollama health endpoint (only when the advisor
      feature is configured).

    Returns ``200`` when all enabled checks pass; ``503`` otherwise.
    """
    import httpx

    checks: dict = {}
    ok = True

    # --- Database ---
    try:
        from retire.adapters.outbound.postgres.engine import engine as db_engine
        async with db_engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as e:
        checks["database"] = f"error: {e}"
        ok = False

    # --- JWKS ---
    if settings.jwks_enabled:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                r = await client.get(f"{settings.frontend_url}/api/auth/jwks")
                r.raise_for_status()
            checks["jwks"] = "ok"
        except Exception as e:
            checks["jwks"] = f"error: {e}"
            ok = False

    # --- Alembic migration head ---
    try:
        from pathlib import Path as _Path
        if _Path("alembic.ini").exists():
            from alembic.config import Config as _AlembicConfig
            from alembic.runtime.migration import MigrationContext
            from alembic.script import ScriptDirectory
            from retire.adapters.outbound.postgres.engine import engine as db_engine
            cfg = _AlembicConfig("alembic.ini")
            script = ScriptDirectory.from_config(cfg)
            expected_heads = set(script.get_heads())
            async with db_engine.connect() as conn:
                # MigrationContext needs a sync connection
                sync_conn = await conn.get_raw_connection()
                ctx = MigrationContext.configure(sync_conn.driver_connection)
                current_heads = set(ctx.get_current_heads())
            if expected_heads and current_heads == expected_heads:
                checks["alembic"] = "at_head"
            else:
                checks["alembic"] = f"pending_upgrade (current={current_heads}, head={expected_heads})"
                ok = False
        else:
            checks["alembic"] = "not_configured"
    except Exception as e:
        checks["alembic"] = f"check_error: {e}"
        # Alembic check failure is non-fatal (P1.2 not yet landed)

    # --- Ollama (when configured) ---
    ollama_host: str = "http://localhost:11434"
    try:
        from retire.domain.ollama_advisor import check_ollama_status  # type: ignore[import]
        ollama_status = await check_ollama_status(host=ollama_host)
        if ollama_status.get("available"):
            checks["ollama"] = "ok"
        else:
            checks["ollama"] = "unavailable (non-fatal)"
    except Exception:
        pass  # Ollama is optional; skip if advisor not installed

    if not ok:
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "checks": checks},
        )
    return {"status": "ready", "checks": checks}

@app.get("/health", tags=["health"])
async def health_check():
    """Legacy health endpoint — kept for backward compatibility.

    Prefer ``/live`` or ``/ready`` for new integrations.
    """
    try:
        from retire.adapters.outbound.postgres.engine import engine as db_engine

        async with db_engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return {"status": "healthy", "database": "connected", "version": "1.0.0"}
    except Exception as e:
        logger.error("health check db failure", error=str(e))
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "database": "unavailable", "version": "1.0.0"},
        )


@app.get("/", include_in_schema=False)
async def root():
    """Redirect to API documentation."""
    return RedirectResponse(url="/docs")


@app.get("/api", include_in_schema=False)
async def api_root():
    """API root - redirect to v1 documentation."""
    return {
        "message": "Monte Carlo Retire API",
        "version": "1.0.0",
        "docs": "/docs",
        "v1": "/api/v1",
    }


# Static files
static_dir = Path(__file__).parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


def run():
    """Run the development server."""
    import uvicorn
    uvicorn.run(
        "retire.main:app",
        host=settings.host,
        port=settings.port,
        reload=True,
    )


if __name__ == "__main__":
    run()
