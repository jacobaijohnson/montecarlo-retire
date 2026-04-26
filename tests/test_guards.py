"""Behavioral tests for retire.guards.

Refs: Backend review §Coverage gaps, §High guards.py; Plan Phase 8.2d
"""


import pytest
from fastapi import Depends, FastAPI
from fastapi.routing import APIRoute

from retire.guards import (
    AUTH_EXEMPT_PATHS,
    RATE_LIMITED_PATHS,
    _has_auth_dependency,
    _normalize_path,
    startup_security_check,
    verify_auth_on_write_endpoints,
    verify_no_error_leakage,
    verify_worker_count_for_rate_limiter,
)


# ---------------------------------------------------------------------------
# _normalize_path
# ---------------------------------------------------------------------------

class TestNormalizePath:
    def test_removes_trailing_slash(self):
        assert _normalize_path("/api/v1/") == "/api/v1"

    def test_root_path_preserved(self):
        assert _normalize_path("/") == "/"

    def test_no_trailing_slash_unchanged(self):
        assert _normalize_path("/health") == "/health"

    def test_empty_string_becomes_root(self):
        assert _normalize_path("") == "/"


# ---------------------------------------------------------------------------
# _has_auth_dependency — false-positive detection
# ---------------------------------------------------------------------------

class TestHasAuthDependency:
    """
    Guards detect auth by checking for 'User' in parameter annotation strings.
    Backend §High: this produces false positives for types whose name contains 'User'
    as a substring (e.g., UserCreate, UserUpdate, UserOut).
    """

    def _make_route(self, endpoint) -> APIRoute:
        app = FastAPI()
        app.post("/test")(endpoint)
        return next(r for r in app.routes if getattr(r, "path", "") == "/test")

    def test_route_with_no_deps_not_detected(self):
        async def endpoint(name: str):
            return {}
        route = self._make_route(endpoint)
        assert _has_auth_dependency(route) is False

    def test_route_with_require_auth_dep_detected(self):
        def require_auth():
            pass

        async def endpoint(user=Depends(require_auth)):
            return {}
        route = self._make_route(endpoint)
        assert _has_auth_dependency(route) is True

    def test_route_with_get_current_user_dep_detected(self):
        def get_current_user():
            pass

        async def endpoint(user=Depends(get_current_user)):
            return {}
        route = self._make_route(endpoint)
        assert _has_auth_dependency(route) is True

    @pytest.mark.xfail(
        reason="Backend §High: 'User' in ann_str matches 'UserCreate', 'UserUpdate', etc. "
               "causing false positives. Post-fix should use exact class name matching "
               "against a known set of auth User models rather than substring search.",
        strict=True,
    )
    def test_auth_dep_detection_does_not_match_user_create():
        """
        'User' substring in ann_str must NOT match 'UserCreate' as an auth dependency.
        A route receiving UserCreate as a request body is NOT an authenticated route.
        """
        # Define a UserCreate class (not the auth User model)
        class UserCreate:
            """Request body for user registration — NOT an auth guard."""
            pass

        async def register_endpoint(body: UserCreate):
            return {}

        app = FastAPI()
        app.post("/api/v1/auth/register")(register_endpoint)
        route = next(r for r in app.routes if getattr(r, "path", "") == "/api/v1/auth/register")

        result = _has_auth_dependency(route)
        assert result is False, (
            "UserCreate annotation must NOT be detected as auth dependency; "
            "only actual auth User model annotations should trigger this check"
        )


# ---------------------------------------------------------------------------
# Backend §High — standalone test (also xfail)
# ---------------------------------------------------------------------------

@pytest.mark.xfail(
    reason="Backend §High: 'User' substring check matches UserCreate. See _has_auth_dependency.",
    strict=True,
)
def test_auth_dep_detection_does_not_match_user_create():
    """
    Regression: a route annotated with UserCreate must not be flagged as authenticated.
    """
    class UserCreate:
        pass

    async def endpoint(body: UserCreate):
        return {}

    app = FastAPI()
    app.post("/test-register")(endpoint)
    route = next(r for r in app.routes if getattr(r, "path", "") == "/test-register")

    assert _has_auth_dependency(route) is False, (
        "'User' in 'UserCreate' is True — false positive in auth dep detection"
    )


# ---------------------------------------------------------------------------
# verify_auth_on_write_endpoints
# ---------------------------------------------------------------------------

class TestVerifyAuthOnWriteEndpoints:
    def test_clean_app_has_no_violations(self):
        app = FastAPI()

        def require_auth():
            pass

        @app.post("/api/v1/data")
        async def create_data(user=Depends(require_auth)):
            return {}

        violations = verify_auth_on_write_endpoints(app)
        assert violations == []

    def test_unprotected_post_is_violation(self):
        app = FastAPI()

        @app.post("/api/v1/unprotected")
        async def unprotected():
            return {}

        violations = verify_auth_on_write_endpoints(app)
        assert len(violations) == 1
        assert "unprotected" in violations[0]

    def test_exempt_paths_not_flagged(self):
        app = FastAPI()

        @app.post("/api/v1/auth/login")
        async def login():
            return {}

        violations = verify_auth_on_write_endpoints(app)
        assert violations == []

    def test_get_endpoint_not_flagged(self):
        """GET endpoints don't require auth in this guard (only mutating methods)."""
        app = FastAPI()

        @app.get("/api/v1/public-data")
        async def public_data():
            return {}

        violations = verify_auth_on_write_endpoints(app)
        assert violations == []


# ---------------------------------------------------------------------------
# verify_worker_count_for_rate_limiter
# ---------------------------------------------------------------------------

class TestVerifyWorkerCount:
    def test_single_worker_no_violation(self, monkeypatch):
        monkeypatch.setenv("WEB_CONCURRENCY", "1")
        violations = verify_worker_count_for_rate_limiter()
        assert violations == []

    def test_multiple_workers_memory_backend_is_violation(self, monkeypatch):
        monkeypatch.setenv("WEB_CONCURRENCY", "4")
        monkeypatch.setenv("RATE_LIMITER_BACKEND", "memory")
        violations = verify_worker_count_for_rate_limiter()
        assert len(violations) == 1
        assert "rate limit" in violations[0].lower() or "rate_limit" in violations[0].lower()

    def test_multiple_workers_redis_backend_no_violation(self, monkeypatch):
        monkeypatch.setenv("WEB_CONCURRENCY", "4")
        monkeypatch.setenv("RATE_LIMITER_BACKEND", "redis")
        violations = verify_worker_count_for_rate_limiter()
        assert violations == []


# ---------------------------------------------------------------------------
# verify_no_error_leakage
# ---------------------------------------------------------------------------

class TestVerifyNoErrorLeakage:
    def test_debug_in_production_is_violation(self, monkeypatch):
        monkeypatch.setenv("DEBUG", "true")
        violations = verify_no_error_leakage(is_production=True)
        assert len(violations) == 1
        assert "DEBUG" in violations[0]

    def test_debug_not_set_in_production_no_violation(self, monkeypatch):
        monkeypatch.setenv("DEBUG", "false")
        violations = verify_no_error_leakage(is_production=True)
        assert violations == []

    def test_debug_in_dev_no_violation(self, monkeypatch):
        monkeypatch.setenv("DEBUG", "true")
        violations = verify_no_error_leakage(is_production=False)
        assert violations == []


# ---------------------------------------------------------------------------
# startup_security_check
# ---------------------------------------------------------------------------

def test_startup_security_check_dev_mode_does_not_raise():
    """In dev mode (fail_on_violation=False), violations must only log, not raise."""
    app = FastAPI()

    @app.post("/unprotected-write")
    async def bad_endpoint():
        return {}

    # Should not raise even with violations
    startup_security_check(app, fail_on_violation=False)


def test_startup_security_check_production_raises_on_violation():
    """In production mode (fail_on_violation=True), violations must raise RuntimeError."""
    app = FastAPI()

    @app.post("/unprotected-write")
    async def bad_endpoint():
        return {}

    with pytest.raises(RuntimeError, match="Security"):
        startup_security_check(app, fail_on_violation=True)


def test_startup_security_check_clean_app_passes():
    """A well-configured app must pass all security checks without raising."""
    app = FastAPI()

    def require_auth():
        pass

    @app.post("/api/v1/data")
    async def protected(user=Depends(require_auth)):
        return {}

    # Must not raise
    startup_security_check(app, fail_on_violation=True)


# ---------------------------------------------------------------------------
# AUTH_EXEMPT_PATHS / RATE_LIMITED_PATHS sanity
# ---------------------------------------------------------------------------

def test_auth_exempt_paths_contains_core_auth_endpoints():
    assert "/api/v1/auth/login" in AUTH_EXEMPT_PATHS
    assert "/api/v1/auth/register" in AUTH_EXEMPT_PATHS
    assert "/health" in AUTH_EXEMPT_PATHS
    assert "/docs" in AUTH_EXEMPT_PATHS


def test_rate_limited_paths_subset_of_auth_exempt():
    """All rate-limited paths must be auth-exempt (no double protection needed)."""
    for path in RATE_LIMITED_PATHS:
        assert path in AUTH_EXEMPT_PATHS, (
            f"{path} is rate-limited but not in AUTH_EXEMPT_PATHS"
        )
