"""Block-bootstrap return generator using historical S&P 500 data.

Canonical location: ``retire.engine.returns.historical_bootstrap``.

Extracts the stochastic bootstrap mode from ``HistoricalEngine`` so that
callers who want randomised historical sampling can use this class without
coupling to the deprecated deterministic-tile projection mode (years 2024-2070)
that P3.1 removes from ``HistoricalEngine``.

The old path ``retire.engine.historical.HistoricalEngine(use_provided_data=False)``
continues to work via the shim in ``historical.py``, but new code should
prefer this class.
"""

from pathlib import Path
from typing import Optional

import numpy as np
from numpy.typing import NDArray


_DATA_DIR = Path(__file__).parent.parent.parent.parent.parent / "data"

# S&P 500 annual returns 1928-2023 (1928-2023 subset for bootstrapping).
# Copied verbatim from HistoricalEngine._load_historical_returns so that
# this module is self-contained and independent of the deprecated projection data.
_FALLBACK_HISTORICAL_RETURNS = np.array(
    [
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
)


class HistoricalBootstrapEngine:
    """
    Block-bootstrap return generator using historical S&P 500 data.

    Generates stochastic return paths by sampling with replacement from
    historical returns using a block bootstrap that preserves short-run
    autocorrelation structure.

    This class wraps only the bootstrap mode of the legacy ``HistoricalEngine``
    and explicitly does NOT support the deterministic year-by-year projection
    tile mode that ``HistoricalEngine(use_provided_data=True)`` provided.
    """

    def __init__(self, seed: Optional[int] = None):
        """
        Initialize the bootstrap engine.

        Args:
            seed: Random seed for reproducibility.
        """
        self.historical_returns = _FALLBACK_HISTORICAL_RETURNS.copy()
        self.seed = seed

    def generate_returns(
        self,
        n_simulations: int,
        n_years: int,
    ) -> NDArray[np.float64]:
        """
        Generate return paths using block bootstrap.

        Args:
            n_simulations: Number of simulation paths.
            n_years: Number of years per path.

        Returns:
            Array of shape (n_simulations, n_years).
        """
        return self._bootstrap_historical(n_simulations, n_years, self.seed)

    def _bootstrap_historical(
        self,
        n_simulations: int,
        n_years: int,
        seed: Optional[int] = None,
    ) -> NDArray[np.float64]:
        """
        Bootstrap returns by randomly sampling from historical data.

        Uses block bootstrap to preserve some autocorrelation.
        Block size of 5 preserves ~5-year autocorrelation structure.
        Optimal block size depends on data: Politis-Romano (2004) suggests
        data-driven selection. For annual returns, 3-7 is typical.
        """
        rng = np.random.default_rng(seed)
        n_historical = len(self.historical_returns)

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
