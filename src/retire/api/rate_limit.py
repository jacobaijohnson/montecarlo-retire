"""
Rate Limiting Middleware

Simple in-memory rate limiting for API endpoints.

WARNING: This is an in-memory rate limiter. In multi-worker deployments
(uvicorn --workers N), each worker maintains independent state, so effective
rate limits are multiplied by the worker count. For production with multiple
workers, use a Redis-based implementation (e.g., redis + aioredis).

Features:
- IP-based rate limiting
- Configurable limits per endpoint type
- Automatic cleanup of old entries
- Graceful degradation if limits are disabled
"""

import logging
import time
from collections import defaultdict
from threading import Lock
from typing import Callable, Optional

from fastapi import HTTPException, Request, status

from retire.config import settings

logger = logging.getLogger(__name__)


class RateLimiter:
    """
    Thread-safe in-memory rate limiter using sliding window algorithm.

    For multi-worker deployments, replace with Redis-based implementation.
    """

    def __init__(self):
        self._requests: dict[str, list[float]] = defaultdict(list)
        self._lock = Lock()
        self._cleanup_interval = 60  # Clean up old entries every 60 seconds
        self._last_cleanup = time.time()

    def _cleanup_old_entries(self) -> None:
        """Remove entries older than 60 seconds."""
        now = time.time()
        if now - self._last_cleanup < self._cleanup_interval:
            return

        cutoff = now - 60
        keys_to_remove = []

        for key, timestamps in self._requests.items():
            # Filter out old timestamps
            self._requests[key] = [ts for ts in timestamps if ts > cutoff]
            if not self._requests[key]:
                keys_to_remove.append(key)

        for key in keys_to_remove:
            del self._requests[key]

        self._last_cleanup = now

    def is_allowed(self, key: str, limit: int, window_seconds: int = 60) -> bool:
        """
        Check if a request is allowed under the rate limit.

        Args:
            key: Unique identifier (e.g., IP address + endpoint)
            limit: Maximum requests allowed in the window
            window_seconds: Time window in seconds

        Returns:
            True if allowed, False if rate limited
        """
        if not settings.rate_limit_enabled:
            return True

        now = time.time()
        cutoff = now - window_seconds

        with self._lock:
            self._cleanup_old_entries()

            # Get recent requests
            recent = [ts for ts in self._requests[key] if ts > cutoff]

            if len(recent) >= limit:
                return False

            # Add this request
            self._requests[key].append(now)
            return True

    def get_remaining(self, key: str, limit: int, window_seconds: int = 60) -> int:
        """Get remaining requests allowed in the current window."""
        if not settings.rate_limit_enabled:
            return limit

        now = time.time()
        cutoff = now - window_seconds

        with self._lock:
            recent = [ts for ts in self._requests[key] if ts > cutoff]
            return max(0, limit - len(recent))


# Global rate limiter instance
_rate_limiter: Optional[RateLimiter] = None


def get_rate_limiter() -> RateLimiter:
    """Get the singleton rate limiter instance."""
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = RateLimiter()
    return _rate_limiter


def rate_limit(
    limit: int,
    window_seconds: int = 60,
    key_func: Optional[Callable[[Request], str]] = None,
    error_message: str = "Too many requests. Please try again later.",
):
    """
    Rate limiting dependency for FastAPI endpoints.

    Usage:
        @router.post("/login")
        async def login(
            request: Request,
            _: None = Depends(rate_limit(5, 60)),  # 5 requests per minute
        ):
            ...

    Args:
        limit: Maximum requests allowed in the window
        window_seconds: Time window in seconds
        key_func: Custom function to extract rate limit key from request
        error_message: Error message when rate limited

    Returns:
        FastAPI dependency function
    """
    def _get_client_ip(request: Request) -> str:
        """Extract client IP from request, handling proxies."""
        # Check X-Forwarded-For header (set by reverse proxies)
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            # First IP in the list is the client
            return forwarded.split(",")[0].strip()

        # Check X-Real-IP header (nginx)
        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip

        # Fall back to direct client IP
        if request.client:
            return request.client.host

        return "unknown"

    async def dependency(request: Request) -> None:
        """Rate limit dependency to be used with Depends()."""
        if not settings.rate_limit_enabled:
            return

        # Get the rate limit key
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


# Pre-configured rate limiters for common use cases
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
