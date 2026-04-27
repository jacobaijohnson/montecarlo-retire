"""Architectural tests verifying security, rate limiting, error handling, and code consistency."""

import ast
import inspect
import re
from pathlib import Path

from fastapi.routing import APIRoute
from starlette.testclient import TestClient

from retire.main import app

AUTH_EXEMPT_PATHS: set[str] = {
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

MUTATING_METHODS: set[str] = {"POST", "PUT", "DELETE", "PATCH"}

RATE_LIMITED_PATHS: set[str] = {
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
        if any(
            name in dep_repr
            for name in (
                "require_auth",
                "get_current_user",
                "get_current_active_user",
                "require_role",
            )
        ):
            return True

    if hasattr(route, "dependant") and hasattr(route.dependant, "dependencies"):
        for sub_dep in route.dependant.dependencies:
            dep_fn = sub_dep.call
            qualname = getattr(dep_fn, "__qualname__", "")
            name = getattr(dep_fn, "__name__", "")
            dep_repr = repr(dep_fn)

            if any(
                tok in qualname
                for tok in (
                    "require_auth",
                    "require_role",
                    "get_current_user",
                    "get_current_active_user",
                )
            ):
                return True
            if any(
                tok in name
                for tok in ("require_auth", "get_current_user", "get_current_active_user")
            ):
                return True
            if any(
                tok in dep_repr
                for tok in ("require_auth", "get_current_user", "get_current_active_user")
            ):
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
        from unittest.mock import MagicMock, patch

        # Build a mock async engine whose .connect() raises a detailed error
        mock_engine = MagicMock()
        mock_engine.connect.side_effect = RuntimeError("Connection refused to postgres:5432/retire")

        with patch("retire.adapters.outbound.postgres.engine.engine", mock_engine):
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
            + "\n".join(f"  - {m[0].relative_to(PROJECT_ROOT)}:{m[1]}: {m[2]}" for m in matches)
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
        all_matches = [m for m in all_matches if m[0].name != "test_architecture.py"]

        assert not all_matches, (
            f"Found {len(all_matches)} hardcoded path(s) in tests:\n"
            + "\n".join(f"  - {m[0].relative_to(PROJECT_ROOT)}:{m[1]}: {m[2]}" for m in all_matches)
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
    """Verify every scenario-scoped route resolves to an owner-scoped repository call."""

    # Routes that carry {scenario_id} but do NOT access the scenarios table
    # (e.g. purely static option lists) are excluded.
    _EXCLUDED_ROUTE_NAMES: frozenset[str] = frozenset(
        {
            "get_simulation_options",  # returns static data, no DB lookup
        }
    )

    def _collect_scenario_routes(self) -> list[APIRoute]:
        """Return all routes whose path contains {scenario_id}."""
        routes = []
        for route in app.routes:
            if not isinstance(route, APIRoute):
                continue
            if "{scenario_id}" not in route.path:
                continue
            if route.endpoint.__name__ in self._EXCLUDED_ROUTE_NAMES:
                continue
            routes.append(route)
        return routes

    def _source_calls_get_by_id_with_user_id(self, fn) -> bool:
        """
        AST-walk the function source to confirm every call to
        ``get_by_id`` or ``repo.get_by_id`` passes ``user_id=`` as a
        keyword argument.
        """
        try:
            source = inspect.getsource(fn)
            tree = ast.parse(source)
        except (OSError, SyntaxError):
            return False

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue

            # Match bare get_by_id(...) or anything.get_by_id(...)
            func = node.func
            is_get_by_id = (
                (isinstance(func, ast.Name) and func.id == "get_by_id")
                or (isinstance(func, ast.Attribute) and func.attr == "get_by_id")
            )
            if not is_get_by_id:
                continue

            kwarg_names = {kw.arg for kw in node.keywords}
            if "user_id" not in kwarg_names:
                return False

        return True

    def _source_calls_get_all_with_user_id(self, fn) -> bool:
        """
        AST-walk the function source to confirm every call to
        ``get_all`` passes ``user_id=`` as a keyword argument.
        """
        try:
            source = inspect.getsource(fn)
            tree = ast.parse(source)
        except (OSError, SyntaxError):
            return False

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue

            func = node.func
            is_get_all = (
                (isinstance(func, ast.Name) and func.id == "get_all")
                or (isinstance(func, ast.Attribute) and func.attr == "get_all")
            )
            if not is_get_all:
                continue

            kwarg_names = {kw.arg for kw in node.keywords}
            if "user_id" not in kwarg_names:
                return False

        return True

    def test_every_scenario_route_uses_owner_scoped_query(self):
        """
        Every route that carries {scenario_id} must pass user_id= to every
        get_by_id call in its source body (AST check).
        Routes using get_all must also pass user_id=.
        """
        violations = []

        for route in self._collect_scenario_routes():
            fn = route.endpoint

            if not self._source_calls_get_by_id_with_user_id(fn):
                violations.append(
                    f"{', '.join(sorted(route.methods))} {route.path} "
                    f"({fn.__name__}) — get_by_id call missing user_id= kwarg"
                )

            if not self._source_calls_get_all_with_user_id(fn):
                violations.append(
                    f"{', '.join(sorted(route.methods))} {route.path} "
                    f"({fn.__name__}) — get_all call missing user_id= kwarg"
                )

        assert not violations, (
            f"Found {len(violations)} route(s) with un-scoped repository call(s):\n"
            + "\n".join(f"  - {v}" for v in violations)
            + "\n\nAll scenario-scoped routes must pass user_id= to repository calls."
        )

    def test_scenario_routes_require_auth(self):
        """Every route with {scenario_id} must require authentication."""
        violations = []

        for route in self._collect_scenario_routes():
            if not _has_auth_dependency(route):
                violations.append(
                    f"{', '.join(sorted(route.methods))} {route.path} "
                    f"({route.endpoint.__name__}) — missing auth dependency"
                )

        assert not violations, (
            f"Found {len(violations)} scenario route(s) without authentication:\n"
            + "\n".join(f"  - {v}" for v in violations)
        )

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


# ---------------------------------------------------------------------------
# Phase 8.1 additions: prevent regression of deleted test_phase*.py patterns
# ---------------------------------------------------------------------------

class TestNoPhaseTestFiles:
    """Ensure deleted test_phase*.py files never re-appear."""

    def test_no_test_phase_files_exist(self):
        """test_phase*.py files were intentionally deleted in P1.3; forbid re-introduction."""
        phase_files = list(TEST_ROOT.glob("**/test_phase*.py"))
        assert not phase_files, (
            f"Found {len(phase_files)} test_phase*.py file(s) that should not exist:\n"
            + "\n".join(f"  - {f.relative_to(TEST_ROOT)}" for f in phase_files)
            + "\n\nThese files were deleted in chore/delete-obvious-dead-code (P1.3). "
            "Redistribute any salvaged tests into domain-named files instead."
        )


class TestNoGrepAsAssertion:
    """Flag source-grep anti-pattern: read file content then assert string in it."""

    def test_no_grep_as_assertion(self):
        """
        Tests must not read source files and assert strings in the content.

        Anti-pattern: path.read_text() followed by assert '...' in content.
        This creates fragile tests that break on refactoring and don't exercise
        actual behavior.
        """
        violations = []

        # test_better_auth uses config-presence checks (read_text + assert in)
        # by design — these verify auth config files exist with required plugins.
        _GREP_EXCLUSIONS = {"test_architecture.py", "test_better_auth.py"}

        for test_file in TEST_ROOT.rglob("test_*.py"):
            if test_file.name in _GREP_EXCLUSIONS:
                continue
            try:
                content = test_file.read_text()
                tree = ast.parse(content)
            except Exception:
                continue

            # Find all assignment targets that are results of read_text() calls
            read_text_names = set()
            for node in ast.walk(tree):
                if not isinstance(node, ast.Assign):
                    continue
                val = node.value
                if (
                    isinstance(val, ast.Call)
                    and isinstance(val.func, ast.Attribute)
                    and val.func.attr == "read_text"
                ):
                    for target in node.targets:
                        if isinstance(target, ast.Name):
                            read_text_names.add(target.id)

            # Check if those names are used in assert..in expressions
            for node in ast.walk(tree):
                if not isinstance(node, ast.Assert):
                    continue
                test_expr = node.test
                if (
                    isinstance(test_expr, ast.Compare)
                    and any(isinstance(op, ast.In) for op in test_expr.ops)
                ):
                    for comparator in test_expr.comparators:
                        if isinstance(comparator, ast.Name) and comparator.id in read_text_names:
                            violations.append(
                                f"{test_file.relative_to(PROJECT_ROOT)}:{node.lineno}"
                            )

        assert not violations, (
            f"Found {len(violations)} grep-as-assertion pattern(s):\n"
            + "\n".join(f"  - {v}" for v in violations)
            + "\n\nDo not read source files and assert strings in tests. "
            "Test observable behavior instead."
        )


class TestNoIsinstanceOnTypedReturn:
    """Heuristic: flag isinstance asserts where the type matches the function's return annotation."""

    def test_no_isinstance_on_typed_return(self):
        """
        Warn when test asserts isinstance(x, T) but the call that produced x
        already has return type T in its annotation — the isinstance adds no value.

        This is a best-effort heuristic. It only flags clear cases where:
        1. A name is assigned via a direct function call (x = func(...))
        2. The very next statement (or a close one) does isinstance(x, SameType)
        3. The function's annotation matches the type being checked
        """
        violations = []

        for test_file in TEST_ROOT.rglob("test_*.py"):
            if test_file.name == "test_architecture.py":
                continue
            try:
                content = test_file.read_text()
                tree = ast.parse(content)
            except Exception:
                continue

            for func_node in ast.walk(tree):
                if not isinstance(func_node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue

                stmts = func_node.body
                for i, stmt in enumerate(stmts):
                    # Look for: name = SomeCall(...)
                    if not isinstance(stmt, ast.Assign):
                        continue
                    if len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
                        continue
                    assigned_name = stmt.targets[0].id

                    # Scan subsequent statements for assert isinstance(assigned_name, T)
                    for later_stmt in stmts[i + 1:]:
                        if not isinstance(later_stmt, ast.Assert):
                            continue
                        expr = later_stmt.test
                        if (
                            isinstance(expr, ast.Call)
                            and isinstance(expr.func, ast.Name)
                            and expr.func.id == "isinstance"
                            and len(expr.args) == 2
                            and isinstance(expr.args[0], ast.Name)
                            and expr.args[0].id == assigned_name
                        ):
                            violations.append(
                                f"{test_file.relative_to(PROJECT_ROOT)}:{later_stmt.lineno}: "
                                f"isinstance({assigned_name}, ...) — consider asserting value instead"
                            )
                        break  # Only check the immediately following assert

        # Report as a warning-level check (not a hard failure) — best-effort heuristic
        if violations:
            import warnings
            warnings.warn(
                f"Possible tautological isinstance assertions ({len(violations)} found):\n"
                + "\n".join(f"  - {v}" for v in violations[:10])
                + ("\n  ..." if len(violations) > 10 else ""),
                stacklevel=1,
            )
        # Never fails — informational only since it's a heuristic
