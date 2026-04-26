"""Latin Hypercube Sampling (LHS) for Monte Carlo simulation.

LHS divides each dimension into *n* equal intervals and ensures exactly
one sample per interval per dimension, providing more uniform coverage
than simple random sampling.

References
----------
McKay, Beckman, Conover (1979) "A Comparison of Three Methods for
Selecting Values of Input Variables in the Analysis of Output from a
Computer Code", Technometrics.
"""

from __future__ import annotations

from typing import Optional

import numpy as np
from numpy.typing import NDArray


def generate_lhs_samples(
    n_simulations: int,
    n_years: int,
    rng: np.random.Generator,
    use_median: bool = False,
) -> NDArray[np.float64]:
    """
    Generate Latin Hypercube samples in [0, 1]^(n_simulations × n_years).

    Latin Hypercube divides each dimension into n equal intervals and
    ensures exactly one sample in each interval per dimension.
    This provides more uniform coverage than simple random sampling.

    Args:
        n_simulations: Number of samples (rows).
        n_years: Number of dimensions / years (columns).
        rng: NumPy random Generator (caller-owned for reproducibility).
        use_median: If True, use the median of each interval (Median LHS,
                    more accurate). If False, use a random point within
                    each interval (standard LHS).

    Returns:
        Array of shape (n_simulations, n_years) with uniform [0, 1] samples.

    Notes
    -----
    Shuffling is performed after LHS generation to preserve marginal
    stratification while breaking ordered structure.  A stratified
    permutation would preserve negative correlation more precisely but
    is not required for the current use-case.
    """
    samples = np.zeros((n_simulations, n_years))

    for year in range(n_years):
        # Create interval boundaries: 0, 1/n, 2/n, ..., 1
        intervals = np.linspace(0, 1, n_simulations + 1)

        if use_median:
            # Median Latin Hypercube: centre of each interval
            points = (intervals[:-1] + intervals[1:]) / 2
        else:
            # Standard LHS: random point within each interval
            points = intervals[:-1] + rng.random(n_simulations) / n_simulations

        # NOTE: Shuffling after LHS generation. This preserves marginal
        # stratification but breaks the ordered structure. A stratified
        # permutation would be more appropriate for preserving negative
        # correlation.
        rng.shuffle(points)
        samples[:, year] = points

    return samples
