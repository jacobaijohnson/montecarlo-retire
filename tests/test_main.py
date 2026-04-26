"""Behavioral tests for retire.main — lifespan, middleware, /docs production gating.

Refs: Backend review §Coverage gaps; post-P7.1, post-P2.3 fixes; Plan Phase 8.2d
"""


import pytest


# ---------------------------------------------------------------------------
# Import the app without triggering lifespan side-effects.
# We test the *configuration* of the FastAPI app object directly.
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def app():
    """Import the FastAPI app. Lifespan is NOT invoked here."""
    from retire.main import app as _app
    return _app


# ---------------------------------------------------------------------------
# test_docs_enabled_in_dev
# ---------------------------------------------------------------------------

def test_docs_enabled_in_dev(app):
    """
    In development mode (default), /docs, /redoc, and /openapi.json
    must be configured on the FastAPI app object.
    """
    assert app.docs_url == "/docs", (
        "docs_url must be '/docs' in development mode"
    )
    assert app.redoc_url == "/redoc", (
        "redoc_url must be '/redoc' in development mode"
    )
    assert app.openapi_url == "/openapi.json", (
        "openapi_url must be '/openapi.json' in development mode"
    )


# ---------------------------------------------------------------------------
# test_docs_redoc_openapi_disabled_in_production
# ---------------------------------------------------------------------------

@pytest.mark.xfail(
    reason="Production /docs gating not yet implemented: "
           "FastAPI app is constructed at import time with docs_url='/docs' hardcoded "
           "regardless of settings.env. Post-fix must conditionally set "
           "docs_url=None, redoc_url=None in production.",
    strict=True,
)
def test_docs_redoc_openapi_disabled_in_production(app):
    """
    When settings.env='production', /docs /redoc /openapi.json must return 404.
    The app currently serves docs unconditionally — this test documents the gap.
    """
    # In production the app should be constructed with docs_url=None
    assert app.docs_url is None, (
        "docs_url must be None (disabled) in production; "
        "currently hardcoded to '/docs'"
    )
    assert app.redoc_url is None, (
        "redoc_url must be None (disabled) in production"
    )


# ---------------------------------------------------------------------------
# Middleware stack
# ---------------------------------------------------------------------------

def test_cors_middleware_is_wired(app):
    """CORSMiddleware must be present in the middleware stack."""
    from starlette.middleware.cors import CORSMiddleware
    middleware_classes = [m.cls for m in app.user_middleware]
    assert CORSMiddleware in middleware_classes, (
        "CORSMiddleware not found in app.user_middleware"
    )


def test_cors_middleware_exposes_x_request_id_header(app):
    """CORSMiddleware must expose X-Request-ID in the expose_headers list."""
    from starlette.middleware.cors import CORSMiddleware
    for m in app.user_middleware:
        if m.cls is CORSMiddleware:
            exposed = m.kwargs.get("expose_headers", [])
            assert "X-Request-ID" in exposed
            return
    pytest.fail("CORSMiddleware not found")


# ---------------------------------------------------------------------------
# test_request_id_middleware_attaches_id (post-P7.1)
# ---------------------------------------------------------------------------

@pytest.mark.xfail(
    reason="post-P7.1: RequestID middleware not yet wired in retire.main — "
           "X-Request-ID header not attached to responses.",
    strict=True,
)
def test_request_id_middleware_attaches_id(app):
    """
    After P7.1 the RequestIDMiddleware must attach an X-Request-ID header
    to every response. Currently no such middleware exists in the stack.
    """
    middleware_reprs = [repr(m) for m in app.user_middleware]
    has_request_id = any(
        "RequestID" in r or "request_id" in r for r in middleware_reprs
    )
    assert has_request_id, "RequestIDMiddleware is not wired into the app"


# ---------------------------------------------------------------------------
# test_lifespan_does_not_seed_admin_in_workers (post-P2.3)
# ---------------------------------------------------------------------------

@pytest.mark.xfail(
    reason="post-P2.3: lifespan always calls seed_admin regardless of worker index. "
           "Post-fix must skip seeding on non-primary workers (WEB_CONCURRENCY > 1) "
           "to avoid race conditions.",
    strict=True,
)
def test_lifespan_does_not_seed_admin_in_workers():
    """
    When WEB_CONCURRENCY > 1, seed_admin must only run on worker index 0/1.
    Currently the lifespan runs seed_admin unconditionally on every worker.
    """
    import inspect
    from retire.main import lifespan

    source = inspect.getsource(lifespan)
    # Post-fix: source must check WEB_CONCURRENCY or worker index
    assert "WEB_CONCURRENCY" in source or "worker_id" in source or "WORKER_ID" in source, (
        "lifespan does not check worker count before seeding admin; "
        "all workers will race to seed on startup"
    )


# ---------------------------------------------------------------------------
# Router structure
# ---------------------------------------------------------------------------

def test_api_v1_routes_registered(app):
    """Core API routers must be registered under /api/v1/."""
    route_paths = [
        getattr(r, "path", "") for r in app.routes
    ]
    # At least some /api/v1 prefixed routes should exist
    v1_routes = [p for p in route_paths if p.startswith("/api/v1")]
    assert len(v1_routes) > 0, "No /api/v1 routes registered"


def test_health_endpoint_registered(app):
    """/health endpoint must be registered."""
    route_paths = [getattr(r, "path", "") for r in app.routes]
    assert "/health" in route_paths


def test_root_redirect_registered(app):
    """Root / endpoint must be registered."""
    route_paths = [getattr(r, "path", "") for r in app.routes]
    assert "/" in route_paths
