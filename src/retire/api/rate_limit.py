"""
Rate Limiting Middleware

Simple in-memory rate limiting for API endpoints.

WARNING: This is an in-memory rate limiter. In multi-worker deployments
(uvicorn --workers N), each worker maintains independent state.
TODO: follow-up branch should move this to Redis for multi-worker coordination.
"""

import logging
import time
from threading import Lock
from typing import Callable, Optional

from cachetools import TTLCache

from fastapi import HTTPException, Request, status

from retire.config import settings

logger = logging.getLogger(__name__)


class RateLimiter:
    """Thread-safe in-memory rate limiter using sliding window algorithm.

    Uses a cachetools.TTLCache so entries are evicted automatically and the
    store is bounded — the old defaultdict(list) was unbounded and iterated
    while mutating (a bug under concurrent load).

    TODO(follow-up): move to Redis for multi-worker coordination.
    """

    def __init__(self):
        # TTL matches the rate-limit window so old entries are evicted
        # automatically.  maxsize=100_000 caps memory at ~8 MB worst-case.
        self._requests: TTLCache = TTLCache(
            maxsize=100_000, ttl=settings.rate_limit_window_seconds
        )
        self._lock = Lock()

    def is_allowed(self, key: str, limit: int, window_seconds: int = 60) -> bool:
        """Check if a request is allowed under the rate limit."""
        if not settings.rate_limit_enabled:
            return True

        now = time.time()
        cutoff = now - window_seconds

        with self._lock:
            # Snapshot before mutating to avoid RuntimeError on concurrent
            # modification (TTLCache evicts lazily on access).
            existing: list[float] = self._requests.get(key, [])
            recent = [ts for ts in existing if ts > cutoff]

            if len(recent) >= limit:
                self._requests[key] = recent
                return False

            recent.append(now)
            self._requests[key] = recent
            return True

    def get_remaining(self, key: str, limit: int, window_seconds: int = 60) -> int:
        """Get remaining requests allowed in the current window."""
        if not settings.rate_limit_enabled:
            return limit

        now = time.time()
        cutoff = now - window_seconds

        with self._lock:
            existing: list[float] = self._requests.get(key, [])
            recent = [ts for ts in existing if ts > cutoff]
            return max(0, limit - len(recent))


# Global rate limiter instance
_rate_limiter: Optional[RateLimiter] = None


def get_rate_limiter() -> RateLimiter:
    """Get the singleton rate limiter instance."""
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = RateLimiter()
    return _rate_limiter


def _get_client_ip(request: Request) -> str:
    """
    Extract the real client IP from the request.

    Only trusts X-Forwarded-For when the immediate peer IP is in
    ``settings.trusted_proxies``. If trusted, uses the LAST non-empty
    address in the XFF chain (closest to our trusted proxy boundary),
    not the first (which can be trivially forged by the client).

    If the peer is NOT in the trusted list, falls back directly to
    ``request.client.host`` to prevent IP spoofing via crafted headers.
    """
    peer_ip = request.client.host if request.client else None

    if peer_ip and peer_ip in settings.trusted_proxies:
        # Peer is a trusted proxy — honour X-Forwarded-For.
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            # Take the LAST (rightmost) value — inserted by our trusted proxy.
            candidates = [ip.strip() for ip in forwarded.split(",") if ip.strip()]
            if candidates:
                return candidates[-1]

        # X-Real-IP is also acceptable from a trusted proxy.
        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip.strip()

    # Untrusted peer (or no peer): use the direct connection IP.
    return peer_ip or "unknown"


def rate_limit(
    limit: int,
    window_seconds: int = 60,
    key_func: Optional[Callable[[Request], str]] = None,
    error_message: str = "Too many requests. Please try again later.",
):
    """Rate limiting dependency for FastAPI endpoints."""

    async def dependency(request: Request) -> None:
        if not settings.rate_limit_enabled:
            return

        if key_func:
            key = key_func(request)
        else:
            client_ip = _get_client_ip(request)
            endpoint = request.url.path
            key = f"{client_ip}:{endpoint}"

        limiter = get_rate_limiter()

        if not limiter.is_allowed(key, limit, window_seconds):
            remaining = limiter.get_remaining(key, limit, window_seconds)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=error_message,
                headers={
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": str(remaining),
                    "X-RateLimit-Reset": str(window_seconds),
                    "Retry-After": str(window_seconds),
                },
            )

    return dependency


def rate_limit_login():
    """Rate limiter for login endpoint (5 attempts per minute)."""
    return rate_limit(
        limit=settings.rate_limit_login_attempts,
        window_seconds=60,
        error_message="Too many login attempts. Please wait before trying again.",
    )


def rate_limit_register():
    """Rate limiter for registration endpoint (3 attempts per minute)."""
    return rate_limit(
        limit=settings.rate_limit_register_attempts,
        window_seconds=60,
        error_message="Too many registration attempts. Please wait before trying again.",
    )


def rate_limit_api():
    """Rate limiter for general API endpoints (100 requests per minute)."""
    return rate_limit(
        limit=settings.rate_limit_api_requests,
        window_seconds=60,
        error_message="Rate limit exceeded. Please slow down your requests.",
    )
