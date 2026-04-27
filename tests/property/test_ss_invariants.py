"""Property-based tests for Social Security benefit invariants."""

from hypothesis import given, settings
from hypothesis import strategies as st

from retire.domain.social_security import SocialSecurityCalculator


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
    The returned benefit never exceeds the greater of:
      - 50% of the higher earner's PIA (the spousal component), or
      - the lower earner's own benefit (which includes DRCs if claiming > FRA).

    calculate_spousal_benefit returns max(own_benefit, spousal_benefit).
    When the lower earner's own benefit with DRCs exceeds 50% of the higher
    earner's PIA, the returned value can be above 50%.
    """
    calc = SocialSecurityCalculator(birth_year=1960)
    spousal = calc.calculate_spousal_benefit(
        higher_earner_pia=higher_earner_pia,
        lower_earner_pia=lower_earner_pia,
        claiming_age=claiming_age,
    )
    own_benefit = calc.calculate_benefit_at_age(lower_earner_pia, claiming_age)
    upper_bound = max(higher_earner_pia * 0.50, own_benefit) + 0.01
    assert spousal <= upper_bound


@settings(max_examples=100, deadline=None)
@given(
    aime=st.floats(min_value=0, max_value=9_000, allow_nan=False, allow_infinity=False),
)
def test_pia_always_non_negative(aime):
    """PIA must be >= 0 for any non-negative AIME."""
    calc = SocialSecurityCalculator(birth_year=1960)
    pia = calc.calculate_pia(aime)
    assert pia >= 0.0
