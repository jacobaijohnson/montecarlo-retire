"""Simple baseline numpy-RNG sampler.

Wraps numpy's default random generator to produce uniform [0, 1] samples
in the same (n_simulations, n_years) shape expected by all transform
functions in this package.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray


def generate_simple_samples(
    n_simulations: int,
    n_years: int,
    rng: np.random.Generator,
) -> NDArray[np.float64]:
    """
    Generate simple random samples in [0, 1] (standard Monte Carlo).

    Args:
        n_simulations: Number of simulation paths (rows).
        n_years: Number of years per path (columns).
        rng: NumPy random Generator (caller-owned for reproducibility).

    Returns:
        Array of shape (n_simulations, n_years) with uniform [0, 1] samples.
    """
    return rng.random((n_simulations, n_years))
