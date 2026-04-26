"""Tests for annuity life-expectancy formula correctness.

Regression guard for the conditional-LE inversion bug fixed in
src/retire/engine/annuity_integration.py.
"""

from retire.engine.annuity_integration import AnnuityParams, LifetimeIncomeCalculator


def _conditional_le(start_age: int, gender: str = "male") -> float:
    """Return expected_years_receiving from calculate_premium_for_income."""
    calc = LifetimeIncomeCalculator(AnnuityParams())
    result = calc.calculate_premium_for_income(
        target_income=10_000,
        start_age=start_age,
        gender=gender,
    )
    return result["expected_years"]


class TestAnnuityLifeExpectancyFormula:
    def test_annuity_le_increases_with_age(self):
        """Conditional LE at 70 must exceed LE(65) - 5.

        Surviving 5 more years provides a survivorship benefit: each extra year
        shaves off less than 1 year from remaining expectancy.
        """
        le_65 = _conditional_le(65, "male")
        le_70 = _conditional_le(70, "male")

        assert le_70 > le_65 - 5, (
            f"conditional_le(70)={le_70:.2f} should be > conditional_le(65)-5={le_65 - 5:.2f}. "
            "The LE formula is likely double-subtracting the age gap."
        )

    def test_annuity_le_decreases_monotonically(self):
        """Older start ages should have fewer expected years remaining."""
        le_65 = _conditional_le(65)
        le_70 = _conditional_le(70)
        le_75 = _conditional_le(75)

        assert le_65 > le_70 > le_75, (
            f"Expected LE to decrease: le_65={le_65:.2f}, le_70={le_70:.2f}, le_75={le_75:.2f}"
        )

    def test_female_le_higher_than_male(self):
        """Female life expectancy at 65 is higher than male."""
        assert _conditional_le(65, "female") > _conditional_le(65, "male")

    def test_expected_years_positive(self):
        """Expected years receiving must always be positive for reasonable ages."""
        for age in (65, 70, 75, 80, 85):
            assert _conditional_le(age) > 0, f"Expected positive LE at age {age}"
