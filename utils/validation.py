"""
Validation utilities for the Monte Carlo Retire.

Includes validation functions and real-time UI feedback components.
"""

from dataclasses import dataclass
from typing import Optional
import streamlit as st

from retire.exceptions import (
    AgeValidationError,
    InvalidStateError,
    ValidationError,
)

# Type alias for validation result tuples
ValidationResult = tuple[bool, Optional[str]]


# Real-time Validation Feedback Components

@dataclass
class ValidationFeedback:
    """Feedback for a validation result."""
    is_valid: bool
    message: str
    icon: str = ""


def show_age_validation_feedback(
    current_age: int,
    retirement_age: int,
    life_expectancy: int,
) -> bool:
    """
    Show real-time validation feedback for age parameters.

    Returns True if all validations pass.
    """
    issues = []
    warnings = []

    # Current age check
    if not 18 <= current_age <= 100:
        issues.append(f"⚠️ Current age must be 18-100 (got {current_age})")

    # Retirement age check
    if retirement_age <= current_age:
        years_needed = current_age - retirement_age + 1
        issues.append(
            f"🗓️ Retirement age ({retirement_age}) must be after current age ({current_age}). "
            f"Add at least {years_needed} years."
        )
    elif retirement_age - current_age < 1:
        warnings.append("💡 You're planning to retire very soon!")

    # Life expectancy check
    if life_expectancy <= retirement_age:
        issues.append(
            f"📊 Life expectancy ({life_expectancy}) must be after retirement ({retirement_age})"
        )
    elif life_expectancy < 80:
        warnings.append("💡 Consider a higher life expectancy for safer planning")

    # Retirement years calculation
    if retirement_age > current_age and life_expectancy > retirement_age:
        retirement_years = life_expectancy - retirement_age
        accumulation_years = retirement_age - current_age
        st.caption(
            f"📈 **{accumulation_years}** years to save, "
            f"**{retirement_years}** years in retirement"
        )

    # Show issues
    for issue in issues:
        st.error(issue)

    # Show warnings
    for warning in warnings:
        st.warning(warning)

    # Show success if no issues
    if not issues:
        st.success("✅ Age parameters look good!")
        return True

    return False


def show_inline_validation(
    is_valid: bool,
    success_msg: str = "Valid",
    error_msg: str = "Invalid",
) -> None:
    """Show inline validation indicator (green check or red x)."""
    if is_valid:
        st.markdown(f"<span style='color: green;'>✓ {success_msg}</span>", unsafe_allow_html=True)
    else:
        st.markdown(f"<span style='color: red;'>✗ {error_msg}</span>", unsafe_allow_html=True)


def validate_and_show_feedback(
    value: float,
    min_val: float,
    max_val: float,
    field_name: str,
    unit: str = "",
    context_hint: Optional[str] = None,
) -> bool:
    """
    Validate a numeric value and show real-time feedback.

    Args:
        value: The value to validate
        min_val: Minimum allowed value
        max_val: Maximum allowed value
        field_name: Display name of the field
        unit: Unit to display (e.g., "%", "years")
        context_hint: Optional hint about typical values

    Returns:
        True if valid
    """
    is_valid = min_val <= value <= max_val

    if is_valid:
        if context_hint:
            st.caption(f"✅ {context_hint}")
    else:
        if value < min_val:
            st.error(f"⬆️ {field_name} should be at least {min_val}{unit}")
        else:
            st.error(f"⬇️ {field_name} should be at most {max_val}{unit}")

    return is_valid


def get_validation_color(is_valid: bool) -> str:
    """Get CSS color for validation state."""
    return "green" if is_valid else "red"

# Valid US state codes
VALID_US_STATES = {
    'AL', 'AK', 'AZ', 'AR', 'CA', 'CO', 'CT', 'DE', 'FL', 'GA',
    'HI', 'ID', 'IL', 'IN', 'IA', 'KS', 'KY', 'LA', 'ME', 'MD',
    'MA', 'MI', 'MN', 'MS', 'MO', 'MT', 'NE', 'NV', 'NH', 'NJ',
    'NM', 'NY', 'NC', 'ND', 'OH', 'OK', 'OR', 'PA', 'RI', 'SC',
    'SD', 'TN', 'TX', 'UT', 'VT', 'VA', 'WA', 'WV', 'WI', 'WY',
    'DC',  # District of Columbia
}


def validate_state_code(state: str, raise_on_error: bool = False) -> tuple[bool, Optional[str]]:
    """
    Validate a US state code.

    Args:
        state: Two-letter state code (e.g., 'CA', 'NY')
        raise_on_error: If True, raise InvalidStateError instead of returning tuple

    Returns:
        Tuple of (is_valid, error_message)
        error_message is None if valid

    Raises:
        InvalidStateError: If raise_on_error is True and validation fails
    """
    if not state:
        error_msg = "State code is required. Please provide a two-letter US state code (e.g., 'CA', 'NY')."
        if raise_on_error:
            raise InvalidStateError(error_msg)
        return False, error_msg

    state_upper = state.upper().strip()

    if len(state_upper) != 2:
        error_msg = f"State code must be exactly 2 letters. Received: '{state}' ({len(state)} characters)"
        if raise_on_error:
            raise InvalidStateError(error_msg)
        return False, error_msg

    if state_upper not in VALID_US_STATES:
        error_msg = (
            f"'{state_upper}' is not a valid US state code. "
            f"Please use a valid two-letter state abbreviation (e.g., 'CA', 'NY', 'TX')."
        )
        if raise_on_error:
            raise InvalidStateError(error_msg)
        return False, error_msg

    return True, None


def validate_age_constraints(
    current_age: int,
    retirement_age: int,
    life_expectancy: int,
    raise_on_error: bool = False,
) -> tuple[bool, Optional[str]]:
    """
    Validate age-related constraints.

    Args:
        current_age: Current age
        retirement_age: Planned retirement age
        life_expectancy: Expected lifespan
        raise_on_error: If True, raise AgeValidationError instead of returning tuple

    Returns:
        Tuple of (is_valid, error_message)

    Raises:
        AgeValidationError: If raise_on_error is True and validation fails
    """
    # Validate current age range
    if not 18 <= current_age <= 100:
        error_msg = (
            f"Current age ({current_age}) must be between 18 and 100. "
            f"Please enter a realistic age value."
        )
        if raise_on_error:
            raise AgeValidationError(error_msg)
        return False, error_msg

    # Validate retirement age range
    if not 18 <= retirement_age <= 100:
        error_msg = (
            f"Retirement age ({retirement_age}) must be between 18 and 100. "
            f"Please enter a realistic retirement age."
        )
        if raise_on_error:
            raise AgeValidationError(error_msg)
        return False, error_msg

    # Validate life expectancy range
    if not 50 <= life_expectancy <= 120:
        error_msg = (
            f"Life expectancy ({life_expectancy}) must be between 50 and 120. "
            f"Please enter a realistic life expectancy."
        )
        if raise_on_error:
            raise AgeValidationError(error_msg)
        return False, error_msg

    # Validate logical constraints
    if retirement_age <= current_age:
        years_diff = current_age - retirement_age + 1
        error_msg = (
            f"Retirement age ({retirement_age}) must be greater than current age ({current_age}). "
            f"You need to add at least {years_diff} years to your retirement age."
        )
        if raise_on_error:
            raise AgeValidationError(error_msg)
        return False, error_msg

    if life_expectancy <= retirement_age:
        error_msg = (
            f"Life expectancy ({life_expectancy}) must be greater than retirement age ({retirement_age}). "
            f"This ensures you have retirement years to plan for."
        )
        if raise_on_error:
            raise AgeValidationError(error_msg)
        return False, error_msg

    return True, None


def validate_financial_params(
    withdrawal_rate: float,
    expected_return: float,
    inflation_rate: float,
    raise_on_error: bool = False,
) -> tuple[bool, Optional[str]]:
    """
    Validate financial parameters.

    Args:
        withdrawal_rate: Annual withdrawal rate (e.g., 0.04 for 4%)
        expected_return: Expected annual return (e.g., 0.07 for 7%)
        inflation_rate: Expected inflation rate (e.g., 0.03 for 3%)
        raise_on_error: If True, raise FinancialValidationError instead of returning tuple

    Returns:
        Tuple of (is_valid, error_message)

    Raises:
        ValidationError: If raise_on_error is True and validation fails
    """
    warnings = []

    if not 0.01 <= withdrawal_rate <= 0.20:
        error_msg = (
            f"Withdrawal rate ({withdrawal_rate*100:.1f}%) is outside the valid range. "
            f"Must be between 1% and 20%. "
            f"The commonly recommended safe withdrawal rate is around 4%."
        )
        if raise_on_error:
            raise ValidationError(error_msg)
        return False, error_msg

    if not 0.0 <= expected_return <= 0.30:
        error_msg = (
            f"Expected return ({expected_return*100:.1f}%) is outside the valid range. "
            f"Must be between 0% and 30%. "
            f"Historical stock market average is around 7-10% annually."
        )
        if raise_on_error:
            raise ValidationError(error_msg)
        return False, error_msg

    if not 0.0 <= inflation_rate <= 0.15:
        error_msg = (
            f"Inflation rate ({inflation_rate*100:.1f}%) is outside the valid range. "
            f"Must be between 0% and 15%. "
            f"Historical average inflation in the US is around 2-3%."
        )
        if raise_on_error:
            raise ValidationError(error_msg)
        return False, error_msg

    # Warn if withdrawal rate exceeds expected real return
    real_return = expected_return - inflation_rate
    if withdrawal_rate > real_return and real_return > 0:
        warnings.append(
            "Withdrawal rate exceeds expected real return. "
            "Portfolio may deplete faster than projected."
        )

    if warnings:
        return True, "; ".join(warnings)
    return True, None


def validate_positive_number(
    value: float,
    field_name: str,
    raise_on_error: bool = False,
) -> tuple[bool, Optional[str]]:
    """
    Validate that a number is positive.

    Args:
        value: The value to validate
        field_name: Name of the field for error messages
        raise_on_error: If True, raise ValidationError instead of returning tuple

    Returns:
        Tuple of (is_valid, error_message)

    Raises:
        ValidationError: If raise_on_error is True and validation fails
    """
    if value < 0:
        error_msg = f"{field_name} cannot be negative. Received: {value}"
        if raise_on_error:
            raise ValidationError(error_msg)
        return False, error_msg

    return True, None


def validate_percentage(
    value: float,
    field_name: str,
    min_val: float = 0.0,
    max_val: float = 1.0,
    raise_on_error: bool = False,
) -> tuple[bool, Optional[str]]:
    """
    Validate that a percentage value is within bounds.

    Args:
        value: The percentage value (as decimal, e.g., 0.04 for 4%)
        field_name: Name of the field for error messages
        min_val: Minimum allowed value (default 0.0)
        max_val: Maximum allowed value (default 1.0)
        raise_on_error: If True, raise ValidationError instead of returning tuple

    Returns:
        Tuple of (is_valid, error_message)

    Raises:
        ValidationError: If raise_on_error is True and validation fails
    """
    if not min_val <= value <= max_val:
        error_msg = (
            f"{field_name} ({value*100:.1f}%) must be between "
            f"{min_val*100:.1f}% and {max_val*100:.1f}%."
        )
        if raise_on_error:
            raise ValidationError(error_msg)
        return False, error_msg

    return True, None
