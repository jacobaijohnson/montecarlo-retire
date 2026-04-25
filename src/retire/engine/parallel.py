"""Parallel simulation execution for running multiple scenarios concurrently."""

import multiprocessing
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Optional, Callable

from retire.models.scenario import Scenario
from retire.models.simulation import SimulationResult
from retire.engine.simulator import Simulator, SimulationConfig


@dataclass
class ParallelConfig:
    """Configuration for parallel simulation execution."""

    max_workers: Optional[int] = None  # None = use all available CPUs
    use_processes: bool = True  # True = multiprocessing, False = threading
    batch_size: int = 1  # Number of scenarios per batch


def _run_single_simulation(args: tuple) -> SimulationResult:
    """
    Worker function for running a single simulation.

    Must be a module-level function for multiprocessing compatibility.
    """
    scenario_dict, config_dict = args

    # Reconstruct objects from dicts (needed for multiprocessing)
    from retire.models.scenario import Scenario
    from retire.engine.simulator import Simulator, SimulationConfig

    scenario = Scenario.model_validate(scenario_dict)
    config = SimulationConfig(
        num_simulations=config_dict["num_simulations"],
        random_seed=config_dict.get("random_seed"),
        # Note: progress_callback not supported across process boundaries
    )

    simulator = Simulator(scenario, config)
    return simulator.run()


class ParallelSimulator:
    """
    Run multiple scenario simulations in parallel.

    Uses ProcessPoolExecutor for CPU-bound Monte Carlo simulations
    to bypass Python's GIL and fully utilize multiple cores.
    """

    def __init__(self, config: Optional[ParallelConfig] = None):
        """
        Initialize parallel simulator.

        Args:
            config: Configuration for parallel execution
        """
        self.config = config or ParallelConfig()

    def run_scenarios(
        self,
        scenarios: list[Scenario],
        sim_config: SimulationConfig,
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
    ) -> list[SimulationResult]:
        """
        Run simulations for multiple scenarios in parallel.

        Args:
            scenarios: List of scenarios to simulate
            sim_config: Simulation configuration (same for all scenarios)
            progress_callback: Optional callback (scenario_index, total, scenario_name)

        Returns:
            List of SimulationResults in same order as input scenarios
        """
        total = len(scenarios)

        # Prepare arguments for worker processes
        # Convert to dicts since Pydantic models can't be pickled directly
        worker_args = [
            (
                scenario.model_dump(mode="json"),
                {
                    "num_simulations": sim_config.num_simulations,
                    "random_seed": sim_config.random_seed,
                },
            )
            for scenario in scenarios
        ]

        results: list[Optional[SimulationResult]] = [None] * total

        # Choose executor based on configuration
        ExecutorClass = (
            ProcessPoolExecutor if self.config.use_processes else ThreadPoolExecutor
        )
        # Use at most 75% of available CPUs to avoid starving the system
        max_workers = self.config.max_workers or max(1, min(multiprocessing.cpu_count() - 1, multiprocessing.cpu_count() * 3 // 4))

        with ExecutorClass(max_workers=max_workers) as executor:
            # Submit all tasks
            future_to_index = {
                executor.submit(_run_single_simulation, args): i
                for i, args in enumerate(worker_args)
            }

            # Collect results, logging individual failures instead of aborting batch
            completed = 0
            for future in as_completed(future_to_index):
                index = future_to_index[future]
                try:
                    results[index] = future.result()
                    completed += 1

                    if progress_callback:
                        progress_callback(
                            completed, total, scenarios[index].name
                        )
                except Exception as e:
                    import logging
                    logging.getLogger(__name__).error(f"Simulation batch failed: {e}")
                    # Continue with remaining futures instead of aborting

        # Return the full aligned list (keeping Nones for failed sims).
        # The caller is responsible for filtering (scenario, result) pairs where
        # result is not None, preserving scenario-to-result correspondence.
        return results

    def run_scenarios_threaded(
        self,
        scenarios: list[Scenario],
        sim_config: SimulationConfig,
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
    ) -> list[SimulationResult]:
        """
        Run simulations using threads (for I/O-bound operations or when
        multiprocessing is problematic).

        Note: Due to Python's GIL, this won't provide true parallelism for
        CPU-bound NumPy operations that don't release the GIL.
        """
        total = len(scenarios)
        results: list[Optional[SimulationResult]] = [None] * total

        def run_one(index: int, scenario: Scenario) -> tuple[int, SimulationResult]:
            simulator = Simulator(scenario, sim_config)
            return index, simulator.run()

        max_workers = self.config.max_workers or min(32, total)

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_index = {
                executor.submit(run_one, i, s): i for i, s in enumerate(scenarios)
            }

            completed = 0
            for future in as_completed(future_to_index):
                try:
                    index, result = future.result()
                    results[index] = result
                    completed += 1

                    if progress_callback:
                        progress_callback(completed, total, scenarios[index].name)
                except Exception as e:
                    index = future_to_index[future]
                    raise RuntimeError(
                        f"Simulation failed for scenario '{scenarios[index].name}': {e}"
                    ) from e

        return [r for r in results if r is not None]


def compare_scenarios(
    scenarios: list[Scenario],
    num_simulations: int = 1000,
    random_seed: Optional[int] = None,
    parallel: bool = True,
) -> dict[str, SimulationResult]:
    """
    Convenience function to compare multiple scenarios.

    Args:
        scenarios: Scenarios to compare
        num_simulations: Number of Monte Carlo runs per scenario
        random_seed: Optional seed for reproducibility
        parallel: Whether to run in parallel

    Returns:
        Dict mapping scenario ID to SimulationResult
    """
    sim_config = SimulationConfig(
        num_simulations=num_simulations,
        random_seed=random_seed,
    )

    if parallel and len(scenarios) > 1:
        runner = ParallelSimulator()
        aligned_results = runner.run_scenarios(scenarios, sim_config)
    else:
        # Run sequentially; align as (scenario, result) pairs with None placeholders
        aligned_results = []
        for scenario in scenarios:
            try:
                simulator = Simulator(scenario, sim_config)
                aligned_results.append(simulator.run())
            except Exception as e:
                import logging
                logging.getLogger(__name__).error(f"Sequential simulation failed: {e}")
                aligned_results.append(None)

    # Build dict, skipping failed (None) results to preserve scenario-ID alignment
    return {
        scenario.id or f"scenario_{i}": result
        for i, (scenario, result) in enumerate(zip(scenarios, aligned_results))
        if result is not None
    }
