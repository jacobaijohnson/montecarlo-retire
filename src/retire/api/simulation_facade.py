"""
Simulation Facade — API boundary between UI and engine layers.

REQ-013: The Streamlit UI should import simulation-related classes from this
facade module rather than directly from retire.engine.* modules. This creates
a clean architectural boundary that:

1. Decouples the UI from engine internals
2. Allows the engine to be refactored without breaking UI imports
3. Provides a single point of control for engine access
4. Enables future migration to a distributed architecture (Celery, etc.)

Usage in Streamlit:
    from retire.api.simulation_facade import Simulator, SimulationConfig
    from retire.api.simulation_facade import SensitivityAnalyzer
    from retire.api.simulation_facade import check_ollama_status
"""

# Re-export core simulation classes
from retire.engine.simulator import (
    Simulator,
    SimulationConfig,
    SimulationResult,
    SimulationRun,
    YearlySnapshot,
)

# Re-export sensitivity analysis
from retire.engine.advanced_monte_carlo import SensitivityAnalyzer

# Re-export Ollama advisor status check
from retire.engine.ollama_advisor import check_ollama_status

__all__ = [
    "Simulator",
    "SimulationConfig",
    "SimulationResult",
    "SimulationRun",
    "YearlySnapshot",
    "SensitivityAnalyzer",
    "check_ollama_status",
]
