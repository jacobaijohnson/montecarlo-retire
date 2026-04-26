"""Architectural tests verifying security, rate limiting, error handling, and code consistency."""

import ast
import inspect
import re
from pathlib import Path
from typing import Set

from fastapi.routing import APIRoute
from starlette.testclient import TestClient

from retire.main import app


AUTH_EXEMPT_PATHS: Set[str] = {
    "/",
    "/health",
    "/docs",
    "/openapi.json",
    "/redoc",
    "/api",
    "/api/v1/auth/login",
    "/api/v1/auth/login/json",
    "/api/v1/auth/register",
    "/api/v1/auth/logout",
    "/api/v1/auth/refresh",
    "/api/v1/auth/setup/status",
    "/api/v1/auth/setup/create-admin",
}

MUTATING_METHODS: Set[str] = {"POST", "PUT", "DELETE", "PATCH"}

RATE_LIMITED_PATHS: Set[str] = {
    "/api/v1/auth/login",
    "/api/v1/auth/login/json",
    "/api/v1/auth/register",
    "/api/v1/auth/setup/create-admin",
}

PROJECT_ROOT = Path(__file__).parent.parent
SRC_ROOT = PROJECT_ROOT / "src" / "retire"
TEST_ROOT = PROJECT_ROOT / "tests"


def _normalize(path: str) -> str:
    """Strip trailing slash, treating bare '/' as '/'."""
    return path.rstrip("/") or "/"


def _has_auth_dependency(route: APIRoute) -> bool:
    """Check if a route requires authentication via any supported pattern."""
    for dep in route.dependencies:
        dep_repr = repr(dep.dependency)
        if any(name in dep_repr for name in ("require_auth", "get_current_user",
                                              "get_current_active_user", "require_role")):
            return True

    if hasattr(route, "dependant") and hasattr(route.dependant, "dependencies"):
        for sub_dep in route.dependant.dependencies:
            dep_fn = sub_dep.call
            qualname = getattr(dep_fn, "__qualname__", "")
            name = getattr(dep_fn, "__name__", "")
            dep_repr = repr(dep_fn)

            if any(tok in qualname for tok in ("require_auth", "require_role",
                                               "get_current_user", "get_current_active_user")):
                return True
            if any(tok in name for tok in ("require_auth", "get_current_user",
                                           "get_current_active_user")):
                return True
            if any(tok in dep_repr for tok in ("require_auth", "get_current_user",
                                               "get_current_active_user")):
                return True

    endpoint = route.endpoint
    sig = inspect.signature(endpoint)
    for param in sig.parameters.values():
        ann = param.annotation
        ann_str = str(ann) if ann != inspect.Parameter.empty else ""
        if "User" in ann_str:
            return True

    return False


def _has_rate_limit_dependency(route: APIRoute) -> bool:
    """Check if a route has a rate-limiting dependency."""
    for dep in route.dependencies:
        dep_repr = repr(dep.dependency)
        if any(tok in dep_repr for tok in ("rate_limit", "RateLimiter", "throttle")):
            return True

    if hasattr(route, "dependant") and hasattr(route.dependant, "dependencies"):
        for sub_dep in route.dependant.dependencies:
            qualname = getattr(sub_dep.call, "__qualname__", "")
            dep_repr = repr(sub_dep.call)
            if any(tok in qualname for tok in ("rate_limit",)):
                return True
            if any(tok in dep_repr for tok in ("rate_limit",)):
                return True

    return False


def _scan_python_files(root: Path, pattern: str) -> list[tuple[Path, int, str]]:
    """Scan Python files for a regex pattern, returning (file, line, content) tuples."""
    matches = []
    compiled = re.compile(pattern)
    for py_file in root.rglob("*.py"):
        try:
            content = py_file.read_text()
            for i, line in enumerate(content.splitlines(), start=1):
                if compiled.search(line):
                    matches.append((py_file, i, line.strip()))
        except Exception:
            continue
    return matches


class TestRouteSecurityArchitecture:
    """Verify FastAPI routes have appropriate security controls."""

    def test_all_write_endpoints_require_auth(self):
        """Every mutating endpoint must require authentication unless explicitly exempt."""
        violations = []

        for route in app.routes:
            if not isinstance(route, APIRoute):
                continue

            path = _normalize(route.path)
            if path in AUTH_EXEMPT_PATHS or f"{path}/" in AUTH_EXEMPT_PATHS:
                continue

            mutating = route.methods & MUTATING_METHODS
            if not mutating:
                continue

            if not _has_auth_dependency(route):
                violations.append(
                    f"{', '.join(sorted(mutating))} {route.path} — missing auth dependency"
                )

        assert not violations, (
            f"Found {len(violations)} endpoint(s) without authentication:\n"
            + "\n".join(f"  - {v}" for v in violations)
        )

    def test_auth_endpoints_have_rate_limiting(self):
        """Login and registration endpoints must have rate limiting."""
        violations = []

        for route in app.routes:
            if not isinstance(route, APIRoute):
                continue

            path = _normalize(route.path)
            if path not in RATE_LIMITED_PATHS and f"{path}/" not in RATE_LIMITED_PATHS:
                continue

            if not _has_rate_limit_dependency(route):
                violations.append(f"{route.path} — missing rate limiting")

        assert not violations, (
            f"Found {len(violations)} auth endpoint(s) without rate limiting:\n"
            + "\n".join(f"  - {v}" for v in violations)
        )

    def test_health_check_does_not_leak_errors(self):
        """Health check must not expose internal error details on failure."""
        from unittest.mock import patch, MagicMock

        # Build a mock async engine whose .connect() raises a detailed error
        mock_engine = MagicMock()
        mock_engine.connect.side_effect = RuntimeError(
            "Connection refused to postgres:5432/retire"
        )

        with patch("retire.db.engine.engine", mock_engine):
            client = TestClient(app, raise_server_exceptions=False)
            response = client.get("/health")

        body = response.text.lower()

        # Must NOT contain internal details
        assert "connection refused" not in body
        assert "postgres" not in body
        assert "traceback" not in body
        assert "runtimeerror" not in body

        # Must return a generic degraded status
        data = response.json()
        assert data["status"] in ("degraded", "unhealthy")


class TestCodeConsistency:
    """Verify source code follows consistent patterns and avoids known anti-patterns."""

    def test_no_substring_filing_status_checks(self):
        """Filing status checks must use equality, not substring matching."""
        pattern = r"""['"](?:married|single)['"]\s+in\s+"""
        matches = _scan_python_files(SRC_ROOT, pattern)

        assert not matches, (
            f"Found {len(matches)} substring-based filing status check(s):\n"
            + "\n".join(
                f"  - {m[0].relative_to(PROJECT_ROOT)}:{m[1]}: {m[2]}"
                for m in matches
            )
            + "\n\nUse equality checks instead: status == 'married_filing_jointly'"
        )

    def test_no_hardcoded_paths_in_tests(self):
        """Test files must not contain absolute paths."""
        patterns = [
            r"/Users/\w+",
            r"/home/\w+",
            r"C:\\\\Users\\\\",
        ]

        all_matches = []
        for pattern in patterns:
            matches = _scan_python_files(TEST_ROOT, pattern)
            all_matches.extend(matches)

        # Exclude this file's own scan_python_files call and config constants
        all_matches = [
            m for m in all_matches
            if m[0].name != "test_architecture.py"
        ]

        assert not all_matches, (
            f"Found {len(all_matches)} hardcoded path(s) in tests:\n"
            + "\n".join(
                f"  - {m[0].relative_to(PROJECT_ROOT)}:{m[1]}: {m[2]}"
                for m in all_matches
            )
            + "\n\nUse tmp_path fixture or pathlib.Path(__file__).parent"
        )


class TestTestQuality:
    """Verify test files don't contain trivial assertions that always pass."""

    def test_no_trivial_constant_assertions(self):
        """Tests must not assert on constant expressions (assert True, assert 1 == 1)."""
        violations = []

        for test_file in TEST_ROOT.rglob("test_*.py"):
            if test_file.name == "test_architecture.py":
                continue
            try:
                content = test_file.read_text()
                tree = ast.parse(content)
            except Exception:
                continue

            for node in ast.walk(tree):
                if not isinstance(node, ast.Assert):
                    continue

                test_expr = node.test

                if isinstance(test_expr, ast.Constant):
                    violations.append(
                        f"{test_file.relative_to(PROJECT_ROOT)}:{node.lineno}: "
                        f"assert {test_expr.value!r}"
                    )
                elif isinstance(test_expr, ast.Compare):
                    left = test_expr.left
                    comparators = test_expr.comparators
                    if isinstance(left, ast.Constant) and all(
                        isinstance(c, ast.Constant) for c in comparators
                    ):
                        violations.append(
                            f"{test_file.relative_to(PROJECT_ROOT)}:{node.lineno}: "
                            f"constant comparison in assert"
                        )

        assert not violations, (
            f"Found {len(violations)} trivial assertion(s):\n"
            + "\n".join(f"  - {v}" for v in violations)
            + "\n\nTests should assert on computed values, not constants"
        )


class TestOwnerScopingArchitecture:
    """Assert that every scenario-scoped route resolves to an owner-scoped query."""

    # API modules that contain scenario-scoped routes
    _SCENARIO_API_FILES = [
        SRC_ROOT / "api" / "scenarios.py",
        SRC_ROOT / "api" / "simulations.py",
        SRC_ROOT / "api" / "comparisons.py",
        SRC_ROOT / "api" / "advisor.py",
    ]

    @staticmethod
    def _route_fns_with_scenario_id(source: str) -> list[ast.FunctionDef]:
        """Return all async route functions that accept a `scenario_id` parameter."""
        tree = ast.parse(source)
        fns = []
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            # Must have a decorator (i.e. be a route)
            if not node.decorator_list:
                continue
            # Must have scenario_id in its parameters
            param_names = [a.arg for a in node.args.args]
            if "scenario_id" in param_names:
                fns.append(node)
        return fns

    @staticmethod
    def _has_user_id_kwarg(fn: ast.FunctionDef) -> bool:
        """Return True if the function body contains a call with `user_id=` keyword arg."""
        for node in ast.walk(fn):
            if not isinstance(node, ast.Call):
                continue
            for kw in node.keywords:
                if kw.arg == "user_id":
                    return True
        return False

    def test_every_scenario_route_is_owner_scoped(self):
        """AST walk: every route that accepts scenario_id must pass user_id= to a repo call.

        This detects regressions where a new endpoint is added without the
        owner-scoping guard.
        """
        violations: list[str] = []

        for api_file in self._SCENARIO_API_FILES:
            if not api_file.exists():
                continue
            source = api_file.read_text()
            route_fns = self._route_fns_with_scenario_id(source)

            for fn in route_fns:
                if not self._has_user_id_kwarg(fn):
                    violations.append(
                        f"{api_file.relative_to(PROJECT_ROOT)}:"
                        f"{fn.lineno}: `{fn.name}` has scenario_id but no user_id= kwarg"
                    )

        assert not violations, (
            f"Found {len(violations)} scenario-scoped route(s) missing owner-scoped "
            f"repository call:\n" + "\n".join(f"  - {v}" for v in violations)
        )


class TestErrorExposure:
    """Verify API code doesn't expose internal error details to clients."""

    def test_no_str_exception_in_api(self):
        """API except blocks must not use str(e) — may leak internal details."""
        api_root = SRC_ROOT / "api"
        violations = []

        for py_file in api_root.rglob("*.py"):
            try:
                content = py_file.read_text()
                tree = ast.parse(content)
            except Exception:
                continue

            for node in ast.walk(tree):
                if not isinstance(node, ast.ExceptHandler):
                    continue

                exc_name = node.name
                if not exc_name:
                    continue

                for child in ast.walk(node):
                    if isinstance(child, ast.Call):
                        if (
                            isinstance(child.func, ast.Name)
                            and child.func.id == "str"
                            and len(child.args) == 1
                            and isinstance(child.args[0], ast.Name)
                            and child.args[0].id == exc_name
                        ):
                            violations.append(
                                f"{py_file.relative_to(PROJECT_ROOT)}:{child.lineno}: "
                                f"str({exc_name}) in except block"
                            )

        assert not violations, (
            f"Found {len(violations)} str(exception) usage(s) in API code:\n"
            + "\n".join(f"  - {v}" for v in violations)
            + "\n\nUse generic error messages instead of exposing exception details"
        )
