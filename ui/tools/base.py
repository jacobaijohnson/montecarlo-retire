"""
Base classes for retirement planning tools.

Defines the interface and common functionality for all tools.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional, TYPE_CHECKING

import streamlit as st

from ui.state import get_result_cache

if TYPE_CHECKING:
    from retire.models.scenario import Scenario


class ToolCategory(Enum):
    """Categories for organizing tools."""

    TIMING = "timing"
    TAX = "tax"
    INCOME = "income"
    HEALTHCARE = "healthcare"
    RISK = "risk"
    ESTATE = "estate"
    SAVINGS = "savings"
    DEBT = "debt"
    ANALYSIS = "analysis"


@dataclass
class ToolConfig:
    """Configuration for a tool."""

    id: str
    name: str
    icon: str
    category: ToolCategory
    description: str

    # Display options
    tab_name: str = ""
    priority: int = 50  # Lower = appears first
    enabled: bool = True

    # Feature flags
    requires_simulation: bool = False
    requires_spouse: bool = False

    def __post_init__(self):
        if not self.tab_name:
            self.tab_name = f"{self.icon} {self.name}"


@dataclass
class ToolResult:
    """Result from running a tool."""

    success: bool
    data: dict = field(default_factory=dict)
    summary: str = ""
    warnings: list = field(default_factory=list)
    recommendations: list = field(default_factory=list)
    charts: list = field(default_factory=list)

    # For report generation
    report_sections: list = field(default_factory=list)


class BaseTool(ABC):
    """
    Base class for all retirement planning tools.

    Subclasses implement specific tools (RMD, Tax Bracket, etc.)
    by overriding the render() and calculate() methods.
    """

    config: ToolConfig

    def __init__(self):
        """Initialize the tool."""
        self._result: Optional[ToolResult] = None

    @property
    def id(self) -> str:
        return self.config.id

    @property
    def name(self) -> str:
        return self.config.name

    @property
    def category(self) -> ToolCategory:
        return self.config.category

    @property
    def tab_name(self) -> str:
        return self.config.tab_name

    @property
    def result(self) -> Optional[ToolResult]:
        """Get the last calculation result."""
        return self._result

    def can_run(self, scenario: Scenario) -> tuple[bool, str]:
        """
        Check if this tool can run with the given scenario.

        Returns:
            Tuple of (can_run, reason_if_not)
        """
        if scenario is None:
            return False, "Can't run tool without scenario"

        if self.config.requires_spouse and scenario.spouse is None:
            return False, "This tool requires a spouse to be configured."

        if self.config.requires_simulation:
            result = st.session_state.get('result')
            if not result:
                return False, "Please run a Monte Carlo simulation first."

        return True, ""

    @abstractmethod
    def render(self, scenario: Scenario) -> None:
        """
        Render the tool's UI.

        This is the main entry point for displaying the tool
        in the Streamlit interface.
        """
        pass

    def get_session_key(self, key: str) -> str:
        """Get a namespaced session state key for this tool."""
        return f"tool_{self.id}_{key}"

    def get_state(self, key: str, default: Any = None) -> Any:
        """Get a value from session state for this tool."""
        return st.session_state.get(self.get_session_key(key), default)

    def set_state(self, key: str, value: Any) -> None:
        """Set a value in session state for this tool."""
        st.session_state[self.get_session_key(key)] = value

    def clear_state(self) -> None:
        """Clear all session state for this tool."""
        prefix = f"tool_{self.id}_"
        keys_to_remove = [
            k for k in st.session_state.keys()
            if k.startswith(prefix)
        ]
        for k in keys_to_remove:
            del st.session_state[k]

    def generate_report_section(self, scenario: Scenario) -> dict:
        """
        Generate a report section for this tool's results.

        Override this to provide custom report content.

        Returns:
            Dict with keys: title, summary, details, charts, recommendations
        """
        if not self._result:
            return {}

        return {
            "title": self.name,
            "icon": self.config.icon,
            "summary": self._result.summary,
            "details": self._result.data,
            "charts": self._result.charts,
            "recommendations": self._result.recommendations,
            "warnings": self._result.warnings,
        }

    def get_eli5_summary(self, scenario: Scenario) -> str:
        """
        Get an ELI5 (Explain Like I'm 5) summary.

        Override this to provide simple explanations.
        """
        return self._result.summary if self._result else ""

    def get_cached_result(
        self, scenario: "Scenario", params: dict = None
    ) -> Optional[dict]:
        """Retrieve a cached calculation result from the ToolResultCache."""
        cache = get_result_cache()
        return cache.get(self.id, scenario, params)

    def store_cached_result(
        self, scenario: "Scenario", result: dict, params: dict = None
    ) -> None:
        """Store a calculation result in the ToolResultCache."""
        cache = get_result_cache()
        cache.set(self.id, scenario, result, params)

    def invalidate_cache(self) -> None:
        """Invalidate cached results for this tool."""
        cache = get_result_cache()
        cache.invalidate(self.id)
