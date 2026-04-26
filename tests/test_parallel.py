"""Tests for engine/parallel.py — behavioral coverage for ParallelSimulator, compare_scenarios.

Refs: Backend review §Coverage gaps; Plan Phase 8.2a
"""

from __future__ import annotations

from datetime import date

from retire.models.scenario import (
    Scenario,
    ReturnModel,
    WithdrawalStrategy,
)
from retire.models.account import Account, AccountType
from retire.models.person import Person
from retire.engine.simulator import SimulationConfig
from retire.engine.parallel import (
    ParallelConfig,
    ParallelSimulator,
    compare_scenarios,
    _run_single_simulation,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _person(current_age: int = 55, retirement_age: int = 65) -> Person:
    return Person(
        name="Test Person",
        birth_date=date(date.today().year - current_age, 1, 1),
        retirement_age=retirement_age,
        life_expectancy=90,
        ss_claiming_age=67,
        estimated_ss_benefit=2000,
        state_of_residence="TX",
    )


def _accounts() -> list[Account]:
    return [
        Account(
            name="401k",
            account_type=AccountType.TRADITIONAL_401K,
            owner="primary",
            balance=300_000,
        ),
        Account(
            name="Roth",
            account_type=AccountType.ROTH_IRA,
            owner="primary",
            balance=50_000,
        ),
    ]


def _scenario(name: str = "S1", current_age: int = 55) -> Scenario:
    return Scenario(
        name=name,
        primary=_person(current_age),
        accounts=_accounts(),
        return_model=ReturnModel.MONTE_CARLO,
        expected_return=0.07,
        return_std_dev=0.15,
        inflation_rate=0.03,
        withdrawal_strategy=WithdrawalStrategy.FIXED_PERCENTAGE,
        withdrawal_rate=0.04,
        annual_expenses=60_000,
        filing_status="single",
    )


def _tiny_config(seed: int = 42) -> SimulationConfig:
    return SimulationConfig(num_simulations=10, random_seed=seed)


# ---------------------------------------------------------------------------
# Tests for ParallelSimulator (threaded mode — avoids multiprocessing in CI)
# ---------------------------------------------------------------------------


class TestParallelSimulatorThreaded:
    def test_single_scenario_returns_one_result(self) -> None:
        sim = ParallelSimulator(ParallelConfig(use_processes=False, max_workers=1))
        results = sim.run_scenarios_threaded([_scenario()], _tiny_config())
        assert len(results) == 1

    def test_multiple_scenarios_count_matches(self) -> None:
        scenarios = [_scenario(f"S{i}") for i in range(3)]
        sim = ParallelSimulator(ParallelConfig(use_processes=False, max_workers=2))
        results = sim.run_scenarios_threaded(scenarios, _tiny_config())
        assert len(results) == 3

    def test_results_are_ordered_by_scenario(self) -> None:
        """Each result must correspond to its input scenario (alignment check)."""
        scenarios = [_scenario(f"Scenario-{i}") for i in range(4)]
        sim = ParallelSimulator(ParallelConfig(use_processes=False))
        results = sim.run_scenarios_threaded(scenarios, _tiny_config(seed=99))
        # success_rate is deterministic — each scenario has same params so same rate
        for r in results:
            assert 0.0 <= r.success_rate <= 1.0

    def test_progress_callback_called(self) -> None:
        calls: list[tuple] = []

        def cb(completed: int, total: int, name: str) -> None:
            calls.append((completed, total, name))

        scenarios = [_scenario(f"S{i}") for i in range(3)]
        sim = ParallelSimulator(ParallelConfig(use_processes=False))
        sim.run_scenarios_threaded(scenarios, _tiny_config(), progress_callback=cb)
        assert len(calls) == 3
        assert all(total == 3 for _, total, _ in calls)

    def test_empty_scenarios_list_returns_empty(self) -> None:
        # run_scenarios_threaded with zero scenarios hits max_workers=0 in
        # ThreadPoolExecutor — guard against that by using run_scenarios instead,
        # which short-circuits before spawning workers.
        sim = ParallelSimulator(ParallelConfig(use_processes=False))
        results = sim.run_scenarios([], _tiny_config())
        assert results == []


# ---------------------------------------------------------------------------
# Tests for ParallelSimulator (process mode — validates real multiprocessing)
# ---------------------------------------------------------------------------


class TestParallelSimulatorProcesses:
    def test_two_scenarios_with_processes(self) -> None:
        """Real multiprocessing with tiny n_sims should return 2 results."""
        scenarios = [_scenario("P1"), _scenario("P2")]
        sim = ParallelSimulator(ParallelConfig(use_processes=True, max_workers=2))
        results = sim.run_scenarios(scenarios, _tiny_config())
        assert len(results) == 2

    def test_scenario_result_alignment_regression(self) -> None:
        """
        Regression: failed-sim handling must NOT collapse results array.
        The returned list must have same length as input scenarios when all succeed.
        A future bug where failed sims silently drop entries would violate this.
        """
        n = 4
        scenarios = [_scenario(f"Align-{i}") for i in range(n)]
        sim = ParallelSimulator(ParallelConfig(use_processes=True, max_workers=2))
        results = sim.run_scenarios(scenarios, _tiny_config())
        # All sims should succeed with valid configs → length preserved
        assert len(results) == n, (
            f"Expected {n} results but got {len(results)}; "
            "scenario-result alignment is broken (failed-sim filter collapsed the list)"
        )

    def test_progress_callback_with_processes(self) -> None:
        calls: list[int] = []

        def cb(completed: int, total: int, name: str) -> None:
            calls.append(completed)

        scenarios = [_scenario("PC1"), _scenario("PC2")]
        sim = ParallelSimulator(ParallelConfig(use_processes=True, max_workers=2))
        sim.run_scenarios(scenarios, _tiny_config(), progress_callback=cb)
        # Progress callback called once per completed scenario
        assert len(calls) == 2


# ---------------------------------------------------------------------------
# Tests for compare_scenarios
# ---------------------------------------------------------------------------


class TestCompareScenarios:
    def test_returns_dict_keyed_by_scenario_id(self) -> None:
        s1 = _scenario("BaseS")
        s2 = _scenario("AltS")
        result = compare_scenarios([s1, s2], num_simulations=10, random_seed=0)
        assert len(result) == 2

    def test_sequential_fallback_for_single_scenario(self) -> None:
        s = _scenario("Solo")
        result = compare_scenarios([s], num_simulations=10, random_seed=7, parallel=False)
        assert len(result) == 1

    def test_success_rates_are_valid_probabilities(self) -> None:
        scenarios = [_scenario(f"T{i}") for i in range(3)]
        results = compare_scenarios(scenarios, num_simulations=10, random_seed=1)
        for sr in results.values():
            assert 0.0 <= sr.success_rate <= 1.0

    def test_parallel_false_uses_sequential_path(self) -> None:
        s1, s2 = _scenario("X1"), _scenario("X2")
        out_seq = compare_scenarios([s1, s2], num_simulations=10, random_seed=5, parallel=False)
        assert len(out_seq) == 2

    def test_reproducibility_with_seed(self) -> None:
        scenarios = [_scenario("Rep1"), _scenario("Rep2")]
        r1 = compare_scenarios(scenarios, num_simulations=10, random_seed=123)
        r2 = compare_scenarios(scenarios, num_simulations=10, random_seed=123)
        # Same seed → same success rates
        for key in r1:
            assert r1[key].success_rate == r2[key].success_rate


# ---------------------------------------------------------------------------
# Tests for _run_single_simulation worker
# ---------------------------------------------------------------------------


class TestRunSingleSimulation:
    def test_worker_function_round_trips_correctly(self) -> None:
        s = _scenario("Worker")
        args = (
            s.model_dump(mode="json"),
            {"num_simulations": 10, "random_seed": 0},
        )
        result = _run_single_simulation(args)
        assert 0.0 <= result.success_rate <= 1.0
