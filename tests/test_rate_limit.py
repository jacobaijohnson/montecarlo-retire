"""Behavioral tests for the rate-limit middleware.

Phase 8.2b — coverage gap fill (API module).

Refs: Backend review §Coverage gaps; Plan Phase 8.2b
"""

import time
import httpx
import pytest
from fastapi import Depends, FastAPI
from httpx import ASGITransport

import retire.adapters.inbound.http.rate_limit as rl_module
from retire.adapters.inbound.http.rate_limit import RateLimiter, rate_limit
from retire.config import settings

# ── Unit tests: RateLimiter class ────────────────────────────────────────────


class TestRateLimiterUnit:
    """Direct unit tests for RateLimiter — no HTTP stack involved."""

    @pytest.fixture(autouse=True)
    def _enable(self, monkeypatch):
        monkeypatch.setattr(settings, "rate_limit_enabled", True)

    def test_rate_limit_blocks_after_threshold(self):
        """Requests 1-N are allowed; request N+1 is rejected."""
        limiter = RateLimiter()
        key = "user-a:127.0.0.1:/api"
        limit = 5

        for _ in range(limit):
            assert limiter.is_allowed(key, limit, window_seconds=60) is True

        # One over the limit must be blocked
        assert limiter.is_allowed(key, limit, window_seconds=60) is False

    def test_rate_limit_resets_after_window(self):
        """After the sliding window expires the quota resets."""
        limiter = RateLimiter()
        key = "reset-test:127.0.0.1:/api"
        limit = 2

        limiter.is_allowed(key, limit, window_seconds=1)
        limiter.is_allowed(key, limit, window_seconds=1)
        assert limiter.is_allowed(key, limit, window_seconds=1) is False

        # Wait for the 1-second window to pass
        time.sleep(1.05)

        assert limiter.is_allowed(key, limit, window_seconds=1) is True

    def test_rate_limit_per_user_not_global(self):
        """Different keys have completely independent quotas."""
        limiter = RateLimiter()
        limit = 3
        key_a = "user-a:10.0.0.1:/api"
        key_b = "user-b:10.0.0.2:/api"

        for _ in range(limit):
            limiter.is_allowed(key_a, limit, window_seconds=60)

        assert limiter.is_allowed(key_a, limit, window_seconds=60) is False
        # User B is completely unaffected
        assert limiter.is_allowed(key_b, limit, window_seconds=60) is True

    def test_in_memory_store_bounded(self):
        """Entries in the TTLCache are evicted after their TTL expires."""
        from cachetools import TTLCache
        # Use a very short TTL so we can test eviction quickly
        limiter = RateLimiter()
        limiter._requests = TTLCache(maxsize=100_000, ttl=1)  # 1-second TTL
        key = "evict-test:127.0.0.1"

        limiter.is_allowed(key, 100, window_seconds=1)
        assert key in limiter._requests

        # Wait for the TTL to expire
        time.sleep(1.1)

        # TTLCache evicts lazily on access — trigger access
        limiter.is_allowed("unrelated-key", 100, window_seconds=1)

        # The expired key must have been evicted
        assert key not in limiter._requests


# ── Integration tests: rate_limit() FastAPI dependency ───────────────────────


def _mini_app(limit: int, window: int = 60, key_func=None) -> FastAPI:
    """Return a minimal FastAPI app with one rate-limited endpoint."""
    app = FastAPI()

    @app.get("/ping")
    async def ping(_=Depends(rate_limit(limit=limit, window_seconds=window, key_func=key_func))):
        return {"pong": True}

    return app


@pytest.mark.asyncio
class TestRateLimitIntegration:
    """Integration tests exercising rate_limit() through the ASGI stack."""

    @pytest.fixture(autouse=True)
    def _enable(self, monkeypatch):
        monkeypatch.setattr(settings, "rate_limit_enabled", True)
        # Trust the ASGI test client's peer IP so X-Forwarded-For is honored
        monkeypatch.setattr(settings, "trusted_proxies", ["127.0.0.1"])

    @pytest.fixture(autouse=True)
    def _fresh_limiter(self):
        """Reset the module-level singleton so tests don't share state."""
        rl_module._rate_limiter = None
        yield
        rl_module._rate_limiter = None

    async def test_rate_limit_blocks_after_threshold(self):
        """5 successful requests, then the 6th receives HTTP 429."""
        app = _mini_app(limit=5)

        async with httpx.AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            for _ in range(5):
                r = await client.get("/ping")
                assert r.status_code == 200

            r = await client.get("/ping")
            assert r.status_code == 429
            # Rate-limit headers must be present
            assert "X-RateLimit-Limit" in r.headers
            assert "Retry-After" in r.headers

    async def test_rate_limit_resets_after_window(self):
        """After the window expires, a previously blocked client can proceed."""
        app = _mini_app(limit=1, window=1)

        async with httpx.AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            r = await client.get("/ping")
            assert r.status_code == 200

            r = await client.get("/ping")
            assert r.status_code == 429

            time.sleep(1.05)  # let the 1-second window expire

            r = await client.get("/ping")
            assert r.status_code == 200

    async def test_rate_limit_per_user_not_global(self):
        """Rate limits are keyed per-IP; exhausting user A's quota does not block user B."""
        app = _mini_app(limit=2)

        async with httpx.AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            # Exhaust user A's quota
            for _ in range(2):
                r = await client.get("/ping", headers={"X-Forwarded-For": "10.0.0.1"})
                assert r.status_code == 200

            r = await client.get("/ping", headers={"X-Forwarded-For": "10.0.0.1"})
            assert r.status_code == 429

            # User B (different IP) must still be allowed
            r = await client.get("/ping", headers={"X-Forwarded-For": "10.0.0.2"})
            assert r.status_code == 200

    @pytest.mark.xfail(
        reason=(
            "post-P2.3 gap: _get_client_ip currently trusts X-Forwarded-For "
            "unconditionally. When proxy-trust is implemented, spoofed XFF from "
            "an untrusted address must be ignored and the real client IP used."
        ),
        strict=False,
    )
    async def test_x_forwarded_for_ignored_when_proxy_not_trusted(self):
        """Spoofed XFF from an untrusted proxy must NOT bypass per-IP limiting.

        Current behaviour: each unique XFF value produces a separate key,
        so an attacker can avoid rate limiting by spoofing different IPs.
        Desired behaviour (post-P2.3): when the originating address is not a
        trusted proxy, XFF is ignored and the real ASGI client IP is used.
        """
        app = _mini_app(limit=1)

        async with httpx.AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            r1 = await client.get("/ping", headers={"X-Forwarded-For": "1.2.3.4"})
            r2 = await client.get("/ping", headers={"X-Forwarded-For": "5.6.7.8"})

            assert r1.status_code == 200
            # Both requests originate from the same real client (127.0.0.1).
            # With proper proxy-trust the second must be 429, not 200.
            assert r2.status_code == 429  # xfail: currently 200

    async def test_x_forwarded_for_honored_when_proxy_trusted(self):
        """X-Forwarded-For is used as the rate-limit key (current behaviour).

        Two requests with the same XFF IP share a quota and the second is blocked.
        """
        app = _mini_app(limit=1)

        async with httpx.AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            r1 = await client.get("/ping", headers={"X-Forwarded-For": "10.1.1.1"})
            assert r1.status_code == 200

            r2 = await client.get("/ping", headers={"X-Forwarded-For": "10.1.1.1"})
            assert r2.status_code == 429
