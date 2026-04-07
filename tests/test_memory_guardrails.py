"""Tests for cross-platform memory guardrails."""

from retire.engine.memory_guardrails import (
    estimate_simulation_memory,
    get_available_memory,
    check_memory_budget,
    calculate_max_safe_sims,
    MemoryEstimate,
)


class TestEstimateSimulationMemory:

    def test_returns_memory_estimate(self):
        est = estimate_simulation_memory(1000, 30, n_workers=1)
        assert isinstance(est, MemoryEstimate)
        assert est.total_bytes > 0

    def test_scales_linearly_with_sims(self):
        est_1k = estimate_simulation_memory(1000, 30, n_workers=1)
        est_10k = estimate_simulation_memory(10000, 30, n_workers=1)
        ratio = est_10k.total_bytes / est_1k.total_bytes
        assert 9.5 < ratio < 10.5  # ~10x for 10x sims

    def test_scales_linearly_with_years(self):
        est_30y = estimate_simulation_memory(1000, 30, n_workers=1)
        est_60y = estimate_simulation_memory(1000, 60, n_workers=1)
        ratio = est_60y.total_bytes / est_30y.total_bytes
        assert 1.8 < ratio < 2.2  # ~2x for 2x years

    def test_workers_increase_estimate(self):
        est_1w = estimate_simulation_memory(100000, 30, n_workers=1)
        est_4w = estimate_simulation_memory(100000, 30, n_workers=4)
        assert est_4w.total_bytes > est_1w.total_bytes

    def test_known_value_1m_sims(self):
        """1M sims x 60 years should be roughly 2-6 GB with 1 worker."""
        est = estimate_simulation_memory(1_000_000, 60, n_workers=1)
        assert 1.5 < est.total_gb < 8.0

    def test_base_bytes_independent_of_workers(self):
        est_1w = estimate_simulation_memory(5000, 30, n_workers=1)
        est_8w = estimate_simulation_memory(5000, 30, n_workers=8)
        assert est_1w.base_bytes == est_8w.base_bytes

    def test_worker_bytes_scales_with_workers(self):
        est_2w = estimate_simulation_memory(5000, 30, n_workers=2)
        est_4w = estimate_simulation_memory(5000, 30, n_workers=4)
        ratio = est_4w.worker_bytes / est_2w.worker_bytes
        assert 1.9 < ratio < 2.1  # ~2x for 2x workers

    def test_total_equals_base_plus_worker(self):
        est = estimate_simulation_memory(10000, 40, n_workers=3)
        assert est.total_bytes == est.base_bytes + est.worker_bytes

    def test_total_gb_matches_total_bytes(self):
        est = estimate_simulation_memory(50000, 25, n_workers=2)
        expected_gb = est.total_bytes / (1024**3)
        assert abs(est.total_gb - expected_gb) < 1e-9


class TestGetAvailableMemory:

    def test_returns_positive_on_current_platform(self):
        mem = get_available_memory()
        assert mem > 0

    def test_returns_reasonable_value(self):
        mem = get_available_memory()
        assert mem > 100 * 1024 * 1024  # At least 100 MB
        assert mem < 2048 * 1024 * 1024 * 1024  # Less than 2 TB


class TestCheckMemoryBudget:

    def test_small_sim_passes(self):
        ok, msg, max_safe = check_memory_budget(1000, 30, n_workers=1)
        assert ok is True
        assert max_safe > 0

    def test_absurd_sim_fails(self):
        ok, msg, max_safe = check_memory_budget(1_000_000_000, 60, n_workers=1)
        assert ok is False
        assert max_safe < 1_000_000_000
        assert max_safe > 0

    def test_max_safe_is_usable(self):
        """max_safe from a failed check should itself pass."""
        ok, msg, max_safe = check_memory_budget(1_000_000_000, 60, n_workers=1)
        if not ok and max_safe > 0:
            ok2, _, _ = check_memory_budget(max_safe, 60, n_workers=1)
            assert ok2 is True

    def test_message_contains_info(self):
        _, msg, _ = check_memory_budget(1000, 30, n_workers=1)
        assert "Memory" in msg or "memory" in msg


class TestCalculateMaxSafeSims:

    def test_returns_positive_for_reasonable_memory(self):
        max_sims = calculate_max_safe_sims(4 * 1024**3, 60, n_workers=1)
        assert max_sims > 0

    def test_scales_with_memory(self):
        max_4gb = calculate_max_safe_sims(4 * 1024**3, 60, n_workers=1)
        max_8gb = calculate_max_safe_sims(8 * 1024**3, 60, n_workers=1)
        assert max_8gb > max_4gb

    def test_fewer_years_allows_more_sims(self):
        max_30y = calculate_max_safe_sims(4 * 1024**3, 30, n_workers=1)
        max_60y = calculate_max_safe_sims(4 * 1024**3, 60, n_workers=1)
        assert max_30y > max_60y

    def test_more_workers_reduces_max_sims(self):
        max_1w = calculate_max_safe_sims(4 * 1024**3, 30, n_workers=1)
        max_4w = calculate_max_safe_sims(4 * 1024**3, 30, n_workers=4)
        assert max_1w > max_4w

    def test_zero_memory_returns_zero(self):
        assert calculate_max_safe_sims(0, 30, n_workers=1) == 0

    def test_zero_years_returns_zero(self):
        assert calculate_max_safe_sims(4 * 1024**3, 0, n_workers=1) == 0

    def test_negative_memory_returns_zero(self):
        assert calculate_max_safe_sims(-1, 30, n_workers=1) == 0
