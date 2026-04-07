"""
Tool registry for dynamic tool loading.

This module provides a centralized registry for managing and
discovering retirement planning tools.
"""

from __future__ import annotations

from typing import Optional

from .base import BaseTool, ToolCategory


class ToolRegistry:
    """
    Central registry for all retirement planning tools.

    Supports:
    - Dynamic tool discovery and loading
    - Tool organization by category
    """

    def __init__(self):
        self._tools: dict[str, BaseTool] = {}
        self._categories: dict[ToolCategory, list[BaseTool]] = {
            cat: [] for cat in ToolCategory
        }
        self._loaded = False

    def register(self, tool: BaseTool) -> None:
        """
        Register a tool with the registry.

        Args:
            tool: The tool instance to register
        """
        self._tools[tool.id] = tool
        self._categories[tool.category].append(tool)

    def get_tool(self, tool_id: str) -> Optional[BaseTool]:
        """Get a tool by ID."""
        return self._tools.get(tool_id)

    def get_tools(
        self,
        category: Optional[ToolCategory] = None,
        enabled_only: bool = True,
    ) -> list[BaseTool]:
        """
        Get all registered tools.

        Args:
            category: Filter by category (optional)
            enabled_only: Only return enabled tools

        Returns:
            List of tools sorted by priority
        """
        if category:
            tools = self._categories.get(category, [])
        else:
            tools = list(self._tools.values())

        if enabled_only:
            tools = [t for t in tools if t.config.enabled]

        return sorted(tools, key=lambda t: t.config.priority)

    def discover_tools(self, package_path: str = None) -> None:
        """
        Discover and load tools from the tools package.

        This method scans the tools directory for tool modules
        and automatically registers any BaseTool subclasses found.
        """
        if self._loaded:
            return

        # Import the planning tools module
        try:
            from ui.tools import planning
            planning.register_all(self)
        except ImportError as e:
            # Fallback: try direct import
            try:
                import ui.tools.planning as planning_module
                planning_module.register_all(self)
            except ImportError:
                pass

        # Import equity tools module
        try:
            from ui.tools import equity
            equity.register_equity(self)
        except ImportError as e:
            # Equity tools are optional
            pass

        self._loaded = True


# Global registry instance
_registry: Optional[ToolRegistry] = None


def get_registry() -> ToolRegistry:
    """Get the global tool registry."""
    global _registry
    if _registry is None:
        _registry = ToolRegistry()
        _registry.discover_tools()
    return _registry
