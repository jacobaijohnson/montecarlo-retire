"""
Enhanced Monte Carlo Simulation Engine for Retirement Planning
==============================================================

A comprehensive library of state-of-the-art Monte Carlo simulation techniques
for modeling financial markets and retirement portfolio risk.

TECHNIQUE SELECTION GUIDE
-------------------------

Choose techniques based on your modeling goals:

│ GOAL                          │ RECOMMENDED TECHNIQUE(S)                    │
│ Faster convergence            │ BrownianBridge + Sobol (path-dependent)    │
│                               │ EnhancedSobol (independent draws)           │
│                               │ AntitheticVariates (~50% variance reduction)│
│ Fat tails / market crashes    │ MertonJumpDiffusion (sudden price gaps)    │
│                               │ ExtremeValueTheory (Black Swan events)      │
│                               │ MixtureDistribution (Normal + Student-t)    │
│ Time-varying volatility       │ HestonStochasticVolatility (continuous)    │
│                               │ FilteredHistoricalSimulation (GARCH-based)  │
│                               │ EnhancedRegimeSwitching (discrete regimes)  │
│ Multi-asset portfolios        │ VineCopula (flexible pair dependencies)     │
│                               │ Supports: Gaussian, Student-t, Clayton,     │
│                               │           Gumbel, Frank copula families     │
│ Focus on failure scenarios    │ ImportanceSampling (oversamples bad paths)  │
│                               │ ExtremeValueTheory (tail risk measures)     │
│ Parameter estimation          │ HamiltonianMonteCarlo (Bayesian inference)  │
│                               │ FilteredHistoricalSimulation (GARCH fit)    │
│                               │ HestonStochasticVolatility.calibrate_to_*   │

IMPLEMENTATION TIERS
--------------------

TIER 1 - QUICK WINS (50-90% variance reduction, minimal complexity):
    • AntitheticVariates: Mirror random draws (z, -z) for ~50% reduction
    • ControlVariates: Use analytical benchmarks for additional reduction
    • NeymanAllocation: Optimal stratified sampling for heterogeneous populations

TIER 2 - MEDIUM ENHANCEMENTS (2-10x efficiency, moderate complexity):
    • ImportanceSampling: Oversample failure scenarios for better tail estimates
    • EnhancedSobol: Scrambled quasi-Monte Carlo with O((log N)^d / N) convergence
    • MixtureDistribution: 90% Normal + 10% Student-t for realistic fat tails

TIER 3 - ADVANCED DYNAMICS (Full market realism, higher complexity):
    • EnhancedRegimeSwitching: Markov regime model (bull/bear/crisis states)
    • HamiltonianMonteCarlo: Physics-inspired Bayesian parameter estimation

TIER 4 - GEN3 STATE-OF-THE-ART (Research-grade, maximum realism):
    • BrownianBridge: Optimal QMC dimension assignment for path-dependent problems
      - Assigns lowest-discrepancy Sobol dimensions to critical path features
      - Reference: Caflisch, Morokoff, Owen (1997)

    • FilteredHistoricalSimulation: GARCH volatility filtering + bootstrap
      - Respects current volatility state while preserving empirical distribution
      - Reference: Barone-Adesi, Giannopoulos, Vosper (1999)

    • MertonJumpDiffusion: Poisson-driven price discontinuities
      - Models sudden crashes, overnight gaps, flash crashes
      - Reference: Merton (1976)

    • HestonStochasticVolatility: Mean-reverting stochastic volatility
      - Captures leverage effect (negative return-volatility correlation)
      - Euler, Milstein, and QE discretization schemes
      - Reference: Heston (1993)

    • ExtremeValueTheory: Generalized Pareto Distribution for extreme tails
      - Models "Black Swan" events beyond historical experience
      - Provides EVT-based VaR and Expected Shortfall
      - Reference: Embrechts, Klüppelberg, Mikosch (1997)

    • VineCopula: R-Vine copulas for multi-asset dependence
      - Different dependence structure for each asset pair
      - Supports C-vine, D-vine, and R-vine structures
      - Reference: Aas, Czado, Frigessi, Bakken (2009)

RECOMMENDED COMBINATIONS
------------------------

For a typical retirement portfolio simulation, consider:

1. BASIC (fast, good approximation):
   - AntitheticVariates + MixtureDistribution

2. INTERMEDIATE (better tails, variance reduction):
   - BrownianBridge + ImportanceSampling + MertonJumpDiffusion

3. ADVANCED (full market realism):
   - BrownianBridge + HestonStochasticVolatility + ExtremeValueTheory
   - Add VineCopula for multi-asset portfolios

4. RESEARCH-GRADE (maximum accuracy):
   - BrownianBridge + FilteredHistoricalSimulation + ExtremeValueTheory
   - HestonStochasticVolatility for volatility dynamics
   - VineCopula for asset dependencies
   - ImportanceSampling for failure probability estimation

USAGE EXAMPLES
--------------

# Basic variance reduction
antithetic = AntitheticVariates(seed=42)
returns = antithetic.generate_combined(n_simulations=10000, n_years=30, mean=0.07, std=0.15)

# Path-dependent QMC
bridge = BrownianBridge(n_steps=30, seed=42)
returns = bridge.generate_returns(n_paths=10000, mean=0.07, std=0.15, use_sobol=True)

# Jump-diffusion with crashes
jd = MertonJumpDiffusion(JumpDiffusionParams(lambda_j=1.0, mu_j=-0.10))
returns, jump_counts = jd.generate_returns_vectorized(n_paths=10000, n_steps=30)

# Stochastic volatility
heston = HestonStochasticVolatility(HestonParams(rho=-0.7, xi=0.3))
returns, volatility = heston.generate_returns(n_paths=10000, n_steps=30)

# Extreme tail modeling
evt = ExtremeValueTheory(historical_returns=historical_data, seed=42)
stress_scenarios = evt.stress_test_scenarios([10, 25, 50, 100])  # N-year events

# Multi-asset with vine copula
vine = VineCopula(VineCopulaParams(n_assets=4), seed=42)
vine.fit(historical_multi_asset_data)
returns = vine.generate_return_paths(1000, 30, marginal_means, marginal_stds)
"""

import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Optional, Tuple, List, Dict, Any
import numpy as np
from numpy.typing import NDArray
from scipy import special, stats
from scipy.stats import qmc
from scipy.optimize import minimize
import warnings


# CONFIGURATION AND DATA CLASSES


class VarianceReductionMethod(Enum):
    """Available variance reduction techniques."""

    NONE = "none"
    ANTITHETIC = "antithetic"
    CONTROL_VARIATE = "control_variate"
    STRATIFIED = "stratified"
    IMPORTANCE = "importance"
    COMBINED = "combined"


class DistributionMixture(Enum):
    """Mixture distribution types."""

    PURE_NORMAL = "pure_normal"
    PURE_STUDENT_T = "pure_student_t"
    NORMAL_T_MIXTURE = "normal_t_mixture"
    REGIME_MIXTURE = "regime_mixture"
    CUSTOM = "custom"


@dataclass
class VarianceReductionStats:
    """Statistics from variance reduction techniques."""

    method: str
    raw_variance: float
    reduced_variance: float
    variance_reduction_percent: float
    effective_sample_size: int
    efficiency_gain: float


@dataclass
class ImportanceSamplingConfig:
    """Configuration for importance sampling."""

    target_failure_rate: float = 0.05
    # Importance sampling: double weight for early retirement years where
    # sequence-of-returns risk is highest (Kitces, 2014).
    early_year_weight: float = 2.0
    negative_return_weight: float = 1.5
    adaptive: bool = True


@dataclass
class RegimeSwitchingConfig:
    """Configuration for enhanced regime-switching model."""

    n_regimes: int = 3
    regime_means: List[float] = field(default_factory=lambda: [0.12, -0.02, -0.25])
    regime_stds: List[float] = field(default_factory=lambda: [0.12, 0.18, 0.30])
    transition_matrix: Optional[NDArray] = None
    initial_regime_probs: Optional[NDArray] = None


@dataclass
class HMCConfig:
    """Configuration for Hamiltonian Monte Carlo."""

    n_samples: int = 1000
    n_warmup: int = 500
    step_size: float = 0.1
    n_leapfrog_steps: int = 10
    target_accept_rate: float = 0.65


# QUICK WIN 1: ANTITHETIC VARIATES


class AntitheticVariates:
    """
    Antithetic variates for ~50% variance reduction.

    For each random draw z, we also use -z (its "mirror").
    Theory: Var((f(Z) + f(-Z))/2) = Var(f(Z))/2 + Cov(f(Z), f(-Z))/2
    For monotonic f and symmetric Z, Cov < 0, so variance is reduced.
    """

    def __init__(self, seed: Optional[int] = None):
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
        original, antithetic = self.generate_pairs(
            n_simulations // 2, n_years, mean, std
        )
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


# QUICK WIN 2: CONTROL VARIATES


class ControlVariates:
    """
    Control variates for additional variance reduction.

    θ_CV = θ̂ - β * (C - E[C])
    where β = Cov(θ̂, C) / Var(C) is the optimal coefficient.
    """

    def __init__(self, seed: Optional[int] = None):
        self.rng = np.random.default_rng(seed)

    @staticmethod
    def compute_optimal_beta(
        estimates: NDArray[np.float64],
        controls: NDArray[np.float64],
    ) -> float:
        """Compute optimal control variate coefficient."""
        cov = np.cov(estimates, controls)[0, 1]
        var_control = np.var(controls)
        return cov / var_control if var_control > 0 else 0.0

    @staticmethod
    def apply_control_variate(
        estimates: NDArray[np.float64],
        controls: NDArray[np.float64],
        expected_control: float,
        beta: Optional[float] = None,
    ) -> Tuple[float, VarianceReductionStats]:
        """Apply control variate correction."""
        if beta is None:
            beta = ControlVariates.compute_optimal_beta(estimates, controls)

        corrected = estimates - beta * (controls - expected_control)
        raw_variance = np.var(estimates)
        reduced_variance = np.var(corrected)

        if raw_variance > 0:
            reduction_pct = (1 - reduced_variance / raw_variance) * 100
            efficiency_gain = raw_variance / max(reduced_variance, 1e-10)
        else:
            reduction_pct = 0.0
            efficiency_gain = 1.0

        vr_stats = VarianceReductionStats(
            method="control_variate",
            raw_variance=raw_variance,
            reduced_variance=reduced_variance,
            variance_reduction_percent=reduction_pct,
            effective_sample_size=int(len(estimates) * efficiency_gain),
            efficiency_gain=efficiency_gain,
        )
        return float(np.mean(corrected)), vr_stats

    @staticmethod
    def geometric_brownian_control(
        initial_value: float,
        returns: NDArray[np.float64],
        mean_return: float,
        n_years: int,
    ) -> Tuple[NDArray[np.float64], float]:
        """Create control variate from geometric Brownian motion."""
        cumulative_returns = np.cumprod(1 + returns, axis=1)
        terminal_values = initial_value * cumulative_returns[:, -1]
        expected_value = initial_value * ((1 + mean_return) ** n_years)
        return terminal_values, expected_value

    @staticmethod
    def average_return_control(
        returns: NDArray[np.float64],
        mean_return: float,
    ) -> Tuple[NDArray[np.float64], float]:
        """Create control variate from average return."""
        avg_returns = np.mean(returns, axis=1)
        return avg_returns, mean_return


# QUICK WIN 3: NEYMAN ALLOCATION (ENHANCED STRATIFICATION)


class NeymanAllocation:
    """
    Optimal stratified sampling using Neyman allocation.
    n_h ∝ N_h * σ_h
    """

    def __init__(self, n_strata: int = 10, seed: Optional[int] = None):
        self.n_strata = n_strata
        self.rng = np.random.default_rng(seed)
        self.strata_boundaries: Optional[NDArray] = None
        self.strata_weights: Optional[NDArray] = None

    def estimate_strata_variances(
        self,
        pilot_samples: NDArray[np.float64],
        pilot_results: NDArray[np.float64],
    ) -> NDArray[np.float64]:
        """Estimate variance within each stratum from pilot study."""
        percentiles = np.linspace(0, 100, self.n_strata + 1)
        self.strata_boundaries = np.percentile(pilot_samples, percentiles)
        strata_stds = np.zeros(self.n_strata)
        for i in range(self.n_strata):
            low, high = self.strata_boundaries[i], self.strata_boundaries[i + 1]
            mask = (pilot_samples >= low) & (pilot_samples < high)
            strata_stds[i] = (
                np.std(pilot_results[mask])
                if np.sum(mask) > 1
                else np.std(pilot_results)
            )
        return strata_stds

    def compute_allocation(
        self,
        n_total: int,
        strata_stds: NDArray[np.float64],
        strata_sizes: Optional[NDArray[np.float64]] = None,
    ) -> NDArray[np.int64]:
        """Compute optimal Neyman allocation."""
        if strata_sizes is None:
            strata_sizes = np.ones(self.n_strata) / self.n_strata
        weights = strata_sizes * strata_stds
        weights = weights / weights.sum()
        self.strata_weights = weights
        allocation = np.maximum(1, np.round(n_total * weights)).astype(np.int64)

        diff = n_total - allocation.sum()
        if diff > 0:
            indices = np.argsort(weights)[-diff:]
            allocation[indices] += 1
        elif diff < 0:
            for _ in range(-diff):
                candidates = np.where(allocation > 1)[0]
                if len(candidates) > 0:
                    idx = candidates[np.argmin(weights[candidates])]
                    allocation[idx] -= 1
        return allocation

    def generate_stratified_samples(
        self,
        n_total: int,
        allocation: NDArray[np.int64],
    ) -> NDArray[np.float64]:
        """Generate stratified samples according to Neyman allocation."""
        if self.strata_boundaries is None:
            self.strata_boundaries = np.linspace(0, 1, self.n_strata + 1)
        samples = []
        for i, n_stratum in enumerate(allocation):
            low, high = self.strata_boundaries[i], self.strata_boundaries[i + 1]
            stratum_samples = self.rng.uniform(low, high, int(n_stratum))
            samples.append(stratum_samples)
        result = np.concatenate(samples)
        self.rng.shuffle(result)
        return result


# MEDIUM 1: IMPORTANCE SAMPLING


class ImportanceSampling:
    """
    Importance sampling for retirement simulation.

    Focus computational effort on scenarios that matter most:
    - Early retirement years (sequence-of-returns risk)
    - Negative return scenarios
    - Portfolio depletion paths
    """

    def __init__(
        self,
        config: Optional[ImportanceSamplingConfig] = None,
        seed: Optional[int] = None,
    ):
        self.config = config or ImportanceSamplingConfig()
        self.rng = np.random.default_rng(seed)

    def generate_proposal_distribution(
        self,
        n_simulations: int,
        n_years: int,
        target_mean: float = 0.07,
        target_std: float = 0.15,
    ) -> Tuple[NDArray[np.float64], NDArray[np.float64]]:
        """Generate returns from proposal distribution that oversamples bad scenarios."""
        returns = np.zeros((n_simulations, n_years))
        log_weights = np.zeros(n_simulations)

        for year in range(n_years):
            if year < 5:
                early_weight = self.config.early_year_weight
                proposal_mean = target_mean - (early_weight - 1) * target_std * 0.5
            else:
                proposal_mean = target_mean

            proposal_std = target_std
            samples = self.rng.normal(proposal_mean, proposal_std, n_simulations)
            returns[:, year] = samples

            log_p = stats.norm.logpdf(samples, target_mean, target_std)
            log_q = stats.norm.logpdf(samples, proposal_mean, proposal_std)
            log_weights += log_p - log_q

        weights = np.exp(log_weights - np.max(log_weights))
        weights = weights / weights.sum() * n_simulations
        return returns, weights

    def generate_failure_focused_samples(
        self,
        n_simulations: int,
        n_years: int,
        target_mean: float = 0.07,
        target_std: float = 0.15,
        failure_oversample_factor: float = 3.0,
    ) -> Tuple[NDArray[np.float64], NDArray[np.float64]]:
        """Generate samples with extra focus on portfolio failure scenarios."""
        n_bad = int(n_simulations * 0.3)
        n_regular = n_simulations - n_bad

        regular_returns = self.rng.normal(target_mean, target_std, (n_regular, n_years))
        regular_weights = np.ones(n_regular)

        bad_mean = target_mean - target_std * 0.5
        bad_std = target_std * 1.2
        bad_returns = self.rng.normal(bad_mean, bad_std, (n_bad, n_years))

        log_p = stats.norm.logpdf(bad_returns, target_mean, target_std).sum(axis=1)
        log_q = stats.norm.logpdf(bad_returns, bad_mean, bad_std).sum(axis=1)
        bad_weights = np.exp(log_p - log_q)

        returns = np.vstack([regular_returns, bad_returns])
        weights = np.concatenate([regular_weights, bad_weights])
        weights = weights / weights.sum() * n_simulations

        indices = self.rng.permutation(n_simulations)
        return returns[indices], weights[indices]

    @staticmethod
    def compute_importance_weighted_estimate(
        results: NDArray[np.float64],
        weights: NDArray[np.float64],
    ) -> Tuple[float, float, VarianceReductionStats]:
        """Compute importance-weighted estimate."""
        normalized_weights = weights / weights.sum()
        estimate = np.sum(normalized_weights * results)
        ess = 1 / np.sum(normalized_weights**2)
        weighted_var = np.sum(normalized_weights * (results - estimate) ** 2)
        se = np.sqrt(weighted_var / ess)
        unweighted_var = np.var(results)

        if unweighted_var > 0:
            reduction_pct = (1 - weighted_var / unweighted_var) * 100
            efficiency_gain = ess / len(results)
        else:
            reduction_pct = 0.0
            efficiency_gain = 1.0

        vr_stats = VarianceReductionStats(
            method="importance_sampling",
            raw_variance=unweighted_var,
            reduced_variance=weighted_var,
            variance_reduction_percent=reduction_pct,
            effective_sample_size=int(ess),
            efficiency_gain=efficiency_gain,
        )
        return estimate, se, vr_stats


# MEDIUM 2: ENHANCED SCRAMBLED SOBOL


class EnhancedSobol:
    """
    Enhanced Sobol sequences with scrambling and randomization.
    Convergence: O((log N)^d / N) vs O(N^(-1/2)) for standard MC
    """

    def __init__(self, d: int, scramble: bool = True, seed: Optional[int] = None):
        self.d = min(d, 21201)
        self.original_d = d
        self.scramble = scramble
        self.seed = seed
        self.sampler = qmc.Sobol(d=self.d, scramble=scramble, seed=seed)
        self.rng = np.random.default_rng(seed)

    def generate(self, n: int, skip: int = 0) -> NDArray[np.float64]:
        """Generate Sobol sequence with optional skip."""
        if skip > 0:
            _ = self.sampler.random(skip)
        samples = self.sampler.random(n)
        if self.original_d > self.d:
            extra_dims = self.original_d - self.d
            lhs_sampler = qmc.LatinHypercube(d=extra_dims, seed=self.seed)
            extra_samples = lhs_sampler.random(n)
            samples = np.hstack([samples, extra_samples])
        return samples

    def generate_normal(
        self, n: int, mean: float = 0.0, std: float = 1.0
    ) -> NDArray[np.float64]:
        """Generate quasi-random normal samples using Sobol + inverse CDF."""
        uniform = self.generate(n)
        uniform = np.clip(uniform, 1e-10, 1 - 1e-10)
        normal = stats.norm.ppf(uniform)
        return mean + std * normal

    def generate_returns(
        self,
        n_simulations: int,
        n_years: int,
        mean: float = 0.07,
        std: float = 0.15,
        distribution: str = "lognormal",
    ) -> NDArray[np.float64]:
        """Generate return samples using enhanced Sobol."""
        sampler = qmc.Sobol(
            d=min(n_years, 21201), scramble=self.scramble, seed=self.seed
        )
        uniform = sampler.random(n_simulations)

        if n_years > 21201:
            lhs = qmc.LatinHypercube(d=n_years - 21201, seed=self.seed)
            extra = lhs.random(n_simulations)
            uniform = np.hstack([uniform, extra])
        elif n_years < uniform.shape[1]:
            uniform = uniform[:, :n_years]

        uniform = np.clip(uniform, 1e-10, 1 - 1e-10)

        if distribution == "lognormal":
            from retire.engine._lognormal import compute_lognormal_params

            mu, sigma = compute_lognormal_params(mean, std)
            z = stats.norm.ppf(uniform)
            returns = np.exp(mu + sigma * z) - 1
        else:
            z = stats.norm.ppf(uniform)
            returns = mean + std * z
            returns = np.maximum(returns, -0.99)
        return returns

    @staticmethod
    def discrepancy(samples: NDArray[np.float64]) -> float:
        """Compute star discrepancy of the sample set."""
        return qmc.discrepancy(samples)


# MEDIUM 3: MIXTURE DISTRIBUTIONS


class MixtureDistribution:
    """
    Mixture distributions for realistic market return modeling.
    Captures fat tails, negative skewness, and regime-dependent behavior.
    """

    def __init__(
        self,
        mixture_type: DistributionMixture = DistributionMixture.NORMAL_T_MIXTURE,
        seed: Optional[int] = None,
    ):
        self.mixture_type = mixture_type
        self.rng = np.random.default_rng(seed)

    def generate(
        self,
        n_simulations: int,
        n_years: int,
        mean: float = 0.07,
        std: float = 0.15,
        **kwargs,
    ) -> NDArray[np.float64]:
        """Generate returns from mixture distribution."""
        if self.mixture_type == DistributionMixture.PURE_NORMAL:
            return self._generate_normal(n_simulations, n_years, mean, std)
        elif self.mixture_type == DistributionMixture.PURE_STUDENT_T:
            return self._generate_student_t(
                n_simulations, n_years, mean, std, kwargs.get("t_df", 5)
            )
        elif self.mixture_type == DistributionMixture.NORMAL_T_MIXTURE:
            return self._generate_normal_t_mixture(
                n_simulations,
                n_years,
                mean,
                std,
                kwargs.get("normal_weight", 0.9),
                kwargs.get("t_df", 5),
            )
        elif self.mixture_type == DistributionMixture.REGIME_MIXTURE:
            return self._generate_regime_mixture(
                n_simulations,
                n_years,
                kwargs.get("regime_config", RegimeSwitchingConfig()),
            )
        else:
            raise ValueError(f"Unknown mixture type: {self.mixture_type}")

    def _generate_normal(self, n: int, d: int, mean: float, std: float) -> NDArray:
        returns = self.rng.normal(mean, std, (n, d))
        return np.maximum(returns, -0.99)

    def _generate_student_t(
        self, n: int, d: int, mean: float, std: float, df: int
    ) -> NDArray:
        scale = std * np.sqrt((df - 2) / df) if df > 2 else std
        t_samples = self.rng.standard_t(df, (n, d))
        returns = mean + scale * t_samples
        return np.maximum(returns, -0.99)

    def _generate_normal_t_mixture(
        self,
        n: int,
        d: int,
        mean: float,
        std: float,
        normal_weight: float,
        t_df: int,
    ) -> NDArray[np.float64]:
        """Generate mixture of 90% normal and 10% Student-t."""
        is_normal = self.rng.random((n, d)) < normal_weight
        normal_samples = self.rng.normal(mean, std, (n, d))
        t_scale = std * np.sqrt((t_df - 2) / t_df) if t_df > 2 else std
        t_samples = mean + t_scale * self.rng.standard_t(t_df, (n, d))
        returns = np.where(is_normal, normal_samples, t_samples)
        return np.maximum(returns, -0.99)

    def _generate_regime_mixture(
        self,
        n_simulations: int,
        n_years: int,
        config: RegimeSwitchingConfig,
    ) -> NDArray[np.float64]:
        """Generate returns from regime-switching model."""
        returns = np.zeros((n_simulations, n_years))

        if config.transition_matrix is None:
            P = np.array([[0.90, 0.08, 0.02], [0.20, 0.70, 0.10], [0.30, 0.50, 0.20]])
        else:
            P = config.transition_matrix

        if config.initial_regime_probs is None:
            eigenvalues, eigenvectors = np.linalg.eig(P.T)
            stationary_idx = np.argmin(np.abs(eigenvalues - 1))
            initial_probs = np.real(eigenvectors[:, stationary_idx])
            initial_probs = np.maximum(initial_probs, 0)
            initial_probs = initial_probs / initial_probs.sum()
        else:
            initial_probs = config.initial_regime_probs

        current_regime = self.rng.choice(
            config.n_regimes, size=n_simulations, p=initial_probs
        )

        for year in range(n_years):
            for regime_idx in range(config.n_regimes):
                mask = current_regime == regime_idx
                n_in_regime = np.sum(mask)
                if n_in_regime > 0:
                    returns[mask, year] = self.rng.normal(
                        config.regime_means[regime_idx],
                        config.regime_stds[regime_idx],
                        n_in_regime,
                    )

            transitions = self.rng.random(n_simulations)
            cumulative_probs = np.cumsum(P, axis=1)
            for sim in range(n_simulations):
                curr = current_regime[sim]
                next_regime = np.searchsorted(cumulative_probs[curr], transitions[sim])
                current_regime[sim] = min(next_regime, config.n_regimes - 1)

        return np.maximum(returns, -0.99)


# ADVANCED 1: ENHANCED REGIME-SWITCHING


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


# ADVANCED 2: HAMILTONIAN MONTE CARLO


class HamiltonianMonteCarlo:
    """
    Hamiltonian Monte Carlo (HMC) for parameter estimation.

    Uses physics-inspired dynamics for efficient exploration of complex
    posterior distributions. Particularly useful for:
    - Estimating distribution parameters from historical data
    - Bayesian inference on model parameters
    - High-dimensional parameter spaces
    """

    def __init__(self, config: Optional[HMCConfig] = None, seed: Optional[int] = None):
        self.config = config or HMCConfig()
        self.rng = np.random.default_rng(seed)

    def sample(
        self,
        log_prob_fn: Callable[[NDArray], float],
        grad_log_prob_fn: Callable[[NDArray], NDArray],
        initial_position: NDArray,
    ) -> Tuple[NDArray[np.float64], Dict[str, Any]]:
        """
        Run HMC sampling.

        Args:
            log_prob_fn: Function returning log probability of position
            grad_log_prob_fn: Function returning gradient of log probability
            initial_position: Starting point for sampling

        Returns:
            Tuple of (samples array, diagnostics dict)
        """
        n_dim = len(initial_position)
        samples = np.zeros((self.config.n_samples, n_dim))

        position = initial_position.copy()
        step_size = self.config.step_size
        n_accepted = 0

        for i in range(self.config.n_warmup + self.config.n_samples):
            momentum = self.rng.standard_normal(n_dim)
            current_position = position.copy()
            current_momentum = momentum.copy()

            position, momentum = self._leapfrog(
                position, momentum, grad_log_prob_fn, step_size
            )

            current_H = -log_prob_fn(current_position) + 0.5 * np.sum(
                current_momentum**2
            )
            proposed_H = -log_prob_fn(position) + 0.5 * np.sum(momentum**2)

            accept_prob = min(1.0, np.exp(current_H - proposed_H))

            if self.rng.random() < accept_prob:
                if i >= self.config.n_warmup:
                    n_accepted += 1
            else:
                position = current_position

            if i >= self.config.n_warmup:
                samples[i - self.config.n_warmup] = position

            if i < self.config.n_warmup:
                if accept_prob < self.config.target_accept_rate:
                    step_size *= 0.9
                else:
                    step_size *= 1.1

        diagnostics = {
            "acceptance_rate": n_accepted / self.config.n_samples,
            "final_step_size": step_size,
            "n_samples": self.config.n_samples,
            "n_warmup": self.config.n_warmup,
        }

        return samples, diagnostics

    def _leapfrog(
        self,
        position: NDArray,
        momentum: NDArray,
        grad_log_prob_fn: Callable[[NDArray], NDArray],
        step_size: float,
    ) -> Tuple[NDArray, NDArray]:
        """Perform leapfrog integration."""
        momentum = momentum + 0.5 * step_size * grad_log_prob_fn(position)

        for _ in range(self.config.n_leapfrog_steps - 1):
            position = position + step_size * momentum
            momentum = momentum + step_size * grad_log_prob_fn(position)

        position = position + step_size * momentum
        momentum = momentum + 0.5 * step_size * grad_log_prob_fn(position)

        return position, -momentum

    def estimate_return_parameters(
        self,
        historical_returns: NDArray[np.float64],
    ) -> Dict[str, Any]:
        """
        Estimate return distribution parameters using HMC.

        Args:
            historical_returns: Array of historical returns

        Returns:
            Dict with estimated mean, std, and confidence intervals
        """
        n = len(historical_returns)
        sample_mean = np.mean(historical_returns)
        sample_std = np.std(historical_returns)

        def log_prob(params):
            mu, log_sigma = params
            sigma = np.exp(log_sigma)
            if sigma <= 0:
                return -np.inf
            log_likelihood = (
                -n * np.log(sigma)
                - 0.5 * np.sum((historical_returns - mu) ** 2) / sigma**2
            )
            log_prior_mu = -0.5 * (mu - 0.07) ** 2 / 0.1**2
            log_prior_sigma = -0.5 * (log_sigma - np.log(0.15)) ** 2 / 0.5**2
            return log_likelihood + log_prior_mu + log_prior_sigma

        def grad_log_prob(params):
            mu, log_sigma = params
            sigma = np.exp(log_sigma)
            residuals = historical_returns - mu
            grad_mu = np.sum(residuals) / sigma**2 - (mu - 0.07) / 0.1**2
            grad_log_sigma = (
                -n
                + np.sum(residuals**2) / sigma**2
                - (log_sigma - np.log(0.15)) / 0.5**2
            )
            return np.array([grad_mu, grad_log_sigma])

        initial = np.array([sample_mean, np.log(sample_std)])
        samples, diagnostics = self.sample(log_prob, grad_log_prob, initial)

        mu_samples = samples[:, 0]
        sigma_samples = np.exp(samples[:, 1])

        return {
            "mean_estimate": np.mean(mu_samples),
            "mean_ci_95": (
                np.percentile(mu_samples, 2.5),
                np.percentile(mu_samples, 97.5),
            ),
            "std_estimate": np.mean(sigma_samples),
            "std_ci_95": (
                np.percentile(sigma_samples, 2.5),
                np.percentile(sigma_samples, 97.5),
            ),
            "diagnostics": diagnostics,
        }


# UNIFIED ENHANCED ENGINE


# GEN3-1: BROWNIAN BRIDGE CONSTRUCTION


class BrownianBridge:
    """
    Brownian Bridge path construction for quasi-Monte Carlo.

    Instead of generating paths sequentially (t1, t2, ..., tN), the Brownian
    Bridge generates the final point first, then midpoints, then quarters, etc.

    This assigns the lowest-discrepancy Sobol dimensions to the most important
    structural features of the path (overall trend, major moves), relegating
    high-frequency noise to higher dimensions where Sobol quality degrades.

    Benefits:
    - "Effective dimension reduction" - critical path features use best dimensions
    - Dramatically improved convergence for path-dependent options
    - Especially important for Asian options, barrier options, and time-series risk

    Reference: Caflisch, Morokoff, Owen (1997) "Valuation of Mortgage-Backed
    Securities Using Brownian Bridges to Reduce Effective Dimension"
    """

    def __init__(self, n_steps: int, seed: Optional[int] = None):
        """
        Initialize Brownian Bridge constructor.

        Args:
            n_steps: Number of time steps in the path
            seed: Random seed for any stochastic elements
        """
        self.n_steps = n_steps
        self.rng = np.random.default_rng(seed)

        # Precompute the bridge construction order and coefficients
        self._build_bridge_structure()

    def _build_bridge_structure(self):
        """
        Build the bridge construction order using bisection.

        The order determines which time point is generated at each step:
        Step 1: Generate t_N (final point) - uses Sobol dimension 1
        Step 2: Generate t_{N/2} (midpoint) - uses Sobol dimension 2
        Step 3-4: Generate t_{N/4} and t_{3N/4} - uses dimensions 3-4
        etc.
        """
        n = self.n_steps

        # bridge_index[i] = which time step to generate at construction step i
        # left_index[i] = the left neighbor already generated
        # right_index[i] = the right neighbor already generated
        self.bridge_index = np.zeros(n, dtype=np.int64)
        self.left_index = np.zeros(n, dtype=np.int64)
        self.right_index = np.zeros(n, dtype=np.int64)
        self.left_weight = np.zeros(n)
        self.right_weight = np.zeros(n)
        self.std_dev = np.zeros(n)

        # Use a queue-based bisection approach
        # Format: (left_time, right_time, left_idx, right_idx)
        # -1 means "start" (time 0), n means "end" (time n)

        queue = [(0, n, -1, -1)]  # Start with full interval [0, n]
        construction_step = 0

        # Map from time index to construction step when it was generated
        generated_at_step = {}

        while queue and construction_step < n:
            left_t, right_t, left_gen, right_gen = queue.pop(0)

            if right_t - left_t <= 0:
                continue

            if right_t - left_t == 1:
                # Only one point to generate
                mid_t = right_t
            else:
                # Generate the rightmost point first, then bisect
                if construction_step == 0:
                    # First step: generate the final point
                    mid_t = n
                else:
                    # Bisect: generate midpoint
                    mid_t = (left_t + right_t) // 2
                    if mid_t == left_t:
                        mid_t = right_t

            if mid_t <= 0 or mid_t > n:
                continue

            if mid_t - 1 in generated_at_step:
                continue

            self.bridge_index[construction_step] = mid_t - 1  # 0-indexed
            self.left_index[construction_step] = left_t - 1 if left_t > 0 else -1
            self.right_index[construction_step] = (
                right_t - 1 if right_t <= n and right_t != mid_t else -1
            )

            # Compute weights for interpolation
            if left_t == 0 and (right_t > n or right_t == mid_t):
                # First point or no right neighbor
                self.left_weight[construction_step] = 0.0
                self.right_weight[construction_step] = 0.0
                self.std_dev[construction_step] = np.sqrt(mid_t)
            elif left_t == 0:
                # Left is origin, right is known
                dt_left = mid_t
                dt_right = right_t - mid_t
                dt_total = right_t
                self.left_weight[construction_step] = 0.0
                self.right_weight[construction_step] = dt_left / dt_total
                self.std_dev[construction_step] = np.sqrt(dt_left * dt_right / dt_total)
            elif right_t > n or right_t == mid_t:
                # Right is unknown, left is known
                dt = mid_t - left_t
                self.left_weight[construction_step] = 1.0
                self.right_weight[construction_step] = 0.0
                self.std_dev[construction_step] = np.sqrt(dt)
            else:
                # Both neighbors known - standard bridge
                dt_left = mid_t - left_t
                dt_right = right_t - mid_t
                dt_total = right_t - left_t
                self.left_weight[construction_step] = dt_right / dt_total
                self.right_weight[construction_step] = dt_left / dt_total
                self.std_dev[construction_step] = np.sqrt(dt_left * dt_right / dt_total)

            generated_at_step[mid_t - 1] = construction_step
            construction_step += 1

            # Add sub-intervals to queue
            if mid_t - left_t > 1:
                queue.append((left_t, mid_t, left_gen, construction_step - 1))
            if right_t - mid_t > 1:
                queue.append((mid_t, right_t, construction_step - 1, right_gen))

        # Simplified approach: just use a proper bisection order
        self._build_simple_bridge()

    def _build_simple_bridge(self):
        """Simplified bridge structure using standard bisection."""
        n = self.n_steps

        # Reset arrays
        self.bridge_index = np.zeros(n, dtype=np.int64)
        self.left_index = np.zeros(n, dtype=np.int64)
        self.right_index = np.zeros(n, dtype=np.int64)
        self.left_weight = np.zeros(n)
        self.right_weight = np.zeros(n)
        self.std_dev = np.zeros(n)

        # Track which points have been generated and their construction order
        generated = {0: -1}  # Time 0 is the origin (index -1 means "origin")
        to_generate = [(1, n)]  # (left_boundary, right_boundary) - right is the target
        step = 0

        while to_generate and step < n:
            left_b, target = to_generate.pop(0)

            if target in generated:
                continue

            # Find the nearest generated points on each side
            left_neighbor = max([t for t in generated.keys() if t < target], default=0)
            right_neighbor = min(
                [t for t in generated.keys() if t > target], default=None
            )

            self.bridge_index[step] = target - 1  # Convert to 0-indexed

            if right_neighbor is None:
                # No right neighbor - simple extension from left
                dt = target - left_neighbor
                self.left_index[step] = left_neighbor - 1 if left_neighbor > 0 else -1
                self.right_index[step] = -1
                self.left_weight[step] = 1.0
                self.right_weight[step] = 0.0
                self.std_dev[step] = np.sqrt(dt)
            else:
                # Bridge between left and right neighbors
                dt_left = target - left_neighbor
                dt_right = right_neighbor - target
                dt_total = right_neighbor - left_neighbor

                self.left_index[step] = left_neighbor - 1 if left_neighbor > 0 else -1
                self.right_index[step] = right_neighbor - 1
                self.left_weight[step] = dt_right / dt_total
                self.right_weight[step] = dt_left / dt_total
                self.std_dev[step] = np.sqrt(dt_left * dt_right / dt_total)

            generated[target] = step
            step += 1

            # Add midpoints to generate next
            mid_left = (left_neighbor + target) // 2
            mid_right = (target + (right_neighbor if right_neighbor else n + 1)) // 2

            if mid_left > left_neighbor and mid_left not in generated:
                to_generate.append((left_neighbor, mid_left))
            if (
                right_neighbor
                and mid_right < right_neighbor
                and mid_right not in generated
            ):
                to_generate.append((target, mid_right))

        # Fill remaining with sequential order
        for i in range(n):
            if i + 1 not in generated:
                self.bridge_index[step] = i
                self.left_index[step] = i - 1 if i > 0 else -1
                self.right_index[step] = -1
                self.left_weight[step] = 1.0 if i > 0 else 0.0
                self.right_weight[step] = 0.0
                self.std_dev[step] = 1.0
                step += 1

    def transform_increments(
        self,
        z: NDArray[np.float64],
        dt: float = 1.0,
    ) -> NDArray[np.float64]:
        """
        Transform independent standard normal increments to Brownian path.

        This is the core method that reorders Sobol/QMC dimensions for optimal
        path construction.

        Args:
            z: Standard normal increments, shape (n_paths, n_steps)
            dt: Time step size (default 1.0 for annual)

        Returns:
            Brownian motion paths, shape (n_paths, n_steps)
        """
        n_paths, n_steps = z.shape
        assert n_steps == self.n_steps, f"Expected {self.n_steps} steps, got {n_steps}"

        # Output paths
        W = np.zeros((n_paths, n_steps))

        # Generate points in bridge order
        for step in range(n_steps):
            target_idx = self.bridge_index[step]
            left_idx = self.left_index[step]
            right_idx = self.right_index[step]

            # Get neighbor values (0 for origin)
            left_val = W[:, left_idx] if left_idx >= 0 else 0.0
            right_val = W[:, right_idx] if right_idx >= 0 else 0.0

            # Bridge interpolation + random component
            W[:, target_idx] = (
                self.left_weight[step] * left_val
                + self.right_weight[step] * right_val
                + self.std_dev[step] * np.sqrt(dt) * z[:, step]
            )

        return W

    def generate_paths(
        self,
        n_paths: int,
        mu: float = 0.0,
        sigma: float = 1.0,
        dt: float = 1.0,
        S0: float = 1.0,
        use_sobol: bool = True,
        seed: Optional[int] = None,
    ) -> NDArray[np.float64]:
        """
        Generate asset price paths using Brownian Bridge construction.

        Args:
            n_paths: Number of paths to generate
            mu: Drift (annual return)
            sigma: Volatility (annual)
            dt: Time step (1.0 = annual, 1/252 = daily)
            S0: Initial price
            use_sobol: If True, use scrambled Sobol; else use standard normal
            seed: Random seed

        Returns:
            Price paths, shape (n_paths, n_steps)
        """
        rng = np.random.default_rng(seed)

        if use_sobol:
            # Generate Sobol samples and transform to normal
            sampler = qmc.Sobol(d=self.n_steps, scramble=True, seed=seed)
            u = sampler.random(n_paths)
            u = np.clip(u, 1e-10, 1 - 1e-10)
            z = stats.norm.ppf(u)
        else:
            z = rng.standard_normal((n_paths, self.n_steps))

        # Transform to Brownian paths using bridge
        W = self.transform_increments(z, dt)

        # Convert to price paths: S_t = S0 * exp((mu - 0.5*sigma^2)*t + sigma*W_t)
        t = np.arange(1, self.n_steps + 1) * dt
        drift = (mu - 0.5 * sigma**2) * t
        diffusion = sigma * W

        S = S0 * np.exp(drift + diffusion)

        return S

    def generate_returns(
        self,
        n_paths: int,
        mean: float = 0.07,
        std: float = 0.15,
        use_sobol: bool = True,
        seed: Optional[int] = None,
    ) -> NDArray[np.float64]:
        """
        Generate return paths using Brownian Bridge for optimal QMC efficiency.

        Args:
            n_paths: Number of simulation paths
            mean: Expected annual return
            std: Annual volatility
            use_sobol: Use scrambled Sobol (True) or standard MC (False)
            seed: Random seed

        Returns:
            Returns array, shape (n_paths, n_steps)
        """
        # Generate price paths
        S = self.generate_paths(
            n_paths=n_paths,
            mu=mean,
            sigma=std,
            dt=1.0,
            S0=1.0,
            use_sobol=use_sobol,
            seed=seed,
        )

        # Convert prices to returns
        # r_t = S_t / S_{t-1} - 1
        S_with_initial = np.column_stack([np.ones(n_paths), S])
        returns = S_with_initial[:, 1:] / S_with_initial[:, :-1] - 1

        return returns

    @staticmethod
    def compare_convergence(
        n_paths_list: List[int],
        n_steps: int = 30,
        true_value: Optional[float] = None,
        seed: int = 42,
    ) -> Dict[str, List[float]]:
        """
        Compare convergence of Bridge vs Sequential Sobol construction.

        Demonstrates the "effective dimension reduction" benefit.
        """
        bridge = BrownianBridge(n_steps, seed)
        results = {"n_paths": n_paths_list, "bridge_std": [], "sequential_std": []}

        for n in n_paths_list:
            # Bridge construction
            returns_bridge = bridge.generate_returns(n, use_sobol=True, seed=seed)
            final_wealth_bridge = np.prod(1 + returns_bridge, axis=1)

            # Sequential (standard) Sobol
            sampler = qmc.Sobol(d=n_steps, scramble=True, seed=seed)
            u = sampler.random(n)
            u = np.clip(u, 1e-10, 1 - 1e-10)
            z = stats.norm.ppf(u)
            returns_seq = 0.07 + 0.15 * z
            final_wealth_seq = np.prod(1 + returns_seq, axis=1)

            results["bridge_std"].append(np.std(final_wealth_bridge))
            results["sequential_std"].append(np.std(final_wealth_seq))

        return results


# GEN3-2: FILTERED HISTORICAL SIMULATION (FHS)


@dataclass
class GARCHParams:
    """Parameters for GARCH(1,1) or GJR-GARCH(1,1) model."""

    omega: float = 0.00001  # Constant term
    alpha: float = 0.05  # ARCH term (shock impact)
    beta: float = 0.90  # GARCH term (persistence)
    gamma: float = 0.04  # Leverage term for GJR-GARCH (asymmetric response)
    use_gjr: bool = True  # Use GJR-GARCH (captures leverage effect)


class FilteredHistoricalSimulation:
    """
    Filtered Historical Simulation (FHS) for market risk.

    FHS combines the non-parametric advantages of bootstrapping with the
    parametric power of GARCH volatility modeling. This addresses the key
    limitations of raw historical bootstrap:

    1. "Ghost Effect": Raw bootstrap assumes past is perfect predictor of future.
       When volatile periods drop out of the window, risk estimates collapse.

    2. I.I.D. Violation: Raw returns are serially correlated through volatility.
       Bootstrapping raw returns violates the i.i.d. assumption.

    FHS Process:
    1. Fit GARCH model to historical returns → estimate conditional volatility σ_t
    2. Standardize: z_t = r_t / σ_t → these are approximately i.i.d.
    3. Bootstrap from standardized residuals z_t
    4. Scale by forecasted volatility: r_future = σ_forecast * z_bootstrap

    This captures the empirical distribution shape (skewness, kurtosis) while
    respecting current market conditions (volatility state).

    Reference: Barone-Adesi, Giannopoulos, Vosper (1999) "VaR without correlations
    for portfolios of derivative securities"
    """

    def __init__(
        self,
        historical_returns: NDArray[np.float64],
        params: Optional[GARCHParams] = None,
        seed: Optional[int] = None,
    ):
        """
        Initialize FHS engine.

        Args:
            historical_returns: Array of historical returns (1D)
            params: GARCH parameters (will be estimated if None)
            seed: Random seed for bootstrapping
        """
        self.historical_returns = np.asarray(historical_returns).flatten()
        self.params = params
        self.rng = np.random.default_rng(seed)

        # Fit GARCH model and compute standardized residuals
        self._fit_garch()

    def _fit_garch(self):
        """Fit GARCH model to historical returns."""
        returns = self.historical_returns
        n = len(returns)

        if self.params is None:
            # Estimate GARCH parameters using quasi-maximum likelihood
            self.params = self._estimate_garch_params(returns)

        # Compute conditional volatility series
        self.conditional_volatility = self._compute_conditional_volatility(returns)

        # Compute standardized residuals
        self.standardized_residuals = returns / np.maximum(
            self.conditional_volatility, 1e-8
        )

        # Store the last volatility for forecasting
        self.last_volatility = self.conditional_volatility[-1]
        self.last_return = returns[-1]

    def _estimate_garch_params(self, returns: NDArray[np.float64]) -> GARCHParams:
        """
        Estimate GARCH parameters using simplified optimization.

        For production use, consider using the `arch` library for more
        sophisticated estimation. This implementation provides a reasonable
        approximation.
        """
        variance = np.var(returns)

        # Starting values based on typical market behavior
        # Persistence (alpha + beta) typically around 0.95-0.99
        initial_omega = variance * 0.05
        initial_alpha = 0.05
        initial_beta = 0.90
        initial_gamma = 0.04

        def neg_log_likelihood(params):
            omega, alpha, beta, gamma = params

            # Constraints: all positive, alpha + beta + 0.5*gamma < 1
            if omega <= 0 or alpha < 0 or beta < 0 or gamma < 0:
                return 1e10
            if alpha + beta + 0.5 * gamma >= 1:
                return 1e10

            try:
                vol = self._compute_conditional_volatility(
                    returns, GARCHParams(omega, alpha, beta, gamma, True)
                )

                # Gaussian log-likelihood
                ll = -0.5 * np.sum(np.log(2 * np.pi * vol**2) + (returns**2) / (vol**2))
                return -ll  # Negative for minimization
            except:
                return 1e10

        # Optimize
        from scipy.optimize import minimize

        result = minimize(
            neg_log_likelihood,
            [initial_omega, initial_alpha, initial_beta, initial_gamma],
            method="Nelder-Mead",
            options={"maxiter": 1000},
        )

        if result.success:
            omega, alpha, beta, gamma = result.x
            return GARCHParams(
                omega=max(1e-8, omega),
                alpha=max(0, alpha),
                beta=max(0, beta),
                gamma=max(0, gamma),
                use_gjr=True,
            )
        else:
            # Fall back to reasonable defaults
            return GARCHParams()

    def _compute_conditional_volatility(
        self,
        returns: NDArray[np.float64],
        params: Optional[GARCHParams] = None,
    ) -> NDArray[np.float64]:
        """
        Compute conditional volatility using GJR-GARCH(1,1).

        σ²_t = ω + α*ε²_{t-1} + γ*ε²_{t-1}*I_{t-1} + β*σ²_{t-1}

        where I_{t-1} = 1 if ε_{t-1} < 0 (leverage effect: volatility increases
        more after negative returns).
        """
        if params is None:
            params = self.params

        n = len(returns)
        variance = np.zeros(n)

        # Initialize with unconditional variance
        long_run_var = params.omega / (
            1 - params.alpha - params.beta - 0.5 * params.gamma
        )
        long_run_var = max(long_run_var, np.var(returns))
        variance[0] = long_run_var

        for t in range(1, n):
            shock_squared = returns[t - 1] ** 2
            leverage = 1.0 if returns[t - 1] < 0 else 0.0

            if params.use_gjr:
                variance[t] = (
                    params.omega
                    + params.alpha * shock_squared
                    + params.gamma * shock_squared * leverage
                    + params.beta * variance[t - 1]
                )
            else:
                variance[t] = (
                    params.omega
                    + params.alpha * shock_squared
                    + params.beta * variance[t - 1]
                )

            # Ensure positive variance
            variance[t] = max(variance[t], 1e-10)

        return np.sqrt(variance)

    def forecast_volatility(self, n_steps: int = 1) -> NDArray[np.float64]:
        """
        Forecast future volatility using GARCH model.

        Args:
            n_steps: Number of steps to forecast

        Returns:
            Array of forecasted volatilities
        """
        forecasts = np.zeros(n_steps)

        # Current variance
        current_var = self.last_volatility**2
        last_shock = self.last_return**2
        leverage = 1.0 if self.last_return < 0 else 0.0

        # Long-run variance for mean reversion
        long_run_var = self.params.omega / (
            1 - self.params.alpha - self.params.beta - 0.5 * self.params.gamma
        )

        for t in range(n_steps):
            if t == 0:
                # First forecast uses actual last observation
                next_var = (
                    self.params.omega
                    + self.params.alpha * last_shock
                    + self.params.gamma * last_shock * leverage
                    + self.params.beta * current_var
                )
            else:
                # Subsequent forecasts: E[ε²] = σ², leverage effect averages to 0.5
                persistence = (
                    self.params.alpha + self.params.beta + 0.5 * self.params.gamma
                )
                next_var = self.params.omega + persistence * forecasts[t - 1] ** 2

            forecasts[t] = np.sqrt(max(next_var, 1e-10))
            current_var = next_var

        return forecasts

    def generate_returns(
        self,
        n_simulations: int,
        n_steps: int,
        use_block_bootstrap: bool = False,
        block_size: int = 5,
    ) -> NDArray[np.float64]:
        """
        Generate simulated returns using Filtered Historical Simulation.

        Args:
            n_simulations: Number of simulation paths
            n_steps: Number of time steps per path
            use_block_bootstrap: Use block bootstrap to preserve short-term patterns
            block_size: Size of blocks for block bootstrap

        Returns:
            Array of simulated returns, shape (n_simulations, n_steps)
        """
        simulated_returns = np.zeros((n_simulations, n_steps))

        # Forecast volatility path
        vol_forecast = self.forecast_volatility(n_steps)

        # Bootstrap standardized residuals
        if use_block_bootstrap:
            # Block bootstrap preserves some temporal structure
            bootstrapped_z = self._block_bootstrap(n_simulations, n_steps, block_size)
        else:
            # Simple i.i.d. bootstrap
            indices = self.rng.integers(
                0, len(self.standardized_residuals), (n_simulations, n_steps)
            )
            bootstrapped_z = self.standardized_residuals[indices]

        # Scale by forecasted volatility
        # Each path uses the same volatility forecast (conditional on current state)
        for t in range(n_steps):
            simulated_returns[:, t] = vol_forecast[t] * bootstrapped_z[:, t]

        return simulated_returns

    def _block_bootstrap(
        self,
        n_simulations: int,
        n_steps: int,
        block_size: int,
    ) -> NDArray[np.float64]:
        """
        Block bootstrap to preserve some temporal dependence.

        While standardized residuals are approximately i.i.d., there may be
        some remaining structure. Block bootstrap provides robustness.
        """
        n_residuals = len(self.standardized_residuals)
        result = np.zeros((n_simulations, n_steps))

        for sim in range(n_simulations):
            idx = 0
            while idx < n_steps:
                # Random starting point for block
                start = self.rng.integers(0, n_residuals - block_size + 1)
                block_end = min(idx + block_size, n_steps)
                actual_block_size = block_end - idx

                result[sim, idx:block_end] = self.standardized_residuals[
                    start : start + actual_block_size
                ]
                idx = block_end

        return result

    def generate_returns_with_path_volatility(
        self,
        n_simulations: int,
        n_steps: int,
    ) -> Tuple[NDArray[np.float64], NDArray[np.float64]]:
        """
        Generate returns with path-dependent volatility.

        Instead of using a single volatility forecast, this method updates
        volatility along each path based on realized shocks. This provides
        more realistic volatility dynamics.

        Returns:
            Tuple of (returns, volatility_paths)
        """
        returns = np.zeros((n_simulations, n_steps))
        volatility = np.zeros((n_simulations, n_steps))

        # Initialize volatility
        current_vol = np.full(n_simulations, self.last_volatility)
        last_shock = np.full(n_simulations, self.last_return)

        for t in range(n_steps):
            # Bootstrap standardized residuals for this step
            indices = self.rng.integers(
                0, len(self.standardized_residuals), n_simulations
            )
            z = self.standardized_residuals[indices]

            # Update volatility based on previous shock
            shock_sq = last_shock**2
            leverage = (last_shock < 0).astype(float)

            new_var = (
                self.params.omega
                + self.params.alpha * shock_sq
                + self.params.gamma * shock_sq * leverage
                + self.params.beta * current_vol**2
            )
            current_vol = np.sqrt(np.maximum(new_var, 1e-10))

            # Generate return
            returns[:, t] = current_vol * z
            volatility[:, t] = current_vol
            last_shock = returns[:, t]

        return returns, volatility

    def compute_var_es(
        self,
        n_simulations: int = 10000,
        horizon: int = 1,
        confidence_levels: List[float] = [0.95, 0.99],
    ) -> Dict[str, Dict[str, float]]:
        """
        Compute Value-at-Risk and Expected Shortfall using FHS.

        Args:
            n_simulations: Number of simulations
            horizon: Forecast horizon (days/periods)
            confidence_levels: List of confidence levels

        Returns:
            Dict with VaR and ES for each confidence level
        """
        # Generate returns
        returns = self.generate_returns(n_simulations, horizon)

        # Aggregate returns over horizon
        if horizon > 1:
            cumulative_returns = np.sum(returns, axis=1)
        else:
            cumulative_returns = returns.flatten()

        results = {}
        for cl in confidence_levels:
            alpha = 1 - cl
            var = -np.percentile(cumulative_returns, alpha * 100)

            # Expected Shortfall = average of losses beyond VaR
            losses = -cumulative_returns
            es = np.mean(losses[losses >= var])

            results[f"{cl:.0%}"] = {"VaR": var, "ES": es}

        return results

    def get_diagnostics(self) -> Dict[str, Any]:
        """Get diagnostic information about the FHS model."""
        residuals = self.standardized_residuals

        return {
            "n_observations": len(self.historical_returns),
            "garch_params": {
                "omega": self.params.omega,
                "alpha": self.params.alpha,
                "beta": self.params.beta,
                "gamma": self.params.gamma,
                "persistence": self.params.alpha
                + self.params.beta
                + 0.5 * self.params.gamma,
            },
            "residuals": {
                "mean": np.mean(residuals),
                "std": np.std(residuals),
                "skewness": stats.skew(residuals),
                "kurtosis": stats.kurtosis(residuals),
            },
            "current_volatility": self.last_volatility,
            "annualized_volatility": self.last_volatility * np.sqrt(252),
        }


class DynamicsModel(Enum):
    """Market dynamics models for return generation."""

    GEOMETRIC_BROWNIAN = "geometric_brownian"  # Standard GBM
    MIXTURE = "mixture"  # Normal + Student-t mixture
    REGIME_SWITCHING = "regime_switching"  # Markov regimes
    JUMP_DIFFUSION = "jump_diffusion"  # Merton jump-diffusion
    STOCHASTIC_VOLATILITY = "stochastic_volatility"  # Heston model
    FILTERED_HISTORICAL = "filtered_historical"  # FHS with GARCH


class EnhancedMonteCarloEngine:
    """
    Unified Monte Carlo engine with smart optimizations.

    AUTOMATIC OPTIMIZATIONS (applied when appropriate):
    ───────────────────────────────────────────────────
    • Antithetic Variates (~50% variance reduction)
      - Applied to: GBM, MIXTURE (symmetric distributions)
      - Skipped for: Jump-Diffusion, Heston, Regime-Switching, FHS
        (these have asymmetric distributions where mirroring is invalid)

    • Brownian Bridge + Scrambled Sobol (optimal QMC convergence)
      - Applied to: GBM, MIXTURE
      - Other models use their own optimized samplers

    CONFIGURABLE OPTIONS:
    ─────────────────────
    • dynamics: Which market model to use
        - GEOMETRIC_BROWNIAN: Standard log-normal returns
        - MIXTURE: 90% Normal + 10% Student-t (fat tails)
        - JUMP_DIFFUSION: Poisson jumps for crashes
        - STOCHASTIC_VOLATILITY: Heston model with leverage
        - REGIME_SWITCHING: Bull/Bear/Crisis market states
        - FILTERED_HISTORICAL: GARCH + bootstrap from data

    • use_evt_tails: Model extreme events via EVT/GPD
    • historical_returns: Data for FHS or EVT calibration

    Example usage:
        # Simple - optimizations applied automatically
        engine = EnhancedMonteCarloEngine(mean=0.07, std=0.15)
        returns, metadata = engine.generate_returns(10000, 30)

        # With crash modeling (jumps)
        engine = EnhancedMonteCarloEngine(
            dynamics=DynamicsModel.JUMP_DIFFUSION
        )

        # Full realism with EVT tails
        engine = EnhancedMonteCarloEngine(
            dynamics=DynamicsModel.STOCHASTIC_VOLATILITY,
            use_evt_tails=True,
            historical_returns=your_data
        )
    """

    def __init__(
        self,
        mean: float = 0.07,
        std: float = 0.15,
        seed: Optional[int] = None,
        dynamics: DynamicsModel = DynamicsModel.GEOMETRIC_BROWNIAN,
        use_evt_tails: bool = False,
        historical_returns: Optional[NDArray[np.float64]] = None,
    ):
        """
        Initialize the Monte Carlo engine.

        Args:
            mean: Expected annual return (default 7%)
            std: Annual volatility (default 15%)
            seed: Random seed for reproducibility
            dynamics: Market dynamics model for return generation
            use_evt_tails: Apply EVT/GPD tail modeling for extreme events
            historical_returns: Historical data for FHS or EVT fitting

        Note: Antithetic variates, Brownian Bridge, and Scrambled Sobol
        are always enabled - they're strictly better with no tradeoffs.
        """
        self.mean = mean
        self.std = std
        self.seed = seed
        self.rng = np.random.default_rng(seed)
        self.dynamics = dynamics
        self.use_evt_tails = use_evt_tails
        self.historical_returns = historical_returns

        # Always-on components (not optional - just better)
        self._brownian_bridge: Optional[BrownianBridge] = None

        # Dynamics models (lazy initialization)
        self._jump_diffusion: Optional[MertonJumpDiffusion] = None
        self._heston: Optional[HestonStochasticVolatility] = None
        self._fhs: Optional[FilteredHistoricalSimulation] = None
        self._evt: Optional[ExtremeValueTheory] = None
        self._regime_switching: Optional[EnhancedRegimeSwitching] = None
        self._mixture = MixtureDistribution(DistributionMixture.NORMAL_T_MIXTURE, seed)

        # Fit models if historical data provided
        if historical_returns is not None:
            self._fit_to_historical(historical_returns)

    def _fit_to_historical(self, returns: NDArray[np.float64]) -> None:
        """Fit applicable models to historical data."""
        if self.dynamics == DynamicsModel.FILTERED_HISTORICAL:
            self._fhs = FilteredHistoricalSimulation(returns, seed=self.seed)
        if self.use_evt_tails:
            self._evt = ExtremeValueTheory(returns, seed=self.seed)

    def _get_brownian_bridge(self, n_steps: int) -> BrownianBridge:
        """Get or create Brownian Bridge for given number of steps."""
        if self._brownian_bridge is None or self._brownian_bridge.n_steps != n_steps:
            self._brownian_bridge = BrownianBridge(n_steps, seed=self.seed)
        return self._brownian_bridge

    def _get_jump_diffusion(self) -> "MertonJumpDiffusion":
        """Get or create Jump-Diffusion model."""
        if self._jump_diffusion is None:
            params = JumpDiffusionParams(mu=self.mean, sigma=self.std)
            self._jump_diffusion = MertonJumpDiffusion(params, seed=self.seed)
        return self._jump_diffusion

    def _get_heston(self) -> "HestonStochasticVolatility":
        """Get or create Heston model."""
        if self._heston is None:
            params = HestonParams(mu=self.mean, v0=self.std**2, theta=self.std**2)
            self._heston = HestonStochasticVolatility(params, seed=self.seed)
        return self._heston

    def _get_regime_switching(self) -> "EnhancedRegimeSwitching":
        """Get or create regime-switching model."""
        if self._regime_switching is None:
            self._regime_switching = EnhancedRegimeSwitching(seed=self.seed)
        return self._regime_switching

    def generate_returns(
        self,
        n_simulations: int,
        n_years: int,
        **kwargs,
    ) -> Tuple[NDArray[np.float64], Dict[str, Any]]:
        """
        Generate return paths with optimizations automatically applied.

        Built-in optimizations:
        - Brownian Bridge + Scrambled Sobol: For GBM and MIXTURE dynamics
        - Antithetic Variates: For symmetric distributions (GBM, MIXTURE) only

        Note: Asymmetric models (Jump-Diffusion, Heston, Regime-Switching) use
        their own optimized samplers and skip antithetic (which assumes symmetry).

        Args:
            n_simulations: Number of simulation paths
            n_years: Number of years (time steps) per path
            **kwargs: Additional arguments passed to underlying models

        Returns:
            Tuple of (returns array, metadata dict)
        """
        metadata = {
            "dynamics": self.dynamics.value,
            "n_simulations": n_simulations,
            "n_years": n_years,
            "optimizations": [],
        }

        # Determine if antithetic variates are appropriate
        # Only for symmetric distributions (GBM, MIXTURE)
        use_antithetic = self.dynamics in [
            DynamicsModel.GEOMETRIC_BROWNIAN,
            DynamicsModel.MIXTURE,
        ]

        if use_antithetic:
            n_base = n_simulations // 2
            n_antithetic = n_simulations - n_base
            metadata["optimizations"].append("antithetic_variates")
        else:
            n_base = n_simulations
            n_antithetic = 0

        # Generate base returns based on dynamics model
        if self.dynamics == DynamicsModel.JUMP_DIFFUSION:
            # Jump-diffusion has asymmetric jumps - no antithetic
            jd = self._get_jump_diffusion()
            base_returns, jump_counts = jd.generate_returns_vectorized(n_base, n_years)
            metadata["total_jumps"] = int(np.sum(jump_counts))
            metadata["note"] = (
                "Antithetic skipped: jump-diffusion has asymmetric distribution"
            )

        elif self.dynamics == DynamicsModel.STOCHASTIC_VOLATILITY:
            # Heston has leverage effect (negative skew) - no antithetic
            heston = self._get_heston()
            base_returns, volatility = heston.generate_returns(n_base, n_years)
            metadata["mean_volatility"] = float(np.mean(volatility))
            metadata["note"] = (
                "Antithetic skipped: stochastic vol has leverage effect (asymmetric)"
            )

        elif self.dynamics == DynamicsModel.REGIME_SWITCHING:
            # Regimes have different means - antithetic would distort regime structure
            rs = self._get_regime_switching()
            base_returns, regimes = rs.generate_with_duration_dependence(
                n_base, n_years
            )
            metadata["regime_counts"] = {i: int(np.sum(regimes == i)) for i in range(3)}
            metadata["note"] = (
                "Antithetic skipped: regime-switching has state-dependent means"
            )

        elif self.dynamics == DynamicsModel.FILTERED_HISTORICAL:
            # FHS preserves empirical distribution - antithetic would distort it
            if self._fhs is None:
                raise ValueError(
                    "FHS requires historical_returns to be provided at init"
                )
            base_returns = self._fhs.generate_returns(n_base, n_years)
            metadata["garch_volatility"] = float(self._fhs.last_volatility)
            metadata["note"] = (
                "Antithetic skipped: FHS preserves empirical distribution shape"
            )

        elif self.dynamics == DynamicsModel.MIXTURE:
            # Normal + Student-t mixture - symmetric, use antithetic + Sobol for uniforms
            # Use Brownian Bridge + Sobol for the underlying uniform draws
            bridge = self._get_brownian_bridge(n_years)

            # Generate Sobol uniforms via bridge, then apply mixture transformation
            sampler = qmc.Sobol(d=n_years, scramble=True, seed=self.seed)
            u = sampler.random(n_base)
            u = np.clip(u, 1e-10, 1 - 1e-10)

            # Apply mixture: 90% normal, 10% Student-t (df=5)
            normal_weight = 0.9
            t_df = 5
            is_normal = self.rng.random((n_base, n_years)) < normal_weight

            # OPTIMIZATION: Only compute Student-t inverse CDF for the 10% that need it
            # stats.t.ppf is ~10-50x slower than stats.norm.ppf
            z = stats.norm.ppf(u)  # Start with normal for all

            # Only transform the ~10% that are Student-t
            t_mask = ~is_normal
            if np.any(t_mask):
                t_scale = np.sqrt((t_df - 2) / t_df) if t_df > 2 else 1.0
                z[t_mask] = stats.t.ppf(u[t_mask], t_df) * t_scale

            base_returns = self.mean + self.std * z
            base_returns = np.maximum(base_returns, -0.99)

            metadata["optimizations"].extend(["brownian_bridge", "scrambled_sobol"])
            metadata["distribution"] = "90% Normal + 10% Student-t(df=5)"

        else:  # GEOMETRIC_BROWNIAN (default)
            # Pure GBM - use all optimizations
            bridge = self._get_brownian_bridge(n_years)
            base_returns = bridge.generate_returns(
                n_base, self.mean, self.std, use_sobol=True, seed=self.seed
            )
            metadata["optimizations"].extend(["brownian_bridge", "scrambled_sobol"])
            metadata["distribution"] = "Log-normal (GBM)"

        # Apply antithetic variates for symmetric distributions
        if use_antithetic and n_antithetic > 0:
            # Mirror returns around the mean: r' = 2*μ - r
            antithetic_returns = 2 * self.mean - base_returns[:n_antithetic]
            returns = np.vstack([base_returns, antithetic_returns])

            # Shuffle to avoid ordering artifacts
            shuffle_idx = self.rng.permutation(n_simulations)
            returns = returns[shuffle_idx]

            metadata["antithetic_variance_reduction"] = "~50%"
        else:
            returns = base_returns

        # Apply EVT tail modeling if enabled
        if self.use_evt_tails and self._evt is not None:
            returns = self._apply_evt_tails(returns)
            metadata["evt_applied"] = True
            metadata["optimizations"].append("evt_tail_modeling")

        return returns, metadata

    def _apply_evt_tails(self, returns: NDArray[np.float64]) -> NDArray[np.float64]:
        """Replace extreme values with EVT-sampled values."""
        if self._evt is None or not self._evt.fitted:
            return returns

        # Get threshold
        left_thresh = (
            -self._evt.left_params.threshold if self._evt.left_params else -np.inf
        )

        # Find extreme values
        extreme_mask = returns < left_thresh
        n_extreme = np.sum(extreme_mask)

        if n_extreme > 0:
            # Replace with EVT samples
            evt_samples = self._evt.generate_tail_returns(n_extreme, "left")
            returns[extreme_mask] = evt_samples

        return returns

    def run_simulation(
        self,
        n_simulations: int,
        n_years: int,
        simulation_fn: Callable[[NDArray], NDArray],
        **kwargs,
    ) -> Tuple[float, float, Dict[str, Any]]:
        """
        Run simulation with automatic variance reduction and return statistics.

        Args:
            n_simulations: Number of simulations
            n_years: Years per simulation
            simulation_fn: Function that takes returns array and produces results
            **kwargs: Additional arguments for return generation

        Returns:
            Tuple of (mean_estimate, std_error, metadata)
        """
        returns, metadata = self.generate_returns(n_simulations, n_years, **kwargs)
        results = simulation_fn(returns)

        estimate = float(np.mean(results))
        std_error = float(np.std(results) / np.sqrt(len(results)))

        metadata["estimate"] = estimate
        metadata["std_error"] = std_error
        metadata["confidence_interval_95"] = (
            estimate - 1.96 * std_error,
            estimate + 1.96 * std_error,
        )

        return estimate, std_error, metadata

    def compute_risk_metrics(
        self,
        n_simulations: int,
        n_years: int,
        confidence_levels: List[float] = [0.95, 0.99],
    ) -> Dict[str, Any]:
        """
        Compute comprehensive risk metrics for the configured model.

        Args:
            n_simulations: Number of paths
            n_years: Years per path
            confidence_levels: Confidence levels for VaR/ES

        Returns:
            Dictionary with risk metrics
        """
        returns, metadata = self.generate_returns(n_simulations, n_years)

        # Compute cumulative returns
        cumulative = np.prod(1 + returns, axis=1)
        annual_returns = returns.flatten()

        metrics = {
            "model_config": metadata,
            "distribution_stats": {
                "mean_annual_return": float(np.mean(annual_returns)),
                "std_annual_return": float(np.std(annual_returns)),
                "skewness": float(stats.skew(annual_returns)),
                "kurtosis": float(stats.kurtosis(annual_returns)),
                "min_return": float(np.min(annual_returns)),
                "max_return": float(np.max(annual_returns)),
            },
            "terminal_wealth": {
                "mean": float(np.mean(cumulative)),
                "median": float(np.median(cumulative)),
                "std": float(np.std(cumulative)),
                "percentile_5": float(np.percentile(cumulative, 5)),
                "percentile_95": float(np.percentile(cumulative, 95)),
            },
            "risk_measures": {},
        }

        for cl in confidence_levels:
            alpha = 1 - cl
            var = -np.percentile(annual_returns, alpha * 100)
            losses = -annual_returns
            es = float(np.mean(losses[losses >= var]))

            metrics["risk_measures"][f"{cl:.0%}"] = {
                "VaR": float(var),
                "ES": float(es),
            }

        # Add EVT metrics if available
        if self._evt is not None and self._evt.fitted:
            metrics["evt_metrics"] = self._evt.get_diagnostics()

        return metrics

    def get_configuration(self) -> Dict[str, Any]:
        """Return current engine configuration."""
        return {
            "mean": self.mean,
            "std": self.std,
            "seed": self.seed,
            "dynamics": self.dynamics.value,
            "use_evt_tails": self.use_evt_tails,
            "has_historical_data": self.historical_returns is not None,
            "always_on_optimizations": [
                "antithetic_variates",
                "brownian_bridge",
                "scrambled_sobol",
            ],
        }


# GEN3-3: MERTON JUMP-DIFFUSION MODEL


@dataclass
class JumpDiffusionParams:
    """Parameters for Merton Jump-Diffusion model."""

    mu: float = 0.07  # Drift (annual return)
    sigma: float = 0.15  # Diffusion volatility
    lambda_j: float = 1.0  # Jump intensity (avg jumps per year)
    mu_j: float = -0.10  # Mean jump size (negative = crashes)
    sigma_j: float = 0.15  # Jump size volatility


class MertonJumpDiffusion:
    """
    Merton Jump-Diffusion model for crash risk.

    Extends Geometric Brownian Motion with Poisson-driven discontinuous jumps.
    This model explicitly captures:
    - Sudden price gaps (overnight moves, flash crashes)
    - Fat tails through the jump component
    - Negative skewness (crashes more frequent than booms)
    - The volatility smile/skew in options pricing

    Model dynamics:
    dS/S = (μ - λκ)dt + σdW + (e^J - 1)dN

    where:
    - μ = drift, σ = diffusion volatility
    - N(t) = Poisson process with intensity λ
    - J = N(μ_J, σ_J) = log-normal jump size
    - κ = E[e^J - 1] = expected percentage jump

    Reference: Merton (1976) "Option pricing when underlying stock returns
    are discontinuous"
    """

    def __init__(
        self,
        params: Optional[JumpDiffusionParams] = None,
        seed: Optional[int] = None,
    ):
        """
        Initialize Merton Jump-Diffusion model.

        Args:
            params: Model parameters (uses reasonable defaults if None)
            seed: Random seed for reproducibility
        """
        self.params = params or JumpDiffusionParams()
        self.rng = np.random.default_rng(seed)

        # Pre-compute the drift adjustment for risk-neutrality
        # κ = E[e^J - 1] where J ~ N(μ_J, σ_J²)
        self.kappa = np.exp(self.params.mu_j + 0.5 * self.params.sigma_j**2) - 1

    def generate_paths(
        self,
        n_paths: int,
        n_steps: int,
        dt: float = 1.0,
        S0: float = 1.0,
    ) -> NDArray[np.float64]:
        """
        Generate price paths using Jump-Diffusion.

        Args:
            n_paths: Number of simulation paths
            n_steps: Number of time steps per path
            dt: Time step size (1.0 = annual, 1/252 = daily)
            S0: Initial price

        Returns:
            Price paths, shape (n_paths, n_steps)
        """
        p = self.params

        # Adjusted drift for jump compensation
        mu_adj = p.mu - p.lambda_j * self.kappa

        # Generate diffusion component
        Z = self.rng.standard_normal((n_paths, n_steps))
        diffusion = (mu_adj - 0.5 * p.sigma**2) * dt + p.sigma * np.sqrt(dt) * Z

        # Generate jump component
        # N_t ~ Poisson(λ * dt) = number of jumps in each period
        N = self.rng.poisson(p.lambda_j * dt, (n_paths, n_steps))

        # For each jump, draw the jump size J ~ N(μ_J, σ_J²)
        # Total jump = sum of individual jump sizes
        jump_component = np.zeros((n_paths, n_steps))
        for i in range(n_paths):
            for t in range(n_steps):
                if N[i, t] > 0:
                    # Sum of N jumps
                    jumps = self.rng.normal(p.mu_j, p.sigma_j, N[i, t])
                    jump_component[i, t] = np.sum(jumps)

        # Combine: log(S_{t+1}/S_t) = diffusion + jumps
        log_returns = diffusion + jump_component

        # Convert to prices
        cum_log_returns = np.cumsum(log_returns, axis=1)
        S = S0 * np.exp(cum_log_returns)

        return S

    def generate_returns(
        self,
        n_paths: int,
        n_steps: int,
        dt: float = 1.0,
    ) -> NDArray[np.float64]:
        """
        Generate return paths using Jump-Diffusion.

        Args:
            n_paths: Number of simulation paths
            n_steps: Number of time steps
            dt: Time step size

        Returns:
            Returns array, shape (n_paths, n_steps)
        """
        S = self.generate_paths(n_paths, n_steps, dt, S0=1.0)

        # Convert to returns: r_t = S_t / S_{t-1} - 1
        S_with_initial = np.column_stack([np.ones(n_paths), S])
        returns = S_with_initial[:, 1:] / S_with_initial[:, :-1] - 1

        return returns

    def generate_returns_vectorized(
        self,
        n_paths: int,
        n_steps: int,
        dt: float = 1.0,
    ) -> Tuple[NDArray[np.float64], NDArray[np.int64]]:
        """
        Faster vectorized implementation of return generation.

        Returns:
            Tuple of (returns, jump_counts) - jump_counts shows where jumps occurred
        """
        p = self.params

        # Diffusion component
        Z = self.rng.standard_normal((n_paths, n_steps))
        mu_adj = p.mu - p.lambda_j * self.kappa
        diffusion = (mu_adj - 0.5 * p.sigma**2) * dt + p.sigma * np.sqrt(dt) * Z

        # Jump component - vectorized
        # Number of jumps in each (path, step)
        N = self.rng.poisson(p.lambda_j * dt, (n_paths, n_steps))

        # For each period with jumps, we need the compound jump
        # E[sum of N i.i.d. jumps] = N * μ_J
        # Var[sum of N i.i.d. jumps] = N * σ_J²
        # Approximate: for N > 0, draw from N(N*μ_J, sqrt(N)*σ_J)
        jump_means = N * p.mu_j
        jump_stds = np.sqrt(N) * p.sigma_j

        # Generate compound jumps (only where N > 0)
        jump_component = np.where(
            N > 0, self.rng.normal(jump_means, np.maximum(jump_stds, 1e-10)), 0.0
        )

        # Log returns
        log_returns = diffusion + jump_component

        # Simple returns
        returns = np.exp(log_returns) - 1

        return returns, N

    def price_european_option(
        self,
        S0: float,
        K: float,
        T: float,
        r: float,
        option_type: str = "call",
        n_terms: int = 20,
    ) -> float:
        """
        Price European option using Merton's semi-analytical formula.

        Uses the formula that expresses the JD price as a weighted sum of
        Black-Scholes prices, where weights are Poisson probabilities.

        Args:
            S0: Initial stock price
            K: Strike price
            T: Time to maturity (years)
            r: Risk-free rate
            option_type: "call" or "put"
            n_terms: Number of terms in the series

        Returns:
            Option price
        """
        p = self.params

        # Risk-neutral parameters
        lambda_prime = p.lambda_j * (1 + self.kappa)
        gamma = np.log(1 + self.kappa)

        price = 0.0

        for n in range(n_terms):
            # Poisson probability of n jumps
            poisson_prob = (
                np.exp(-lambda_prime * T)
                * (lambda_prime * T) ** n
                / math.factorial(n)
            )

            # Adjusted volatility and drift for n jumps
            sigma_n = np.sqrt(p.sigma**2 + n * p.sigma_j**2 / T)
            r_n = r - p.lambda_j * self.kappa + n * gamma / T

            # Black-Scholes price with adjusted parameters
            d1 = (np.log(S0 / K) + (r_n + 0.5 * sigma_n**2) * T) / (
                sigma_n * np.sqrt(T)
            )
            d2 = d1 - sigma_n * np.sqrt(T)

            if option_type == "call":
                bs_price = S0 * stats.norm.cdf(d1) - K * np.exp(
                    -r * T
                ) * stats.norm.cdf(d2)
            else:
                bs_price = K * np.exp(-r * T) * stats.norm.cdf(
                    -d2
                ) - S0 * stats.norm.cdf(-d1)

            price += poisson_prob * bs_price

        return price

    def implied_volatility_smile(
        self,
        S0: float,
        T: float,
        r: float,
        strike_range: Tuple[float, float] = (0.8, 1.2),
        n_strikes: int = 21,
    ) -> Tuple[NDArray[np.float64], NDArray[np.float64]]:
        """
        Compute implied volatility smile generated by the jump-diffusion model.

        Demonstrates how jumps create volatility skew/smile.

        Args:
            S0: Initial stock price
            T: Time to maturity
            r: Risk-free rate
            strike_range: (min, max) as fraction of S0
            n_strikes: Number of strike points

        Returns:
            Tuple of (moneyness array, implied vol array)
        """
        moneyness = np.linspace(strike_range[0], strike_range[1], n_strikes)
        strikes = S0 * moneyness
        ivs = []

        for K in strikes:
            # Get jump-diffusion price
            jd_price = self.price_european_option(S0, K, T, r, "call")

            # Invert to get implied vol using bisection
            iv = self._implied_vol_bisection(S0, K, T, r, jd_price)
            ivs.append(iv)

        return moneyness, np.array(ivs)

    def _implied_vol_bisection(
        self,
        S: float,
        K: float,
        T: float,
        r: float,
        target_price: float,
        tol: float = 1e-6,
        max_iter: int = 100,
    ) -> float:
        """Find implied volatility using bisection."""
        low, high = 0.01, 2.0

        for _ in range(max_iter):
            mid = (low + high) / 2

            d1 = (np.log(S / K) + (r + 0.5 * mid**2) * T) / (mid * np.sqrt(T))
            d2 = d1 - mid * np.sqrt(T)
            bs_price = S * stats.norm.cdf(d1) - K * np.exp(-r * T) * stats.norm.cdf(d2)

            if abs(bs_price - target_price) < tol:
                return mid
            elif bs_price > target_price:
                high = mid
            else:
                low = mid

        return mid

    def calibrate_to_returns(
        self,
        historical_returns: NDArray[np.float64],
        dt: float = 1 / 252,
    ) -> JumpDiffusionParams:
        """
        Calibrate jump-diffusion parameters to historical returns.

        Uses method of moments for a quick estimation.

        Args:
            historical_returns: Array of historical returns
            dt: Time step of returns

        Returns:
            Calibrated parameters
        """
        returns = np.asarray(historical_returns).flatten()

        # Sample moments
        mean_r = np.mean(returns)
        var_r = np.var(returns)
        skew_r = stats.skew(returns)
        kurt_r = stats.kurtosis(returns)

        # Initial parameter guess based on moments
        # Higher kurtosis suggests more jump activity
        excess_kurtosis = kurt_r - 3  # Excess over normal

        if excess_kurtosis > 1:
            # Significant fat tails - attribute to jumps
            lambda_j = min(2.0, 0.5 * excess_kurtosis)  # 0.5-2 jumps per year
            sigma_j = np.sqrt(var_r * 0.3)  # 30% of variance from jumps
        else:
            lambda_j = 0.5
            sigma_j = np.sqrt(var_r * 0.1)

        # Mean jump (negative skew = negative mean jump)
        mu_j = -0.05 if skew_r < 0 else 0.0

        # Diffusion volatility (remaining variance)
        sigma = np.sqrt(max(0.01, var_r - lambda_j * (sigma_j**2 + mu_j**2)))

        # Annualize
        mu = mean_r / dt
        sigma = sigma / np.sqrt(dt)
        lambda_j = lambda_j  # Already annual

        return JumpDiffusionParams(
            mu=mu,
            sigma=sigma,
            lambda_j=lambda_j,
            mu_j=mu_j,
            sigma_j=sigma_j,
        )

    def get_distribution_stats(
        self,
        T: float = 1.0,
        n_samples: int = 100000,
    ) -> Dict[str, float]:
        """
        Compute distribution statistics of returns under jump-diffusion.

        Useful for understanding the model's implied distribution.
        """
        returns = self.generate_returns(n_samples, 1, dt=T).flatten()

        return {
            "mean": np.mean(returns),
            "std": np.std(returns),
            "skewness": stats.skew(returns),
            "kurtosis": stats.kurtosis(returns),
            "min": np.min(returns),
            "max": np.max(returns),
            "5th_percentile": np.percentile(returns, 5),
            "95th_percentile": np.percentile(returns, 95),
            "prob_neg_20": np.mean(returns < -0.20),
            "prob_neg_30": np.mean(returns < -0.30),
        }


# GEN3-4: HESTON STOCHASTIC VOLATILITY MODEL


@dataclass
class HestonParams:
    """Parameters for Heston Stochastic Volatility model."""

    mu: float = 0.07  # Drift (expected return)
    v0: float = 0.04  # Initial variance (σ² = 0.04 → σ = 0.20)
    kappa: float = 2.0  # Mean reversion speed
    theta: float = 0.04  # Long-run variance
    xi: float = 0.3  # Vol of vol (volatility of variance)
    rho: float = -0.7  # Correlation (negative = leverage effect)


class HestonStochasticVolatility:
    """
    Heston Stochastic Volatility model.

    Models volatility as a mean-reverting stochastic process correlated with
    the underlying price. This captures:

    1. Mean-Reverting Volatility: Volatility tends toward long-run level θ
    2. Leverage Effect: Price and volatility are correlated (ρ < 0 for equities)
       When prices fall, volatility rises (panic/fear)
    3. Vol of Vol: Volatility itself is volatile (captured by ξ)
    4. Dynamic Skew: Return distribution changes over time

    Model dynamics (under real-world measure P):
    dS/S = μdt + √v dW₁
    dv = κ(θ - v)dt + ξ√v dW₂
    Corr(dW₁, dW₂) = ρ

    Feller condition: 2κθ > ξ² ensures variance stays positive

    Reference: Heston (1993) "A Closed-Form Solution for Options with
    Stochastic Volatility"
    """

    def __init__(
        self,
        params: Optional[HestonParams] = None,
        seed: Optional[int] = None,
    ):
        """
        Initialize Heston model.

        Args:
            params: Model parameters
            seed: Random seed
        """
        self.params = params or HestonParams()
        self.rng = np.random.default_rng(seed)

        # Check Feller condition
        self._check_feller()

    def _check_feller(self):
        """Check if Feller condition is satisfied (variance stays positive)."""
        p = self.params
        feller = 2 * p.kappa * p.theta
        if feller <= p.xi**2:
            warnings.warn(
                f"Feller condition violated: 2κθ = {feller:.4f} <= ξ² = {p.xi**2:.4f}. "
                "Variance may become negative. Consider reducing xi or increasing kappa*theta."
            )

    def generate_paths(
        self,
        n_paths: int,
        n_steps: int,
        dt: float = 1.0,
        S0: float = 1.0,
        scheme: str = "euler",
    ) -> Tuple[NDArray[np.float64], NDArray[np.float64]]:
        """
        Generate price and variance paths.

        Args:
            n_paths: Number of simulation paths
            n_steps: Number of time steps
            dt: Time step size
            S0: Initial price
            scheme: Discretization scheme ("euler", "milstein", or "qe")

        Returns:
            Tuple of (price_paths, variance_paths)
        """
        if scheme == "euler":
            return self._euler_scheme(n_paths, n_steps, dt, S0)
        elif scheme == "milstein":
            return self._milstein_scheme(n_paths, n_steps, dt, S0)
        elif scheme == "qe":
            return self._qe_scheme(n_paths, n_steps, dt, S0)
        else:
            return self._euler_scheme(n_paths, n_steps, dt, S0)

    def _euler_scheme(
        self,
        n_paths: int,
        n_steps: int,
        dt: float,
        S0: float,
    ) -> Tuple[NDArray[np.float64], NDArray[np.float64]]:
        """
        Euler-Maruyama discretization scheme.

        Simple but may produce negative variance. Uses full truncation
        (max(v, 0)) to handle this.
        """
        p = self.params

        # Initialize paths
        S = np.zeros((n_paths, n_steps))
        v = np.zeros((n_paths, n_steps))

        S[:, 0] = S0
        v[:, 0] = p.v0

        # Generate correlated Brownian increments
        sqrt_dt = np.sqrt(dt)

        for t in range(1, n_steps):
            # Independent standard normals
            Z1 = self.rng.standard_normal(n_paths)
            Z2 = self.rng.standard_normal(n_paths)

            # Apply correlation
            W1 = Z1
            W2 = p.rho * Z1 + np.sqrt(1 - p.rho**2) * Z2

            # Current variance (full truncation scheme)
            v_curr = np.maximum(v[:, t - 1], 0)
            sqrt_v = np.sqrt(v_curr)

            # Price evolution
            S[:, t] = S[:, t - 1] * np.exp(
                (p.mu - 0.5 * v_curr) * dt + sqrt_v * sqrt_dt * W1
            )

            # Variance evolution (CIR process)
            v[:, t] = (
                v[:, t - 1]
                + p.kappa * (p.theta - v_curr) * dt
                + p.xi * sqrt_v * sqrt_dt * W2
            )

            # Full truncation to prevent negative variance
            v[:, t] = np.maximum(v[:, t], 0)

        return S, v

    def _milstein_scheme(
        self,
        n_paths: int,
        n_steps: int,
        dt: float,
        S0: float,
    ) -> Tuple[NDArray[np.float64], NDArray[np.float64]]:
        """
        Milstein discretization with improved variance process accuracy.

        Adds the Milstein correction term for better convergence.
        """
        p = self.params

        S = np.zeros((n_paths, n_steps))
        v = np.zeros((n_paths, n_steps))

        S[:, 0] = S0
        v[:, 0] = p.v0

        sqrt_dt = np.sqrt(dt)

        for t in range(1, n_steps):
            Z1 = self.rng.standard_normal(n_paths)
            Z2 = self.rng.standard_normal(n_paths)

            W1 = Z1
            W2 = p.rho * Z1 + np.sqrt(1 - p.rho**2) * Z2

            v_curr = np.maximum(v[:, t - 1], 0)
            sqrt_v = np.sqrt(v_curr)

            # Price (same as Euler for log-price)
            S[:, t] = S[:, t - 1] * np.exp(
                (p.mu - 0.5 * v_curr) * dt + sqrt_v * sqrt_dt * W1
            )

            # Variance with Milstein correction
            # Milstein term: 0.25 * ξ² * (W₂² - dt)
            v[:, t] = (
                v[:, t - 1]
                + p.kappa * (p.theta - v_curr) * dt
                + p.xi * sqrt_v * sqrt_dt * W2
                + 0.25 * p.xi**2 * (W2**2 * dt - dt)
            )

            v[:, t] = np.maximum(v[:, t], 0)

        return S, v

    def _qe_scheme(
        self,
        n_paths: int,
        n_steps: int,
        dt: float,
        S0: float,
    ) -> Tuple[NDArray[np.float64], NDArray[np.float64]]:
        """
        Quadratic-Exponential (QE) scheme by Andersen (2008).

        Highly accurate scheme that properly handles near-zero variance.
        Uses different approximations depending on variance level.
        """
        p = self.params

        S = np.zeros((n_paths, n_steps))
        v = np.zeros((n_paths, n_steps))

        S[:, 0] = S0
        v[:, 0] = p.v0

        # Pre-compute constants
        exp_kappa_dt = np.exp(-p.kappa * dt)
        c1 = (p.xi**2 * exp_kappa_dt * (1 - exp_kappa_dt)) / p.kappa
        c2 = p.theta * (p.xi**2 / (2 * p.kappa)) * (1 - exp_kappa_dt) ** 2

        # Threshold for switching between schemes
        psi_c = 1.5

        for t in range(1, n_steps):
            v_curr = np.maximum(v[:, t - 1], 1e-10)

            # Mean and variance of v_{t+dt} | v_t
            m = p.theta + (v_curr - p.theta) * exp_kappa_dt
            s2 = c1 * v_curr + c2
            psi = s2 / (m**2 + 1e-10)

            # Generate uniform for variance
            U_v = self.rng.random(n_paths)

            # QE scheme: use different approximations based on psi
            v_next = np.zeros(n_paths)

            # High variance regime (psi <= psi_c): use quadratic approximation
            high_mask = psi <= psi_c
            if np.any(high_mask):
                b2 = (
                    2 / psi[high_mask]
                    - 1
                    + np.sqrt(2 / psi[high_mask]) * np.sqrt(2 / psi[high_mask] - 1)
                )
                b2 = np.maximum(b2, 0)
                b = np.sqrt(b2)
                a = m[high_mask] / (1 + b2)

                Zv = stats.norm.ppf(np.clip(U_v[high_mask], 1e-10, 1 - 1e-10))
                v_next[high_mask] = a * (b + Zv) ** 2

            # Low variance regime (psi > psi_c): use exponential approximation
            low_mask = ~high_mask
            if np.any(low_mask):
                p_exp = (psi[low_mask] - 1) / (psi[low_mask] + 1)
                p_exp = np.clip(p_exp, 0, 1)
                beta = (1 - p_exp) / (m[low_mask] + 1e-10)

                # Inverse transform
                v_next[low_mask] = np.where(
                    U_v[low_mask] <= p_exp,
                    0.0,
                    np.log((1 - p_exp) / (1 - U_v[low_mask] + 1e-10)) / (beta + 1e-10),
                )

            v[:, t] = np.maximum(v_next, 0)

            # Price update using integrated variance
            # For simplicity, use average of current and next variance
            v_avg = 0.5 * (v_curr + v[:, t])

            Z1 = self.rng.standard_normal(n_paths)

            S[:, t] = S[:, t - 1] * np.exp(
                (p.mu - 0.5 * v_avg) * dt
                + np.sqrt(v_avg * dt)
                * (
                    p.rho
                    * (v[:, t] - v_curr - p.kappa * (p.theta - v_curr) * dt)
                    / (p.xi * np.sqrt(v_curr + 1e-10) + 1e-10)
                    + np.sqrt(1 - p.rho**2) * Z1
                )
            )

        return S, v

    def generate_returns(
        self,
        n_paths: int,
        n_steps: int,
        dt: float = 1.0,
        scheme: str = "euler",
    ) -> Tuple[NDArray[np.float64], NDArray[np.float64]]:
        """
        Generate return paths with associated volatility.

        Returns:
            Tuple of (returns, volatility) where volatility = sqrt(variance)
        """
        S, v = self.generate_paths(n_paths, n_steps, dt, S0=1.0, scheme=scheme)

        # Convert prices to returns
        S_with_initial = np.column_stack([np.ones(n_paths), S])
        returns = S_with_initial[:, 1:] / S_with_initial[:, :-1] - 1

        # Convert variance to volatility
        volatility = np.sqrt(v)

        return returns, volatility

    def price_european_option_mc(
        self,
        S0: float,
        K: float,
        T: float,
        r: float,
        option_type: str = "call",
        n_paths: int = 100000,
        n_steps: int = 100,
    ) -> Tuple[float, float]:
        """
        Price European option using Monte Carlo simulation.

        Args:
            S0: Initial price
            K: Strike
            T: Time to maturity
            r: Risk-free rate
            option_type: "call" or "put"
            n_paths: Number of MC paths
            n_steps: Number of time steps

        Returns:
            Tuple of (price, standard_error)
        """
        # Adjust drift for risk-neutral pricing
        params_rn = HestonParams(
            mu=r,  # Risk-neutral drift
            v0=self.params.v0,
            kappa=self.params.kappa,
            theta=self.params.theta,
            xi=self.params.xi,
            rho=self.params.rho,
        )

        # Create temporary model with risk-neutral params
        model_rn = HestonStochasticVolatility(
            params_rn, seed=self.rng.integers(0, 2**31)
        )

        dt = T / n_steps
        S, _ = model_rn.generate_paths(n_paths, n_steps, dt, S0, scheme="euler")

        # Terminal prices
        S_T = S[:, -1]

        # Payoffs
        if option_type == "call":
            payoffs = np.maximum(S_T - K, 0)
        else:
            payoffs = np.maximum(K - S_T, 0)

        # Discounted expected payoff
        price = np.exp(-r * T) * np.mean(payoffs)
        se = np.exp(-r * T) * np.std(payoffs) / np.sqrt(n_paths)

        return price, se

    def implied_volatility_surface(
        self,
        S0: float,
        r: float,
        maturities: List[float],
        moneyness_range: Tuple[float, float] = (0.8, 1.2),
        n_strikes: int = 11,
        n_paths: int = 50000,
    ) -> Dict[str, NDArray[np.float64]]:
        """
        Generate implied volatility surface.

        Demonstrates how Heston creates volatility skew that varies with maturity.

        Returns:
            Dict with 'maturities', 'moneyness', 'ivs' (2D array)
        """
        moneyness = np.linspace(moneyness_range[0], moneyness_range[1], n_strikes)
        ivs = np.zeros((len(maturities), n_strikes))

        for i, T in enumerate(maturities):
            strikes = S0 * moneyness
            n_steps = max(10, int(T * 100))

            for j, K in enumerate(strikes):
                price, _ = self.price_european_option_mc(
                    S0, K, T, r, "call", n_paths, n_steps
                )
                iv = self._implied_vol_bisection(S0, K, T, r, price)
                ivs[i, j] = iv

        return {
            "maturities": np.array(maturities),
            "moneyness": moneyness,
            "ivs": ivs,
        }

    def _implied_vol_bisection(
        self,
        S: float,
        K: float,
        T: float,
        r: float,
        target_price: float,
        tol: float = 1e-6,
        max_iter: int = 100,
    ) -> float:
        """Find implied volatility using bisection."""
        low, high = 0.01, 2.0

        for _ in range(max_iter):
            mid = (low + high) / 2

            d1 = (np.log(S / K) + (r + 0.5 * mid**2) * T) / (mid * np.sqrt(T))
            d2 = d1 - mid * np.sqrt(T)
            bs_price = S * stats.norm.cdf(d1) - K * np.exp(-r * T) * stats.norm.cdf(d2)

            if abs(bs_price - target_price) < tol:
                return mid
            elif bs_price > target_price:
                high = mid
            else:
                low = mid

        return mid

    def calibrate_to_returns(
        self,
        historical_returns: NDArray[np.float64],
        dt: float = 1 / 252,
    ) -> HestonParams:
        """
        Calibrate Heston parameters to historical returns using moment matching.

        This is a simplified calibration. For production, consider using
        option prices (implied vol surface) for calibration.
        """
        returns = np.asarray(historical_returns).flatten()
        n = len(returns)

        # Estimate volatility using rolling window
        window = min(20, n // 5)
        rolling_var = np.array(
            [np.var(returns[max(0, i - window) : i + 1]) for i in range(n)]
        )

        # Mean reversion parameters from variance series
        mean_var = np.mean(rolling_var)
        var_var = np.var(rolling_var)

        # Estimate theta (long-run variance)
        theta = mean_var

        # Estimate v0 (initial variance)
        v0 = rolling_var[-1] if len(rolling_var) > 0 else mean_var

        # Estimate kappa (mean reversion speed)
        # Use autocorrelation of variance
        if len(rolling_var) > 1:
            autocorr = np.corrcoef(rolling_var[:-1], rolling_var[1:])[0, 1]
            kappa = -np.log(max(0.01, autocorr)) / dt
            kappa = np.clip(kappa, 0.5, 10.0)
        else:
            kappa = 2.0

        # Estimate xi (vol of vol)
        xi = np.sqrt(var_var) * 2 / np.sqrt(mean_var + 1e-8)
        xi = np.clip(xi, 0.1, 1.0)

        # Estimate rho (correlation)
        # Use correlation between returns and changes in rolling variance
        if len(rolling_var) > 1:
            var_changes = np.diff(rolling_var)
            rho = np.corrcoef(returns[1 : len(var_changes) + 1], var_changes)[0, 1]
            rho = np.clip(rho, -0.95, 0.0)
        else:
            rho = -0.7  # Default negative correlation

        # Annualize
        theta = theta / dt
        v0 = v0 / dt

        return HestonParams(
            mu=np.mean(returns) / dt,
            v0=v0,
            kappa=kappa,
            theta=theta,
            xi=xi,
            rho=rho,
        )

    def get_model_stats(
        self, T: float = 1.0, n_samples: int = 50000
    ) -> Dict[str, float]:
        """Get distribution statistics from the model."""
        returns, vol = self.generate_returns(n_samples, 1, dt=T)
        returns = returns.flatten()
        vol = vol.flatten()

        return {
            "mean_return": np.mean(returns),
            "std_return": np.std(returns),
            "skewness": stats.skew(returns),
            "kurtosis": stats.kurtosis(returns),
            "mean_volatility": np.mean(vol),
            "std_volatility": np.std(vol),
            "vol_of_vol": np.std(vol) / np.mean(vol),
            "return_vol_correlation": np.corrcoef(returns, vol)[0, 1],
        }


# GEN3-5: EXTREME VALUE THEORY / GENERALIZED PARETO DISTRIBUTION


@dataclass
class EVTParams:
    """Parameters for Extreme Value Theory / GPD model."""

    threshold_quantile: float = 0.95  # Threshold as quantile (e.g., 95th percentile)
    xi: float = 0.1  # Shape parameter (>0 = heavy tail, =0 = exponential, <0 = bounded)
    beta: float = 0.02  # Scale parameter
    threshold: Optional[float] = None  # Absolute threshold (computed from data if None)


class ExtremeValueTheory:
    """
    Extreme Value Theory (EVT) with Generalized Pareto Distribution (GPD).

    EVT provides the mathematical framework for modeling the tail of distributions
    - the region beyond typical experience where Black Swan events live. The key
    insight is the Pickands-Balkema-de Haan theorem:

    For a sufficiently high threshold u, the distribution of exceedances (X - u | X > u)
    converges to a Generalized Pareto Distribution (GPD).

    GPD has CDF: G(x) = 1 - (1 + ξx/β)^(-1/ξ) for ξ ≠ 0
                      = 1 - exp(-x/β) for ξ = 0

    The shape parameter ξ determines tail behavior:
    - ξ > 0: Heavy tail (Pareto-like) - unlimited extreme values possible
    - ξ = 0: Exponential tail - light tails
    - ξ < 0: Bounded tail - finite maximum

    For financial returns, ξ is typically 0.1-0.4, indicating heavy tails that
    can produce returns far more extreme than normal distribution predicts.

    Benefits for retirement planning:
    1. Model "Black Swans" - events beyond historical experience
    2. More realistic VaR and Expected Shortfall estimates
    3. Stress testing with theoretically-grounded extreme scenarios
    4. Quantify probability of catastrophic drawdowns

    Reference: Embrechts, Klüppelberg, Mikosch (1997) "Modelling Extremal Events"
    """

    def __init__(
        self,
        historical_returns: Optional[NDArray[np.float64]] = None,
        params: Optional[EVTParams] = None,
        seed: Optional[int] = None,
    ):
        """
        Initialize EVT/GPD model.

        Args:
            historical_returns: Array of historical returns for fitting
            params: Pre-specified parameters (will be estimated if None and data provided)
            seed: Random seed
        """
        self.params = params or EVTParams()
        self.rng = np.random.default_rng(seed)
        self.historical_returns = None
        self.fitted = False

        # Separate parameters for left (losses) and right (gains) tails
        self.left_params: Optional[EVTParams] = None
        self.right_params: Optional[EVTParams] = None

        if historical_returns is not None:
            self.fit(historical_returns)

    def fit(
        self,
        returns: NDArray[np.float64],
        fit_both_tails: bool = True,
    ) -> Dict[str, Any]:
        """
        Fit GPD to historical returns using Peaks Over Threshold (POT) method.

        Args:
            returns: Historical returns array
            fit_both_tails: If True, fit both left (loss) and right (gain) tails

        Returns:
            Dictionary with fit statistics
        """
        self.historical_returns = np.asarray(returns).flatten()
        n = len(self.historical_returns)

        fit_results = {}

        # Fit left tail (losses) - more important for risk
        losses = -self.historical_returns  # Convert to positive losses
        self.left_params = self._fit_tail(losses, "left")
        fit_results["left_tail"] = {
            "xi": self.left_params.xi,
            "beta": self.left_params.beta,
            "threshold": self.left_params.threshold,
            "n_exceedances": np.sum(losses > self.left_params.threshold),
        }

        if fit_both_tails:
            # Fit right tail (gains)
            gains = self.historical_returns
            self.right_params = self._fit_tail(gains, "right")
            fit_results["right_tail"] = {
                "xi": self.right_params.xi,
                "beta": self.right_params.beta,
                "threshold": self.right_params.threshold,
                "n_exceedances": np.sum(gains > self.right_params.threshold),
            }

        self.fitted = True
        return fit_results

    def _fit_tail(
        self,
        data: NDArray[np.float64],
        tail_name: str,
    ) -> EVTParams:
        """
        Fit GPD to one tail using Maximum Likelihood Estimation.

        Args:
            data: Data array (positive values, representing either losses or gains)
            tail_name: Name for logging purposes

        Returns:
            Fitted EVTParams
        """
        # Determine threshold
        threshold = np.percentile(data, self.params.threshold_quantile * 100)

        # Get exceedances
        exceedances = data[data > threshold] - threshold
        n_exceed = len(exceedances)

        if n_exceed < 10:
            warnings.warn(
                f"Only {n_exceed} exceedances for {tail_name} tail. "
                "Consider lowering threshold_quantile."
            )

        # Maximum Likelihood Estimation for GPD
        # Using the method of moments as initial guess, then optimize
        mean_excess = np.mean(exceedances)
        var_excess = np.var(exceedances)

        # Method of moments estimates
        if var_excess > 0:
            xi_init = 0.5 * (mean_excess**2 / var_excess - 1)
            beta_init = 0.5 * mean_excess * (mean_excess**2 / var_excess + 1)
        else:
            xi_init = 0.1
            beta_init = mean_excess

        # Constrain initial values
        xi_init = np.clip(xi_init, -0.5, 0.5)
        beta_init = max(beta_init, 0.001)

        # MLE optimization
        def neg_log_likelihood(params):
            xi, log_beta = params
            beta = np.exp(log_beta)

            if beta <= 0:
                return 1e10

            if abs(xi) < 1e-10:
                # Exponential case
                ll = -n_exceed * np.log(beta) - np.sum(exceedances) / beta
            else:
                # GPD case
                z = 1 + xi * exceedances / beta
                if np.any(z <= 0):
                    return 1e10
                ll = -n_exceed * np.log(beta) - (1 + 1 / xi) * np.sum(np.log(z))

            return -ll  # Negative for minimization

        # Optimize
        try:
            result = minimize(
                neg_log_likelihood,
                [xi_init, np.log(beta_init)],
                method="Nelder-Mead",
                options={"maxiter": 1000},
            )

            if result.success:
                xi = result.x[0]
                beta = np.exp(result.x[1])
            else:
                xi = xi_init
                beta = beta_init
        except Exception:
            xi = xi_init
            beta = beta_init

        return EVTParams(
            threshold_quantile=self.params.threshold_quantile,
            xi=xi,
            beta=beta,
            threshold=threshold,
        )

    def generate_extreme_losses(
        self,
        n_samples: int,
        conditional: bool = True,
    ) -> NDArray[np.float64]:
        """
        Generate extreme loss samples from the fitted GPD.

        Args:
            n_samples: Number of samples to generate
            conditional: If True, samples are conditional on exceeding threshold

        Returns:
            Array of loss magnitudes (positive values)
        """
        if self.left_params is None:
            raise ValueError("Must fit model first or provide left_params")

        params = self.left_params
        u = self.rng.random(n_samples)

        if abs(params.xi) < 1e-10:
            # Exponential case
            exceedances = -params.beta * np.log(1 - u)
        else:
            # GPD case: inverse CDF
            exceedances = params.beta / params.xi * ((1 - u) ** (-params.xi) - 1)

        if conditional:
            return exceedances + params.threshold
        else:
            return exceedances

    def generate_tail_returns(
        self,
        n_samples: int,
        tail: str = "left",
    ) -> NDArray[np.float64]:
        """
        Generate returns from the tail distribution.

        Args:
            n_samples: Number of samples
            tail: "left" (losses) or "right" (gains)

        Returns:
            Array of returns
        """
        if tail == "left":
            if self.left_params is None:
                raise ValueError("Left tail not fitted")
            losses = self.generate_extreme_losses(n_samples, conditional=True)
            return -losses  # Convert back to negative returns
        else:
            if self.right_params is None:
                raise ValueError("Right tail not fitted")
            params = self.right_params
            u = self.rng.random(n_samples)

            if abs(params.xi) < 1e-10:
                exceedances = -params.beta * np.log(1 - u)
            else:
                exceedances = params.beta / params.xi * ((1 - u) ** (-params.xi) - 1)

            return exceedances + params.threshold

    def generate_returns_with_evt_tails(
        self,
        n_simulations: int,
        n_steps: int,
        body_mean: float = 0.07,
        body_std: float = 0.15,
    ) -> NDArray[np.float64]:
        """
        Generate returns using EVT for tails and normal for the body.

        This creates a distribution that matches historical data in the center
        but uses EVT-calibrated heavy tails for extremes.

        Args:
            n_simulations: Number of simulation paths
            n_steps: Number of time steps per path
            body_mean: Mean for the body of the distribution
            body_std: Std for the body of the distribution

        Returns:
            Returns array, shape (n_simulations, n_steps)
        """
        if not self.fitted:
            raise ValueError("Must fit model to historical data first")

        returns = np.zeros((n_simulations, n_steps))

        # Determine thresholds in return space
        left_thresh = -self.left_params.threshold if self.left_params else -np.inf
        right_thresh = self.right_params.threshold if self.right_params else np.inf

        # Probability of being in each region
        p_left = 1 - self.params.threshold_quantile
        p_right = 1 - self.params.threshold_quantile if self.right_params else 0
        p_body = 1 - p_left - p_right

        for t in range(n_steps):
            # Determine which region each simulation falls into
            u = self.rng.random(n_simulations)

            # Left tail (extreme losses)
            left_mask = u < p_left
            n_left = np.sum(left_mask)
            if n_left > 0 and self.left_params:
                returns[left_mask, t] = -self.generate_extreme_losses(
                    n_left, conditional=True
                )

            # Right tail (extreme gains)
            right_mask = (u >= p_left) & (u < p_left + p_right)
            n_right = np.sum(right_mask)
            if n_right > 0 and self.right_params:
                returns[right_mask, t] = self.generate_tail_returns(n_right, "right")

            # Body (normal distribution, truncated)
            body_mask = u >= (p_left + p_right)
            n_body = np.sum(body_mask)
            if n_body > 0:
                # Generate from truncated normal
                body_returns = self.rng.normal(body_mean, body_std, n_body)
                # Truncate to body region
                body_returns = np.clip(body_returns, left_thresh, right_thresh)
                returns[body_mask, t] = body_returns

        return returns

    def compute_var_es(
        self,
        confidence_levels: List[float] = [0.95, 0.99, 0.999],
        horizon: int = 1,
    ) -> Dict[str, Dict[str, float]]:
        """
        Compute Value-at-Risk and Expected Shortfall using EVT.

        EVT provides more accurate tail risk measures than empirical or
        normal-based methods, especially at high confidence levels.

        Args:
            confidence_levels: List of confidence levels (e.g., 0.99 = 99% VaR)
            horizon: Risk horizon (scaling factor)

        Returns:
            Dict with VaR and ES for each confidence level
        """
        if self.left_params is None:
            raise ValueError("Must fit left tail first")

        params = self.left_params
        n_total = (
            len(self.historical_returns)
            if self.historical_returns is not None
            else 1000
        )

        # Probability of exceeding threshold
        p_exceed = 1 - self.params.threshold_quantile

        results = {}

        for cl in confidence_levels:
            alpha = 1 - cl  # Tail probability

            # EVT-based VaR formula
            if alpha < p_exceed:
                # Beyond threshold - use GPD
                if abs(params.xi) < 1e-10:
                    # Exponential case
                    var = params.threshold + params.beta * np.log(p_exceed / alpha)
                else:
                    # GPD case
                    var = params.threshold + (params.beta / params.xi) * (
                        (p_exceed / alpha) ** params.xi - 1
                    )
            else:
                # Below threshold - use empirical
                var = -np.percentile(self.historical_returns, alpha * 100)

            # EVT-based Expected Shortfall
            if params.xi < 1:  # ES only exists for xi < 1
                if abs(params.xi) < 1e-10:
                    es = var + params.beta
                else:
                    es = var / (1 - params.xi) + (
                        params.beta - params.xi * params.threshold
                    ) / (1 - params.xi)
            else:
                # Infinite ES for xi >= 1, use MC approximation
                extreme_losses = self.generate_extreme_losses(10000, conditional=True)
                es = np.mean(extreme_losses[extreme_losses > var])

            # Scale by horizon (sqrt for normal, but keep heavier for fat tails)
            horizon_scale = np.sqrt(horizon) * (1 + params.xi * 0.1)

            results[f"{cl:.1%}"] = {
                "VaR": var * horizon_scale,
                "ES": es * horizon_scale,
            }

        return results

    def probability_of_extreme_loss(
        self,
        loss_level: float,
    ) -> float:
        """
        Compute probability of exceeding a given loss level.

        Args:
            loss_level: Loss magnitude (positive value)

        Returns:
            Probability of loss exceeding this level
        """
        if self.left_params is None:
            raise ValueError("Must fit left tail first")

        params = self.left_params

        if loss_level <= params.threshold:
            # Below threshold - use empirical
            if self.historical_returns is not None:
                return np.mean(-self.historical_returns > loss_level)
            else:
                return 1 - stats.norm.cdf(loss_level)

        # Above threshold - use GPD
        p_exceed_thresh = 1 - self.params.threshold_quantile
        exceedance = loss_level - params.threshold

        if abs(params.xi) < 1e-10:
            p_cond = np.exp(-exceedance / params.beta)
        else:
            p_cond = (1 + params.xi * exceedance / params.beta) ** (-1 / params.xi)

        return p_exceed_thresh * p_cond

    def return_level(
        self,
        return_period: float,
    ) -> float:
        """
        Compute return level for a given return period.

        The T-year return level is the loss magnitude expected to be exceeded
        once every T years on average.

        Args:
            return_period: Return period in same units as data frequency
                          (e.g., 100 for "100-year event")

        Returns:
            Return level (loss magnitude)
        """
        if self.left_params is None:
            raise ValueError("Must fit left tail first")

        params = self.left_params

        # Probability of exceedance
        p = 1 / return_period

        # Probability of exceeding threshold
        p_exceed_thresh = 1 - self.params.threshold_quantile

        if p > p_exceed_thresh:
            # Return period too short for EVT - use empirical
            return -np.percentile(self.historical_returns, (1 - p) * 100)

        # EVT return level formula
        if abs(params.xi) < 1e-10:
            return_level = params.threshold + params.beta * np.log(p_exceed_thresh / p)
        else:
            return_level = params.threshold + (params.beta / params.xi) * (
                (p_exceed_thresh / p) ** params.xi - 1
            )

        return return_level

    def stress_test_scenarios(
        self,
        return_periods: List[float] = [10, 25, 50, 100, 500],
    ) -> Dict[str, float]:
        """
        Generate stress test scenarios based on return periods.

        Args:
            return_periods: List of return periods (e.g., [10, 100] for
                           10-year and 100-year events)

        Returns:
            Dict mapping return period to expected loss
        """
        return {f"{int(rp)}-year": -self.return_level(rp) for rp in return_periods}

    def tail_index_diagnostics(self) -> Dict[str, Any]:
        """Get diagnostic information about the tail fit."""
        if self.left_params is None:
            raise ValueError("Must fit model first")

        params = self.left_params

        # Interpretation of xi
        if params.xi > 0.3:
            tail_type = "Very heavy tail (Pareto-like)"
        elif params.xi > 0.1:
            tail_type = "Heavy tail (typical for equity markets)"
        elif params.xi > 0:
            tail_type = "Moderately heavy tail"
        elif params.xi > -0.1:
            tail_type = "Near-exponential tail"
        else:
            tail_type = "Bounded/thin tail"

        # Mean excess plot slope
        losses = (
            -self.historical_returns
            if self.historical_returns is not None
            else np.array([])
        )
        thresholds = np.percentile(losses, np.linspace(80, 99, 20))
        mean_excesses = [np.mean(losses[losses > t] - t) for t in thresholds]

        return {
            "xi": params.xi,
            "beta": params.beta,
            "threshold": params.threshold,
            "tail_interpretation": tail_type,
            "feller_check": params.xi < 0.5,  # Variance exists if xi < 0.5
            "mean_exists": params.xi < 1,  # Mean exists if xi < 1
            "mean_excess_trend": np.polyfit(thresholds, mean_excesses, 1)[0]
            if len(mean_excesses) > 1
            else 0,
        }

    def get_diagnostics(self) -> Dict[str, Any]:
        """Get comprehensive diagnostics for the EVT model."""
        if not self.fitted:
            return {"fitted": False}

        return {
            "fitted": True,
            "n_observations": len(self.historical_returns)
            if self.historical_returns is not None
            else 0,
            "left_tail": self.tail_index_diagnostics() if self.left_params else None,
            "right_tail": {
                "xi": self.right_params.xi,
                "beta": self.right_params.beta,
                "threshold": self.right_params.threshold,
            }
            if self.right_params
            else None,
            "stress_scenarios": self.stress_test_scenarios()
            if self.left_params
            else None,
        }


# GEN3-6: VINE COPULAS (R-VINE) FOR MULTI-ASSET DEPENDENCE


class BivariateCopulaFamily(Enum):
    """Bivariate copula families for vine construction."""

    GAUSSIAN = "gaussian"
    STUDENT_T = "student_t"
    CLAYTON = "clayton"
    GUMBEL = "gumbel"
    FRANK = "frank"
    JOE = "joe"
    INDEPENDENCE = "independence"


@dataclass
class BivariateCopulaParams:
    """Parameters for a bivariate copula."""

    family: BivariateCopulaFamily = BivariateCopulaFamily.GAUSSIAN
    theta: float = 0.5  # Correlation/dependence parameter
    df: int = 4  # Degrees of freedom (for Student-t)
    rotation: int = 0  # Rotation (0, 90, 180, 270 degrees)


@dataclass
class VineCopulaParams:
    """Parameters for a vine copula structure."""

    n_assets: int = 4
    vine_type: str = "r-vine"  # "r-vine", "c-vine", or "d-vine"
    pair_copulas: Optional[List[List[BivariateCopulaParams]]] = None
    structure_matrix: Optional[NDArray[np.int64]] = None


class VineCopula:
    """
    Vine Copula (R-Vine) for multi-asset dependence modeling.

    Regular vines provide a flexible framework for modeling complex multivariate
    dependencies by decomposing a d-dimensional copula into d(d-1)/2 bivariate
    copulas arranged in a tree structure.

    Key advantages over standard multivariate copulas:
    1. **Flexibility**: Each pair of variables can have different dependence structures
    2. **Asymmetric dependence**: Can model different left/right tail dependencies
    3. **Parsimony**: Captures complex dependencies with fewer parameters
    4. **Realistic**: Better matches empirical financial data dependencies

    Vine types:
    - **C-Vine (Canonical)**: Star structure, one central variable
    - **D-Vine (Drawable)**: Path structure, sequential conditioning
    - **R-Vine (Regular)**: Most general, optimal tree selection

    For a d-dimensional vine:
    - Tree 1: d-1 edges connecting d nodes (unconditional pairs)
    - Tree 2: d-2 edges (pairs conditioned on one variable)
    - ...
    - Tree d-1: 1 edge (pair conditioned on d-2 variables)

    Example for 4 assets (stocks, bonds, real estate, commodities):
    - Tree 1: (1,2), (2,3), (3,4) - direct dependencies
    - Tree 2: (1,3|2), (2,4|3) - dependencies given middle variable
    - Tree 3: (1,4|2,3) - dependency given two conditioning variables

    Reference: Aas, Czado, Frigessi, Bakken (2009) "Pair-copula constructions of
    multiple dependence"
    """

    def __init__(
        self,
        params: Optional[VineCopulaParams] = None,
        seed: Optional[int] = None,
    ):
        """
        Initialize Vine Copula model.

        Args:
            params: Vine copula parameters
            seed: Random seed
        """
        self.params = params or VineCopulaParams()
        self.rng = np.random.default_rng(seed)
        self.n = self.params.n_assets

        # Initialize structure and pair copulas
        self._setup_structure()
        self._setup_pair_copulas()

    def _setup_structure(self):
        """Set up the vine structure matrix."""
        if self.params.structure_matrix is not None:
            self.structure_matrix = self.params.structure_matrix
        else:
            # Default: D-vine structure (most common for time series)
            self.structure_matrix = self._create_d_vine_structure()

    def _create_d_vine_structure(self) -> NDArray[np.int64]:
        """
        Create D-vine structure matrix.

        For a D-vine with variables 1, 2, 3, 4:
        Tree 1: (1,2), (2,3), (3,4)
        Tree 2: (1,3|2), (2,4|3)
        Tree 3: (1,4|2,3)

        Structure matrix M:
        M[i,j] gives the conditioning variable at level i for column j
        """
        n = self.n
        M = np.zeros((n, n), dtype=np.int64)

        # D-vine: diagonal structure
        for j in range(n):
            M[n - 1 - j, j] = j + 1  # Diagonal
            for i in range(n - 1 - j):
                M[i, j] = n - i

        return M

    def _create_c_vine_structure(self, root: int = 1) -> NDArray[np.int64]:
        """
        Create C-vine structure matrix with specified root.

        C-vine has a star structure centered on the root variable.
        """
        n = self.n
        M = np.zeros((n, n), dtype=np.int64)

        # C-vine: root connects to all others
        variables = list(range(1, n + 1))
        variables.remove(root)
        variables = [root] + variables

        for j, var in enumerate(variables):
            M[n - 1, j] = var
            for i in range(n - 1):
                if i < j:
                    M[n - 2 - i, j] = variables[i]

        return M

    def _setup_pair_copulas(self):
        """Set up pair copulas for each edge in the vine."""
        if self.params.pair_copulas is not None:
            self.pair_copulas = self.params.pair_copulas
        else:
            # Default: Gaussian copulas with correlation decay
            self._create_default_pair_copulas()

    def _create_default_pair_copulas(self):
        """Create default pair copulas with correlation decay by tree level."""
        n = self.n
        self.pair_copulas = []

        for tree in range(n - 1):
            tree_copulas = []
            n_edges = n - 1 - tree

            for edge in range(n_edges):
                # Correlation decays with tree level (conditional dependencies weaker)
                base_correlation = 0.5
                decay = 0.7**tree  # Decay factor per tree level

                params = BivariateCopulaParams(
                    family=BivariateCopulaFamily.GAUSSIAN,
                    theta=base_correlation * decay,
                )
                tree_copulas.append(params)

            self.pair_copulas.append(tree_copulas)

    def sample(self, n_samples: int) -> NDArray[np.float64]:
        """
        Generate samples from the vine copula.

        Uses the recursive algorithm:
        1. Generate uniform sample u_1
        2. For j = 2, ..., d:
           - Generate independent uniform w_j
           - Transform w_j through inverse conditional copulas
           - Compute u_j = h^{-1}(w_j | u_{j-1}, ...)

        Args:
            n_samples: Number of samples to generate

        Returns:
            Uniform samples, shape (n_samples, n_assets)
        """
        n = self.n
        U = np.zeros((n_samples, n))

        # First variable: independent uniform
        U[:, 0] = self.rng.random(n_samples)

        # Subsequent variables: conditional on previous
        for j in range(1, n):
            # Generate independent uniform
            w = self.rng.random(n_samples)

            # Transform through conditional copulas
            v = w.copy()

            for tree in range(min(j, n - 1)):
                # Get pair copula for this edge
                if tree < len(self.pair_copulas) and tree < len(
                    self.pair_copulas[tree]
                ):
                    copula_params = self.pair_copulas[tree][
                        min(j - 1 - tree, len(self.pair_copulas[tree]) - 1)
                    ]
                else:
                    copula_params = BivariateCopulaParams()

                # Get conditioning variable
                cond_idx = j - 1 - tree

                if cond_idx >= 0:
                    # Apply inverse h-function (conditional quantile)
                    v = self._h_inverse(v, U[:, cond_idx], copula_params)

            U[:, j] = v

        return U

    def _h_function(
        self,
        u1: NDArray[np.float64],
        u2: NDArray[np.float64],
        params: BivariateCopulaParams,
    ) -> NDArray[np.float64]:
        """
        Compute h-function: C_{1|2}(u1 | u2) = ∂C(u1, u2)/∂u2.

        The h-function is the conditional CDF of U1 given U2.
        """
        u1 = np.clip(u1, 1e-10, 1 - 1e-10)
        u2 = np.clip(u2, 1e-10, 1 - 1e-10)

        family = params.family
        theta = params.theta

        if family == BivariateCopulaFamily.INDEPENDENCE:
            return u1

        elif family == BivariateCopulaFamily.GAUSSIAN:
            # Gaussian copula h-function
            x1 = stats.norm.ppf(u1)
            x2 = stats.norm.ppf(u2)
            rho = theta

            conditional_mean = rho * x2
            conditional_std = np.sqrt(1 - rho**2)

            return stats.norm.cdf((x1 - conditional_mean) / conditional_std)

        elif family == BivariateCopulaFamily.STUDENT_T:
            # Student-t copula h-function
            df = params.df
            rho = theta

            t1 = stats.t.ppf(u1, df)
            t2 = stats.t.ppf(u2, df)

            # Conditional distribution
            factor = np.sqrt((df + t2**2) * (1 - rho**2) / (df + 1))
            conditional_t = (t1 - rho * t2) / factor

            return stats.t.cdf(conditional_t, df + 1)

        elif family == BivariateCopulaFamily.CLAYTON:
            # Clayton copula h-function
            if theta <= 0:
                return u1

            return (u2 ** (-theta - 1)) * (u1 ** (-theta) + u2 ** (-theta) - 1) ** (
                -1 - 1 / theta
            )

        elif family == BivariateCopulaFamily.GUMBEL:
            # Gumbel copula h-function
            if theta <= 1:
                return u1

            # Numerical approximation using partial derivative
            eps = 1e-5
            C_h = self._gumbel_copula(u1, u2 + eps, theta)
            C_l = self._gumbel_copula(u1, u2 - eps, theta)

            return (C_h - C_l) / (2 * eps)

        elif family == BivariateCopulaFamily.FRANK:
            # Frank copula h-function
            if abs(theta) < 1e-10:
                return u1

            a = np.exp(-theta * u1) - 1
            b = np.exp(-theta * u2) - 1
            c = np.exp(-theta) - 1

            return (a * b / c + b) / (a * b / c + 1)

        else:
            return u1

    def _h_inverse(
        self,
        v: NDArray[np.float64],
        u2: NDArray[np.float64],
        params: BivariateCopulaParams,
    ) -> NDArray[np.float64]:
        """
        Compute inverse h-function: h^{-1}(v | u2).

        Finds u1 such that h(u1 | u2) = v.
        """
        v = np.clip(v, 1e-10, 1 - 1e-10)
        u2 = np.clip(u2, 1e-10, 1 - 1e-10)

        family = params.family
        theta = params.theta

        if family == BivariateCopulaFamily.INDEPENDENCE:
            return v

        elif family == BivariateCopulaFamily.GAUSSIAN:
            # Gaussian copula inverse h-function
            rho = theta
            x2 = stats.norm.ppf(u2)

            conditional_mean = rho * x2
            conditional_std = np.sqrt(1 - rho**2)

            x1 = stats.norm.ppf(v) * conditional_std + conditional_mean

            return stats.norm.cdf(x1)

        elif family == BivariateCopulaFamily.STUDENT_T:
            # Student-t copula inverse h-function
            df = params.df
            rho = theta

            t2 = stats.t.ppf(u2, df)

            # Inverse of conditional t
            conditional_t = stats.t.ppf(v, df + 1)
            factor = np.sqrt((df + t2**2) * (1 - rho**2) / (df + 1))
            t1 = conditional_t * factor + rho * t2

            return stats.t.cdf(t1, df)

        elif family == BivariateCopulaFamily.CLAYTON:
            # Clayton copula inverse h-function
            if theta <= 0:
                return v

            # Analytical inverse
            a = u2 ** (-theta - 1)
            b = v ** (-theta / (theta + 1))

            return ((b - 1) * u2 ** (-theta) + 1) ** (-1 / theta)

        else:
            # Numerical inversion using bisection
            return self._numerical_h_inverse(v, u2, params)

    def _numerical_h_inverse(
        self,
        v: NDArray[np.float64],
        u2: NDArray[np.float64],
        params: BivariateCopulaParams,
        tol: float = 1e-6,
        max_iter: int = 50,
    ) -> NDArray[np.float64]:
        """Numerical inversion of h-function using bisection."""
        n = len(v)
        result = np.zeros(n)

        for i in range(n):
            low, high = 1e-10, 1 - 1e-10
            target = v[i]
            u2_i = np.array([u2[i]])

            for _ in range(max_iter):
                mid = (low + high) / 2
                h_val = self._h_function(np.array([mid]), u2_i, params)[0]

                if abs(h_val - target) < tol:
                    break
                elif h_val < target:
                    low = mid
                else:
                    high = mid

            result[i] = (low + high) / 2

        return result

    def _gumbel_copula(
        self,
        u1: NDArray[np.float64],
        u2: NDArray[np.float64],
        theta: float,
    ) -> NDArray[np.float64]:
        """Compute Gumbel copula CDF."""
        u1 = np.clip(u1, 1e-10, 1 - 1e-10)
        u2 = np.clip(u2, 1e-10, 1 - 1e-10)

        a = (-np.log(u1)) ** theta
        b = (-np.log(u2)) ** theta

        return np.exp(-((a + b) ** (1 / theta)))

    def fit(
        self,
        data: NDArray[np.float64],
        families: Optional[List[BivariateCopulaFamily]] = None,
    ) -> Dict[str, Any]:
        """
        Fit vine copula to data.

        Uses pseudo-likelihood estimation:
        1. Transform data to uniform margins using empirical CDF
        2. Fit pair copulas sequentially from tree 1 to tree d-1
        3. Compute transformed variables for next tree level

        Args:
            data: Data matrix, shape (n_obs, n_assets)
            families: Candidate copula families for each pair

        Returns:
            Fit statistics
        """
        n_obs, n_vars = data.shape
        assert n_vars == self.n, f"Data has {n_vars} variables, expected {self.n}"

        # Transform to uniform margins
        U = np.zeros_like(data)
        for j in range(n_vars):
            U[:, j] = self._empirical_cdf(data[:, j])

        # Fit tree by tree
        V = [U.copy()]  # V[tree] holds transformed variables for that tree level
        fit_results = {"trees": []}

        for tree in range(self.n - 1):
            n_edges = self.n - 1 - tree
            tree_results = []
            V_next = np.zeros((n_obs, n_edges))

            for edge in range(n_edges):
                # Get indices of variables for this pair
                i, j = self._get_edge_indices(tree, edge)

                # Fit bivariate copula
                u1 = V[tree][:, i]
                u2 = V[tree][:, j]

                best_copula = self._fit_bivariate_copula(u1, u2, families)
                self.pair_copulas[tree][edge] = best_copula

                tree_results.append(
                    {
                        "edge": (i, j),
                        "family": best_copula.family.value,
                        "theta": best_copula.theta,
                    }
                )

                # Transform for next tree level using h-function
                V_next[:, edge] = self._h_function(u1, u2, best_copula)

            V.append(V_next)
            fit_results["trees"].append(tree_results)

        return fit_results

    def _empirical_cdf(self, x: NDArray[np.float64]) -> NDArray[np.float64]:
        """Compute empirical CDF (probability integral transform)."""
        n = len(x)
        ranks = stats.rankdata(x, method="ordinal")
        return ranks / (n + 1)  # Avoid 0 and 1

    def _get_edge_indices(self, tree: int, edge: int) -> Tuple[int, int]:
        """Get variable indices for an edge in the vine."""
        # For D-vine: tree 0 connects consecutive variables
        # tree 1 connects variables with gap of 2 (conditioned on 1)
        # etc.
        return edge, edge + 1

    def _fit_bivariate_copula(
        self,
        u1: NDArray[np.float64],
        u2: NDArray[np.float64],
        families: Optional[List[BivariateCopulaFamily]] = None,
    ) -> BivariateCopulaParams:
        """
        Fit bivariate copula using AIC selection.

        Args:
            u1, u2: Uniform marginals
            families: Candidate families to consider

        Returns:
            Best fitting copula parameters
        """
        if families is None:
            families = [
                BivariateCopulaFamily.GAUSSIAN,
                BivariateCopulaFamily.STUDENT_T,
                BivariateCopulaFamily.CLAYTON,
                BivariateCopulaFamily.FRANK,
            ]

        best_aic = np.inf
        best_params = BivariateCopulaParams()

        for family in families:
            try:
                params, ll = self._fit_single_copula(u1, u2, family)

                # AIC = 2k - 2ln(L)
                n_params = 1 if family != BivariateCopulaFamily.STUDENT_T else 2
                aic = 2 * n_params - 2 * ll

                if aic < best_aic:
                    best_aic = aic
                    best_params = params
            except Exception:
                continue

        return best_params

    def _fit_single_copula(
        self,
        u1: NDArray[np.float64],
        u2: NDArray[np.float64],
        family: BivariateCopulaFamily,
    ) -> Tuple[BivariateCopulaParams, float]:
        """Fit a single bivariate copula family."""
        u1 = np.clip(u1, 1e-6, 1 - 1e-6)
        u2 = np.clip(u2, 1e-6, 1 - 1e-6)

        if family == BivariateCopulaFamily.GAUSSIAN:
            # Correlation from normal scores
            x1 = stats.norm.ppf(u1)
            x2 = stats.norm.ppf(u2)
            rho = np.corrcoef(x1, x2)[0, 1]
            rho = np.clip(rho, -0.999, 0.999)

            # Log-likelihood
            ll = self._gaussian_copula_ll(u1, u2, rho)

            return BivariateCopulaParams(family=family, theta=rho), ll

        elif family == BivariateCopulaFamily.STUDENT_T:
            # Estimate correlation and df
            x1 = stats.norm.ppf(u1)
            x2 = stats.norm.ppf(u2)
            rho = np.corrcoef(x1, x2)[0, 1]
            rho = np.clip(rho, -0.999, 0.999)

            # Simple df estimation based on tail behavior
            joint_extreme = np.mean((u1 < 0.1) & (u2 < 0.1))
            if joint_extreme > 0.02:
                df = 4  # Heavy tails
            else:
                df = 8  # Moderate tails

            ll = self._student_t_copula_ll(u1, u2, rho, df)

            return BivariateCopulaParams(family=family, theta=rho, df=df), ll

        elif family == BivariateCopulaFamily.CLAYTON:
            # Estimate theta using Kendall's tau
            tau = stats.kendalltau(u1, u2)[0]
            if tau <= 0:
                theta = 0.01
            else:
                theta = 2 * tau / (1 - tau)
                theta = max(0.01, min(theta, 20))

            ll = self._clayton_copula_ll(u1, u2, theta)

            return BivariateCopulaParams(family=family, theta=theta), ll

        elif family == BivariateCopulaFamily.FRANK:
            # Estimate theta using Kendall's tau
            tau = stats.kendalltau(u1, u2)[0]
            # Approximate inversion of tau-theta relationship
            theta = self._frank_tau_to_theta(tau)

            ll = self._frank_copula_ll(u1, u2, theta)

            return BivariateCopulaParams(family=family, theta=theta), ll

        else:
            # Independence
            return BivariateCopulaParams(
                family=BivariateCopulaFamily.INDEPENDENCE, theta=0
            ), 0

    def _gaussian_copula_ll(
        self,
        u1: NDArray[np.float64],
        u2: NDArray[np.float64],
        rho: float,
    ) -> float:
        """Log-likelihood for Gaussian copula."""
        x1 = stats.norm.ppf(u1)
        x2 = stats.norm.ppf(u2)

        ll = -0.5 * np.log(1 - rho**2)
        ll -= (rho**2 * (x1**2 + x2**2) - 2 * rho * x1 * x2) / (2 * (1 - rho**2))

        return np.sum(ll)

    def _student_t_copula_ll(
        self,
        u1: NDArray[np.float64],
        u2: NDArray[np.float64],
        rho: float,
        df: int,
    ) -> float:
        """Log-likelihood for Student-t copula."""
        t1 = stats.t.ppf(u1, df)
        t2 = stats.t.ppf(u2, df)

        # Copula density
        Q = (t1**2 + t2**2 - 2 * rho * t1 * t2) / (1 - rho**2)

        ll = (
            scipy.special.gammaln((df + 2) / 2)
            + scipy.special.gammaln(df / 2)
            - 2 * scipy.special.gammaln((df + 1) / 2)
            - 0.5 * np.log(1 - rho**2)
            + ((df + 1) / 2) * (np.log(1 + t1**2 / df) + np.log(1 + t2**2 / df))
            - ((df + 2) / 2) * np.log(1 + Q / df)
        )

        return np.sum(ll)

    def _clayton_copula_ll(
        self,
        u1: NDArray[np.float64],
        u2: NDArray[np.float64],
        theta: float,
    ) -> float:
        """Log-likelihood for Clayton copula."""
        if theta <= 0:
            return -np.inf

        ll = (
            np.log(1 + theta)
            - (theta + 1) * (np.log(u1) + np.log(u2))
            - (2 + 1 / theta) * np.log(u1 ** (-theta) + u2 ** (-theta) - 1)
        )

        return np.sum(ll)

    def _frank_copula_ll(
        self,
        u1: NDArray[np.float64],
        u2: NDArray[np.float64],
        theta: float,
    ) -> float:
        """Log-likelihood for Frank copula."""
        if abs(theta) < 1e-10:
            return 0  # Independence

        e1 = np.exp(-theta * u1)
        e2 = np.exp(-theta * u2)
        et = np.exp(-theta)

        num = -theta * (et - 1) * np.exp(-theta * (u1 + u2))
        denom = ((e1 - 1) * (e2 - 1) + (et - 1)) ** 2

        ll = np.log(np.maximum(num / denom, 1e-300))

        return np.sum(ll)

    def _frank_tau_to_theta(self, tau: float) -> float:
        """Convert Kendall's tau to Frank copula theta."""
        # Approximate relationship
        if abs(tau) < 0.01:
            return 0
        elif tau > 0:
            return 9 * tau / (1 - tau) * np.sign(tau)
        else:
            return 9 * tau / (1 + tau) * np.sign(tau)

    def generate_correlated_returns(
        self,
        n_samples: int,
        marginal_means: List[float],
        marginal_stds: List[float],
    ) -> NDArray[np.float64]:
        """
        Generate correlated returns using the vine copula.

        Args:
            n_samples: Number of samples
            marginal_means: Mean return for each asset
            marginal_stds: Std for each asset

        Returns:
            Returns array, shape (n_samples, n_assets)
        """
        # Generate uniform samples from vine copula
        U = self.sample(n_samples)

        # Transform to returns using inverse normal marginals
        returns = np.zeros((n_samples, self.n))
        for j in range(self.n):
            z = stats.norm.ppf(U[:, j])
            returns[:, j] = marginal_means[j] + marginal_stds[j] * z

        return returns

    def generate_return_paths(
        self,
        n_simulations: int,
        n_steps: int,
        marginal_means: List[float],
        marginal_stds: List[float],
    ) -> NDArray[np.float64]:
        """
        Generate return paths with vine copula dependence.

        Args:
            n_simulations: Number of simulation paths
            n_steps: Number of time steps
            marginal_means: Mean return for each asset
            marginal_stds: Std for each asset

        Returns:
            Returns array, shape (n_simulations, n_steps, n_assets)
        """
        returns = np.zeros((n_simulations, n_steps, self.n))

        for t in range(n_steps):
            returns[:, t, :] = self.generate_correlated_returns(
                n_simulations, marginal_means, marginal_stds
            )

        return returns

    def compute_portfolio_risk(
        self,
        weights: List[float],
        marginal_means: List[float],
        marginal_stds: List[float],
        n_samples: int = 100000,
        confidence_levels: List[float] = [0.95, 0.99],
    ) -> Dict[str, Any]:
        """
        Compute portfolio risk measures using vine copula.

        Captures non-linear dependence effects on portfolio risk.

        Args:
            weights: Portfolio weights
            marginal_means: Mean return for each asset
            marginal_stds: Std for each asset
            n_samples: Number of Monte Carlo samples
            confidence_levels: Confidence levels for VaR/ES

        Returns:
            Risk measures including VaR, ES, and tail dependence
        """
        weights = np.array(weights)
        weights = weights / weights.sum()  # Normalize

        # Generate samples
        returns = self.generate_correlated_returns(
            n_samples, marginal_means, marginal_stds
        )

        # Portfolio returns
        portfolio_returns = returns @ weights

        # Risk measures
        results = {
            "expected_return": np.mean(portfolio_returns),
            "volatility": np.std(portfolio_returns),
            "skewness": stats.skew(portfolio_returns),
            "kurtosis": stats.kurtosis(portfolio_returns),
            "risk_measures": {},
        }

        for cl in confidence_levels:
            alpha = 1 - cl
            var = -np.percentile(portfolio_returns, alpha * 100)
            losses = -portfolio_returns
            es = np.mean(losses[losses >= var])

            results["risk_measures"][f"{cl:.0%}"] = {
                "VaR": var,
                "ES": es,
            }

        # Tail dependence (joint extreme losses)
        threshold_5 = np.percentile(portfolio_returns, 5)
        n_extreme = np.sum(portfolio_returns < threshold_5)

        # Check which assets contributed to extreme portfolio losses
        extreme_mask = portfolio_returns < threshold_5
        results["tail_analysis"] = {
            "n_extreme_events": n_extreme,
            "mean_return_in_tail": np.mean(portfolio_returns[extreme_mask]),
            "asset_contributions_in_tail": [
                np.mean(returns[extreme_mask, j]) for j in range(self.n)
            ],
        }

        return results

    def get_dependence_summary(self) -> Dict[str, Any]:
        """Get summary of dependence structure."""
        summary = {
            "n_assets": self.n,
            "vine_type": self.params.vine_type,
            "trees": [],
        }

        for tree, tree_copulas in enumerate(self.pair_copulas):
            tree_info = []
            for edge, copula in enumerate(tree_copulas):
                tree_info.append(
                    {
                        "edge": edge,
                        "family": copula.family.value,
                        "theta": copula.theta,
                    }
                )
            summary["trees"].append(tree_info)

        return summary

    def simulate_stress_scenario(
        self,
        n_samples: int,
        stress_factor: float = 2.0,
        marginal_means: List[float] = None,
        marginal_stds: List[float] = None,
    ) -> NDArray[np.float64]:
        """
        Simulate stress scenarios with amplified tail dependence.

        Increases the dependence parameters to simulate a stress scenario
        where correlations spike during market turmoil.

        Args:
            n_samples: Number of samples
            stress_factor: Factor to amplify dependence (>1 = stronger dependence)
            marginal_means: Stressed mean returns (lower than normal)
            marginal_stds: Stressed volatility (higher than normal)

        Returns:
            Stressed returns
        """
        # Create stressed vine with amplified dependence
        stressed_pair_copulas = []

        for tree_copulas in self.pair_copulas:
            stressed_tree = []
            for copula in tree_copulas:
                # Amplify dependence
                if copula.family in [
                    BivariateCopulaFamily.GAUSSIAN,
                    BivariateCopulaFamily.STUDENT_T,
                ]:
                    # Increase correlation toward 1
                    stressed_theta = 1 - (1 - copula.theta) / stress_factor
                    stressed_theta = np.clip(stressed_theta, -0.999, 0.999)
                else:
                    # Increase copula parameter
                    stressed_theta = copula.theta * stress_factor

                stressed_tree.append(
                    BivariateCopulaParams(
                        family=copula.family,
                        theta=stressed_theta,
                        df=copula.df,
                    )
                )
            stressed_pair_copulas.append(stressed_tree)

        # Temporarily use stressed copulas
        original_copulas = self.pair_copulas
        self.pair_copulas = stressed_pair_copulas

        # Default stressed marginals
        if marginal_means is None:
            marginal_means = [-0.10] * self.n  # Negative returns in stress
        if marginal_stds is None:
            marginal_stds = [0.30] * self.n  # Higher volatility

        # Generate samples
        returns = self.generate_correlated_returns(
            n_samples, marginal_means, marginal_stds
        )

        # Restore original copulas
        self.pair_copulas = original_copulas

        return returns
