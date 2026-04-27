"""Shared lognormal parameter computation.

Converts arithmetic mean/std of returns to the mu/sigma parameters
of the underlying normal distribution, using exact moment matching.

Reference: if X = exp(Z) - 1, Z ~ N(mu, sigma^2), then
    E[X] = exp(mu + sigma^2/2) - 1  = arithmetic_mean
    Var[X] = (exp(sigma^2) - 1) * exp(2*mu + sigma^2)  = arithmetic_std^2

Solving:
    m = 1 + arithmetic_mean   (arithmetic mean of 1+r)
    v = arithmetic_std^2
    sigma^2 = log(1 + v / m^2)
    mu      = log(m) - sigma^2 / 2
"""

from __future__ import annotations

import numpy as np


def compute_lognormal_params(
    arithmetic_mean: float,
    arithmetic_std: float,
) -> tuple[float, float]:
    """Return (mu, sigma) for the lognormal's underlying normal distribution.

    Args:
        arithmetic_mean: Expected arithmetic return, e.g. 0.07 for 7%.
        arithmetic_std:  Standard deviation of arithmetic returns, e.g. 0.15.

    Returns:
        (mu, sigma) — parameters of the normal Z where return = exp(Z) - 1.
    """
    m = 1.0 + arithmetic_mean  # mean of (1 + r)
    v = arithmetic_std**2  # variance of r  ==  variance of (1+r)
    sigma_sq = np.log(1.0 + v / (m * m))
    sigma = np.sqrt(sigma_sq)
    mu = np.log(m) - 0.5 * sigma_sq
    return float(mu), float(sigma)
