"""Property-based tests for Social Security benefit invariants."""

from hypothesis import given, settings
from hypothesis import strategies as st

from retire.engine.social_security import SocialSecurityCalculator


@settings(max_examples=200, deadline=None)
@given(
    aime_low=st.floats(min_value=0, max_value=9_000, allow_nan=False, allow_infinity=False),
    delta=st.floats(min_value=1, max_value=5_000, allow_nan=False, allow_infinity=False),
)
def test_pia_monotonically_non_decreasing(aime_low, delta):
    """PIA is monotonically non-decreasing in AIME."""
    aime_high = aime_low + delta
    calc = SocialSecurityCalculator(birth_year=1960)
    pia_low = calc.calculate_pia(aime_low)
    pia_high = calc.calculate_pia(aime_high)
    assert pia_high >= pia_low - 0.01


@settings(max_examples=150, deadline=None)
@given(
    higher_earner_pia=st.floats(min_value=500, max_value=4_000, allow_nan=False, allow_infinity=False),
    lower_earner_pia=st.floats(min_value=0, max_value=2_000, allow_nan=False, allow_infinity=False),
    claiming_age=st.integers(min_value=62, max_value=70),
)
def test_spousal_benefit_lte_half_primary_pia(higher_earner_pia, lower_earner_pia, claiming_age):
    """
    Spousal benefit never exceeds 50% of the primary earner's PIA.

    Social Security rules: the maximum spousal benefit at FRA is 50% of the
    worker's PIA. Early claiming reduces it further; it cannot go above 50%.
    """
    calc = SocialSecurityCalculator(birth_year=1960)
    spousal = calc.calculate_spousal_benefit(
        higher_earner_pia=higher_earner_pia,
        lower_earner_pia=lower_earner_pia,
        claiming_age=claiming_age,
    )
    assert spousal <= higher_earner_pia * 0.50 + 0.01


@settings(max_examples=100, deadline=None)
@given(
    aime=st.floats(min_value=0, max_value=9_000, allow_nan=False, allow_infinity=False),
)
def test_pia_always_non_negative(aime):
    """PIA must be >= 0 for any non-negative AIME."""
    calc = SocialSecurityCalculator(birth_year=1960)
    pia = calc.calculate_pia(aime)
    assert pia >= 0.0
