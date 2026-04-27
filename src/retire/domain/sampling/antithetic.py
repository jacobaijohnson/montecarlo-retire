"""Antithetic variates variance-reduction sampler.

For each random draw *z*, the antithetic mirror *-z* is also used.
Theory: Var((f(Z) + f(-Z))/2) = Var(f(Z))/2 + Cov(f(Z), f(-Z))/2.
For monotonic *f* and symmetric *Z*, Cov < 0, so variance is reduced.

References
----------
Hammersley & Morton (1956); Bratley, Fox, Schrage (1987).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np
from numpy.typing import NDArray


@dataclass
class VarianceReductionStats:
    """Statistics from variance reduction techniques."""

    method: str
    raw_variance: float
    reduced_variance: float
    variance_reduction_percent: float
    effective_sample_size: int
    efficiency_gain: float


class AntitheticVariates:
    """
    Antithetic variates for ~50% variance reduction.

    For each random draw z, we also use -z (its "mirror").
    Theory: Var((f(Z) + f(-Z))/2) = Var(f(Z))/2 + Cov(f(Z), f(-Z))/2
    For monotonic f and symmetric Z, Cov < 0, so variance is reduced.
    """

    def __init__(self, seed: Optional[int] = None) -> None:
        self.rng = np.random.default_rng(seed)

    def generate_pairs(
        self,
        n_simulations: int,
        n_years: int,
        mean: float = 0.0,
        std: float = 1.0,
    ) -> Tuple[NDArray[np.float64], NDArray[np.float64]]:
        """Generate antithetic pairs of standard normal samples."""
        z = self.rng.standard_normal((n_simulations, n_years))
        z_anti = -z
        original = mean + std * z
        antithetic = mean + std * z_anti
        return original, antithetic

    def generate_combined(
        self,
        n_simulations: int,
        n_years: int,
        mean: float = 0.0,
        std: float = 1.0,
    ) -> NDArray[np.float64]:
        """Generate combined samples (original + antithetic)."""
        original, antithetic = self.generate_pairs(n_simulations // 2, n_years, mean, std)
        return np.vstack([original, antithetic])

    def apply_to_returns(
        self,
        base_returns: NDArray[np.float64],
        mean_return: float,
    ) -> Tuple[NDArray[np.float64], NDArray[np.float64]]:
        """Apply antithetic transformation to pre-generated returns."""
        antithetic = 2 * mean_return - base_returns
        return base_returns, antithetic

    @staticmethod
    def compute_antithetic_estimate(
        results_original: NDArray[np.float64],
        results_antithetic: NDArray[np.float64],
    ) -> Tuple[float, VarianceReductionStats]:
        """Compute estimate and variance reduction statistics."""
        paired_estimates = (results_original + results_antithetic) / 2
        estimate = np.mean(paired_estimates)
        raw_variance = np.var(results_original)
        reduced_variance = np.var(paired_estimates)

        if raw_variance > 0:
            reduction_pct = (1 - reduced_variance / raw_variance) * 100
            efficiency_gain = raw_variance / max(reduced_variance, 1e-10)
        else:
            reduction_pct = 0.0
            efficiency_gain = 1.0

        vr_stats = VarianceReductionStats(
            method="antithetic_variates",
            raw_variance=raw_variance,
            reduced_variance=reduced_variance,
            variance_reduction_percent=reduction_pct,
            effective_sample_size=int(len(results_original) * efficiency_gain),
            efficiency_gain=efficiency_gain,
        )
        return estimate, vr_stats


def generate_antithetic_returns(
    base_returns: NDArray[np.float64],
    mean: float,
) -> NDArray[np.float64]:
    """
    Generate antithetic returns for variance reduction.

    For each random return r, also use (2*mean - r) as its antithetic pair.
    This ensures negative and positive deviations are balanced.

    Applied at DRAW stage (post-P3.1 fix), not after correlation.

    Args:
        base_returns: Original random returns (n_sims, n_years)
        mean: Expected mean return

    Returns:
        Combined array with original + antithetic returns (2*n_sims, n_years)
    """
    # Antithetic variates: for each random path Z, generate mirror path -Z.
    # Variance reduction works when paths are negatively correlated.
    # NOTE: If paths include non-linear transformations (e.g., option pricing),
    # antithetic pairing may not achieve optimal variance reduction.

    # Calculate antithetic pairs: reflect around the mean
    antithetic = 2 * mean - base_returns

    # Combine original and antithetic
    combined = np.vstack([base_returns, antithetic])

    return combined
