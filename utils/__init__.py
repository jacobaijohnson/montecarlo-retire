"""Utility functions for the Monte Carlo Retire."""

from utils.persistence import (
    load_scenarios,
    save_scenarios,
    get_last_scenario_id,
    save_last_scenario_id,
    SCENARIOS_FILE,
    LAST_SCENARIO_FILE,
)
from utils.constants import *
from utils.validation import validate_state_code, VALID_US_STATES
from utils.calculations import (
    calculate_full_retirement_age,
    calculate_inflation_factor,
    calculate_inflation_factors_array,
    safe_divide,
    calculate_present_value,
    calculate_future_value,
    annuity_factor,
    calculate_real_return,
)

__all__ = [
    "load_scenarios",
    "save_scenarios",
    "get_last_scenario_id",
    "save_last_scenario_id",
    "SCENARIOS_FILE",
    "LAST_SCENARIO_FILE",
    "validate_state_code",
    "VALID_US_STATES",
    # Calculation utilities
    "calculate_full_retirement_age",
    "calculate_inflation_factor",
    "calculate_inflation_factors_array",
    "safe_divide",
    "calculate_present_value",
    "calculate_future_value",
    "annuity_factor",
    "calculate_real_return",
]
