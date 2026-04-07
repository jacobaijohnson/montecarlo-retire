"""Tests for Required Minimum Distribution (RMD) calculations."""

import pytest
import numpy as np
from datetime import date

from retire.engine.rmd import RMDCalculator, UNIFORM_LIFETIME_TABLE


class TestRMDCalculatorInitialization:
    """Test RMD calculator initialization."""

    def test_initialization_1960_birth_year(self):
        """Test initialization for birth year 1960 (RMD at 75)."""
        calc = RMDCalculator(birth_year=1960)

        assert calc.birth_year == 1960
        assert calc.rmd_start_age == 75

    def test_initialization_1950_birth_year(self):
        """Test initialization for birth year 1950 (RMD at 72)."""
        calc = RMDCalculator(birth_year=1950)

        assert calc.rmd_start_age == 72

    def test_initialization_1955_birth_year(self):
        """Test initialization for birth year 1951-1959 (RMD at 73)."""
        calc = RMDCalculator(birth_year=1955)

        assert calc.rmd_start_age == 73

    def test_secure_20_act_changes(self):
        """Test SECURE 2.0 Act RMD age changes."""
        # Born 1950 or earlier: 72
        calc_1950 = RMDCalculator(birth_year=1950)
        assert calc_1950.rmd_start_age == 72

        # Born 1951-1959: 73
        calc_1955 = RMDCalculator(birth_year=1955)
        assert calc_1955.rmd_start_age == 73

        # Born 1960+: 75
        calc_1960 = RMDCalculator(birth_year=1960)
        assert calc_1960.rmd_start_age == 75


class TestDistributionPeriod:
    """Test distribution period (life expectancy factor) lookups."""

    def test_distribution_period_before_rmd_age(self):
        """Test that distribution period is infinite before RMD age."""
        calc = RMDCalculator(birth_year=1960)

        period = calc.get_distribution_period(age=70)

        assert period == float("inf")

    def test_distribution_period_at_rmd_start(self):
        """Test distribution period at RMD start age."""
        calc = RMDCalculator(birth_year=1960)

        period = calc.get_distribution_period(age=75)

        # Should use table value for age 75
        assert period == UNIFORM_LIFETIME_TABLE[75]
        assert period == 24.6

    def test_distribution_period_age_80(self):
        """Test distribution period at age 80."""
        calc = RMDCalculator(birth_year=1950)

        period = calc.get_distribution_period(age=80)

        assert period == UNIFORM_LIFETIME_TABLE[80]
        assert period == 20.2

    def test_distribution_period_age_90(self):
        """Test distribution period at age 90."""
        calc = RMDCalculator(birth_year=1950)

        period = calc.get_distribution_period(age=90)

        assert period == UNIFORM_LIFETIME_TABLE[90]
        assert period == 12.2

    def test_distribution_period_very_old(self):
        """Test distribution period for age beyond table (120+)."""
        calc = RMDCalculator(birth_year=1950)

        period = calc.get_distribution_period(age=125)

        # Should use minimum value (2.0)
        assert period == 2.0

    def test_distribution_period_decreases_with_age(self):
        """Test that distribution period decreases as age increases."""
        calc = RMDCalculator(birth_year=1950)

        period_75 = calc.get_distribution_period(75)
        period_85 = calc.get_distribution_period(85)
        period_95 = calc.get_distribution_period(95)

        assert period_75 > period_85 > period_95


class TestRMDCalculation:
    """Test RMD calculations."""

    def test_no_rmd_before_start_age(self):
        """Test that no RMD is required before start age."""
        calc = RMDCalculator(birth_year=1960)

        rmd = calc.calculate(age=70, pretax_balance=1000000)

        assert rmd == 0.0

    def test_rmd_at_start_age(self):
        """Test RMD calculation at start age."""
        calc = RMDCalculator(birth_year=1960)

        rmd = calc.calculate(age=75, pretax_balance=1000000)

        # RMD = balance / distribution period
        # At 75: divisor = 24.6
        expected = 1000000 / 24.6
        assert abs(rmd - expected) < 1

    def test_rmd_increases_with_age(self):
        """Test that RMD percentage increases with age."""
        calc = RMDCalculator(birth_year=1950)
        balance = 500000

        rmd_72 = calc.calculate(age=72, pretax_balance=balance)
        rmd_80 = calc.calculate(age=80, pretax_balance=balance)
        rmd_90 = calc.calculate(age=90, pretax_balance=balance)

        # RMD % should increase
        pct_72 = rmd_72 / balance
        pct_80 = rmd_80 / balance
        pct_90 = rmd_90 / balance

        assert pct_72 < pct_80 < pct_90

    def test_rmd_with_zero_balance(self):
        """Test RMD with zero balance."""
        calc = RMDCalculator(birth_year=1950)

        rmd = calc.calculate(age=75, pretax_balance=0)

        assert rmd == 0.0

    def test_rmd_with_small_balance(self):
        """Test RMD with small balance."""
        calc = RMDCalculator(birth_year=1950)

        rmd = calc.calculate(age=75, pretax_balance=10000)

        expected = 10000 / UNIFORM_LIFETIME_TABLE[75]
        assert abs(rmd - expected) < 0.01

    def test_rmd_with_large_balance(self):
        """Test RMD with large balance."""
        calc = RMDCalculator(birth_year=1950)

        rmd = calc.calculate(age=80, pretax_balance=5000000)

        expected = 5000000 / UNIFORM_LIFETIME_TABLE[80]
        assert abs(rmd - expected) < 1

    def test_rmd_age_72_calculation(self):
        """Test specific RMD calculation at age 72."""
        calc = RMDCalculator(birth_year=1950)

        rmd = calc.calculate(age=72, pretax_balance=1000000)

        # At 72: divisor = 27.4
        expected = 1000000 / 27.4
        assert abs(rmd - expected) < 1
        # Should be about 3.65%
        assert 36000 < rmd < 37000

    def test_rmd_age_95_calculation(self):
        """Test RMD calculation at age 95."""
        calc = RMDCalculator(birth_year=1950)

        rmd = calc.calculate(age=95, pretax_balance=200000)

        # At 95: divisor = 8.9
        expected = 200000 / 8.9
        assert abs(rmd - expected) < 1
        # Should be about 11.2%
        assert 22000 < rmd < 23000


class TestVectorizedRMDCalculation:
    """Test vectorized RMD calculations for simulations."""

    def test_vectorized_shape(self):
        """Test vectorized RMD returns correct shape."""
        calc = RMDCalculator(birth_year=1950)

        n_sims = 1000
        balances = np.random.uniform(100000, 2000000, n_sims)

        rmds = calc.calculate_vectorized(age=75, pretax_balances=balances)

        assert rmds.shape == (n_sims,)
        assert np.all(rmds >= 0)

    def test_vectorized_matches_scalar(self):
        """Test that vectorized calculation matches scalar."""
        calc = RMDCalculator(birth_year=1950)

        balance = 1000000
        age = 80

        # Scalar
        scalar_rmd = calc.calculate(age, balance)

        # Vectorized
        vec_rmd = calc.calculate_vectorized(age, np.array([balance]))[0]

        assert abs(scalar_rmd - vec_rmd) < 0.01

    def test_vectorized_before_rmd_age(self):
        """Test vectorized calculation before RMD age returns zeros."""
        calc = RMDCalculator(birth_year=1960)

        balances = np.array([500000, 750000, 1000000])

        rmds = calc.calculate_vectorized(age=70, pretax_balances=balances)

        assert np.all(rmds == 0)

    def test_vectorized_different_balances(self):
        """Test vectorized calculation with different balances."""
        calc = RMDCalculator(birth_year=1950)

        balances = np.array([100000, 500000, 1000000, 2000000])

        rmds = calc.calculate_vectorized(age=75, pretax_balances=balances)

        # RMDs should be proportional to balances
        assert rmds[0] < rmds[1] < rmds[2] < rmds[3]

        # All should use same divisor
        divisor = UNIFORM_LIFETIME_TABLE[75]
        expected = balances / divisor

        np.testing.assert_array_almost_equal(rmds, expected, decimal=2)


class TestLifetimeRMDProjections:
    """Test lifetime RMD projections."""

    def test_lifetime_projection(self):
        """Test basic lifetime RMD projection."""
        calc = RMDCalculator(birth_year=1960)

        projections = calc.calculate_lifetime_rmds(
            start_age=75,
            initial_balance=1000000,
            annual_return=0.05,
            inflation_rate=0.03,
        )

        assert len(projections) > 0
        assert projections[0]["age"] == 75
        assert projections[0]["balance"] == 1000000

    def test_projection_balance_decreases(self):
        """Test that balance decreases over time with RMDs."""
        calc = RMDCalculator(birth_year=1950)

        projections = calc.calculate_lifetime_rmds(
            start_age=72,
            initial_balance=1000000,
            annual_return=0.03,  # Low return
            inflation_rate=0.03,
        )

        # Balance should generally decrease
        initial_balance = projections[0]["balance"]
        final_balance = projections[-1]["balance"]

        assert final_balance < initial_balance

    def test_projection_rmd_rate_increases(self):
        """Test that RMD rate increases over time."""
        calc = RMDCalculator(birth_year=1950)

        projections = calc.calculate_lifetime_rmds(
            start_age=72,
            initial_balance=1000000,
            annual_return=0.05,
            inflation_rate=0.03,
        )

        # RMD rate should increase with age
        first_rate = projections[0]["rmd_rate"]
        last_rate = projections[-1]["rmd_rate"]

        assert last_rate > first_rate

    def test_projection_stops_at_zero_balance(self):
        """Test that projection stops when balance reaches zero."""
        calc = RMDCalculator(birth_year=1950)

        projections = calc.calculate_lifetime_rmds(
            start_age=72,
            initial_balance=100000,
            annual_return=0.00,  # No return
            inflation_rate=0.03,
        )

        # Should stop before age 120
        assert len(projections) <= 49  # 120 - 72 + 1 (includes final year)

        # Last balance should be zero or very small
        assert projections[-1]["balance"] < 1000

    def test_projection_real_rmd_calculation(self):
        """Test that real RMD (inflation-adjusted) is calculated."""
        calc = RMDCalculator(birth_year=1950)

        projections = calc.calculate_lifetime_rmds(
            start_age=72,
            initial_balance=1000000,
            annual_return=0.05,
            inflation_rate=0.03,
        )

        # Real RMD should be less than nominal RMD due to inflation
        for i in range(1, len(projections)):
            assert projections[i]["rmd_real"] <= projections[i]["rmd"]

    def test_projection_with_high_returns(self):
        """Test projection with high returns (balance grows)."""
        calc = RMDCalculator(birth_year=1950)

        projections = calc.calculate_lifetime_rmds(
            start_age=72,
            initial_balance=1000000,
            annual_return=0.10,  # High return
            inflation_rate=0.03,
        )

        # Balance might grow despite RMDs
        # Check that at least some years have growing balance
        growing_years = sum(
            1 for i in range(1, len(projections))
            if projections[i]["balance"] > projections[i-1]["balance"]
        )

        assert growing_years > 0


class TestYearsUntilRMD:
    """Test years until RMD calculation."""

    def test_years_until_rmd_young(self):
        """Test years until RMD for young person."""
        calc = RMDCalculator(birth_year=1960)

        years = calc.years_until_rmd(current_age=50)

        assert years == 25  # 75 - 50

    def test_years_until_rmd_near_start(self):
        """Test years until RMD near start age."""
        calc = RMDCalculator(birth_year=1960)

        years = calc.years_until_rmd(current_age=73)

        assert years == 2  # 75 - 73

    def test_years_until_rmd_at_start(self):
        """Test years until RMD at start age."""
        calc = RMDCalculator(birth_year=1960)

        years = calc.years_until_rmd(current_age=75)

        assert years == 0

    def test_years_until_rmd_past_start(self):
        """Test years until RMD past start age."""
        calc = RMDCalculator(birth_year=1960)

        years = calc.years_until_rmd(current_age=80)

        assert years == 0


class TestRMDAsPercentage:
    """Test RMD as percentage calculation."""

    def test_rmd_percentage_before_start(self):
        """Test RMD percentage before start age."""
        calc = RMDCalculator(birth_year=1960)

        pct = calc.rmd_as_percentage(age=70)

        assert pct == 0.0

    def test_rmd_percentage_at_75(self):
        """Test RMD percentage at age 75."""
        calc = RMDCalculator(birth_year=1950)

        pct = calc.rmd_as_percentage(age=75)

        expected = 1.0 / UNIFORM_LIFETIME_TABLE[75]
        assert abs(pct - expected) < 0.0001

    def test_rmd_percentage_at_90(self):
        """Test RMD percentage at age 90."""
        calc = RMDCalculator(birth_year=1950)

        pct = calc.rmd_as_percentage(age=90)

        expected = 1.0 / UNIFORM_LIFETIME_TABLE[90]
        assert abs(pct - expected) < 0.0001
        # Should be about 8.2% (1/12.2)
        assert 0.08 < pct < 0.09

    def test_rmd_percentage_increases_with_age(self):
        """Test that RMD percentage increases with age."""
        calc = RMDCalculator(birth_year=1950)

        pct_72 = calc.rmd_as_percentage(72)
        pct_80 = calc.rmd_as_percentage(80)
        pct_90 = calc.rmd_as_percentage(90)

        assert pct_72 < pct_80 < pct_90


class TestUniformLifetimeTable:
    """Test the Uniform Lifetime Table values."""

    def test_table_has_required_ages(self):
        """Test that table has all required ages."""
        # Table should cover ages 72-120
        for age in range(72, 121):
            assert age in UNIFORM_LIFETIME_TABLE

    def test_table_values_decrease(self):
        """Test that table values decrease with age."""
        # Life expectancy should decrease as age increases
        for age in range(72, 119):
            assert UNIFORM_LIFETIME_TABLE[age] > UNIFORM_LIFETIME_TABLE[age + 1]

    def test_table_start_value(self):
        """Test table value at age 72."""
        assert UNIFORM_LIFETIME_TABLE[72] == 27.4

    def test_table_end_value(self):
        """Test table value at age 120."""
        assert UNIFORM_LIFETIME_TABLE[120] == 2.0

    def test_table_age_80(self):
        """Test table value at age 80."""
        assert UNIFORM_LIFETIME_TABLE[80] == 20.2

    def test_table_age_95(self):
        """Test table value at age 95."""
        assert UNIFORM_LIFETIME_TABLE[95] == 8.9


class TestEdgeCases:
    """Test edge cases in RMD calculations."""

    def test_exactly_at_rmd_boundary(self):
        """Test RMD calculation exactly at boundary."""
        calc = RMDCalculator(birth_year=1960)

        # Age 74: no RMD
        rmd_74 = calc.calculate(age=74, pretax_balance=1000000)
        assert rmd_74 == 0.0

        # Age 75: RMD required
        rmd_75 = calc.calculate(age=75, pretax_balance=1000000)
        assert rmd_75 > 0

    def test_different_birth_years_same_age(self):
        """Test different birth years at same age have different RMDs."""
        balance = 1000000

        # Person born 1950 (RMD at 72)
        calc_1950 = RMDCalculator(birth_year=1950)
        rmd_1950 = calc_1950.calculate(age=73, pretax_balance=balance)

        # Person born 1960 (RMD at 75)
        calc_1960 = RMDCalculator(birth_year=1960)
        rmd_1960 = calc_1960.calculate(age=73, pretax_balance=balance)

        # 1950 person should have RMD, 1960 person should not
        assert rmd_1950 > 0
        assert rmd_1960 == 0

    def test_very_small_balance_rmd(self):
        """Test RMD with very small balance."""
        calc = RMDCalculator(birth_year=1950)

        rmd = calc.calculate(age=75, pretax_balance=100)

        # Should still calculate correctly
        expected = 100 / UNIFORM_LIFETIME_TABLE[75]
        assert abs(rmd - expected) < 0.01

    def test_fractional_balance(self):
        """Test RMD with fractional balance."""
        calc = RMDCalculator(birth_year=1950)

        rmd = calc.calculate(age=75, pretax_balance=1000000.50)

        expected = 1000000.50 / UNIFORM_LIFETIME_TABLE[75]
        assert abs(rmd - expected) < 0.01

    def test_rmd_comparison_across_ages(self):
        """Test RMD comparison across different ages."""
        calc = RMDCalculator(birth_year=1950)
        balance = 800000

        # Calculate RMDs for different ages
        rmds = {
            age: calc.calculate(age=age, pretax_balance=balance)
            for age in [72, 75, 80, 85, 90, 95]
        }

        # Verify increasing RMD amounts
        ages = [72, 75, 80, 85, 90, 95]
        for i in range(len(ages) - 1):
            # RMD amount might not strictly increase if balance is declining
            # But RMD percentage should increase
            pct_current = rmds[ages[i]] / balance
            pct_next = rmds[ages[i+1]] / balance
            assert pct_next > pct_current
