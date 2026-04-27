"""Property-based tests for withdrawal strategy invariants."""

from hypothesis import given, settings
from hypothesis import strategies as st

from retire.domain.withdrawal import (
    FixedPercentageStrategy,
    FixedDollarStrategy,
    DynamicPercentageStrategy,
    GuardrailsStrategy,
    VariablePercentageStrategy,
)

_STRATEGIES = [
    lambda: FixedPercentageStrategy(withdrawal_rate=0.04),
    lambda: FixedDollarStrategy(annual_amount=40_000),
    lambda: DynamicPercentageStrategy(),
    lambda: GuardrailsStrategy(),
    lambda: VariablePercentageStrategy(life_expectancy=95),
]


@settings(max_examples=200, deadline=None)
@given(
    balance=st.floats(min_value=0, max_value=10_000_000, allow_nan=False, allow_infinity=False),
    year=st.integers(min_value=0, max_value=50),
    inflation=st.floats(min_value=0.5, max_value=3.0, allow_nan=False, allow_infinity=False),
    prior_w=st.floats(min_value=0, max_value=500_000, allow_nan=False, allow_infinity=False),
)
def test_fixed_percentage_never_negative(balance, year, inflation, prior_w):
    """FixedPercentageStrategy never returns a negative withdrawal."""
    strategy = FixedPercentageStrategy(withdrawal_rate=0.04)
    w = strategy.calculate_withdrawal(
        portfolio_balance=balance,
        initial_balance=balance,
        year=year,
        inflation_cumulative=inflation,
        prior_withdrawal=prior_w,
    )
    assert w >= 0.0


@settings(max_examples=200, deadline=None)
@given(
    balance=st.floats(min_value=0, max_value=10_000_000, allow_nan=False, allow_infinity=False),
    year=st.integers(min_value=0, max_value=50),
    prior_w=st.floats(min_value=0, max_value=500_000, allow_nan=False, allow_infinity=False),
)
def test_guardrails_never_negative(balance, year, prior_w):
    """GuardrailsStrategy never returns a negative withdrawal."""
    strategy = GuardrailsStrategy(
        initial_rate=0.05,
        upper_guardrail=0.06,
        lower_guardrail=0.04,
        adjustment_to_rate=0.045,
    )
    w = strategy.calculate_withdrawal(
        portfolio_balance=balance,
        initial_balance=balance,
        year=year,
        inflation_cumulative=1.0,
        prior_withdrawal=prior_w,
    )
    assert w >= 0.0


@settings(max_examples=200, deadline=None)
@given(
    balance=st.floats(min_value=0, max_value=10_000_000, allow_nan=False, allow_infinity=False),
    current_age=st.integers(min_value=50, max_value=94),
)
def test_vpw_never_negative(balance, current_age):
    """VariablePercentageStrategy never returns a negative withdrawal."""
    strategy = VariablePercentageStrategy(life_expectancy=95)
    w = strategy.calculate_withdrawal(
        portfolio_balance=balance,
        initial_balance=balance,
        year=0,
        inflation_cumulative=1.0,
        prior_withdrawal=0,
        current_age=current_age,
    )
    assert w >= 0.0


@settings(max_examples=150, deadline=None)
@given(
    balance=st.floats(min_value=100_000, max_value=10_000_000, allow_nan=False, allow_infinity=False),
    age_young=st.integers(min_value=50, max_value=79),
    age_gap=st.integers(min_value=1, max_value=14),
)
def test_vpw_more_years_means_lower_or_equal_rate(balance, age_young, age_gap):
    """VPW: more years remaining → lower or equal withdrawal rate."""
    age_older = age_young + age_gap
    strategy = VariablePercentageStrategy(life_expectancy=95)

    w_young = strategy.calculate_withdrawal(
        portfolio_balance=balance, initial_balance=balance,
        year=0, inflation_cumulative=1.0, prior_withdrawal=0,
        current_age=age_young,
    )
    w_older = strategy.calculate_withdrawal(
        portfolio_balance=balance, initial_balance=balance,
        year=0, inflation_cumulative=1.0, prior_withdrawal=0,
        current_age=age_older,
    )

    rate_young = w_young / balance if balance > 0 else 0
    rate_older = w_older / balance if balance > 0 else 0

    # Older person (fewer years remaining) should have >= rate than younger person
    assert rate_older >= rate_young - 0.001  # small float tolerance
