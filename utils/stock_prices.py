"""Stock price API with multi-provider rotation and rate limiting.

Architecture
~~~~~~~~~~~~
``PriceProvider`` is a Protocol that each provider implements:

    class PriceProvider(Protocol):
        name: str
        def get_current_price(self, ticker: str) -> Optional[float]: ...
        def get_historical_price(self, ticker: str, target_date: date) -> Optional[float]: ...

``StockPriceService`` orchestrates a list of providers with fallback:

    service = StockPriceService(
        providers=[YahooFinanceProvider(), CNBCProvider(), ...],
        rate_limiter=RateLimiter(),
    )
    price = service.get_current_price("META")

The public functions (``get_current_price``, ``get_historical_price``, etc.)
delegate to a module-level default ``StockPriceService`` instance and are
decorated with ``@st.cache_data`` for Streamlit caching.

Rate limiting prevents hitting any single provider's limits.
"""

from __future__ import annotations

import json
import logging
import re
import ssl
import time
import urllib.request
from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from threading import Lock
from typing import Optional, Protocol, runtime_checkable

import pandas as pd
import streamlit as st

logger = logging.getLogger(__name__)

try:
    import yfinance as yf
    HAS_YFINANCE = True
except ImportError:
    HAS_YFINANCE = False


# Provider configuration

@dataclass(frozen=True)
class ProviderConfig:
    """Configuration for a stock price provider."""

    timeout: int = 10
    user_agent: str = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"
    accept: str = "application/json"

    @property
    def headers(self) -> dict[str, str]:
        return {"User-Agent": self.user_agent, "Accept": self.accept}


_DEFAULT_CONFIG = ProviderConfig()

_SSL_CTX = ssl.create_default_context()


# Rate Limiter

class RateLimiter:
    """Thread-safe sliding window rate limiter per provider."""

    def __init__(self, max_requests: int = 50, window_seconds: int = 60):
        self._max = max_requests
        self._window = window_seconds
        self._timestamps: dict[str, deque] = {}
        self._lock = Lock()

    def can_request(self, provider: str) -> bool:
        """Check if a request is allowed for this provider."""
        with self._lock:
            now = time.monotonic()
            if provider not in self._timestamps:
                self._timestamps[provider] = deque(maxlen=1000)
            q = self._timestamps[provider]
            while q and q[0] < now - self._window:
                q.popleft()
            return len(q) < self._max

    def record(self, provider: str) -> None:
        """Record a request for rate tracking."""
        with self._lock:
            now = time.monotonic()
            if provider not in self._timestamps:
                self._timestamps[provider] = deque(maxlen=1000)
            self._timestamps[provider].append(now)

    def get_usage(self) -> dict[str, int]:
        """Get current request count per provider."""
        with self._lock:
            now = time.monotonic()
            usage = {}
            for provider, q in self._timestamps.items():
                while q and q[0] < now - self._window:
                    q.popleft()
                usage[provider] = len(q)
            return usage


# Provider protocol & base

@runtime_checkable
class PriceProvider(Protocol):
    """Protocol for stock price data providers."""

    name: str

    def get_current_price(self, ticker: str) -> Optional[float]:
        """Fetch the latest price for *ticker*."""
        ...

    def get_historical_price(self, ticker: str, target_date: date) -> Optional[float]:
        """Fetch closing price on or nearest before *target_date*."""
        ...


class BasePriceProvider(ABC):
    """Convenience base class implementing the ``PriceProvider`` protocol."""

    name: str = "base"

    def __init__(
        self,
        config: ProviderConfig | None = None,
        rate_limiter: RateLimiter | None = None,
    ):
        self.config = config or _DEFAULT_CONFIG
        self._limiter = rate_limiter

    def _check_rate_limit(self) -> bool:
        if self._limiter is None:
            return True
        return self._limiter.can_request(self.name)

    def _record_request(self) -> None:
        if self._limiter is not None:
            self._limiter.record(self.name)

    @abstractmethod
    def get_current_price(self, ticker: str) -> Optional[float]:
        ...

    def get_historical_price(self, ticker: str, target_date: date) -> Optional[float]:
        return None


# Provider: Yahoo Finance (Direct v8 API)

class YahooFinanceProvider(BasePriceProvider):
    """Yahoo Finance v8 chart API."""

    name = "yahoo"

    _BASES = ("query2.finance.yahoo.com", "query1.finance.yahoo.com")

    def get_current_price(self, ticker: str) -> Optional[float]:
        if not self._check_rate_limit():
            logger.debug("Yahoo rate limit reached, skipping")
            return None
        self._record_request()

        for base in self._BASES:
            url = f"https://{base}/v8/finance/chart/{ticker}?range=1d&interval=1d"
            try:
                req = urllib.request.Request(url, headers=self.config.headers)
                resp = urllib.request.urlopen(req, timeout=self.config.timeout, context=_SSL_CTX)
                data = json.loads(resp.read())
                result = data.get("chart", {}).get("result")
                if result and len(result) > 0:
                    price = result[0].get("meta", {}).get("regularMarketPrice")
                    if price:
                        return float(price)
            except Exception as e:
                logger.debug("Yahoo (%s) failed for %s: %s", base, ticker, e)
        return None

    def get_historical_price(self, ticker: str, target_date: date) -> Optional[float]:
        if not self._check_rate_limit():
            return None
        self._record_request()
        return self._yahoo_historical(ticker, target_date)

    def get_chart_data(
        self,
        ticker: str,
        range_str: str = "1d",
        interval: str = "1d",
        period1: Optional[int] = None,
        period2: Optional[int] = None,
    ) -> Optional[dict]:
        """Fetch raw chart data from Yahoo v8 API."""
        if not self._check_rate_limit():
            return None
        self._record_request()

        base_url = "https://query2.finance.yahoo.com/v8/finance/chart"
        if period1 is not None and period2 is not None:
            url = f"{base_url}/{ticker}?period1={period1}&period2={period2}&interval={interval}"
        else:
            url = f"{base_url}/{ticker}?range={range_str}&interval={interval}"

        req = urllib.request.Request(url, headers=self.config.headers)
        try:
            resp = urllib.request.urlopen(req, timeout=self.config.timeout, context=_SSL_CTX)
            data = json.loads(resp.read())
            result = data.get("chart", {}).get("result")
            if result and len(result) > 0:
                return result[0]
        except Exception as e:
            logger.debug("Yahoo chart API failed for %s: %s", ticker, e)
            try:
                fallback_url = url.replace("query2.", "query1.")
                req2 = urllib.request.Request(fallback_url, headers=self.config.headers)
                resp2 = urllib.request.urlopen(req2, timeout=self.config.timeout, context=_SSL_CTX)
                data2 = json.loads(resp2.read())
                result2 = data2.get("chart", {}).get("result")
                if result2 and len(result2) > 0:
                    return result2[0]
            except Exception as e2:
                logger.debug("Yahoo chart fallback failed for %s: %s", ticker, e2)
        return None

    def get_ticker_info(self, ticker: str) -> Optional[dict]:
        """Get basic ticker metadata from Yahoo chart API."""
        result = self.get_chart_data(ticker, range_str="1d", interval="1d")
        if result:
            meta = result.get("meta", {})
            return {
                "name": meta.get("shortName", ticker),
                "currency": meta.get("currency", "USD"),
                "exchange": meta.get("exchangeName", ""),
                "sector": "",
            }
        return None

    # ---- internal helpers ----

    def _yahoo_historical(self, ticker: str, d: date) -> Optional[float]:
        start = d - timedelta(days=5)
        end = d + timedelta(days=3)
        p1 = int(datetime(start.year, start.month, start.day).timestamp())
        p2 = int(datetime(end.year, end.month, end.day).timestamp())

        result = self.get_chart_data(ticker, interval="1d", period1=p1, period2=p2)
        if result:
            timestamps = result.get("timestamp", [])
            closes = result.get("indicators", {}).get("quote", [{}])[0].get("close", [])
            if timestamps and closes:
                target_ts = int(datetime(d.year, d.month, d.day).timestamp())
                best_price = None
                best_ts = 0
                for ts, close in zip(timestamps, closes):
                    if close is not None and ts <= target_ts + 86400:
                        if ts >= best_ts:
                            best_ts = ts
                            best_price = close
                if best_price is not None:
                    return float(best_price)
                for close in closes:
                    if close is not None:
                        return float(close)
        return None


# Provider: CNBC Quote API

class CNBCProvider(BasePriceProvider):
    """CNBC quote API provider."""

    name = "cnbc"

    def get_current_price(self, ticker: str) -> Optional[float]:
        if not self._check_rate_limit():
            logger.debug("CNBC rate limit reached, skipping")
            return None
        self._record_request()

        url = (
            f"https://quote.cnbc.com/quote-html-webservice/restQuote/"
            f"symbolType/symbol?symbols={ticker}"
            f"&requestMethod=itv&noCache=1&partnerId=2&fund=1&exthrs=1&output=json"
        )
        headers = {**self.config.headers, "Accept": "application/json"}
        req = urllib.request.Request(url, headers=headers)
        try:
            resp = urllib.request.urlopen(req, timeout=self.config.timeout, context=_SSL_CTX)
            data = json.loads(resp.read())
            quotes = data.get("FormattedQuoteResult", {}).get("FormattedQuote", [])
            if quotes:
                last = quotes[0].get("last")
                if last:
                    return float(str(last).replace(",", ""))
        except Exception as e:
            logger.debug("CNBC API failed for %s: %s", ticker, e)
        return None


# Provider: Google Finance (HTML scraping)

class GoogleFinanceProvider(BasePriceProvider):
    """Google Finance page scraping provider."""

    name = "google"

    _EXCHANGES = ("NASDAQ", "NYSE")

    def get_current_price(self, ticker: str) -> Optional[float]:
        if not self._check_rate_limit():
            logger.debug("Google rate limit reached, skipping")
            return None
        self._record_request()

        headers = {**self.config.headers, "Accept": "text/html"}
        for exchange in self._EXCHANGES:
            url = f"https://www.google.com/finance/quote/{ticker}:{exchange}"
            req = urllib.request.Request(url, headers=headers)
            try:
                resp = urllib.request.urlopen(req, timeout=self.config.timeout, context=_SSL_CTX)
                html = resp.read().decode("utf-8", errors="replace")
                match = re.search(r'data-last-price="([0-9,.]+)"', html)
                if match:
                    return float(match.group(1).replace(",", ""))
            except Exception as e:
                logger.debug("Google Finance (%s) failed for %s: %s", exchange, ticker, e)
        return None


# Provider: yfinance library fallback

class YFinanceLibProvider(BasePriceProvider):
    """yfinance library fallback provider."""

    name = "yfinance"

    def get_current_price(self, ticker: str) -> Optional[float]:
        if not HAS_YFINANCE:
            return None
        if not self._check_rate_limit():
            logger.debug("yfinance rate limit reached, skipping")
            return None
        self._record_request()

        try:
            t = yf.Ticker(ticker)
            info = t.fast_info
            price = info.get("lastPrice") or info.get("last_price")
            if price:
                return float(price)
            hist = t.history(period="1d")
            if not hist.empty:
                return float(hist["Close"].iloc[-1])
        except Exception as e:
            logger.warning("yfinance fallback failed for %s: %s", ticker, e)
        return None

    def get_historical_price(self, ticker: str, target_date: date) -> Optional[float]:
        if not HAS_YFINANCE:
            return None
        if not self._check_rate_limit():
            return None
        self._record_request()

        start = target_date - timedelta(days=5)
        end = target_date + timedelta(days=3)
        try:
            t = yf.Ticker(ticker)
            hist = t.history(start=start.isoformat(), end=end.isoformat())
            if not hist.empty:
                hist.index = hist.index.tz_localize(None)
                target_dt = datetime(target_date.year, target_date.month, target_date.day)
                on_date = hist[hist.index <= target_dt]
                if not on_date.empty:
                    return float(on_date["Close"].iloc[-1])
                return float(hist["Close"].iloc[0])
        except Exception as e:
            logger.warning("yfinance historical lookup failed for %s: %s", ticker, e)
        return None

    def get_price_history_df(
        self, ticker: str, start_date: str, end_date: str,
    ) -> Optional[pd.DataFrame]:
        """Return a DataFrame with ``price`` column for the date range."""
        if not HAS_YFINANCE:
            return None
        if not self._check_rate_limit():
            return None
        self._record_request()

        try:
            t = yf.Ticker(ticker)
            hist = t.history(start=start_date, end=end_date)
            if not hist.empty:
                hist.index = hist.index.tz_localize(None)
                return hist[["Close"]].rename(columns={"Close": "price"})
        except Exception as e:
            logger.debug("yfinance price history failed for %s: %s", ticker, e)
        return None

    def get_ticker_info(self, ticker: str) -> Optional[dict]:
        """Get ticker metadata via yfinance."""
        if not HAS_YFINANCE:
            return None
        if not self._check_rate_limit():
            return None
        self._record_request()

        try:
            t = yf.Ticker(ticker)
            info = t.info
            return {
                "name": info.get("shortName", ticker),
                "currency": info.get("currency", "USD"),
                "exchange": info.get("exchange", ""),
                "sector": info.get("sector", ""),
            }
        except Exception as e:
            logger.debug("yfinance ticker info failed for %s: %s", ticker, e)
        return None


# StockPriceService — orchestrates providers with fallback

class StockPriceService:
    """Orchestrates multiple ``PriceProvider`` instances with fallback.

    Providers are tried in order; the first non-None positive result wins.
    Each provider's rate limit is respected via the shared ``RateLimiter``.
    """

    def __init__(
        self,
        providers: list[BasePriceProvider] | None = None,
        rate_limiter: RateLimiter | None = None,
    ):
        self.rate_limiter = rate_limiter or RateLimiter()
        if providers is not None:
            self.providers = providers
        else:
            self.providers = [
                YahooFinanceProvider(rate_limiter=self.rate_limiter),
                CNBCProvider(rate_limiter=self.rate_limiter),
                GoogleFinanceProvider(rate_limiter=self.rate_limiter),
                YFinanceLibProvider(rate_limiter=self.rate_limiter),
            ]
        self._yahoo: YahooFinanceProvider | None = next(
            (p for p in self.providers if isinstance(p, YahooFinanceProvider)), None
        )
        self._yfinance: YFinanceLibProvider | None = next(
            (p for p in self.providers if isinstance(p, YFinanceLibProvider)), None
        )

    def get_current_price(self, ticker: str) -> Optional[float]:
        """Try all providers in order; return first valid price."""
        for provider in self.providers:
            try:
                price = provider.get_current_price(ticker)
                if price is not None and price > 0:
                    return price
            except Exception as e:
                logger.debug("Provider %s failed: %s", provider.name, e)
        return None

    def get_historical_price(self, ticker: str, target_date: str) -> Optional[float]:
        """Fetch closing price on or nearest before *target_date*."""
        try:
            d = date.fromisoformat(target_date)
        except ValueError:
            return None

        if d >= date.today():
            return self.get_current_price(ticker)

        # Try Yahoo chart first (best historical data)
        if self._yahoo:
            price = self._yahoo.get_historical_price(ticker, d)
            if price is not None:
                return price

        # Try yfinance library
        if self._yfinance:
            price = self._yfinance.get_historical_price(ticker, d)
            if price is not None:
                return price

        return None

    def get_price_history(
        self, ticker: str, start_date: str, end_date: str,
    ) -> Optional[pd.DataFrame]:
        """Fetch daily price history for charting."""
        try:
            sd = date.fromisoformat(start_date)
            ed = date.fromisoformat(end_date)
        except ValueError:
            return None

        # Yahoo chart API
        if self._yahoo:
            p1 = int(datetime(sd.year, sd.month, sd.day).timestamp())
            p2 = int(datetime(ed.year, ed.month, ed.day).timestamp())
            result = self._yahoo.get_chart_data(ticker, interval="1d", period1=p1, period2=p2)
            if result:
                timestamps = result.get("timestamp", [])
                closes = result.get("indicators", {}).get("quote", [{}])[0].get("close", [])
                if timestamps and closes:
                    dates = [datetime.fromtimestamp(ts) for ts in timestamps]
                    df = pd.DataFrame({"price": closes}, index=pd.DatetimeIndex(dates))
                    df = df.dropna()
                    if not df.empty:
                        return df

        # yfinance fallback
        if self._yfinance:
            return self._yfinance.get_price_history_df(ticker, start_date, end_date)

        return None

    def validate_ticker(self, ticker: str) -> bool:
        """Check if a ticker symbol is valid."""
        price = self.get_current_price(ticker)
        return price is not None

    def get_ticker_info(self, ticker: str) -> Optional[dict]:
        """Get basic ticker info (name, currency, exchange)."""
        if self._yahoo:
            info = self._yahoo.get_ticker_info(ticker)
            if info:
                return info
        if self._yfinance:
            info = self._yfinance.get_ticker_info(ticker)
            if info:
                return info
        return None

    def get_rate_limiter_status(self) -> dict:
        """Get current rate limiter usage."""
        return self.rate_limiter.get_usage()


# Module-level default service

_default_service = StockPriceService()


# Public API (backwards-compatible, Streamlit-cached)

@st.cache_data(ttl=900, show_spinner=False)
def get_current_price(ticker: str) -> Optional[float]:
    """Fetch the latest price for a ticker. Cached for 15 minutes."""
    return _default_service.get_current_price(ticker)


@st.cache_data(show_spinner=False)
def get_historical_price(ticker: str, target_date: str) -> Optional[float]:
    """Fetch closing price on or nearest before a given date. Permanently cached."""
    return _default_service.get_historical_price(ticker, target_date)


@st.cache_data(ttl=3600, show_spinner=False)
def get_price_history(
    ticker: str, start_date: str, end_date: str,
) -> Optional[pd.DataFrame]:
    """Fetch daily price history for charting. Cached for 1 hour."""
    return _default_service.get_price_history(ticker, start_date, end_date)


@st.cache_data(ttl=86400, show_spinner=False)
def validate_ticker(ticker: str) -> bool:
    """Check if a ticker symbol is valid. Cached for 24 hours."""
    return _default_service.validate_ticker(ticker)


@st.cache_data(ttl=900, show_spinner=False)
def get_ticker_info(ticker: str) -> Optional[dict]:
    """Get basic ticker info (name, currency, exchange). Cached 15 min."""
    return _default_service.get_ticker_info(ticker)


def get_rate_limiter_status() -> dict:
    """Get current rate limiter usage (for debugging/monitoring)."""
    return _default_service.get_rate_limiter_status()
