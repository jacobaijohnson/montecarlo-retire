"""Historical and provided projection return engine."""

import json
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

# IMPORTANT: This is deterministic historical/projected data, NOT stochastic.
# For Monte Carlo simulation, use bootstrap_returns() which samples with replacement.
# Direct use of this data produces identical results every run.
_FALLBACK_DATA = {
    2000: {"return": -0.091, "phase": "Dot-com Crash", "bear": False},
    2001: {"return": -0.119, "phase": "Recession + 9/11", "bear": False},
    2002: {"return": -0.221, "phase": "Bear Market Bottom", "bear": True},
    2003: {"return": 0.287, "phase": "Recovery Begins", "bear": False},
    2004: {"return": 0.109, "phase": "Steady Recovery", "bear": False},
    2005: {"return": 0.049, "phase": "Mature Expansion", "bear": False},
    2006: {"return": 0.158, "phase": "Housing Boom Peak", "bear": False},
    2007: {"return": 0.055, "phase": "Crisis Warning Signs", "bear": False},
    2008: {"return": -0.370, "phase": "Financial Crisis", "bear": True},
    2009: {"return": 0.265, "phase": "Crisis Recovery", "bear": False},
    2010: {"return": 0.151, "phase": "Post-Crisis Growth", "bear": False},
    2011: {"return": 0.021, "phase": "European Crisis", "bear": False},
    2012: {"return": 0.160, "phase": "QE Expansion", "bear": False},
    2013: {"return": 0.324, "phase": "Bull Market Surge", "bear": False},
    2014: {"return": 0.137, "phase": "Steady Expansion", "bear": False},
    2015: {"return": 0.014, "phase": "Global Slowdown", "bear": False},
    2016: {"return": 0.120, "phase": "Post-Election Rally", "bear": False},
    2017: {"return": 0.218, "phase": "Tax Reform Boom", "bear": False},
    2018: {"return": -0.044, "phase": "Trade War Fears", "bear": False},
    2019: {"return": 0.315, "phase": "Fed Pivot", "bear": False},
    2020: {"return": 0.184, "phase": "Pandemic Recovery", "bear": False},
    2021: {"return": 0.287, "phase": "Reopening Boom", "bear": False},
    2022: {"return": -0.181, "phase": "Inflation Crisis", "bear": True},
    2023: {"return": 0.263, "phase": "AI Revolution Begins", "bear": False},
    2024: {"return": 0.250, "phase": "AI Expansion", "bear": False},
    2025: {"return": 0.134, "phase": "AI Monetization", "bear": False},
    2026: {"return": 0.082, "phase": "AI Implementation", "bear": False},
    2027: {"return": 0.118, "phase": "AI Productivity Surge", "bear": False},
    2028: {"return": 0.142, "phase": "Tech Revolution Peak", "bear": False},
    2029: {"return": 0.105, "phase": "Late Cycle Expansion", "bear": False},
    2030: {"return": 0.061, "phase": "Pre-Correction Cooling", "bear": False},
    2031: {"return": -0.148, "phase": "BEAR MARKET", "bear": True},
    2032: {"return": 0.234, "phase": "Strong Recovery", "bear": False},
    2033: {"return": 0.097, "phase": "Post-Correction Growth", "bear": False},
    2034: {"return": 0.121, "phase": "Innovation Expansion", "bear": False},
    2035: {"return": 0.108, "phase": "Mature AI Economy", "bear": False},
    2036: {"return": 0.079, "phase": "Demographic Pressure Begins", "bear": False},
    2037: {"return": 0.085, "phase": "Tech Offsetting Demographics", "bear": False},
    2038: {"return": -0.167, "phase": "BEAR MARKET", "bear": True},
    2039: {"return": 0.248, "phase": "Automation Recovery", "bear": False},
    2040: {"return": 0.052, "phase": "Demographic Transition", "bear": False},
    2041: {"return": 0.131, "phase": "Automation Dividend", "bear": False},
    2042: {"return": 0.093, "phase": "New Equilibrium", "bear": False},
    2043: {"return": 0.084, "phase": "Sustained Growth", "bear": False},
    2044: {"return": 0.116, "phase": "Infrastructure Renaissance", "bear": False},
    2045: {"return": 0.072, "phase": "Late Demographic Cycle", "bear": False},
    2046: {"return": 0.128, "phase": "Technology Renaissance", "bear": False},
    2047: {"return": 0.159, "phase": "Innovation Explosion", "bear": False},
    2048: {"return": 0.131, "phase": "Multiple Tech Revolutions", "bear": False},
    2049: {"return": 0.107, "phase": "Peak Innovation Cycle", "bear": False},
    2050: {"return": -0.123, "phase": "BEAR MARKET", "bear": True},
    2051: {"return": 0.226, "phase": "Tech Renaissance Recovery", "bear": False},
    2052: {"return": 0.138, "phase": "Next Wave Technologies", "bear": False},
    2053: {"return": 0.112, "phase": "Sustainable Innovation", "bear": False},
    2054: {"return": 0.098, "phase": "Broadening Growth", "bear": False},
    2055: {"return": 0.081, "phase": "Mature Innovation", "bear": False},
    2056: {"return": 0.094, "phase": "Space Economy Emergence", "bear": False},
    2057: {"return": 0.078, "phase": "Steady Innovation", "bear": False},
    2058: {"return": 0.109, "phase": "Pre-Correction Growth", "bear": False},
    2059: {"return": -0.136, "phase": "BEAR MARKET", "bear": True},
    2060: {"return": 0.217, "phase": "Recovery Begins", "bear": False},
    2061: {"return": 0.113, "phase": "Space Economy Boom", "bear": False},
    2062: {"return": 0.128, "phase": "Neural Computing Era", "bear": False},
    2063: {"return": 0.152, "phase": "Fusion Energy Revolution", "bear": False},
    2064: {"return": 0.117, "phase": "Space Mining Profits", "bear": False},
    2065: {"return": 0.091, "phase": "Mature Space Economy", "bear": False},
    2066: {"return": 0.134, "phase": "Life Extension Boom", "bear": False},
    2067: {"return": 0.108, "phase": "Nanotechnology Wave", "bear": False},
    2068: {"return": 0.083, "phase": "Late Cycle Maturation", "bear": False},
    2069: {"return": 0.037, "phase": "Pre-Correction Cooling", "bear": False},
    2070: {"return": -0.172, "phase": "BEAR MARKET", "bear": True},
}

_DATA_DIR = Path(__file__).parent.parent.parent.parent / "data"


def _load_market_data() -> dict:
    """Load market data from JSON, falling back to hardcoded data."""
    path = _DATA_DIR / "historical_returns.json"
    if path.exists():
        with open(path) as f:
            raw = json.load(f)
            return {int(k): v for k, v in raw.items()}
    return _FALLBACK_DATA


MARKET_DATA = _load_market_data()


class HistoricalEngine:
    """Generate returns from historical or provided projection data."""

    def __init__(self, use_provided_data: bool = True):
        """
        Initialize historical return engine.

        Args:
            use_provided_data: If True, use the 2000-2070 projections.
                              If False, bootstrap from historical S&P 500 data.
        """
        self.use_provided = use_provided_data
        self.data = MARKET_DATA

        # Historical S&P 500 returns for bootstrapping (1928-2023)
        self.historical_returns = self._load_historical_returns()

    def _load_historical_returns(self) -> NDArray[np.float64]:
        """Load historical S&P 500 annual returns."""
        # S&P 500 annual returns 1928-2023 (subset for bootstrapping)
        returns = [
            0.4381,
            -0.0830,
            -0.2512,
            -0.4384,
            -0.0864,
            0.4998,
            -0.0119,
            0.4674,
            0.3194,
            -0.3534,
            0.2928,
            -0.0110,
            -0.1067,
            -0.1277,
            0.1917,
            0.2506,
            0.1903,
            0.3582,
            -0.0843,
            0.0548,
            0.0570,
            0.1830,
            0.2368,
            0.1815,
            0.0006,
            -0.1046,
            0.4372,
            0.1953,
            0.0656,
            -0.1085,
            0.4317,
            0.1194,
            0.0034,
            0.2664,
            -0.0881,
            0.2261,
            0.1642,
            0.1245,
            -0.0997,
            0.2380,
            0.1081,
            -0.0824,
            0.0400,
            0.1431,
            0.1898,
            -0.1466,
            -0.2647,
            0.3723,
            0.2393,
            -0.0718,
            0.0656,
            0.1844,
            0.3242,
            -0.0491,
            0.2155,
            0.2256,
            0.0627,
            0.3173,
            0.1867,
            0.0525,
            0.1661,
            0.3169,
            -0.0310,
            0.3047,
            0.0762,
            0.1008,
            0.0132,
            0.3758,
            0.2296,
            0.3336,
            0.2858,
            0.2104,
            -0.0910,
            -0.1189,
            -0.2210,
            0.2869,
            0.1088,
            0.0491,
            0.1579,
            0.0549,
            -0.3700,
            0.2646,
            0.1506,
            0.0211,
            0.1600,
            0.3239,
            0.1369,
            0.0138,
            0.1196,
            0.2183,
            -0.0438,
            0.3149,
            0.1840,
            0.2871,
            -0.1811,
            0.2629,
        ]
        return np.array(returns)

    def generate_returns(
        self,
        n_simulations: int,
        n_years: int,
        start_year: int = 2025,
    ) -> NDArray[np.float64]:
        """
        Generate returns from projection or historical data.

        Args:
            n_simulations: Number of simulation runs
            n_years: Number of years per simulation
            start_year: Starting year for projections

        Returns:
            Array of shape (n_simulations, n_years)
        """
        if self.use_provided:
            # Use single deterministic sequence from projections
            base_returns = self._get_projection_returns(start_year, n_years)
            # Tile the same sequence for all simulations (deterministic)
            returns = np.tile(base_returns, (n_simulations, 1))
        else:
            # Bootstrap from historical data
            returns = self._bootstrap_historical(n_simulations, n_years)

        return returns

    def _get_projection_returns(self, start_year: int, n_years: int) -> NDArray[np.float64]:
        """Extract returns from 2000-2070 projections."""
        returns = []
        for year in range(start_year, start_year + n_years):
            if year in self.data:
                returns.append(self.data[year]["return"])
            else:
                # Beyond projection range, use long-term average
                import logging

                logger = logging.getLogger(__name__)
                logger.info(
                    f"Year {year} beyond historical data range. Using default return of 7%. "
                    f"Consider extending historical data or using Monte Carlo for long projections."
                )
                returns.append(0.07)
        return np.array(returns)

    def _bootstrap_historical(
        self,
        n_simulations: int,
        n_years: int,
        seed: int | None = None,
    ) -> NDArray[np.float64]:
        """
        Bootstrap returns by randomly sampling from historical data.

        Uses block bootstrap to preserve some autocorrelation.
        """
        rng = np.random.default_rng(seed)
        n_historical = len(self.historical_returns)

        # Block bootstrap block_size=5: preserves ~5-year autocorrelation structure.
        # Optimal block size depends on data: Politis-Romano (2004) suggests
        # data-driven selection. For annual returns, 3-7 is typical.
        block_size = 5
        n_blocks = (n_years + block_size - 1) // block_size

        returns = np.zeros((n_simulations, n_years))

        for sim in range(n_simulations):
            sequence = []
            for _ in range(n_blocks):
                # Random starting point for a block
                start_idx = rng.integers(0, n_historical - block_size)
                block = self.historical_returns[start_idx : start_idx + block_size]
                sequence.extend(block)

            returns[sim, :] = sequence[:n_years]

        return returns

    def get_bear_market_years(self, start_year: int = 2025, n_years: int = 50) -> list[int]:
        """Return years marked as bear markets in the projections."""
        bear_years = []
        for year in range(start_year, start_year + n_years):
            if year in self.data and self.data[year].get("bear", False):
                bear_years.append(year)
        return bear_years

    def get_market_phase(self, year: int) -> str:
        """Get the market phase description for a year."""
        if year in self.data:
            return self.data[year].get("phase", "Unknown")
        return "Beyond projection range"
