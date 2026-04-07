"""
Equity & RSU planning tools — BaseTool subclasses for the Monte Carlo Retire.

Provides RSU vest tracking, price simulation, RSU income by year,
and equity settings as integrated planning tools.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ui.tools.base import BaseTool, ToolConfig, ToolCategory

if TYPE_CHECKING:
    from ui.tools.registry import ToolRegistry
    from retire.models.scenario import Scenario


# Add EQUITY category to ToolCategory if not present
# We reuse INCOME since equity is pre-retirement income, or we can use ANALYSIS
# For cleaner UX, equity tools use INCOME category with distinctive icons


class RSUDashboardTool(BaseTool):
    """Track unvested RSUs, upcoming and prior vests with live prices."""

    config = ToolConfig(
        id="rsu_dashboard",
        name="RSU Dashboard",
        icon="📊",
        category=ToolCategory.INCOME,
        description="Track unvested RSUs with live prices, upcoming & prior vests",
        priority=24,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.equity_planning import render_rsu_dashboard
        render_rsu_dashboard(scenario)


class PriceSimulatorTool(BaseTool):
    """What-if analysis for unvested RSUs at different stock prices."""

    config = ToolConfig(
        id="price_simulator",
        name="Price Simulator",
        icon="🎮",
        category=ToolCategory.INCOME,
        description="What-if analysis: see unvested RSU values at simulated prices",
        priority=25,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.equity_planning import render_price_simulator
        render_price_simulator(scenario)


class TotalCompensationTool(BaseTool):
    """RSU income by year with live stock prices."""

    config = ToolConfig(
        id="total_compensation",
        name="RSU Income by Year",
        icon="💰",
        category=ToolCategory.INCOME,
        description="RSU income breakdown by year with live stock prices",
        priority=26,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.equity_planning import render_total_compensation
        render_total_compensation(scenario)


class EquitySettingsTool(BaseTool):
    """Configure stock ticker, grants, vest schedule, and compensation details."""

    config = ToolConfig(
        id="equity_settings",
        name="Equity Settings",
        icon="⚙️",
        category=ToolCategory.INCOME,
        description="Configure stock ticker, RSU grants, vest schedule, and comp details",
        priority=27,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.equity_planning import render_equity_settings
        render_equity_settings(scenario)


class RSUWithholdingTool(BaseTool):
    """Interactive RSU withholding calculator with tax estimate and state comparison."""

    config = ToolConfig(
        id="rsu_withholding",
        name="RSU Withholding",
        icon="🏦",
        category=ToolCategory.TAX,
        description="Calculate RSU withholding (federal, FICA, state), estimate actual tax, compare states",
        priority=16,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.equity_planning import render_rsu_withholding
        render_rsu_withholding(scenario)


# All equity tool classes
EQUITY_TOOLS = [
    RSUDashboardTool,
    PriceSimulatorTool,
    TotalCompensationTool,
    EquitySettingsTool,
    RSUWithholdingTool,
]


def register_equity(registry: "ToolRegistry") -> None:
    """Register all equity tools with the registry."""
    for tool_class in EQUITY_TOOLS:
        try:
            tool = tool_class()
            registry.register(tool)
        except Exception as e:
            print(f"Warning: Failed to register {tool_class.__name__}: {e}")
