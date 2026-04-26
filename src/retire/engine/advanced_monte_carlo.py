"""
Advanced Monte Carlo Simulation Engine

Implements sophisticated sampling methods and distribution options including:
- Latin Hypercube Sampling (LHS) for more efficient coverage
- Median Latin Hypercube for even better accuracy
- Multiple distribution types (Normal, Log-normal, Fat-tailed/Student-t)
- Importance sampling for tail risk analysis
- Sensitivity analysis and importance rankings
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Callable
import json
from pathlib import Path
import numpy as np
from numpy.typing import NDArray
from scipy import stats
from scipy.stats import qmc


class SamplingMethod(Enum):
    """Available sampling methods."""

    SIMPLE_MONTE_CARLO = "simple"
    LATIN_HYPERCUBE = "latin_hypercube"
    MEDIAN_LATIN_HYPERCUBE = "median_latin_hypercube"
    SOBOL = "sobol"


class DistributionType(Enum):
    """Available return distributions."""

    NORMAL = "normal"
    LOG_NORMAL = "log_normal"
    STUDENT_T = "student_t"  # Fat-tailed
    HISTORICAL = "historical"  # Bootstrap from historical data


@dataclass
class MarketRegime:
    """Parameters for a market regime (bull/bear)."""

    name: str
    mean_return: float
    std_dev: float
    probability: float  # Probability of being in this regime


@dataclass
class SensitivityResult:
    """Results from sensitivity analysis."""

    variable_name: str
    base_value: float
    low_value: float
    high_value: float
    low_result: float  # Success rate at low value
    high_result: float  # Success rate at high value
    range_impact: float  # high_result - low_result
    importance_score: float  # Rank correlation coefficient


@dataclass
class TornadoChartData:
    """Data for tornado chart visualization."""

    variables: list[str]
    base_success_rate: float
    low_impacts: list[float]  # Negative values (downside from base)
    high_impacts: list[float]  # Positive values (upside from base)
    sorted_indices: list[int]  # Indices sorted by total impact


class AdvancedMonteCarloEngine:
    """
    Advanced Monte Carlo engine with multiple sampling methods and distributions.

    Implements best practices from Monte Carlo literature including:
    - Latin Hypercube Sampling for better coverage with fewer samples
    - Fat-tailed distributions for more realistic market modeling
    - Sensitivity analysis for understanding key risk drivers
    """

    def __init__(
        self,
        mean: float = 0.07,
        std_dev: float = 0.15,
        seed: Optional[int] = None,
        sampling_method: SamplingMethod = SamplingMethod.LATIN_HYPERCUBE,
        distribution_type: DistributionType = DistributionType.LOG_NORMAL,
        # Student-t with df=5 produces heavier tails than normal distribution,
        # better matching empirical market return distributions (Cont, 2001).
        # df=3 would be more extreme; df=30+ approaches normal.
        degrees_of_freedom: int = 5,  # For Student-t distribution
    ):
        """
        Initialize advanced Monte Carlo engine.

        Args:
            mean: Expected annual return (arithmetic mean)
            std_dev: Standard deviation of returns
            seed: Random seed for reproducibility
            sampling_method: Method for generating samples
            distribution_type: Distribution to use for returns
            degrees_of_freedom: Degrees of freedom for Student-t distribution
        """
        self.mean = mean
        self.std_dev = std_dev
        self.seed = seed
        self.rng = np.random.default_rng(seed)
        self.sampling_method = sampling_method
        self.distribution_type = distribution_type
        self.degrees_of_freedom = degrees_of_freedom

        # Historical S&P 500 annual returns (1928-2023, source: NYU Stern/Damodaran)
        _FALLBACK_RETURNS = np.array(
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
                0.2892,
                -0.1102,
                -0.1067,
                0.1982,
                0.2534,
                0.1936,
                0.3582,
                0.0024,
                -0.1078,
                0.0575,
                0.1831,
                0.2368,
                0.1845,
                -0.0106,
                0.5256,
                0.3262,
                0.0744,
                -0.1046,
                0.4372,
                0.1206,
                0.0034,
                0.2664,
                -0.0881,
                0.2261,
                0.1642,
                0.1256,
                -0.0997,
                0.2380,
                0.1081,
                -0.0824,
                0.0356,
                0.1422,
                0.1898,
                -0.1431,
                -0.2590,
                0.3700,
                0.2383,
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
                0.1652,
                0.3156,
                -0.0310,
                0.3048,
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
                0.2868,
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
                0.2861,
                -0.1811,
                0.2837,
                -0.1900,
                0.2400,
            ]
        )
        self.historical_returns = self._load_historical_returns(_FALLBACK_RETURNS)
        assert len(self.historical_returns) > 50, "Need 50+ years of historical data"

    @staticmethod
    def _load_historical_returns(fallback: NDArray[np.float64]) -> NDArray[np.float64]:
        """Load S&P 500 annual returns from JSON, falling back to hardcoded data."""
        data_path = (
            Path(__file__).parent.parent.parent.parent
            / "data"
            / "sp500_annual_returns.json"
        )
        if data_path.exists():
            with open(data_path) as f:
                return np.array(json.load(f))
        return fallback

    def generate_returns(
        self,
        n_simulations: int,
        n_years: int,
    ) -> NDArray[np.float64]:
        """
        Generate return matrix using configured sampling method and distribution.

        Args:
            n_simulations: Number of simulation runs
            n_years: Number of years per simulation

        Returns:
            Array of shape (n_simulations, n_years) with annual returns
        """
        if self.sampling_method == SamplingMethod.SIMPLE_MONTE_CARLO:
            samples = self._generate_simple_samples(n_simulations, n_years)
        elif self.sampling_method == SamplingMethod.LATIN_HYPERCUBE:
            samples = self._generate_lhs_samples(
                n_simulations, n_years, use_median=False
            )
        elif self.sampling_method == SamplingMethod.MEDIAN_LATIN_HYPERCUBE:
            samples = self._generate_lhs_samples(
                n_simulations, n_years, use_median=True
            )
        elif self.sampling_method == SamplingMethod.SOBOL:
            samples = self._generate_sobol_samples(n_simulations, n_years)
        else:
            samples = self._generate_simple_samples(n_simulations, n_years)

        return self._transform_to_returns(samples)

    def _generate_simple_samples(
        self, n_simulations: int, n_years: int
    ) -> NDArray[np.float64]:
        """Generate simple random samples (standard Monte Carlo)."""
        return self.rng.random((n_simulations, n_years))

    def _generate_lhs_samples(
        self,
        n_simulations: int,
        n_years: int,
        use_median: bool = False,
    ) -> NDArray[np.float64]:
        """
        Generate Latin Hypercube samples.

        Latin Hypercube divides each dimension into n equal intervals and
        ensures exactly one sample in each interval per dimension.
        This provides more uniform coverage than simple random sampling.

        Args:
            n_simulations: Number of samples
            n_years: Number of dimensions (years)
            use_median: If True, use median of each interval (more accurate)
                       If False, use random point within interval
        """
        samples = np.zeros((n_simulations, n_years))

        for year in range(n_years):
            # Create interval boundaries
            intervals = np.linspace(0, 1, n_simulations + 1)

            if use_median:
                # Median Latin Hypercube: use center of each interval
                points = (intervals[:-1] + intervals[1:]) / 2
            else:
                # Standard LHS: random point within each interval
                points = intervals[:-1] + self.rng.random(n_simulations) / n_simulations

            # NOTE: Shuffling after LHS generation. This preserves marginal stratification
            # but breaks the ordered structure. A stratified permutation would be more
            # appropriate for preserving negative correlation.
            self.rng.shuffle(points)
            samples[:, year] = points

        return samples

    def _generate_sobol_samples(
        self,
        n_simulations: int,
        n_years: int,
    ) -> NDArray[np.float64]:
        """
        Generate Sobol quasi-random samples.

        Sobol sequences provide even more uniform coverage than LHS
        for lower-dimensional problems (typically < 7 dimensions).
        For high dimensions, LHS is often preferred.
        """
        # Use scipy's Sobol sampler
        sampler = qmc.Sobol(d=min(n_years, 21201), scramble=True, seed=self.seed)

        # Generate samples
        samples = sampler.random(n_simulations)

        # If we need more years than Sobol supports, extend with LHS
        if n_years > 21201:
            extra_years = n_years - 21201
            extra_samples = self._generate_lhs_samples(n_simulations, extra_years)
            samples = np.concatenate([samples, extra_samples], axis=1)
        elif n_years < samples.shape[1]:
            samples = samples[:, :n_years]

        return samples

    def _transform_to_returns(
        self,
        uniform_samples: NDArray[np.float64],
    ) -> NDArray[np.float64]:
        """
        Transform uniform [0,1] samples to returns based on distribution type.
        """
        if self.distribution_type == DistributionType.NORMAL:
            return self._transform_normal(uniform_samples)
        elif self.distribution_type == DistributionType.LOG_NORMAL:
            return self._transform_lognormal(uniform_samples)
        elif self.distribution_type == DistributionType.STUDENT_T:
            return self._transform_student_t(uniform_samples)
        elif self.distribution_type == DistributionType.HISTORICAL:
            return self._transform_historical(uniform_samples)
        else:
            return self._transform_lognormal(uniform_samples)

    def _transform_normal(
        self,
        uniform_samples: NDArray[np.float64],
    ) -> NDArray[np.float64]:
        """Transform to normal distribution."""
        # Use inverse CDF (percent point function)
        z_scores = stats.norm.ppf(uniform_samples)
        returns = self.mean + self.std_dev * z_scores

        # Cap returns at -99% (can't lose more than everything)
        returns = np.maximum(returns, -0.99)
        return returns

    def _transform_lognormal(
        self,
        uniform_samples: NDArray[np.float64],
    ) -> NDArray[np.float64]:
        """Transform to log-normal distribution."""
        # Convert arithmetic mean/std to log-normal parameters (exact moment matching)
        from retire.engine._lognormal import compute_lognormal_params

        mu, sigma = compute_lognormal_params(self.mean, self.std_dev)

        # Transform uniform to log-normal
        z_scores = stats.norm.ppf(uniform_samples)
        log_returns = mu + sigma * z_scores
        returns = np.exp(log_returns) - 1

        return returns

    def _transform_student_t(
        self,
        uniform_samples: NDArray[np.float64],
    ) -> NDArray[np.float64]:
        """
        Transform to Student-t distribution (fat-tailed).

        Student-t distribution has heavier tails than normal, which better
        captures the observed frequency of extreme market events.
        """
        # Use inverse CDF of Student-t
        t_values = stats.t.ppf(uniform_samples, df=self.degrees_of_freedom)

        # Scale to match desired mean and std
        # Student-t variance = df / (df - 2) for df > 2
        t_std = np.sqrt(self.degrees_of_freedom / (self.degrees_of_freedom - 2))
        returns = self.mean + (self.std_dev / t_std) * t_values

        # Cap returns
        returns = np.maximum(returns, -0.99)
        return returns

    def _transform_historical(
        self,
        uniform_samples: NDArray[np.float64],
    ) -> NDArray[np.float64]:
        """
        Bootstrap from historical returns.

        Uses actual historical market returns, preserving the true
        distribution including fat tails and skewness.
        """
        # Map uniform samples to indices in historical data
        n_historical = len(self.historical_returns)
        indices = (uniform_samples * n_historical).astype(int)
        indices = np.clip(indices, 0, n_historical - 1)

        returns = self.historical_returns[indices]

        # Scale to match desired mean and std (optional)
        hist_mean = np.mean(self.historical_returns)
        hist_std = np.std(self.historical_returns)

        # Standardize and rescale
        returns = (returns - hist_mean) / hist_std * self.std_dev + self.mean

        return returns

    def generate_with_regimes(
        self,
        n_simulations: int,
        n_years: int,
        regimes: list[MarketRegime],
        transition_matrix: NDArray[np.float64],
    ) -> NDArray[np.float64]:
        """
        Generate returns with Markov chain regime switching.

        Models markets as switching between different regimes (e.g., bull, bear, crisis)
        with specified transition probabilities.

        Args:
            n_simulations: Number of simulation runs
            n_years: Number of years per simulation
            regimes: List of market regimes with their parameters
            transition_matrix: Matrix of transition probabilities between regimes
                             Shape: (n_regimes, n_regimes), rows sum to 1

        Returns:
            Array of shape (n_simulations, n_years) with annual returns
        """
        n_regimes = len(regimes)
        returns = np.zeros((n_simulations, n_years))

        # Initialize regime based on stationary distribution
        # Find stationary distribution by solving π = π * P
        eigenvalues, eigenvectors = np.linalg.eig(transition_matrix.T)
        stationary_idx = np.argmin(np.abs(eigenvalues - 1))
        stationary_dist = np.real(eigenvectors[:, stationary_idx])
        stationary_dist = stationary_dist / stationary_dist.sum()

        # Initial regime for each simulation
        current_regime = self.rng.choice(
            n_regimes, size=n_simulations, p=stationary_dist
        )

        for year in range(n_years):
            # Generate returns based on current regime
            for regime_idx, regime in enumerate(regimes):
                mask = current_regime == regime_idx
                n_in_regime = np.sum(mask)
                if n_in_regime > 0:
                    regime_returns = self.rng.normal(
                        regime.mean_return, regime.std_dev, n_in_regime
                    )
                    returns[mask, year] = regime_returns

            # Transition to next regime
            transitions = self.rng.random(n_simulations)
            cumulative_probs = np.cumsum(transition_matrix, axis=1)

            for sim in range(n_simulations):
                curr = current_regime[sim]
                # Find next regime based on transition probabilities
                next_regime = np.searchsorted(cumulative_probs[curr], transitions[sim])
                current_regime[sim] = min(next_regime, n_regimes - 1)

        return returns

    def generate_historical_sequences(
        self,
        n_simulations: int,
        n_years: int,
        allow_overlap: bool = True,
    ) -> NDArray[np.float64]:
        """
        Generate returns by sampling actual historical sequences.

        This preserves year-to-year correlation patterns that exist
        in actual market history.

        Args:
            n_simulations: Number of sequences to generate
            n_years: Years per sequence
            allow_overlap: If True, sequences can overlap
                          If False, requires enough historical data
        """
        n_historical = len(self.historical_returns)
        returns = np.zeros((n_simulations, n_years))

        if not allow_overlap and n_years > n_historical:
            raise ValueError(
                f"Not enough historical data for {n_years} years without overlap"
            )

        for sim in range(n_simulations):
            if allow_overlap:
                # Random start point with wraparound
                start = self.rng.integers(0, n_historical)
                indices = [(start + i) % n_historical for i in range(n_years)]
            else:
                # Non-overlapping contiguous sequences
                max_start = n_historical - n_years
                start = self.rng.integers(0, max_start + 1)
                indices = list(range(start, start + n_years))

            returns[sim, :] = self.historical_returns[indices]

        return returns


class SensitivityAnalyzer:
    """
    Performs sensitivity and importance analysis on Monte Carlo simulations.

    Implements:
    - Tornado charts: Shows impact of varying each input on the output
    - Importance analysis: Ranks inputs by their contribution to output uncertainty
    - Value of information: Estimates the value of reducing uncertainty in each input
    """

    def __init__(self, base_simulator: Callable):
        """
        Initialize analyzer.

        Args:
            base_simulator: Function that takes parameters and returns success rate
        """
        self.base_simulator = base_simulator

    def run_tornado_analysis(
        self,
        base_params: dict,
        variable_ranges: dict[str, tuple[float, float, str]],
        n_simulations: int = 10000,
    ) -> TornadoChartData:
        """
        Run tornado chart analysis.

        For each variable, runs simulations at low and high values while
        holding other variables at their base values.

        Args:
            base_params: Dictionary of base parameter values
            variable_ranges: Dictionary mapping variable names to
                           (low_value, high_value, display_name) tuples
            n_simulations: Number of simulations per run

        Returns:
            TornadoChartData with sorted results
        """
        # Get base success rate
        base_success_rate = self.base_simulator(base_params, n_simulations)

        variables = []
        low_impacts = []
        high_impacts = []

        for var_name, (low_val, high_val, display_name) in variable_ranges.items():
            # Test low value
            low_params = base_params.copy()
            low_params[var_name] = low_val
            low_success = self.base_simulator(low_params, n_simulations)

            # Test high value
            high_params = base_params.copy()
            high_params[var_name] = high_val
            high_success = self.base_simulator(high_params, n_simulations)

            variables.append(display_name)
            low_impacts.append(low_success - base_success_rate)
            high_impacts.append(high_success - base_success_rate)

        # Sort by total impact (absolute range)
        total_impacts = [abs(h - l) for h, l in zip(high_impacts, low_impacts)]
        sorted_indices = sorted(
            range(len(total_impacts)), key=lambda i: total_impacts[i], reverse=True
        )

        return TornadoChartData(
            variables=variables,
            base_success_rate=base_success_rate,
            low_impacts=low_impacts,
            high_impacts=high_impacts,
            sorted_indices=sorted_indices,
        )

    def run_importance_analysis(
        self,
        parameter_samples: NDArray[np.float64],
        parameter_names: list[str],
        results: NDArray[np.float64],
    ) -> list[SensitivityResult]:
        """
        Run importance analysis using rank correlation.

        Measures the contribution of each uncertain input to the
        uncertainty in the output using Spearman rank correlation.

        Args:
            parameter_samples: Array of shape (n_samples, n_parameters)
            parameter_names: Names of the parameters
            results: Array of shape (n_samples,) with simulation results

        Returns:
            List of SensitivityResult sorted by importance
        """
        n_params = parameter_samples.shape[1]
        importance_results = []

        for i, name in enumerate(parameter_names):
            param_values = parameter_samples[:, i]

            # Calculate Spearman rank correlation
            correlation, _ = stats.spearmanr(param_values, results)

            # Get statistics
            base_value = np.median(param_values)
            low_value = np.percentile(param_values, 10)
            high_value = np.percentile(param_values, 90)

            # Estimate impact on results at low/high values
            low_mask = param_values <= np.percentile(param_values, 25)
            high_mask = param_values >= np.percentile(param_values, 75)

            low_result = np.mean(results[low_mask]) if np.any(low_mask) else np.nan
            high_result = np.mean(results[high_mask]) if np.any(high_mask) else np.nan

            importance_results.append(
                SensitivityResult(
                    variable_name=name,
                    base_value=base_value,
                    low_value=low_value,
                    high_value=high_value,
                    low_result=low_result,
                    high_result=high_result,
                    range_impact=high_result - low_result
                    if not (np.isnan(low_result) or np.isnan(high_result))
                    else 0,
                    importance_score=abs(correlation)
                    if not np.isnan(correlation)
                    else 0,
                )
            )

        # Sort by importance score
        importance_results.sort(key=lambda x: x.importance_score, reverse=True)

        return importance_results

    def calculate_contribution_percentages(
        self,
        importance_results: list[SensitivityResult],
    ) -> dict[str, float]:
        """
        Calculate the percentage contribution of each variable to output uncertainty.

        Uses squared correlation coefficients (R²) to estimate variance contribution.
        """
        total_r_squared = sum(r.importance_score**2 for r in importance_results)

        if total_r_squared == 0:
            return {r.variable_name: 0.0 for r in importance_results}

        contributions = {}
        for result in importance_results:
            r_squared = result.importance_score**2
            contributions[result.variable_name] = (r_squared / total_r_squared) * 100

        return contributions
