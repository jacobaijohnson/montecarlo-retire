"""
User-friendly error handling utilities for the Monte Carlo Retire.

Provides contextual error messages with troubleshooting hints instead of
generic technical error messages.
"""

from dataclasses import dataclass
from typing import Optional
import streamlit as st
import logging

logger = logging.getLogger(__name__)


@dataclass
class UserFriendlyError:
    """A user-friendly error with context and troubleshooting hints."""
    title: str
    message: str
    hints: list[str]
    icon: str = "⚠️"
    severity: str = "warning"  # "info", "warning", "error"


# Error Mapping - Maps technical errors to user-friendly messages

ERROR_MAPPINGS = {
    "retirement_age": UserFriendlyError(
        title="Retirement Age Issue",
        message="Your retirement age needs to be greater than your current age.",
        hints=[
            "Check your current age in the Scenario Setup tab",
            "Increase your retirement age to at least 1 year after current age",
            "If you're already retired, set retirement age to your current age"
        ],
        icon="🗓️",
        severity="warning"
    ),
    "life_expectancy": UserFriendlyError(
        title="Life Expectancy Issue",
        message="Life expectancy must be greater than retirement age.",
        hints=[
            "This ensures there are retirement years to plan for",
            "Try increasing life expectancy to at least 85-95 years",
            "Consider using actuarial tables for a realistic estimate"
        ],
        icon="📊",
        severity="warning"
    ),
    "insufficient_balance": UserFriendlyError(
        title="Low Starting Balance",
        message="Your current savings may be too low for the planned withdrawals.",
        hints=[
            "Consider reducing your withdrawal rate",
            "Review your annual expense estimates",
            "Add additional savings or income sources",
            "Consider delaying retirement to save more"
        ],
        icon="💰",
        severity="warning"
    ),
    "simulation_failed": UserFriendlyError(
        title="Simulation Could Not Complete",
        message="The simulation encountered an issue while running.",
        hints=[
            "Try reducing the number of simulations (start with 1,000)",
            "Check your scenario parameters for unusual values",
            "Refresh the page and try again",
            "If the issue persists, try creating a new scenario"
        ],
        icon="🔄",
        severity="error"
    ),
    "save_failed": UserFriendlyError(
        title="Could Not Save Changes",
        message="Your changes couldn't be saved to disk.",
        hints=[
            "Check if the data folder exists and is writable",
            "Try saving again in a few seconds",
            "If using Docker, check volume permissions",
            "Export your scenario as a backup"
        ],
        icon="💾",
        severity="error"
    ),
    "load_failed": UserFriendlyError(
        title="Could Not Load Data",
        message="Unable to load your saved scenarios.",
        hints=[
            "Check if the scenarios.json file exists in the data folder",
            "The file may be corrupted - check for a .bak backup file",
            "Try restarting the application",
            "You may need to create a new scenario"
        ],
        icon="📂",
        severity="error"
    ),
    "invalid_input": UserFriendlyError(
        title="Invalid Input",
        message="One or more of your inputs contains an invalid value.",
        hints=[
            "Check that all numbers are positive",
            "Ensure percentages are between 0-100%",
            "Dates should be in valid format",
            "Remove any special characters from text fields"
        ],
        icon="✏️",
        severity="warning"
    ),
    "connection_error": UserFriendlyError(
        title="Connection Issue",
        message="Unable to connect to the required service.",
        hints=[
            "Check your internet connection",
            "Try refreshing the page",
            "Wait a moment and try again",
            "The service may be temporarily unavailable"
        ],
        icon="🌐",
        severity="error"
    ),
}


def get_friendly_error(
    error_key: str,
    technical_error: Optional[Exception] = None,
) -> UserFriendlyError:
    """
    Get a user-friendly error message for a given error key.

    Args:
        error_key: Key to look up in ERROR_MAPPINGS
        technical_error: Optional technical exception for logging

    Returns:
        UserFriendlyError with context and hints
    """
    if technical_error:
        logger.error(f"Error [{error_key}]: {technical_error}", exc_info=True)

    if error_key in ERROR_MAPPINGS:
        return ERROR_MAPPINGS[error_key]

    # Default fallback error
    return UserFriendlyError(
        title="Something Went Wrong",
        message="An unexpected error occurred.",
        hints=[
            "Try refreshing the page",
            "Check your inputs and try again",
            "If the problem persists, contact support"
        ],
        icon="❌",
        severity="error"
    )


def show_error(
    error: UserFriendlyError,
    expanded: bool = True,
) -> None:
    """
    Display a user-friendly error message in Streamlit.

    Args:
        error: UserFriendlyError to display
        expanded: Whether the hints section should be expanded
    """
    if error.severity == "error":
        st.error(f"{error.icon} **{error.title}**: {error.message}")
    elif error.severity == "warning":
        st.warning(f"{error.icon} **{error.title}**: {error.message}")
    else:
        st.info(f"{error.icon} **{error.title}**: {error.message}")

    if error.hints:
        with st.expander("💡 Troubleshooting Tips", expanded=expanded):
            for i, hint in enumerate(error.hints, 1):
                st.markdown(f"{i}. {hint}")


def show_error_by_key(
    error_key: str,
    technical_error: Optional[Exception] = None,
    expanded: bool = True,
) -> None:
    """
    Convenience function to show error by key.

    Args:
        error_key: Key to look up in ERROR_MAPPINGS
        technical_error: Optional technical exception
        expanded: Whether hints should be expanded
    """
    error = get_friendly_error(error_key, technical_error)
    show_error(error, expanded)


def handle_simulation_error(e: Exception) -> None:
    """
    Handle simulation-related errors with appropriate messaging.

    Analyzes the exception to provide the most relevant user message.

    Args:
        e: The exception that occurred
    """
    error_str = str(e).lower()

    # NOTE: Error pattern matching uses substring contains. This is intentionally
    # loose to catch variations of common errors. For precise matching, consider
    # using regex patterns or error codes.
    if "retirement" in error_str and "age" in error_str:
        show_error_by_key("retirement_age", e)
    elif "life expectancy" in error_str or "life_expectancy" in error_str:
        show_error_by_key("life_expectancy", e)
    elif "balance" in error_str or "insufficient" in error_str:
        show_error_by_key("insufficient_balance", e)
    else:
        show_error_by_key("simulation_failed", e)


def show_success(
    message: str,
    icon: str = "✅",
) -> None:
    """
    Display a success message with icon.

    Args:
        message: Success message to display
        icon: Icon to show (default checkmark)
    """
    st.success(f"{icon} {message}")


def show_info_hint(
    message: str,
    icon: str = "💡",
) -> None:
    """
    Display an informational hint to the user.

    Args:
        message: Hint message
        icon: Icon to show (default lightbulb)
    """
    st.info(f"{icon} {message}")
