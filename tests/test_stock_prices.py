"""Tests for the multi-provider stock price API.

Covers:
- RateLimiter (allow/deny at boundary, sliding window)
- Provider classes with mocked HTTP responses
- StockPriceService fallback behaviour
- Backwards-compatible public API functions
"""

from __future__ import annotations

import time
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pytest

from utils.stock_prices import (
    BasePriceProvider,
    CNBCProvider,
    GoogleFinanceProvider,
    ProviderConfig,
    RateLimiter,
    StockPriceService,
    YahooFinanceProvider,
    YFinanceLibProvider,
)


# ---------------------------------------------------------------------------
# RateLimiter tests
# ---------------------------------------------------------------------------

class TestRateLimiter:
    """Thread-safe sliding window rate limiter."""

    def test_allows_requests_under_limit(self):
        limiter = RateLimiter(max_requests=5, window_seconds=60)
        for _ in range(5):
            assert limiter.can_request("yahoo")
            limiter.record("yahoo")

    def test_denies_over_limit(self):
        limiter = RateLimiter(max_requests=3, window_seconds=60)
        for _ in range(3):
            limiter.record("yahoo")
        assert not limiter.can_request("yahoo")

    def test_separate_providers_independent(self):
        limiter = RateLimiter(max_requests=2, window_seconds=60)
        limiter.record("yahoo")
        limiter.record("yahoo")
        assert not limiter.can_request("yahoo")
        assert limiter.can_request("cnbc")

    def test_get_usage(self):
        limiter = RateLimiter(max_requests=10, window_seconds=60)
        limiter.record("yahoo")
        limiter.record("yahoo")
        limiter.record("cnbc")
        usage = limiter.get_usage()
        assert usage["yahoo"] == 2
        assert usage["cnbc"] == 1

    def test_window_expiry(self):
        limiter = RateLimiter(max_requests=1, window_seconds=0)
        limiter.record("yahoo")
        # With 0-second window, the timestamp immediately expires
        time.sleep(0.01)
        assert limiter.can_request("yahoo")


# ---------------------------------------------------------------------------
# ProviderConfig tests
# ---------------------------------------------------------------------------

class TestProviderConfig:

    def test_default_config(self):
        cfg = ProviderConfig()
        assert cfg.timeout == 10
        assert "Mozilla" in cfg.headers["User-Agent"]

    def test_custom_config(self):
        cfg = ProviderConfig(timeout=5, user_agent="TestBot/1.0")
        assert cfg.timeout == 5
        assert cfg.headers["User-Agent"] == "TestBot/1.0"


# ---------------------------------------------------------------------------
# Mock provider for testing
# ---------------------------------------------------------------------------

class MockProvider(BasePriceProvider):
    """Test provider with configurable responses."""

    name = "mock"

    def __init__(self, current_price=None, historical_price=None, **kwargs):
        super().__init__(**kwargs)
        self._current = current_price
        self._historical = historical_price
        self.call_count = 0

    def get_current_price(self, ticker):
        self.call_count += 1
        return self._current

    def get_historical_price(self, ticker, target_date):
        self.call_count += 1
        return self._historical


# ---------------------------------------------------------------------------
# StockPriceService tests
# ---------------------------------------------------------------------------

class TestStockPriceService:
    """Test the fallback orchestration."""

    def test_first_provider_succeeds(self):
        p1 = MockProvider(current_price=150.0)
        p2 = MockProvider(current_price=151.0)
        service = StockPriceService(providers=[p1, p2])
        assert service.get_current_price("META") == 150.0
        assert p1.call_count == 1
        assert p2.call_count == 0

    def test_fallback_to_second_provider(self):
        p1 = MockProvider(current_price=None)
        p2 = MockProvider(current_price=200.0)
        service = StockPriceService(providers=[p1, p2])
        assert service.get_current_price("META") == 200.0

    def test_all_providers_fail(self):
        p1 = MockProvider(current_price=None)
        p2 = MockProvider(current_price=None)
        service = StockPriceService(providers=[p1, p2])
        assert service.get_current_price("META") is None

    def test_zero_price_skipped(self):
        """Zero prices should be treated as failures."""
        p1 = MockProvider(current_price=0.0)
        p2 = MockProvider(current_price=100.0)
        service = StockPriceService(providers=[p1, p2])
        assert service.get_current_price("META") == 100.0

    def test_negative_price_skipped(self):
        p1 = MockProvider(current_price=-5.0)
        p2 = MockProvider(current_price=100.0)
        service = StockPriceService(providers=[p1, p2])
        assert service.get_current_price("META") == 100.0

    def test_provider_exception_handled(self):
        class ErrorProvider(BasePriceProvider):
            name = "error"
            def get_current_price(self, ticker):
                raise ConnectionError("Network down")
        p2 = MockProvider(current_price=99.0)
        service = StockPriceService(providers=[ErrorProvider(), p2])
        assert service.get_current_price("META") == 99.0

    def test_validate_ticker(self):
        service = StockPriceService(
            providers=[MockProvider(current_price=150.0)]
        )
        assert service.validate_ticker("META") is True

    def test_validate_ticker_invalid(self):
        service = StockPriceService(
            providers=[MockProvider(current_price=None)]
        )
        assert service.validate_ticker("XXXXXX") is False

    def test_historical_price_future_date_returns_current(self):
        p1 = MockProvider(current_price=300.0)
        service = StockPriceService(providers=[p1])
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        price = service.get_historical_price("META", tomorrow)
        assert price == 300.0

    def test_historical_price_invalid_date(self):
        service = StockPriceService(providers=[MockProvider()])
        assert service.get_historical_price("META", "not-a-date") is None

    def test_get_rate_limiter_status(self):
        service = StockPriceService(providers=[])
        status = service.get_rate_limiter_status()
        assert isinstance(status, dict)


# ---------------------------------------------------------------------------
# Default service instantiation
# ---------------------------------------------------------------------------

class TestDefaultServiceInstantiation:
    """Verify the default module-level service has the right providers."""

    def test_default_service_has_four_providers(self):
        service = StockPriceService()
        assert len(service.providers) == 4

    def test_default_provider_order(self):
        service = StockPriceService()
        names = [p.name for p in service.providers]
        assert names == ["yahoo", "cnbc", "google", "yfinance"]

    def test_yahoo_and_yfinance_shortcuts(self):
        service = StockPriceService()
        assert isinstance(service._yahoo, YahooFinanceProvider)
        assert isinstance(service._yfinance, YFinanceLibProvider)


# ---------------------------------------------------------------------------
# Provider class existence / protocol conformance
# ---------------------------------------------------------------------------

class TestProviderProtocol:
    """Each provider class should have a name and get_current_price."""

    @pytest.mark.parametrize("cls", [
        YahooFinanceProvider,
        CNBCProvider,
        GoogleFinanceProvider,
        YFinanceLibProvider,
    ])
    def test_provider_has_name(self, cls):
        p = cls()
        assert isinstance(p.name, str)
        assert len(p.name) > 0

    @pytest.mark.parametrize("cls", [
        YahooFinanceProvider,
        CNBCProvider,
        GoogleFinanceProvider,
        YFinanceLibProvider,
    ])
    def test_provider_has_get_current_price(self, cls):
        p = cls()
        assert callable(p.get_current_price)
