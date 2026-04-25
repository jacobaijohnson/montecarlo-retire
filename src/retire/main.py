"""FastAPI application entry point."""

import logging
import uvicorn
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, APIRouter
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from retire.config import settings
from retire.db.engine import init_db
from retire.guards import startup_security_check
from retire.api import (
    scenarios_router,
    simulations_router,
    comparisons_router,
    advisor_router,
    auth_router,
)

logger = logging.getLogger(__name__)


def _validate_cors_origins(origins: list[str], allow_credentials: bool) -> list[str]:
    """
    Reject dangerous wildcard/null CORS origins when credentials are enabled.

    Combining allow_credentials=True with origin="*" or origin="null" is
    forbidden by the CORS spec and many browsers will reject it. Fail loudly
    at startup rather than silently misconfigure the server.
    """
    if allow_credentials:
        for o in origins:
            if o in ("*", "null"):
                raise ValueError(
                    f"CORS origin {o!r} cannot be combined with allow_credentials=True. "
                    "Set RETIRE_CORS_ORIGINS to explicit domain(s)."
                )
    return origins


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    # Startup
    logger.info(f"Starting {settings.app_name} in {settings.env.value} mode")
    logger.info(f"Auth mode: {settings.auth_mode.value}")

    # Safely log database info (mask credentials)
    db_url = settings.database_url
    try:
        from urllib.parse import urlparse

        parsed = urlparse(db_url)
        safe_url = f"{parsed.scheme}://{parsed.hostname}:{parsed.port or 5432}/{parsed.path.lstrip('/')}"
        logger.info(f"Database: {safe_url}")
    except Exception:
        logger.info("Database: configured")

    # Production security checks
    if settings.is_production:
        if settings.auth_secret_key_is_auto_generated:
            raise RuntimeError(
                "CRITICAL: RETIRE_AUTH_SECRET_KEY must be set in production. "
                "Auto-generated keys invalidate all JWTs on restart. "
                'Generate a key with: python -c "import secrets; print(secrets.token_urlsafe(32))"'
            )
        # Exact set membership — substring match is too broad and can produce
        # false positives (e.g. "notlocalhost.example.com" would match).
        cors_origins_set = set(settings.cors_origins_list)
        localhost_origins = {
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
            "http://localhost",
            "http://127.0.0.1",
        }
        if cors_origins_set & localhost_origins:
            logger.warning(
                "CORS origins contain localhost in production - security risk!"
            )
    else:
        if settings.auth_secret_key_is_auto_generated:
            logger.warning(
                "Auth secret key is auto-generated. JWTs will be invalidated on restart. "
                "Set RETIRE_AUTH_SECRET_KEY for persistent sessions."
            )

    await init_db()

    # Enable SQLite WAL mode for better concurrent read performance
    # WAL allows readers and writers to operate simultaneously without blocking.
    # This is especially important with multiple uvicorn workers.
    try:
        db_url = settings.database_url
        if db_url.startswith("sqlite"):
            from retire.db.engine import engine as db_engine

            async with db_engine.connect() as conn:
                await conn.execute(text("PRAGMA journal_mode=WAL"))
                await conn.execute(text("PRAGMA synchronous=NORMAL"))
                await conn.execute(text("PRAGMA busy_timeout=5000"))
                result = await conn.execute(text("PRAGMA journal_mode"))
                mode = result.scalar()
                logger.info(f"SQLite WAL mode enabled (journal_mode={mode})")
    except Exception as e:
        logger.warning(f"Failed to enable SQLite WAL mode: {e}")

    # Seed admin account from ADMIN_EMAIL / ADMIN_PASSWORD env vars
    # Runs on every startup; idempotent (no-op if admin already exists)
    try:
        from retire.auth.seed import seed_admin
        from retire.db.engine import get_async_session_factory

        factory = get_async_session_factory()
        async with factory() as session:
            await seed_admin(session)
            await session.commit()
    except Exception as e:
        logger.error(f"Admin seed failed: {e}")
        # Non-fatal: app can still start, user can register manually

    # Initialize JWKS verifier for Better Auth JWT bridge
    if settings.jwks_enabled:
        try:
            from retire.auth.jwks_verifier import init_jwks_verifier

            init_jwks_verifier(
                frontend_url=settings.frontend_url,
                issuer=settings.frontend_url,
            )
            logger.info(
                f"JWKS verifier initialized for frontend: {settings.frontend_url}"
            )
        except Exception as e:
            logger.warning(f"Failed to initialize JWKS verifier: {e}")

    # Runtime security guards
    try:
        startup_security_check(app, fail_on_violation=settings.is_production)
    except RuntimeError:
        if settings.is_production:
            raise
        logger.warning("Security guard check failed, continuing in dev mode")
    except Exception as e:
        logger.warning(f"Security guard check error: {e}")

    # Recover any simulation jobs that were in-flight during the last shutdown
    try:
        from utils.background_simulation import (
            recover_interrupted_jobs,
            cleanup_old_jobs,
        )

        interrupted = await recover_interrupted_jobs()
        if interrupted:
            logger.info(
                f"Marked {interrupted} orphaned simulation job(s) as interrupted"
            )
        cleaned = await cleanup_old_jobs()
        if cleaned:
            logger.info(f"Cleaned up {cleaned} old simulation job(s)")
    except Exception as e:
        logger.debug(f"Simulation job recovery skipped: {e}")

    yield

    # ---- Graceful Shutdown ----
    # s6-overlay sends SIGTERM, uvicorn drains in-flight requests (--timeout-graceful-shutdown),
    # then this cleanup runs. Close the DB engine to release connections cleanly.
    logger.info("Shutting down...")
    try:
        from retire.db.engine import engine as db_engine

        await db_engine.dispose()
        logger.info("Database connections closed")
    except Exception as e:
        logger.warning(f"Error during shutdown: {e}")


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

# CORS middleware - uses environment-configured origins.
# Validate before registering: wildcard + allow_credentials=True is forbidden.
_cors_allow_credentials = True
_cors_origins = _validate_cors_origins(
    settings.cors_origins_list, allow_credentials=_cors_allow_credentials
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=_cors_allow_credentials,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
    max_age=3600,
)

# API Version 1 Router

api_v1 = APIRouter(prefix="/api/v1")

# Include all routers under /api/v1
api_v1.include_router(auth_router, prefix="/auth", tags=["authentication"])
api_v1.include_router(scenarios_router, prefix="/scenarios", tags=["scenarios"])
api_v1.include_router(simulations_router, prefix="/simulations", tags=["simulations"])
api_v1.include_router(comparisons_router, prefix="/compare", tags=["compare"])
api_v1.include_router(advisor_router, prefix="/advisor", tags=["advisor"])

# Mount versioned API
app.include_router(api_v1)


@app.get("/health", tags=["health"])
async def health_check():
    """
    Health check endpoint with database connectivity verification.

    Returns the API health status and database connection state.
    Use this endpoint for load balancer health checks and monitoring.
    """
    try:
        from retire.db.engine import engine as db_engine

        async with db_engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return {"status": "healthy", "database": "connected", "version": "1.0.0"}
    except Exception as e:
        logger.error(f"Health check database connection failed: {e}")
        return JSONResponse(
            status_code=503,
            content={
                "status": "degraded",
                "database": "unavailable",
                "version": "1.0.0",
            },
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
    uvicorn.run(
        "retire.main:app",
        host=settings.host,
        port=settings.port,
        reload=True,
    )


if __name__ == "__main__":
    run()
