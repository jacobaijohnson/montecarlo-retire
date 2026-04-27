"""
tests/test_rate_limit_proxy.py

Tests for the trusted-proxy X-Forwarded-For handling (change G).

Covers:
- X-Forwarded-For is IGNORED when the peer IP is not in TRUSTED_PROXIES.
- X-Forwarded-For is HONOURED when the peer IP IS in TRUSTED_PROXIES.
- When trusted, the LAST (rightmost) address in XFF is used, not the first.
- Falls back to request.client.host when no XFF header is present.
"""

from __future__ import annotations

import os
from unittest.mock import MagicMock, patch

import pytest

os.environ.setdefault("RETIRE_ENV", "testing")
os.environ.setdefault("RETIRE_AUTH_SECRET_KEY", "test-secret-key-proxy-tests-32chars!")
os.environ.setdefault("RETIRE_DATABASE_URL", "sqlite+aiosqlite:///:memory:")

from retire.adapters.inbound.http.rate_limit import _get_client_ip


def _make_request(
    peer_host: str | None,
    x_forwarded_for: str | None = None,
    x_real_ip: str | None = None,
) -> MagicMock:
    """Build a minimal mock Request object."""
    req = MagicMock()
    req.client = MagicMock()
    req.client.host = peer_host

    headers: dict[str, str] = {}
    if x_forwarded_for is not None:
        headers["X-Forwarded-For"] = x_forwarded_for
    if x_real_ip is not None:
        headers["X-Real-IP"] = x_real_ip

    req.headers = headers
    return req


class TestGetClientIp:
    def test_xff_ignored_when_peer_not_trusted(self):
        """Attacker-supplied XFF header must be ignored for untrusted peers."""
        req = _make_request(
            peer_host="1.2.3.4",
            x_forwarded_for="9.9.9.9, 8.8.8.8",
        )
        with patch.object(
            __import__("retire.config", fromlist=["settings"]).settings,
            "trusted_proxies",
            [],  # no trusted proxies configured
        ):
            ip = _get_client_ip(req)
        assert ip == "1.2.3.4", "Should use peer IP directly when peer is not trusted"

    def test_xff_honoured_when_peer_is_trusted(self):
        """XFF should be used when the immediate peer is a configured trusted proxy."""
        req = _make_request(
            peer_host="10.0.0.1",
            x_forwarded_for="203.0.113.5, 10.0.0.1",
        )
        with patch.object(
            __import__("retire.config", fromlist=["settings"]).settings,
            "trusted_proxies",
            ["10.0.0.1"],
        ):
            ip = _get_client_ip(req)
        # Last value in XFF when peer is trusted
        assert ip == "10.0.0.1", (
            "Expected last XFF address (rightmost entry inserted by our proxy)"
        )

    def test_xff_last_value_used_not_first(self):
        """Must use the LAST XFF entry (closest to trusted proxy), not the first."""
        req = _make_request(
            peer_host="10.0.0.2",
            x_forwarded_for="evil-client.example.com, 203.0.113.42, 10.0.0.2",
        )
        with patch.object(
            __import__("retire.config", fromlist=["settings"]).settings,
            "trusted_proxies",
            ["10.0.0.2"],
        ):
            ip = _get_client_ip(req)
        assert ip == "10.0.0.2", (
            "Should pick the last (rightmost) XFF entry, not the (forgeable) first"
        )

    def test_x_real_ip_used_from_trusted_proxy(self):
        """X-Real-IP from a trusted proxy should be used when XFF is absent."""
        req = _make_request(
            peer_host="10.0.0.3",
            x_real_ip="203.0.113.99",
        )
        with patch.object(
            __import__("retire.config", fromlist=["settings"]).settings,
            "trusted_proxies",
            ["10.0.0.3"],
        ):
            ip = _get_client_ip(req)
        assert ip == "203.0.113.99"

    def test_x_real_ip_ignored_when_peer_not_trusted(self):
        """X-Real-IP must also be ignored for untrusted peers."""
        req = _make_request(
            peer_host="5.6.7.8",
            x_real_ip="1.1.1.1",
        )
        with patch.object(
            __import__("retire.config", fromlist=["settings"]).settings,
            "trusted_proxies",
            [],
        ):
            ip = _get_client_ip(req)
        assert ip == "5.6.7.8"

    def test_fallback_when_no_client(self):
        """Returns 'unknown' when request.client is None."""
        req = MagicMock()
        req.client = None
        req.headers = {}
        with patch.object(
            __import__("retire.config", fromlist=["settings"]).settings,
            "trusted_proxies",
            [],
        ):
            ip = _get_client_ip(req)
        assert ip == "unknown"

    def test_no_xff_uses_peer_directly_even_for_trusted_proxy(self):
        """If trusted proxy sends no XFF header, fall through to peer IP."""
        req = _make_request(peer_host="10.0.0.4")  # no XFF, no X-Real-IP
        with patch.object(
            __import__("retire.config", fromlist=["settings"]).settings,
            "trusted_proxies",
            ["10.0.0.4"],
        ):
            ip = _get_client_ip(req)
        assert ip == "10.0.0.4"
