"""
Runtime security guards that run at application startup.
Production: Raises RuntimeError on violations. Development: Logs warnings.
"""

import inspect
import logging
import os

from fastapi import FastAPI
from fastapi.routing import APIRoute

logger = logging.getLogger(__name__)


AUTH_EXEMPT_PATHS: set[str] = {
    "/",
    "/health",
    "/docs",
    "/openapi.json",
    "/redoc",
    "/api/v1/auth/login",
    "/api/v1/auth/login/json",
    "/api/v1/auth/register",
    "/api/v1/auth/status",
    "/api/v1/auth/setup/status",
    "/api/v1/auth/setup/create-admin",
    "/api/v1/auth/callback/google",
    "/api/v1/auth/oauth/google",
    "/api/v1/auth/refresh",
    "/api/v1/auth/logout",
}

MUTATING_METHODS: set[str] = {"POST", "PUT", "DELETE", "PATCH"}

RATE_LIMITED_PATHS: set[str] = {
    "/api/v1/auth/login",
    "/api/v1/auth/login/json",
    "/api/v1/auth/register",
    "/api/v1/auth/setup/create-admin",
}


def _normalize_path(path: str) -> str:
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


def verify_auth_on_write_endpoints(app: FastAPI) -> list[str]:
    violations = []

    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue

        path = _normalize_path(route.path)
        if path in AUTH_EXEMPT_PATHS:
            continue

        mutating = route.methods & MUTATING_METHODS
        if not mutating:
            continue

        if not _has_auth_dependency(route):
            violations.append(
                f"SECURITY: {', '.join(sorted(mutating))} {route.path} lacks authentication"
            )

    return violations


def verify_rate_limit_on_auth_endpoints(app: FastAPI) -> list[str]:
    violations = []

    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue

        path = _normalize_path(route.path)
        if path not in RATE_LIMITED_PATHS:
            continue

        if not _has_rate_limit_dependency(route):
            violations.append(f"SECURITY: {route.path} lacks rate limiting (brute force risk)")

    return violations


def verify_worker_count_for_rate_limiter() -> list[str]:
    worker_count = int(os.getenv("WEB_CONCURRENCY", "1"))

    if worker_count > 1:
        rate_limiter_backend = os.getenv("RATE_LIMITER_BACKEND", "memory")

        if rate_limiter_backend == "memory":
            return [
                f"SECURITY: In-memory rate limiter with {worker_count} workers = "
                "rate limits can be bypassed (use Redis backend or single worker)"
            ]

    return []


def verify_no_error_leakage(is_production: bool) -> list[str]:
    if is_production:
        debug_mode = os.getenv("DEBUG", "false").lower() in {"true", "1", "yes"}
        if debug_mode:
            return ["SECURITY: DEBUG=true in production - may leak error details"]

    return []


def startup_security_check(app: FastAPI, *, fail_on_violation: bool = False) -> None:
    """Run all security guards at startup. Raises RuntimeError if fail_on_violation=True."""
    all_violations = []

    all_violations.extend(verify_auth_on_write_endpoints(app))
    all_violations.extend(verify_rate_limit_on_auth_endpoints(app))
    all_violations.extend(verify_worker_count_for_rate_limiter())
    all_violations.extend(verify_no_error_leakage(fail_on_violation))

    if not all_violations:
        logger.info("Security guards passed: all checks OK")
        return

    violation_msg = f"Security guard violations ({len(all_violations)}):\n" + "\n".join(
        f"  - {v}" for v in all_violations
    )

    if fail_on_violation:
        logger.critical(violation_msg)
        raise RuntimeError(
            f"Application startup blocked: {len(all_violations)} security violation(s)\n"
            + violation_msg
        )
    else:
        logger.warning(violation_msg)
        logger.warning("⚠️  Security violations detected - would block startup in production")
