"""
Tests for Glide Path Strategies.

Tests the various glide path allocation strategies for managing
sequence-of-returns risk:
- Rising Equity (Kitces/Pfau research)
- Declining Equity (Traditional)
- Bond Tent
- Static
"""

import numpy as np
import pytest

from retire.engine.modern_techniques import (
    GlidePathConfig,
    GlidePathType,
    GlidePathResult,
    calculate_rising_glide_path,
    calculate_declining_glide_path,
    calculate_bond_tent_glide_path,
    calculate_glide_path,
    calculate_glide_path_detailed,
    get_glide_path_timeline,
    apply_glide_path_to_returns,
    compare_glide_path_strategies,
)


class TestGlidePathType:
    """Test GlidePathType enum values."""

    def test_enum_values(self):
        """Test that all expected strategy types exist."""
        assert GlidePathType.RISING_EQUITY == "rising_equity"
        assert GlidePathType.DECLINING_EQUITY == "declining_equity"
        assert GlidePathType.BOND_TENT == "bond_tent"
        assert GlidePathType.STATIC == "static"

    def test_enum_is_string(self):
        """Test that enum values are strings for JSON serialization."""
        assert isinstance(GlidePathType.RISING_EQUITY.value, str)


class TestGlidePathConfig:
    """Test GlidePathConfig dataclass."""

    def test_default_values(self):
        """Test default configuration values."""
        config = GlidePathConfig()
        assert config.strategy_type == GlidePathType.RISING_EQUITY
        assert config.initial_equity_pct == 0.30
        assert config.final_equity_pct == 0.60
        assert config.transition_years == 15
        assert config.min_equity_pct == 0.20
        assert config.max_equity_pct == 0.80

    def test_custom_values(self):
        """Test custom configuration values."""
        config = GlidePathConfig(
            strategy_type=GlidePathType.DECLINING_EQUITY,
            decline_start_equity=0.80,
            decline_end_equity=0.20,
            decline_years=25,
        )
        assert config.strategy_type == GlidePathType.DECLINING_EQUITY
        assert config.decline_start_equity == 0.80
        assert config.decline_end_equity == 0.20
        assert config.decline_years == 25


class TestRisingGlidePath:
    """Test rising equity glide path (Kitces/Pfau research)."""

    def test_initial_allocation(self):
        """Test allocation at retirement (year 0)."""
        equity, bond = calculate_rising_glide_path(0)
        assert equity == 0.30  # Default initial
        assert bond == 0.70
        assert equity + bond == 1.0

    def test_final_allocation(self):
        """Test allocation after transition complete."""
        config = GlidePathConfig(transition_years=15)
        equity, bond = calculate_rising_glide_path(15, config)
        assert equity == 0.60  # Default final
        assert bond == 0.40

    def test_mid_transition(self):
        """Test allocation during transition."""
        config = GlidePathConfig(
            initial_equity_pct=0.30,
            final_equity_pct=0.60,
            transition_years=10,
        )
        # At year 5 (50% through), should be halfway
        equity, bond = calculate_rising_glide_path(5, config)
        assert equity == pytest.approx(0.45, abs=0.01)

    def test_respects_bounds(self):
        """Test that allocation respects min/max bounds."""
        config = GlidePathConfig(
            initial_equity_pct=0.10,  # Below min
            min_equity_pct=0.20,
        )
        equity, _ = calculate_rising_glide_path(0, config)
        assert equity >= 0.20

    def test_past_transition(self):
        """Test allocation after transition period."""
        equity, _ = calculate_rising_glide_path(20)  # Default transition is 15
        assert equity == 0.60  # Should stay at final


class TestDecliningGlidePath:
    """Test traditional declining equity glide path."""

    def test_initial_allocation(self):
        """Test starting allocation is high equity."""
        config = GlidePathConfig(
            strategy_type=GlidePathType.DECLINING_EQUITY,
            decline_start_equity=0.70,
        )
        equity, bond = calculate_declining_glide_path(0, config)
        assert equity == pytest.approx(0.70, abs=0.001)
        assert bond == pytest.approx(0.30, abs=0.001)

    def test_final_allocation(self):
        """Test ending allocation is low equity."""
        config = GlidePathConfig(
            strategy_type=GlidePathType.DECLINING_EQUITY,
            decline_start_equity=0.70,
            decline_end_equity=0.30,
            decline_years=20,
        )
        equity, bond = calculate_declining_glide_path(20, config)
        assert equity == 0.30
        assert bond == 0.70

    def test_mid_decline(self):
        """Test allocation during decline."""
        config = GlidePathConfig(
            decline_start_equity=0.70,
            decline_end_equity=0.30,
            decline_years=20,
        )
        # At year 10 (50% through), should be 50%
        equity, _ = calculate_declining_glide_path(10, config)
        assert equity == pytest.approx(0.50, abs=0.01)

    def test_decline_direction(self):
        """Test that equity decreases over time."""
        config = GlidePathConfig(
            decline_start_equity=0.70,
            decline_end_equity=0.30,
            decline_years=20,
        )
        equity_year_5, _ = calculate_declining_glide_path(5, config)
        equity_year_15, _ = calculate_declining_glide_path(15, config)
        assert equity_year_5 > equity_year_15


class TestBondTentGlidePath:
    """Test bond tent strategy."""

    def test_tent_peak(self):
        """Test allocation at tent peak (max bonds)."""
        config = GlidePathConfig(
            strategy_type=GlidePathType.BOND_TENT,
            tent_peak_year=0,
            tent_equity_at_peak=0.30,
        )
        equity, bond = calculate_bond_tent_glide_path(0, config)
        assert equity == 0.30  # Minimum equity at peak
        assert bond == 0.70  # Maximum bonds

    def test_recovery_phase(self):
        """Test allocation during recovery from tent peak."""
        config = GlidePathConfig(
            tent_equity_at_peak=0.30,
            tent_recovery_years=10,
            final_equity_pct=0.50,
        )
        # At year 5 (50% through recovery)
        equity, _ = calculate_bond_tent_glide_path(5, config)
        expected = 0.30 + 0.5 * (0.50 - 0.30)  # 0.40
        assert equity == pytest.approx(expected, abs=0.01)

    def test_post_recovery(self):
        """Test allocation after tent recovery."""
        config = GlidePathConfig(
            tent_recovery_years=10,
            final_equity_pct=0.50,
        )
        equity, _ = calculate_bond_tent_glide_path(15, config)
        assert equity == 0.50

    def test_pre_retirement_descent(self):
        """Test allocation before retirement (building tent)."""
        config = GlidePathConfig(
            pre_retirement_equity_pct=0.70,
            tent_equity_at_peak=0.30,
        )
        # 5 years before retirement (negative year)
        equity, _ = calculate_bond_tent_glide_path(-5, config)
        assert equity == 0.70  # Still at pre-retirement allocation


class TestStaticGlidePath:
    """Test static allocation strategy."""

    def test_constant_allocation(self):
        """Test that allocation stays constant over time."""
        config = GlidePathConfig(
            strategy_type=GlidePathType.STATIC,
            initial_equity_pct=0.60,
        )
        equity_year_0, _ = calculate_glide_path(0, config)
        equity_year_10, _ = calculate_glide_path(10, config)
        equity_year_20, _ = calculate_glide_path(20, config)

        assert equity_year_0 == 0.60
        assert equity_year_10 == 0.60
        assert equity_year_20 == 0.60


class TestCalculateGlidePath:
    """Test main entry point function."""

    def test_rising_equity_dispatch(self):
        """Test that rising equity is correctly dispatched."""
        config = GlidePathConfig(strategy_type=GlidePathType.RISING_EQUITY)
        equity, bond = calculate_glide_path(5, config)
        expected_equity, expected_bond = calculate_rising_glide_path(5, config)
        assert equity == expected_equity
        assert bond == expected_bond

    def test_declining_equity_dispatch(self):
        """Test that declining equity is correctly dispatched."""
        config = GlidePathConfig(strategy_type=GlidePathType.DECLINING_EQUITY)
        equity, bond = calculate_glide_path(5, config)
        expected_equity, expected_bond = calculate_declining_glide_path(5, config)
        assert equity == expected_equity
        assert bond == expected_bond

    def test_bond_tent_dispatch(self):
        """Test that bond tent is correctly dispatched."""
        config = GlidePathConfig(strategy_type=GlidePathType.BOND_TENT)
        equity, bond = calculate_glide_path(5, config)
        expected_equity, expected_bond = calculate_bond_tent_glide_path(5, config)
        assert equity == expected_equity
        assert bond == expected_bond

    def test_static_dispatch(self):
        """Test that static strategy returns constant allocation."""
        config = GlidePathConfig(
            strategy_type=GlidePathType.STATIC,
            initial_equity_pct=0.50,
        )
        equity, bond = calculate_glide_path(5, config)
        assert equity == 0.50
        assert bond == 0.50


class TestCalculateGlidePathDetailed:
    """Test detailed glide path calculation with rationale."""

    def test_returns_glide_path_result(self):
        """Test that function returns GlidePathResult dataclass."""
        result = calculate_glide_path_detailed(5)
        assert isinstance(result, GlidePathResult)

    def test_has_all_fields(self):
        """Test that result has all expected fields."""
        result = calculate_glide_path_detailed(5)
        assert hasattr(result, 'equity_pct')
        assert hasattr(result, 'bond_pct')
        assert hasattr(result, 'strategy_type')
        assert hasattr(result, 'years_into_retirement')
        assert hasattr(result, 'phase')
        assert hasattr(result, 'rationale')

    def test_rising_equity_phases(self):
        """Test phase identification for rising equity."""
        config = GlidePathConfig(
            strategy_type=GlidePathType.RISING_EQUITY,
            transition_years=15,
        )

        result_initial = calculate_glide_path_detailed(0, config)
        assert result_initial.phase == "initial"

        result_transition = calculate_glide_path_detailed(7, config)
        assert result_transition.phase == "transition"

        result_final = calculate_glide_path_detailed(20, config)
        assert result_final.phase == "final"

    def test_rationale_not_empty(self):
        """Test that rationale is provided."""
        result = calculate_glide_path_detailed(5)
        assert len(result.rationale) > 0


class TestGetGlidePathTimeline:
    """Test timeline generation."""

    def test_timeline_length(self):
        """Test that timeline has expected length."""
        timeline = get_glide_path_timeline(
            years_before_retirement=5,
            years_after_retirement=30,
        )
        # -5 to +30 inclusive = 36 entries
        assert len(timeline) == 36

    def test_timeline_structure(self):
        """Test timeline entry structure."""
        timeline = get_glide_path_timeline()
        entry = timeline[0]
        assert 'year' in entry
        assert 'label' in entry
        assert 'equity_pct' in entry
        assert 'bond_pct' in entry
        assert 'phase' in entry
        assert 'rationale' in entry

    def test_timeline_progression(self):
        """Test that rising equity timeline shows increasing equity."""
        config = GlidePathConfig(strategy_type=GlidePathType.RISING_EQUITY)
        timeline = get_glide_path_timeline(
            config,
            years_before_retirement=0,
            years_after_retirement=15,
        )

        equity_start = timeline[0]['equity_pct']  # Year 0
        equity_end = timeline[-1]['equity_pct']   # Year 15
        assert equity_end > equity_start


class TestApplyGlidePathToReturns:
    """Test applying glide path to returns."""

    def test_blended_returns_shape(self):
        """Test that output has correct shape."""
        equity_returns = np.random.randn(100, 30) * 0.16 + 0.07
        bond_returns = np.random.randn(100, 30) * 0.05 + 0.04

        blended = apply_glide_path_to_returns(
            equity_returns,
            bond_returns,
            retirement_year=10,
        )

        assert blended.shape == equity_returns.shape

    def test_pre_retirement_allocation(self):
        """Test pre-retirement uses pre_retirement_equity_pct."""
        n_sims, n_years = 10, 20
        equity_returns = np.ones((n_sims, n_years)) * 0.10  # 10% return
        bond_returns = np.ones((n_sims, n_years)) * 0.04   # 4% return

        config = GlidePathConfig(pre_retirement_equity_pct=0.70)

        blended = apply_glide_path_to_returns(
            equity_returns,
            bond_returns,
            retirement_year=10,
            config=config,
        )

        # Pre-retirement: 70% * 10% + 30% * 4% = 8.2%
        expected = 0.70 * 0.10 + 0.30 * 0.04
        assert blended[0, 0] == pytest.approx(expected, abs=0.001)

    def test_different_strategies(self):
        """Test that different strategies produce different results."""
        n_sims, n_years = 100, 30
        equity_returns = np.random.randn(n_sims, n_years) * 0.16 + 0.07
        bond_returns = np.random.randn(n_sims, n_years) * 0.05 + 0.04

        rising_config = GlidePathConfig(strategy_type=GlidePathType.RISING_EQUITY)
        declining_config = GlidePathConfig(strategy_type=GlidePathType.DECLINING_EQUITY)

        rising_blended = apply_glide_path_to_returns(
            equity_returns, bond_returns, 10, rising_config
        )
        declining_blended = apply_glide_path_to_returns(
            equity_returns, bond_returns, 10, declining_config
        )

        # Results should be different
        assert not np.allclose(rising_blended, declining_blended)


class TestCompareGlidePathStrategies:
    """Test strategy comparison function."""

    def test_returns_all_strategies(self):
        """Test that all strategy types are compared."""
        results = compare_glide_path_strategies(10)
        assert "Rising Equity (Kitces/Pfau)" in results
        assert "Declining Equity (Traditional)" in results
        assert "Bond Tent" in results
        assert "Static 60/40" in results

    def test_allocations_sum_to_one(self):
        """Test that equity + bond = 1.0 for all strategies."""
        results = compare_glide_path_strategies(10)
        for name, (equity, bond) in results.items():
            assert equity + bond == pytest.approx(1.0, abs=0.001)

    def test_static_is_constant(self):
        """Test that static strategy is constant across years."""
        results_5 = compare_glide_path_strategies(5)
        results_20 = compare_glide_path_strategies(20)

        assert results_5["Static 60/40"] == results_20["Static 60/40"]

    def test_strategies_differ(self):
        """Test that strategies produce different allocations."""
        results = compare_glide_path_strategies(10)

        # At year 10, strategies should have different allocations
        allocations = [equity for (equity, _) in results.values()]
        # Not all should be the same
        assert len(set(allocations)) > 1


class TestSequenceOfReturnsRiskMitigation:
    """Integration tests for sequence-of-returns risk mitigation."""

    def test_rising_equity_reduces_early_exposure(self):
        """Test that rising equity has lower equity in early years."""
        config = GlidePathConfig(strategy_type=GlidePathType.RISING_EQUITY)

        equity_year_0, _ = calculate_glide_path(0, config)
        equity_year_15, _ = calculate_glide_path(15, config)

        # Early years should have less equity exposure
        assert equity_year_0 < equity_year_15

    def test_bond_tent_protects_critical_years(self):
        """Test that bond tent has lowest equity at retirement."""
        config = GlidePathConfig(
            strategy_type=GlidePathType.BOND_TENT,
            tent_peak_year=0,
            tent_equity_at_peak=0.30,
            tent_recovery_years=10,
            final_equity_pct=0.50,
        )

        equity_at_retirement, _ = calculate_glide_path(0, config)
        equity_year_10, _ = calculate_glide_path(10, config)
        equity_year_20, _ = calculate_glide_path(20, config)

        # Tent peak should be lowest
        assert equity_at_retirement <= equity_year_10
        assert equity_at_retirement <= equity_year_20
