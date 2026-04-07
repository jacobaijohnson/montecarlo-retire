"""Comprehensive tests for the Historical engine."""

import numpy as np
import pytest

from retire.engine.historical import MARKET_DATA, HistoricalEngine


class TestMarketDataConstant:
    """Tests for the MARKET_DATA constant validation."""

    def test_market_data_has_all_years_2000_to_2070(self):
        """Verify MARKET_DATA contains entries for all years from 2000 to 2070."""
        expected_years = set(range(2000, 2071))
        actual_years = set(MARKET_DATA.keys())
        assert actual_years == expected_years, (
            f"Missing years: {expected_years - actual_years}, "
            f"Extra years: {actual_years - expected_years}"
        )

    def test_market_data_has_71_years(self):
        """Verify MARKET_DATA has exactly 71 years of data (2000-2070 inclusive)."""
        assert len(MARKET_DATA) == 71

    @pytest.mark.parametrize("year", list(range(2000, 2071)))
    def test_each_entry_has_required_keys(self, year: int):
        """Each MARKET_DATA entry must have 'return' and 'phase' keys."""
        entry = MARKET_DATA[year]
        assert "return" in entry, f"Year {year} missing 'return' key"
        assert "phase" in entry, f"Year {year} missing 'phase' key"

    @pytest.mark.parametrize("year", list(range(2000, 2071)))
    def test_each_entry_has_bear_key(self, year: int):
        """Each MARKET_DATA entry must have 'bear' key."""
        entry = MARKET_DATA[year]
        assert "bear" in entry, f"Year {year} missing 'bear' key"

    def test_return_values_are_floats(self):
        """All return values should be numeric (int or float)."""
        for year, entry in MARKET_DATA.items():
            assert isinstance(entry["return"], (int, float)), (
                f"Year {year} return is not numeric: {type(entry['return'])}"
            )

    def test_return_values_are_reasonable(self):
        """Return values should be within reasonable bounds (-50% to +60%)."""
        for year, entry in MARKET_DATA.items():
            ret = entry["return"]
            assert -0.50 <= ret <= 0.60, (
                f"Year {year} has unreasonable return: {ret}"
            )

    def test_phase_values_are_strings(self):
        """All phase values should be non-empty strings."""
        for year, entry in MARKET_DATA.items():
            assert isinstance(entry["phase"], str), (
                f"Year {year} phase is not a string"
            )
            assert len(entry["phase"]) > 0, f"Year {year} has empty phase"

    def test_bear_values_are_booleans(self):
        """All bear values should be booleans."""
        for year, entry in MARKET_DATA.items():
            assert isinstance(entry["bear"], bool), (
                f"Year {year} bear is not boolean: {type(entry['bear'])}"
            )

    def test_known_bear_market_years_are_marked(self):
        """Verify specific known bear market years are marked correctly."""
        expected_bear_years = [2002, 2008, 2022, 2031, 2038, 2050, 2059, 2070]
        for year in expected_bear_years:
            assert MARKET_DATA[year]["bear"] is True, (
                f"Year {year} should be marked as bear market"
            )

    def test_bear_market_count(self):
        """Verify the total number of bear markets in the data."""
        bear_count = sum(1 for entry in MARKET_DATA.values() if entry["bear"])
        assert bear_count == 8, f"Expected 8 bear markets, found {bear_count}"

    def test_bear_markets_have_negative_returns(self):
        """Bear market years should have negative returns."""
        for year, entry in MARKET_DATA.items():
            if entry["bear"]:
                assert entry["return"] < 0, (
                    f"Bear market year {year} has non-negative return: {entry['return']}"
                )


class TestHistoricalEngineInitialization:
    """Tests for HistoricalEngine initialization."""

    def test_default_initialization_uses_provided_data(self):
        """Default initialization should use provided data."""
        engine = HistoricalEngine()
        assert engine.use_provided is True

    def test_initialization_with_provided_data_true(self):
        """Explicit initialization with use_provided_data=True."""
        engine = HistoricalEngine(use_provided_data=True)
        assert engine.use_provided is True

    def test_initialization_with_provided_data_false(self):
        """Initialization with use_provided_data=False for bootstrap mode."""
        engine = HistoricalEngine(use_provided_data=False)
        assert engine.use_provided is False

    def test_data_attribute_contains_market_data(self):
        """Engine data attribute should reference MARKET_DATA."""
        engine = HistoricalEngine()
        assert engine.data is MARKET_DATA

    def test_historical_returns_loaded(self):
        """Historical returns should be loaded on initialization."""
        engine = HistoricalEngine()
        assert engine.historical_returns is not None
        assert isinstance(engine.historical_returns, np.ndarray)

    def test_historical_returns_has_data(self):
        """Historical returns array should have data (1928-2023)."""
        engine = HistoricalEngine()
        assert len(engine.historical_returns) == 96

    def test_historical_returns_contains_valid_values(self):
        """Historical returns should be valid market return values."""
        engine = HistoricalEngine()
        assert np.all(engine.historical_returns >= -0.50)
        assert np.all(engine.historical_returns <= 0.60)


class TestGenerateReturnsWithProvidedProjections:
    """Tests for generate_returns() using provided projections."""

    @pytest.fixture
    def engine(self) -> HistoricalEngine:
        """Create a HistoricalEngine with provided data mode."""
        return HistoricalEngine(use_provided_data=True)

    def test_returns_correct_shape(self, engine: HistoricalEngine):
        """Returns array should have shape (n_simulations, n_years)."""
        n_sims, n_years = 100, 30
        returns = engine.generate_returns(n_sims, n_years)
        assert returns.shape == (n_sims, n_years)

    def test_returns_correct_shape_single_simulation(self, engine: HistoricalEngine):
        """Single simulation should return shape (1, n_years)."""
        returns = engine.generate_returns(1, 20)
        assert returns.shape == (1, 20)

    def test_returns_correct_shape_single_year(self, engine: HistoricalEngine):
        """Single year should return shape (n_simulations, 1)."""
        returns = engine.generate_returns(50, 1)
        assert returns.shape == (50, 1)

    def test_returns_match_market_data_values(self, engine: HistoricalEngine):
        """Generated returns should match MARKET_DATA values exactly."""
        start_year = 2025
        n_years = 10
        returns = engine.generate_returns(1, n_years, start_year=start_year)

        for i in range(n_years):
            expected = MARKET_DATA[start_year + i]["return"]
            actual = returns[0, i]
            assert np.isclose(actual, expected), (
                f"Year {start_year + i}: expected {expected}, got {actual}"
            )

    def test_returns_deterministic_across_simulations(self, engine: HistoricalEngine):
        """All simulations should have identical values (deterministic)."""
        returns = engine.generate_returns(100, 30)
        first_sim = returns[0, :]
        for sim in range(1, 100):
            np.testing.assert_array_equal(
                returns[sim, :], first_sim,
                err_msg=f"Simulation {sim} differs from simulation 0"
            )

    def test_returns_deterministic_across_calls(self, engine: HistoricalEngine):
        """Multiple calls should return identical results."""
        returns1 = engine.generate_returns(10, 20, start_year=2030)
        returns2 = engine.generate_returns(10, 20, start_year=2030)
        np.testing.assert_array_equal(returns1, returns2)

    def test_different_start_years_give_different_returns(self, engine: HistoricalEngine):
        """Different start years should produce different return sequences."""
        returns_2025 = engine.generate_returns(1, 10, start_year=2025)
        returns_2030 = engine.generate_returns(1, 10, start_year=2030)
        assert not np.array_equal(returns_2025, returns_2030)

    def test_years_beyond_2070_use_default(self, engine: HistoricalEngine):
        """Years beyond projection range should use 0.07 default."""
        returns = engine.generate_returns(1, 10, start_year=2068)
        # 2068: 0.083, 2069: 0.037, 2070: -0.172, then 2071+ → default 0.07
        assert np.isclose(returns[0, 0], 0.083)
        assert np.isclose(returns[0, 1], 0.037)
        assert np.isclose(returns[0, 2], -0.172)
        for i in range(3, 10):
            assert np.isclose(returns[0, i], 0.07), (
                f"Year {2068 + i} should use default 0.07, got {returns[0, i]}"
            )

    def test_full_projection_range_2000_to_2070(self, engine: HistoricalEngine):
        """Test full projection range from 2000 to 2070."""
        returns = engine.generate_returns(1, 71, start_year=2000)
        assert returns.shape == (1, 71)
        for i in range(71):
            expected = MARKET_DATA[2000 + i]["return"]
            assert np.isclose(returns[0, i], expected)


class TestGenerateReturnsWithBootstrap:
    """Tests for generate_returns() using bootstrap sampling."""

    @pytest.fixture
    def engine(self) -> HistoricalEngine:
        """Create a HistoricalEngine with bootstrap mode."""
        return HistoricalEngine(use_provided_data=False)

    def test_returns_correct_shape(self, engine: HistoricalEngine):
        """Returns array should have shape (n_simulations, n_years)."""
        n_sims, n_years = 100, 30
        returns = engine.generate_returns(n_sims, n_years)
        assert returns.shape == (n_sims, n_years)

    def test_returns_correct_shape_large_simulation(self, engine: HistoricalEngine):
        """Large simulation should return correct shape."""
        returns = engine.generate_returns(1000, 50)
        assert returns.shape == (1000, 50)

    def test_returns_sampled_from_historical(self, engine: HistoricalEngine):
        """All bootstrap returns should come from historical_returns."""
        returns = engine.generate_returns(50, 40)
        historical_set = set(engine.historical_returns)

        for val in returns.flatten():
            assert val in historical_set, (
                f"Value {val} not found in historical returns"
            )

    def test_different_simulations_get_different_values(self, engine: HistoricalEngine):
        """Different simulations should have different return sequences."""
        returns = engine.generate_returns(100, 30)
        unique_rows = len(set(tuple(row) for row in returns))
        assert unique_rows == 100, (
            "Expected all simulations to be unique, but found duplicates"
        )

    def test_bootstrap_is_stochastic(self, engine: HistoricalEngine):
        """Multiple calls should (very likely) produce different results."""
        np.random.seed(None)
        returns1 = engine.generate_returns(10, 20)
        returns2 = engine.generate_returns(10, 20)
        assert not np.array_equal(returns1, returns2), (
            "Bootstrap should produce different results on different calls"
        )

    def test_bootstrap_returns_within_historical_bounds(self, engine: HistoricalEngine):
        """Bootstrap returns should be within historical min/max."""
        returns = engine.generate_returns(100, 50)
        hist_min = engine.historical_returns.min()
        hist_max = engine.historical_returns.max()

        assert np.all(returns >= hist_min)
        assert np.all(returns <= hist_max)

    def test_bootstrap_uses_full_range_of_historical(self, engine: HistoricalEngine):
        """Bootstrap should eventually sample from full historical range."""
        returns = engine.generate_returns(1000, 100)
        unique_values = set(returns.flatten())

        coverage = len(unique_values) / len(engine.historical_returns)
        assert coverage >= 0.90, (
            f"Bootstrap should cover most historical values, but only covered {coverage:.1%}"
        )


class TestBlockBootstrapAutocorrelation:
    """Tests for block bootstrap preserving autocorrelation."""

    @pytest.fixture
    def engine(self) -> HistoricalEngine:
        """Create a HistoricalEngine with bootstrap mode."""
        return HistoricalEngine(use_provided_data=False)

    def test_block_bootstrap_preserves_consecutive_values(self, engine: HistoricalEngine):
        """Block bootstrap should preserve consecutive historical values."""
        returns = engine.generate_returns(1000, 30)
        historical = engine.historical_returns

        consecutive_pairs_found = 0
        total_pairs_checked = 0

        for sim in range(returns.shape[0]):
            for i in range(returns.shape[1] - 1):
                val1, val2 = returns[sim, i], returns[sim, i + 1]
                total_pairs_checked += 1

                for j in range(len(historical) - 1):
                    if np.isclose(historical[j], val1) and np.isclose(historical[j + 1], val2):
                        consecutive_pairs_found += 1
                        break

        ratio = consecutive_pairs_found / total_pairs_checked
        assert ratio > 0.5, (
            f"Expected >50% consecutive pairs preserved, got {ratio:.1%}"
        )

    def test_block_size_affects_structure(self, engine: HistoricalEngine):
        """Block bootstrap should maintain some temporal structure."""
        returns = engine.generate_returns(100, 20)

        runs_of_same_sign = 0
        total_transitions = 0

        for sim in range(returns.shape[0]):
            for i in range(returns.shape[1] - 1):
                total_transitions += 1
                if (returns[sim, i] >= 0) == (returns[sim, i + 1] >= 0):
                    runs_of_same_sign += 1

        same_sign_ratio = runs_of_same_sign / total_transitions
        assert same_sign_ratio > 0.6, (
            f"Expected some sign persistence, got {same_sign_ratio:.1%}"
        )


class TestGetBearMarketYears:
    """Tests for get_bear_market_years() method."""

    @pytest.fixture
    def engine(self) -> HistoricalEngine:
        """Create a HistoricalEngine instance."""
        return HistoricalEngine()

    def test_returns_list(self, engine: HistoricalEngine):
        """Method should return a list."""
        result = engine.get_bear_market_years()
        assert isinstance(result, list)

    def test_returns_integers(self, engine: HistoricalEngine):
        """All returned values should be integers."""
        result = engine.get_bear_market_years()
        for year in result:
            assert isinstance(year, int)

    def test_default_range_2025_to_2074(self, engine: HistoricalEngine):
        """Default range should be 2025 to 2074 (50 years)."""
        result = engine.get_bear_market_years()
        for year in result:
            assert 2025 <= year < 2075

    def test_custom_start_year(self, engine: HistoricalEngine):
        """Should respect custom start_year parameter."""
        result = engine.get_bear_market_years(start_year=2000, n_years=10)
        for year in result:
            assert 2000 <= year < 2010

    def test_custom_n_years(self, engine: HistoricalEngine):
        """Should respect custom n_years parameter."""
        result = engine.get_bear_market_years(start_year=2020, n_years=5)
        for year in result:
            assert 2020 <= year < 2025

    def test_finds_known_bear_years_in_range(self, engine: HistoricalEngine):
        """Should find known bear market years within the range."""
        result = engine.get_bear_market_years(start_year=2000, n_years=25)
        assert 2002 in result
        assert 2008 in result
        assert 2022 in result

    def test_excludes_bear_years_outside_range(self, engine: HistoricalEngine):
        """Should not include bear years outside the specified range."""
        result = engine.get_bear_market_years(start_year=2010, n_years=10)
        assert 2002 not in result
        assert 2008 not in result

    def test_returns_empty_for_no_bear_years_in_range(self, engine: HistoricalEngine):
        """Should return empty list if no bear years in range."""
        result = engine.get_bear_market_years(start_year=2003, n_years=4)
        assert result == []

    def test_all_bear_years_from_2000_to_2070(self, engine: HistoricalEngine):
        """Should find all 8 bear market years in full range."""
        result = engine.get_bear_market_years(start_year=2000, n_years=71)
        expected = [2002, 2008, 2022, 2031, 2038, 2050, 2059, 2070]
        assert result == expected

    def test_sorted_output(self, engine: HistoricalEngine):
        """Bear market years should be returned in sorted order."""
        result = engine.get_bear_market_years(start_year=2000, n_years=71)
        assert result == sorted(result)

    def test_years_beyond_projection_range(self, engine: HistoricalEngine):
        """Years beyond 2070 should not be included as bear markets."""
        result = engine.get_bear_market_years(start_year=2065, n_years=20)
        for year in result:
            assert year <= 2070


class TestGetMarketPhase:
    """Tests for get_market_phase() method."""

    @pytest.fixture
    def engine(self) -> HistoricalEngine:
        """Create a HistoricalEngine instance."""
        return HistoricalEngine()

    def test_returns_string(self, engine: HistoricalEngine):
        """Method should return a string."""
        result = engine.get_market_phase(2025)
        assert isinstance(result, str)

    def test_known_year_returns_correct_phase(self, engine: HistoricalEngine):
        """Should return correct phase for known years."""
        assert engine.get_market_phase(2000) == "Dot-com Crash"
        assert engine.get_market_phase(2008) == "Financial Crisis"
        assert engine.get_market_phase(2023) == "AI Revolution Begins"
        assert engine.get_market_phase(2025) == "AI Monetization"

    def test_bear_market_phases(self, engine: HistoricalEngine):
        """Bear market years should have appropriate phase descriptions."""
        assert engine.get_market_phase(2002) == "Bear Market Bottom"
        assert engine.get_market_phase(2031) == "BEAR MARKET"
        assert engine.get_market_phase(2050) == "BEAR MARKET"

    def test_year_beyond_projection_range(self, engine: HistoricalEngine):
        """Years beyond 2070 should return 'Beyond projection range'."""
        assert engine.get_market_phase(2071) == "Beyond projection range"
        assert engine.get_market_phase(2100) == "Beyond projection range"

    def test_year_before_projection_range(self, engine: HistoricalEngine):
        """Years before 2000 should return 'Beyond projection range'."""
        assert engine.get_market_phase(1999) == "Beyond projection range"
        assert engine.get_market_phase(1900) == "Beyond projection range"

    @pytest.mark.parametrize("year", list(range(2000, 2071)))
    def test_all_projection_years_have_phases(self, engine: HistoricalEngine, year: int):
        """All years from 2000-2070 should have non-empty phases."""
        phase = engine.get_market_phase(year)
        assert phase != "Beyond projection range"
        assert phase != "Unknown"
        assert len(phase) > 0


class TestEdgeCases:
    """Tests for edge cases and boundary conditions."""

    @pytest.fixture
    def engine(self) -> HistoricalEngine:
        """Create a HistoricalEngine instance."""
        return HistoricalEngine()

    def test_zero_simulations(self, engine: HistoricalEngine):
        """Zero simulations should return empty array."""
        returns = engine.generate_returns(0, 30)
        assert returns.shape == (0, 30)

    def test_zero_years(self, engine: HistoricalEngine):
        """Zero years should return empty array."""
        returns = engine.generate_returns(10, 0)
        assert returns.shape == (10, 0)

    def test_large_number_of_simulations(self, engine: HistoricalEngine):
        """Should handle large number of simulations."""
        returns = engine.generate_returns(10000, 5)
        assert returns.shape == (10000, 5)

    def test_long_time_horizon(self, engine: HistoricalEngine):
        """Should handle long time horizons beyond projection range."""
        returns = engine.generate_returns(1, 100, start_year=2025)
        assert returns.shape == (1, 100)
        assert np.isclose(returns[0, 99], 0.07)

    def test_start_year_at_boundary_2000(self, engine: HistoricalEngine):
        """Should work with start year at lower boundary."""
        returns = engine.generate_returns(1, 5, start_year=2000)
        assert np.isclose(returns[0, 0], MARKET_DATA[2000]["return"])

    def test_start_year_at_boundary_2070(self, engine: HistoricalEngine):
        """Should work with start year at upper boundary."""
        returns = engine.generate_returns(1, 5, start_year=2070)
        assert np.isclose(returns[0, 0], MARKET_DATA[2070]["return"])
        assert np.isclose(returns[0, 1], 0.07)

    def test_bear_market_years_empty_range(self, engine: HistoricalEngine):
        """Should handle n_years=0."""
        result = engine.get_bear_market_years(start_year=2025, n_years=0)
        assert result == []


class TestReturnStatistics:
    """Tests for statistical properties of generated returns."""

    @pytest.fixture
    def provided_engine(self) -> HistoricalEngine:
        """Create a HistoricalEngine with provided data."""
        return HistoricalEngine(use_provided_data=True)

    @pytest.fixture
    def bootstrap_engine(self) -> HistoricalEngine:
        """Create a HistoricalEngine with bootstrap mode."""
        return HistoricalEngine(use_provided_data=False)

    def test_provided_returns_mean_reasonable(self, provided_engine: HistoricalEngine):
        """Mean of provided returns should be reasonable (positive, <15%)."""
        returns = provided_engine.generate_returns(1, 71, start_year=2000)
        mean_return = np.mean(returns)
        assert 0 < mean_return < 0.15, f"Mean return {mean_return} is unreasonable"

    def test_bootstrap_returns_mean_converges_to_historical(
        self, bootstrap_engine: HistoricalEngine
    ):
        """Bootstrap mean should converge to historical mean."""
        historical_mean = np.mean(bootstrap_engine.historical_returns)
        returns = bootstrap_engine.generate_returns(1000, 50)
        bootstrap_mean = np.mean(returns)

        assert np.isclose(bootstrap_mean, historical_mean, atol=0.02), (
            f"Bootstrap mean {bootstrap_mean} differs from "
            f"historical mean {historical_mean}"
        )

    def test_bootstrap_returns_std_similar_to_historical(
        self, bootstrap_engine: HistoricalEngine
    ):
        """Bootstrap std should be similar to historical std."""
        historical_std = np.std(bootstrap_engine.historical_returns)
        returns = bootstrap_engine.generate_returns(1000, 50)
        bootstrap_std = np.std(returns)

        assert np.isclose(bootstrap_std, historical_std, atol=0.03), (
            f"Bootstrap std {bootstrap_std} differs from "
            f"historical std {historical_std}"
        )
