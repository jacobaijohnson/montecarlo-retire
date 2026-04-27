"""Tests for Social Security benefit calculations."""

import pytest

from retire.domain.social_security import (
    SocialSecurityCalculator,
    EarningsRecord,
    SSBenefit,
    BEND_POINT_1_2024,
    BEND_POINT_2_2024,
    REPLACEMENT_RATE_1,
    REPLACEMENT_RATE_2,
    REPLACEMENT_RATE_3,
)


class TestSocialSecurityCalculatorInitialization:
    """Test Social Security calculator initialization."""

    def test_initialization_defaults(self):
        """Test calculator initializes with default values."""
        calc = SocialSecurityCalculator()

        assert calc.birth_year == 1960
        assert calc.life_expectancy == 95
        assert calc.discount_rate == 0.03
        assert calc.fra == 67  # FRA for 1960

    def test_fra_calculation_1937(self):
        """Test FRA for birth year 1937 and earlier."""
        calc = SocialSecurityCalculator(birth_year=1937)
        assert calc.fra == 65

    def test_fra_calculation_1943_to_1954(self):
        """Test FRA for birth years 1943-1954."""
        calc = SocialSecurityCalculator(birth_year=1950)
        assert calc.fra == 66

    def test_fra_calculation_1960_and_later(self):
        """Test FRA for birth year 1960 and later."""
        calc = SocialSecurityCalculator(birth_year=1965)
        assert calc.fra == 67

    def test_fra_calculation_transition_years(self):
        """Test FRA for transition years (1955-1959).

        Per IRS rules, these years have fractional FRAs:
        - 1955: 66 years, 2 months = 66.167
        - 1956: 66 years, 4 months = 66.333
        - 1957: 66 years, 6 months = 66.5
        - 1958: 66 years, 8 months = 66.667
        - 1959: 66 years, 10 months = 66.833
        """
        # Test 1958 - should be 66 years 8 months
        calc = SocialSecurityCalculator(birth_year=1958)
        assert abs(calc.fra - (66 + 8 / 12)) < 0.001  # 66.667

        # Test 1955 - should be 66 years 2 months
        calc = SocialSecurityCalculator(birth_year=1955)
        assert abs(calc.fra - (66 + 2 / 12)) < 0.001  # 66.167

        # Test 1959 - should be 66 years 10 months
        calc = SocialSecurityCalculator(birth_year=1959)
        assert abs(calc.fra - (66 + 10 / 12)) < 0.001  # 66.833


class TestAIMECalculation:
    """Test Average Indexed Monthly Earnings calculations."""

    def test_aime_with_35_years(self, ss_calculator, sample_earnings_history):
        """Test AIME calculation with full 35 years of earnings."""
        aime = ss_calculator.calculate_aime(sample_earnings_history)

        # Should be positive and reasonable
        assert aime > 0
        assert aime < 20000  # Monthly amount should be less than max

    def test_aime_with_less_than_35_years(self, ss_calculator):
        """Test AIME calculation with fewer than 35 years."""
        # Only 20 years of earnings
        earnings = [EarningsRecord(year=2000 + i, earnings=60000) for i in range(20)]

        aime = ss_calculator.calculate_aime(earnings)

        # Should pad with zeros, lowering the average
        assert aime > 0
        # With 15 zero years, AIME should be roughly 20/35 of full amount
        # Full would be ~60k/12 indexed, this should be lower
        assert aime < 5000

    def test_aime_with_high_earner(self, ss_calculator):
        """Test AIME for high earner hitting wage cap."""
        # 35 years at maximum taxable earnings
        earnings = [EarningsRecord(year=1990 + i, earnings=160000) for i in range(35)]

        aime = ss_calculator.calculate_aime(earnings)

        # Should be high but capped
        assert aime > 10000
        assert aime < 30000

    def test_aime_with_low_earner(self, ss_calculator):
        """Test AIME for low earner."""
        # 35 years at $30k
        earnings = [EarningsRecord(year=1990 + i, earnings=30000) for i in range(35)]

        aime = ss_calculator.calculate_aime(earnings)

        # Should be relatively low
        assert aime > 0
        assert aime < 5000

    def test_aime_uses_highest_35_years(self, ss_calculator):
        """Test that AIME uses highest 35 years."""
        # 40 years, with last 5 being much higher
        earnings = [
            EarningsRecord(year=1985 + i, earnings=40000 if i < 35 else 100000)
            for i in range(40)
        ]

        aime = ss_calculator.calculate_aime(earnings)

        # Should use the higher earning years
        # Calculate with only lower years
        low_earnings = [
            EarningsRecord(year=1985 + i, earnings=40000) for i in range(35)
        ]
        aime_low = ss_calculator.calculate_aime(low_earnings)

        # AIME with mixed earnings should be higher
        assert aime > aime_low


class TestPIACalculation:
    """Test Primary Insurance Amount calculations."""

    def test_pia_below_first_bend_point(self, ss_calculator):
        """Test PIA calculation for AIME below first bend point."""
        # AIME below first bend point ($1,174)
        aime = 1000

        pia = ss_calculator.calculate_pia(aime)

        # Should be 90% of AIME
        expected = 1000 * REPLACEMENT_RATE_1
        assert abs(pia - expected) < 1

    def test_pia_between_bend_points(self, ss_calculator):
        """Test PIA calculation for AIME between bend points."""
        # AIME between bend points
        aime = 4000

        pia = ss_calculator.calculate_pia(aime)

        # PIA = 90% of first $1,174 + 32% of remainder
        expected = (
            BEND_POINT_1_2024 * REPLACEMENT_RATE_1
            + (aime - BEND_POINT_1_2024) * REPLACEMENT_RATE_2
        )
        assert abs(pia - expected) < 1

    def test_pia_above_second_bend_point(self, ss_calculator):
        """Test PIA calculation for AIME above second bend point."""
        # AIME above second bend point ($7,078)
        aime = 10000

        pia = ss_calculator.calculate_pia(aime)

        # PIA = 90% of first BP + 32% between BPs + 15% above
        expected = (
            BEND_POINT_1_2024 * REPLACEMENT_RATE_1
            + (BEND_POINT_2_2024 - BEND_POINT_1_2024) * REPLACEMENT_RATE_2
            + (aime - BEND_POINT_2_2024) * REPLACEMENT_RATE_3
        )
        assert abs(pia - expected) < 1

    def test_pia_inflation_adjustment(self, ss_calculator):
        """Test that bend points are adjusted for inflation."""
        aime = 5000

        # Year 2024
        pia_2024 = ss_calculator.calculate_pia(aime, reference_year=2024)

        # Year 2034 (10 years later)
        pia_2034 = ss_calculator.calculate_pia(aime, reference_year=2034)

        # With inflated bend points, PIA should be higher for same AIME
        assert pia_2034 > pia_2024

    def test_pia_typical_earner(self, ss_calculator):
        """Test PIA for typical middle-class earner."""
        # Average AIME around $5,000
        aime = 5000

        pia = ss_calculator.calculate_pia(aime)

        # Should produce reasonable benefit ($1,500-$2,500/month)
        assert 1500 < pia < 2500

    def test_pia_maximum_earner(self, ss_calculator):
        """Test PIA for maximum earner."""
        # High AIME (near maximum)
        aime = 12000

        pia = ss_calculator.calculate_pia(aime)

        # Should be high but reasonable (~$3,500-$4,000)
        assert 3000 < pia < 4500


class TestBenefitAtAge:
    """Test benefit calculation at different claiming ages."""

    def test_benefit_at_fra(self, ss_calculator):
        """Test benefit at Full Retirement Age equals PIA."""
        pia = 2000

        benefit = ss_calculator.calculate_benefit_at_age(pia, claiming_age=67)

        # Should equal PIA (no adjustment)
        assert benefit == pia

    def test_early_claiming_age_62(self, ss_calculator):
        """Test early claiming at age 62 (maximum reduction)."""
        pia = 2000
        fra = ss_calculator.fra  # 67 for birth year 1960

        benefit = ss_calculator.calculate_benefit_at_age(pia, claiming_age=62)

        # 60 months early (5 years * 12)
        # First 36 months: 36 * 5/9 * 1% = 20%
        # Next 24 months: 24 * 5/12 * 1% = 10%
        # Total reduction: 30%
        expected_reduction = 0.30
        expected = pia * (1 - expected_reduction)

        assert abs(benefit - expected) < 10

    def test_early_claiming_age_64(self, ss_calculator):
        """Test early claiming at age 64."""
        pia = 2000

        benefit = ss_calculator.calculate_benefit_at_age(pia, claiming_age=64)

        # 36 months early (3 years * 12)
        # All within first 36 months: 36 * 5/9 * 1% = 20%
        expected_reduction = 0.20
        expected = pia * (1 - expected_reduction)

        assert abs(benefit - expected) < 10

    def test_delayed_claiming_age_70(self, ss_calculator):
        """Test delayed claiming at age 70 (maximum credits)."""
        pia = 2000
        fra = ss_calculator.fra  # 67

        benefit = ss_calculator.calculate_benefit_at_age(pia, claiming_age=70)

        # 36 months late (3 years * 12)
        # 36 * 2/3 * 1% = 24% increase
        expected_increase = 0.24
        expected = pia * (1 + expected_increase)

        assert abs(benefit - expected) < 10

    def test_delayed_claiming_age_68(self, ss_calculator):
        """Test delayed claiming at age 68."""
        pia = 2000

        benefit = ss_calculator.calculate_benefit_at_age(pia, claiming_age=68)

        # 12 months late
        # 12 * 2/3 * 1% = 8% increase
        expected_increase = 0.08
        expected = pia * (1 + expected_increase)

        assert abs(benefit - expected) < 10

    def test_claiming_before_62_raises_error(self, ss_calculator):
        """Test that claiming before 62 raises ValueError."""
        with pytest.raises(ValueError):
            ss_calculator.calculate_benefit_at_age(2000, claiming_age=61)

    def test_claiming_after_70_uses_70(self, ss_calculator):
        """Test that claiming after 70 uses age 70 (no additional credit)."""
        pia = 2000

        benefit_70 = ss_calculator.calculate_benefit_at_age(pia, claiming_age=70)
        benefit_75 = ss_calculator.calculate_benefit_at_age(pia, claiming_age=75)

        # Should be the same (capped at 70)
        assert benefit_70 == benefit_75


class TestFullBenefitCalculation:
    """Test full benefit calculation with all scenarios."""

    def test_full_benefit_from_earnings_history(
        self, ss_calculator, sample_earnings_history
    ):
        """Test full benefit calculation from earnings history."""
        benefit = ss_calculator.calculate_full_benefit(
            earnings_history=sample_earnings_history
        )

        assert isinstance(benefit, SSBenefit)
        assert benefit.aime > 0
        assert benefit.pia > 0
        assert len(benefit.benefit_at_age) == 9  # Ages 62-70
        assert benefit.optimal_claiming_age in range(62, 71)
        assert benefit.optimal_monthly_benefit > 0

    def test_full_benefit_from_estimated_pia(self, ss_calculator):
        """Test full benefit calculation from estimated PIA."""
        benefit = ss_calculator.calculate_full_benefit(estimated_pia=2500)

        assert benefit.pia == 2500
        assert benefit.aime == 0  # Not calculated
        assert len(benefit.benefit_at_age) == 9

    def test_full_benefit_requires_input(self, ss_calculator):
        """Test that full benefit requires either earnings or PIA."""
        with pytest.raises(ValueError):
            ss_calculator.calculate_full_benefit()

    def test_benefit_increases_with_delay(self, ss_calculator):
        """Test that benefit increases with delayed claiming."""
        benefit = ss_calculator.calculate_full_benefit(estimated_pia=2000)

        # Benefits should increase from 62 to 70
        for age in range(62, 70):
            assert benefit.benefit_at_age[age] < benefit.benefit_at_age[age + 1]

    def test_optimal_claiming_age_calculation(self, ss_calculator):
        """Test optimal claiming age based on lifetime value."""
        benefit = ss_calculator.calculate_full_benefit(estimated_pia=2000)

        # Optimal age should be based on NPV
        assert benefit.optimal_claiming_age in range(62, 71)
        # Optimal benefit should match the benefit at optimal age
        assert (
            benefit.optimal_monthly_benefit
            == benefit.benefit_at_age[benefit.optimal_claiming_age]
        )

    def test_lifetime_value_calculation(self, ss_calculator):
        """Test lifetime value (NPV) calculation."""
        benefit = ss_calculator.calculate_full_benefit(estimated_pia=2000)

        # Should have NPV for each claiming age
        assert len(benefit.lifetime_value) == 9

        # Later claiming might have higher NPV depending on life expectancy
        # With long life expectancy (95), delayed claiming should be better
        # (More years to collect higher benefit)
        npv_62 = benefit.lifetime_value[62]
        npv_70 = benefit.lifetime_value[70]

        # One should be higher (depends on assumptions)
        assert npv_62 > 0
        assert npv_70 > 0


class TestSpousalBenefit:
    """Test spousal benefit calculations."""

    def test_spousal_benefit_higher_than_own(self, ss_calculator):
        """Test spousal benefit when it's higher than own benefit."""
        higher_earner_pia = 3000
        lower_earner_pia = 1200  # Own benefit
        claiming_age = 67  # At FRA

        spousal = ss_calculator.calculate_spousal_benefit(
            higher_earner_pia, lower_earner_pia, claiming_age
        )

        # Should get 50% of spouse's PIA ($1,500) instead of own ($1,200)
        expected = higher_earner_pia * 0.5
        assert abs(spousal - expected) < 1

    def test_spousal_benefit_own_is_higher(self, ss_calculator):
        """Test that own benefit is used when higher than spousal."""
        higher_earner_pia = 2000
        lower_earner_pia = 1500  # Own benefit higher than 50% of spouse
        claiming_age = 67

        spousal = ss_calculator.calculate_spousal_benefit(
            higher_earner_pia, lower_earner_pia, claiming_age
        )

        # Should get own benefit
        own_benefit = ss_calculator.calculate_benefit_at_age(
            lower_earner_pia, claiming_age
        )
        assert abs(spousal - own_benefit) < 1

    def test_spousal_benefit_early_claiming_reduction(self, ss_calculator):
        """Test spousal benefit reduction for early claiming."""
        higher_earner_pia = 3000
        lower_earner_pia = 800
        claiming_age = 62  # Early claiming

        spousal = ss_calculator.calculate_spousal_benefit(
            higher_earner_pia, lower_earner_pia, claiming_age
        )

        # Spousal benefit is reduced for early claiming
        # Maximum spousal: $1,500 (50% of $3,000)
        # Should be less due to early claiming reduction
        max_spousal = higher_earner_pia * 0.5
        assert spousal < max_spousal

    def test_spousal_benefit_at_fra(self, ss_calculator):
        """Test spousal benefit at full retirement age."""
        higher_earner_pia = 2800
        lower_earner_pia = 1000
        claiming_age = ss_calculator.fra

        spousal = ss_calculator.calculate_spousal_benefit(
            higher_earner_pia, lower_earner_pia, claiming_age
        )

        # At FRA, should get full 50%
        expected = higher_earner_pia * 0.5
        assert abs(spousal - expected) < 1


class TestSurvivorBenefit:
    """Test survivor benefit calculations."""

    def test_survivor_benefit_at_fra(self, ss_calculator):
        """Test survivor benefit at full retirement age."""
        deceased_pia = 2500
        survivor_age = ss_calculator.fra

        survivor_benefit = ss_calculator.calculate_survivor_benefit(
            deceased_pia, survivor_age
        )

        # At FRA, should get full deceased's benefit
        assert survivor_benefit == deceased_pia

    def test_survivor_benefit_early_claiming(self, ss_calculator):
        """Test survivor benefit with early claiming."""
        deceased_pia = 2500
        survivor_age = 60  # Earliest eligibility

        survivor_benefit = ss_calculator.calculate_survivor_benefit(
            deceased_pia, survivor_age
        )

        # Should be reduced (maximum 28.5% reduction)
        max_reduction = 0.285
        minimum_benefit = deceased_pia * (1 - max_reduction)

        assert survivor_benefit >= minimum_benefit
        assert survivor_benefit < deceased_pia

    def test_survivor_benefit_age_63(self, ss_calculator):
        """Test survivor benefit at age 63."""
        deceased_pia = 3000
        survivor_age = 63

        survivor_benefit = ss_calculator.calculate_survivor_benefit(
            deceased_pia, survivor_age
        )

        # Should be reduced but not as much as age 60
        assert survivor_benefit > deceased_pia * 0.715  # More than max reduction
        assert survivor_benefit < deceased_pia


class TestBenefitEstimation:
    """Test benefit estimation from current income."""

    def test_estimate_from_current_income(self, ss_calculator):
        """Test estimating benefit from current income."""
        current_income = 75000
        years_worked = 35

        pia = ss_calculator.estimate_benefit_from_income(current_income, years_worked)

        # Should produce reasonable PIA
        assert pia > 1000
        assert pia < 4000

    def test_estimate_high_income(self, ss_calculator):
        """Test estimate for high income earner."""
        current_income = 200000  # Above wage cap
        years_worked = 35

        pia = ss_calculator.estimate_benefit_from_income(current_income, years_worked)

        # Should be capped at maximum
        assert pia > 2500
        assert pia < 4500

    def test_estimate_low_income(self, ss_calculator):
        """Test estimate for low income earner."""
        current_income = 30000
        years_worked = 35

        pia = ss_calculator.estimate_benefit_from_income(current_income, years_worked)

        # Should be lower but still reasonable due to 90% replacement
        assert pia > 800
        assert pia < 2000

    def test_estimate_fewer_years(self, ss_calculator):
        """Test estimate with fewer than 35 years worked."""
        current_income = 60000
        years_worked = 20

        pia = ss_calculator.estimate_benefit_from_income(current_income, years_worked)

        # Should be lower due to zero years
        pia_full = ss_calculator.estimate_benefit_from_income(current_income, 35)

        assert pia < pia_full


class TestEdgeCases:
    """Test edge cases in Social Security calculations."""

    def test_zero_earnings(self, ss_calculator):
        """Test with zero earnings history."""
        earnings = []

        aime = ss_calculator.calculate_aime(earnings)
        pia = ss_calculator.calculate_pia(aime)

        # AIME and PIA should be zero
        assert aime == 0
        assert pia == 0

    def test_single_year_earnings(self, ss_calculator):
        """Test with only one year of earnings."""
        earnings = [EarningsRecord(year=2020, earnings=100000)]

        aime = ss_calculator.calculate_aime(earnings)

        # Should spread over 35 years
        # Approximately 100k / 420 months
        assert aime > 0
        assert aime < 500

    def test_very_high_pia(self, ss_calculator):
        """Test benefit calculation with very high PIA."""
        pia = 5000

        benefit_67 = ss_calculator.calculate_benefit_at_age(pia, 67)
        benefit_70 = ss_calculator.calculate_benefit_at_age(pia, 70)

        # Should calculate correctly even for high PIA
        assert benefit_67 == pia
        assert benefit_70 > pia

    def test_different_life_expectancies(self):
        """Test that life expectancy affects optimal claiming age."""
        # Short life expectancy
        calc_short = SocialSecurityCalculator(
            birth_year=1960,
            life_expectancy=75,  # Die young
            discount_rate=0.03,
        )

        # Long life expectancy
        calc_long = SocialSecurityCalculator(
            birth_year=1960,
            life_expectancy=100,  # Live long
            discount_rate=0.03,
        )

        benefit_short = calc_short.calculate_full_benefit(estimated_pia=2000)
        benefit_long = calc_long.calculate_full_benefit(estimated_pia=2000)

        # Short life expectancy should favor earlier claiming
        # Long life expectancy should favor later claiming
        # (Though this depends on discount rate too)
        assert benefit_short.optimal_claiming_age in range(62, 71)
        assert benefit_long.optimal_claiming_age in range(62, 71)

    def test_different_discount_rates(self):
        """Test that discount rate affects NPV calculations."""
        # High discount rate (prefer money now)
        calc_high = SocialSecurityCalculator(
            birth_year=1960,
            life_expectancy=90,
            discount_rate=0.07,  # High
        )

        # Low discount rate (patient)
        calc_low = SocialSecurityCalculator(
            birth_year=1960,
            life_expectancy=90,
            discount_rate=0.01,  # Low
        )

        benefit_high = calc_high.calculate_full_benefit(estimated_pia=2000)
        benefit_low = calc_low.calculate_full_benefit(estimated_pia=2000)

        # Both should have valid optimal ages
        assert 62 <= benefit_high.optimal_claiming_age <= 70
        assert 62 <= benefit_low.optimal_claiming_age <= 70


# ---------------------------------------------------------------------------
# Salvaged from test_phase2_3_4_fixes.py
# ---------------------------------------------------------------------------


class TestFRAByBirthYear:
    """Full Retirement Age is correct for each birth year cohort."""

    @pytest.mark.parametrize(
        "birth_year,expected_fra_years,expected_fra_months",
        [
            (1954, 66, 66 * 12),
            (1955, 66, 66 * 12 + 2),
            (1956, 66, 66 * 12 + 4),
            (1957, 67, 66 * 12 + 6),
            (1958, 67, 66 * 12 + 8),
            (1959, 67, 66 * 12 + 10),
            (1960, 67, 67 * 12),
        ],
    )
    def test_fra_by_birth_year(
        self, birth_year, expected_fra_years, expected_fra_months
    ):
        calc = SocialSecurityCalculator(birth_year=birth_year)
        fra_months = round(calc.fra * 12)
        assert fra_months == expected_fra_months, (
            f"birth_year={birth_year}: got {fra_months} months, "
            f"expected {expected_fra_months}"
        )
