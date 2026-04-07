"""Modular UI pages for the Monte Carlo Retire Streamlit application.

This package provides decomposed UI components extracted from the
monolithic streamlit_app.py. Each module handles a specific tab or
section of the application.

Modules:
    overview        — Dashboard with key metrics, gauge, balance distribution
    sidebar         — Scenario navigation, creation, display settings
    scenario_editor — Multi-tab scenario configuration form
    simulation_runner — Monte Carlo execution with background jobs
    charts          — Plotly visualization components (fan charts, withdrawals)
    planning        — What-if analysis, guardrails, income timeline
    stress_test     — Historical scenario backtesting
    advanced_analytics — Deep-dive result analysis
    advanced_planning  — 24 specialized retirement planning tools
    ai_advisor      — Ollama-based personalized advice
    data_service    — Unified persistence layer (JSON / DB)

Usage (requires streamlit to be installed):
    from ui_pages.overview import render_overview
    from ui_pages.sidebar import render_sidebar
    from ui_pages.scenario_editor import render_scenario_editor
    from ui_pages.simulation_runner import render_simulation
    from ui_pages.charts import render_charts
    from ui_pages.data_service import DataService

The imports are lazy to avoid ImportError when streamlit is not
installed (e.g., during backend-only testing).
"""


def __getattr__(name: str):
    """Lazy import to avoid requiring streamlit at import time."""
    _lazy_imports = {
        # Fully extracted modules
        "render_overview": ("ui_pages.overview", "render_overview"),
        "render_sidebar": ("ui_pages.sidebar", "render_sidebar"),
        "render_scenario_editor": ("ui_pages.scenario_editor", "render_scenario_editor"),
        "render_simulation": ("ui_pages.simulation_runner", "render_simulation"),
        "render_charts": ("ui_pages.charts", "render_charts"),
        # Bridge modules (delegate to monolithic functions during migration)
        "render_planning": ("ui_pages.planning", "render_planning"),
        "render_stress_test": ("ui_pages.stress_test", "render_stress_test"),
        "render_advanced_analytics": ("ui_pages.advanced_analytics", "render_advanced_analytics"),
        "render_advanced_planning": ("ui_pages.advanced_planning", "render_advanced_planning"),
        "render_ai_advisor": ("ui_pages.ai_advisor", "render_ai_advisor"),
        # Non-UI utilities (safe to import without streamlit)
        "DataService": ("ui_pages.data_service", "DataService"),
    }
    if name in _lazy_imports:
        module_path, attr_name = _lazy_imports[name]
        import importlib
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
    raise AttributeError(f"module 'ui_pages' has no attribute {name!r}")


__all__ = [
    "render_overview",
    "render_sidebar",
    "render_scenario_editor",
    "render_simulation",
    "render_charts",
    "render_planning",
    "render_stress_test",
    "render_advanced_analytics",
    "render_advanced_planning",
    "render_ai_advisor",
    "DataService",
]
