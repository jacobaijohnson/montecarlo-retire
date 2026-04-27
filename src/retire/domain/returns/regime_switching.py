"""Regime-switching return generator (Enhanced / Markov chain implementation).

Canonical location: ``retire.domain.returns.regime_switching``.

Consolidates three prior implementations:
- ``MonteCarloEngine.generate_with_regime_switching`` (simple 2-state, method on lognormal engine)
- ``AdvancedMonteCarloEngine.generate_with_regimes`` (stationary-init, embedded method —
  left in place because it is intertwined with the LHS/Sobol sampling logic)
- ``EnhancedRegimeSwitching`` (standalone class, 3+ states, duration-dependent transitions)
  ← **selected as canonical** (most-tested, dedicated class, richer API)

The old path ``retire.domain.enhanced_monte_carlo.EnhancedRegimeSwitching`` is a
deprecated re-export shim.

Reference: Hamilton (1989) "A New Approach to the Economic Analysis of Nonstationary
Time Series and the Business Cycle".
"""

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import numpy as np
from numpy.typing import NDArray


@dataclass
class RegimeSwitchingConfig:
    """Configuration for enhanced regime-switching model."""

    n_regimes: int = 3
    regime_means: List[float] = field(default_factory=lambda: [0.12, -0.02, -0.25])
    regime_stds: List[float] = field(default_factory=lambda: [0.12, 0.18, 0.30])
    transition_matrix: Optional[NDArray] = None
    initial_regime_probs: Optional[NDArray] = None


class EnhancedRegimeSwitching:
    """
    Enhanced regime-switching model with multiple features:
    - Variable number of regimes (bull, bear, crisis, recovery)
    - Duration-dependent transitions (longer in regime = more likely to switch)
    - Economic indicator integration
    - Smooth transition probabilities
    """

    def __init__(
        self, config: Optional[RegimeSwitchingConfig] = None, seed: Optional[int] = None
    ):
        self.config = config or RegimeSwitchingConfig()
        self.rng = np.random.default_rng(seed)
        self._setup_transition_matrix()

    def _setup_transition_matrix(self):
        """Setup default transition matrix if not provided."""
        if self.config.transition_matrix is None:
            n = self.config.n_regimes
            if n == 3:
                self.P = np.array(
                    [
                        [0.92, 0.06, 0.02],  # Bull: stay, to bear, to crisis
                        [0.15, 0.75, 0.10],  # Bear: to bull, stay, to crisis
                        [0.10, 0.40, 0.50],  # Crisis: to bull, to bear, stay
                    ]
                )
            elif n == 4:
                self.P = np.array(
                    [
                        [0.90, 0.05, 0.02, 0.03],  # Bull
                        [0.10, 0.75, 0.10, 0.05],  # Bear
                        [0.05, 0.25, 0.60, 0.10],  # Crisis
                        [0.30, 0.10, 0.05, 0.55],  # Recovery
                    ]
                )
            else:
                self.P = np.eye(n) * 0.8 + np.ones((n, n)) * 0.2 / n
        else:
            self.P = self.config.transition_matrix

    def generate_with_duration_dependence(
        self,
        n_simulations: int,
        n_years: int,
        duration_effect: float = 0.05,
    ) -> Tuple[NDArray[np.float64], NDArray[np.int64]]:
        """
        Generate returns with duration-dependent transition probabilities.

        Longer time in a regime increases probability of switching.
        """
        returns = np.zeros((n_simulations, n_years))
        regime_history = np.zeros((n_simulations, n_years), dtype=np.int64)

        eigenvalues, eigenvectors = np.linalg.eig(self.P.T)
        stationary_idx = np.argmin(np.abs(eigenvalues - 1))
        initial_probs = np.real(eigenvectors[:, stationary_idx])
        initial_probs = np.maximum(initial_probs, 0)
        initial_probs = initial_probs / initial_probs.sum()

        current_regime = self.rng.choice(
            self.config.n_regimes, size=n_simulations, p=initial_probs
        )
        duration_in_regime = np.ones(n_simulations)

        for year in range(n_years):
            regime_history[:, year] = current_regime

            for regime_idx in range(self.config.n_regimes):
                mask = current_regime == regime_idx
                n_in_regime = np.sum(mask)
                if n_in_regime > 0:
                    returns[mask, year] = self.rng.normal(
                        self.config.regime_means[regime_idx],
                        self.config.regime_stds[regime_idx],
                        n_in_regime,
                    )

            for sim in range(n_simulations):
                curr = current_regime[sim]
                duration_factor = min(duration_in_regime[sim] * duration_effect, 0.3)
                adjusted_P = self.P[curr].copy()
                adjusted_P[curr] -= duration_factor
                adjusted_P[adjusted_P < 0] = 0
                if curr != np.argmax(adjusted_P) or adjusted_P.sum() == 0:
                    adjusted_P = adjusted_P / adjusted_P.sum()

                transition = self.rng.random()
                cumsum = np.cumsum(adjusted_P)
                next_regime = np.searchsorted(cumsum, transition)
                next_regime = min(next_regime, self.config.n_regimes - 1)

                if next_regime == curr:
                    duration_in_regime[sim] += 1
                else:
                    duration_in_regime[sim] = 1
                    current_regime[sim] = next_regime

        return np.maximum(returns, -0.99), regime_history

    def generate_with_indicators(
        self,
        n_simulations: int,
        n_years: int,
        economic_indicator: Optional[NDArray[np.float64]] = None,
    ) -> Tuple[NDArray[np.float64], NDArray[np.int64]]:
        """Generate returns with economic indicator influence on regimes."""
        if economic_indicator is None:
            economic_indicator = self.rng.normal(0, 1, n_years)

        returns = np.zeros((n_simulations, n_years))
        regime_history = np.zeros((n_simulations, n_years), dtype=np.int64)

        eigenvalues, eigenvectors = np.linalg.eig(self.P.T)
        stationary_idx = np.argmin(np.abs(eigenvalues - 1))
        initial_probs = np.real(eigenvectors[:, stationary_idx])
        initial_probs = np.maximum(initial_probs, 0)
        initial_probs = initial_probs / initial_probs.sum()

        current_regime = self.rng.choice(
            self.config.n_regimes, size=n_simulations, p=initial_probs
        )

        for year in range(n_years):
            regime_history[:, year] = current_regime
            indicator = economic_indicator[year]

            regime_adjustment = np.zeros(self.config.n_regimes)
            if indicator > 1:
                regime_adjustment[0] = 0.1
            elif indicator < -1:
                regime_adjustment[-1] = 0.1

            for regime_idx in range(self.config.n_regimes):
                mask = current_regime == regime_idx
                n_in_regime = np.sum(mask)
                if n_in_regime > 0:
                    adjusted_mean = (
                        self.config.regime_means[regime_idx] + indicator * 0.02
                    )
                    returns[mask, year] = self.rng.normal(
                        adjusted_mean, self.config.regime_stds[regime_idx], n_in_regime
                    )

            transitions = self.rng.random(n_simulations)
            for sim in range(n_simulations):
                curr = current_regime[sim]
                adjusted_P = self.P[curr] + regime_adjustment
                adjusted_P = np.maximum(adjusted_P, 0)
                adjusted_P = adjusted_P / adjusted_P.sum()
                cumsum = np.cumsum(adjusted_P)
                next_regime = np.searchsorted(cumsum, transitions[sim])
                current_regime[sim] = min(next_regime, self.config.n_regimes - 1)

        return np.maximum(returns, -0.99), regime_history
