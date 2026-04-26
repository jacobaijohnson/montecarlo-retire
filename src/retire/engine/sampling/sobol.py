"""Sobol quasi-random sequences and Brownian Bridge path construction.

Classes
-------
EnhancedSobol
    Scrambled Sobol sequences with O((log N)^d / N) convergence.
BrownianBridge
    Optimal QMC dimension assignment for path-dependent problems.
    Assigns lowest-discrepancy Sobol dimensions to critical path features.
    Reference: Caflisch, Morokoff, Owen (1997).
"""

from __future__ import annotations

from typing import Dict, List, Optional

import numpy as np
from numpy.typing import NDArray
from scipy import stats
from scipy.stats import qmc


class EnhancedSobol:
    """
    Enhanced Sobol sequences with scrambling and randomization.
    Convergence: O((log N)^d / N) vs O(N^(-1/2)) for standard MC
    """

    def __init__(self, d: int, scramble: bool = True, seed: Optional[int] = None) -> None:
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
        sampler = qmc.Sobol(d=min(n_years, 21201), scramble=self.scramble, seed=self.seed)
        uniform = sampler.random(n_simulations)

        if n_years > 21201:
            lhs = qmc.LatinHypercube(d=n_years - 21201, seed=self.seed)
            extra = lhs.random(n_simulations)
            uniform = np.hstack([uniform, extra])
        elif n_years < uniform.shape[1]:
            uniform = uniform[:, :n_years]

        uniform = np.clip(uniform, 1e-10, 1 - 1e-10)

        if distribution == "lognormal":
            variance = std ** 2
            mu = np.log(1 + mean) - variance / 2
            sigma = np.sqrt(np.log(1 + variance / (1 + mean) ** 2))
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


class BrownianBridge:
    """
    Brownian Bridge path construction for quasi-Monte Carlo.

    Instead of generating paths sequentially (t1, t2, ..., tN), the Brownian
    Bridge generates the final point first, then midpoints, then quarters, etc.

    This assigns the lowest-discrepancy Sobol dimensions to the most important
    structural features of the path (overall trend, major moves), relegating
    high-frequency noise to higher dimensions where Sobol quality degrades.

    Benefits:
    - "Effective dimension reduction" — critical path features use best dimensions
    - Dramatically improved convergence for path-dependent options
    - Especially important for Asian options, barrier options, and time-series risk

    Reference: Caflisch, Morokoff, Owen (1997) "Valuation of Mortgage-Backed
    Securities Using Brownian Bridges to Reduce Effective Dimension"
    """

    def __init__(self, n_steps: int, seed: Optional[int] = None) -> None:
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

    def _build_bridge_structure(self) -> None:
        """
        Build the bridge construction order using bisection.

        The order determines which time point is generated at each step:
        Step 1: Generate t_N (final point) — uses Sobol dimension 1
        Step 2: Generate t_{N/2} (midpoint) — uses Sobol dimension 2
        Step 3-4: Generate t_{N/4} and t_{3N/4} — uses dimensions 3-4
        etc.
        """
        n = self.n_steps

        self.bridge_index = np.zeros(n, dtype=np.int64)
        self.left_index = np.zeros(n, dtype=np.int64)
        self.right_index = np.zeros(n, dtype=np.int64)
        self.left_weight = np.zeros(n)
        self.right_weight = np.zeros(n)
        self.std_dev = np.zeros(n)

        queue = [(0, n, -1, -1)]
        construction_step = 0
        generated_at_step: dict = {}

        while queue and construction_step < n:
            left_t, right_t, left_gen, right_gen = queue.pop(0)

            if right_t - left_t <= 0:
                continue

            if right_t - left_t == 1:
                mid_t = right_t
            else:
                if construction_step == 0:
                    mid_t = n
                else:
                    mid_t = (left_t + right_t) // 2
                    if mid_t == left_t:
                        mid_t = right_t

            if mid_t <= 0 or mid_t > n:
                continue

            if mid_t - 1 in generated_at_step:
                continue

            self.bridge_index[construction_step] = mid_t - 1
            self.left_index[construction_step] = left_t - 1 if left_t > 0 else -1
            self.right_index[construction_step] = (
                right_t - 1 if right_t <= n and right_t != mid_t else -1
            )

            if left_t == 0 and (right_t > n or right_t == mid_t):
                self.left_weight[construction_step] = 0.0
                self.right_weight[construction_step] = 0.0
                self.std_dev[construction_step] = np.sqrt(mid_t)
            elif left_t == 0:
                dt_left = mid_t
                dt_right = right_t - mid_t
                dt_total = right_t
                self.left_weight[construction_step] = 0.0
                self.right_weight[construction_step] = dt_left / dt_total
                self.std_dev[construction_step] = np.sqrt(dt_left * dt_right / dt_total)
            elif right_t > n or right_t == mid_t:
                dt = mid_t - left_t
                self.left_weight[construction_step] = 1.0
                self.right_weight[construction_step] = 0.0
                self.std_dev[construction_step] = np.sqrt(dt)
            else:
                dt_left = mid_t - left_t
                dt_right = right_t - mid_t
                dt_total = right_t - left_t
                self.left_weight[construction_step] = dt_right / dt_total
                self.right_weight[construction_step] = dt_left / dt_total
                self.std_dev[construction_step] = np.sqrt(dt_left * dt_right / dt_total)

            generated_at_step[mid_t - 1] = construction_step
            construction_step += 1

            if mid_t - left_t > 1:
                queue.append((left_t, mid_t, left_gen, construction_step - 1))
            if right_t - mid_t > 1:
                queue.append((mid_t, right_t, construction_step - 1, right_gen))

        # Simplified approach: just use a proper bisection order
        self._build_simple_bridge()

    def _build_simple_bridge(self) -> None:
        """Simplified bridge structure using standard bisection."""
        n = self.n_steps

        self.bridge_index = np.zeros(n, dtype=np.int64)
        self.left_index = np.zeros(n, dtype=np.int64)
        self.right_index = np.zeros(n, dtype=np.int64)
        self.left_weight = np.zeros(n)
        self.right_weight = np.zeros(n)
        self.std_dev = np.zeros(n)

        generated: dict = {0: -1}
        to_generate = [(1, n)]
        step = 0

        while to_generate and step < n:
            left_b, target = to_generate.pop(0)

            if target in generated:
                continue

            left_neighbor = max([t for t in generated.keys() if t < target], default=0)
            right_neighbor = min(
                [t for t in generated.keys() if t > target], default=None
            )

            self.bridge_index[step] = target - 1

            if right_neighbor is None:
                dt = target - left_neighbor
                self.left_index[step] = left_neighbor - 1 if left_neighbor > 0 else -1
                self.right_index[step] = -1
                self.left_weight[step] = 1.0
                self.right_weight[step] = 0.0
                self.std_dev[step] = np.sqrt(dt)
            else:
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

            mid_left = (left_neighbor + target) // 2
            mid_right = (target + (right_neighbor if right_neighbor else n + 1)) // 2

            if mid_left > left_neighbor and mid_left not in generated:
                to_generate.append((left_neighbor, mid_left))
            if right_neighbor and mid_right < right_neighbor and mid_right not in generated:
                to_generate.append((target, mid_right))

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

        This reorders Sobol/QMC dimensions for optimal path construction.

        Args:
            z: Standard normal increments, shape (n_paths, n_steps)
            dt: Time step size (default 1.0 for annual)

        Returns:
            Brownian motion paths, shape (n_paths, n_steps)
        """
        n_paths, n_steps = z.shape
        assert n_steps == self.n_steps, f"Expected {self.n_steps} steps, got {n_steps}"

        W = np.zeros((n_paths, n_steps))

        for step in range(n_steps):
            target_idx = self.bridge_index[step]
            left_idx = self.left_index[step]
            right_idx = self.right_index[step]

            left_val = W[:, left_idx] if left_idx >= 0 else 0.0
            right_val = W[:, right_idx] if right_idx >= 0 else 0.0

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
            sampler = qmc.Sobol(d=self.n_steps, scramble=True, seed=seed)
            u = sampler.random(n_paths)
            u = np.clip(u, 1e-10, 1 - 1e-10)
            z = stats.norm.ppf(u)
        else:
            z = rng.standard_normal((n_paths, self.n_steps))

        W = self.transform_increments(z, dt)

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
        S = self.generate_paths(
            n_paths=n_paths,
            mu=mean,
            sigma=std,
            dt=1.0,
            S0=1.0,
            use_sobol=use_sobol,
            seed=seed,
        )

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
        results: Dict[str, List[float]] = {
            "n_paths": n_paths_list,
            "bridge_std": [],
            "sequential_std": [],
        }

        for n in n_paths_list:
            returns_bridge = bridge.generate_returns(n, use_sobol=True, seed=seed)
            final_wealth_bridge = np.prod(1 + returns_bridge, axis=1)

            sampler = qmc.Sobol(d=n_steps, scramble=True, seed=seed)
            u = sampler.random(n)
            u = np.clip(u, 1e-10, 1 - 1e-10)
            z = stats.norm.ppf(u)
            returns_seq = 0.07 + 0.15 * z
            final_wealth_seq = np.prod(1 + returns_seq, axis=1)

            results["bridge_std"].append(float(np.std(final_wealth_bridge)))
            results["sequential_std"].append(float(np.std(final_wealth_seq)))

        return results
