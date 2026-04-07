"""
State management module for Monte Carlo Retire.

This module provides centralized state management for:
- Session state persistence
- Tool settings
- User preferences
- Auto-save/restore functionality
"""

from __future__ import annotations

import json
import hashlib
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Optional, TYPE_CHECKING

logger = logging.getLogger(__name__)

import streamlit as st

if TYPE_CHECKING:
    from retire.models.scenario import Scenario


# Default data directory
DATA_DIR = Path(__file__).parent.parent / "data"


class StateManager:
    """
    Centralized state management for the Monte Carlo Retire.

    Features:
    - Automatic session state initialization
    - Tool settings persistence
    - User preferences
    - Scenario auto-save
    """

    def __init__(self):
        self._defaults: dict[str, Any] = {}
        self._initialized = False

    def register_defaults(self, defaults: dict[str, Any]) -> None:
        """Register default values for session state."""
        self._defaults.update(defaults)

    def init_session_state(self) -> None:
        """Initialize all session state with defaults."""
        if self._initialized:
            return

        # Core defaults
        core_defaults = {
            'scenario': None,
            'result': None,
            'sensitivity': None,
            'whatif': None,
            'ollama_ok': None,
            'ollama_models': [],
            'editing_account': None,
            'show_real_dollars': False,

            # Simulation state
            'simulation_running': False,
            'simulation_progress': 0,
            'simulation_status': "",
            'simulation_start_time': None,

            # Cache metadata
            'result_from_cache': False,
            'result_num_sims': 0,
            'result_timestamp': None,

            # Tool settings
            'tool_settings': {},
            'enabled_tools': None,  # None = all enabled

            # User preferences
            'preferences': {
                'default_simulations': 1_000_000,
                'auto_save': True,
                'show_advanced_options': False,
                'chart_theme': 'default',
            },
        }

        # Merge with custom defaults
        all_defaults = {**core_defaults, **self._defaults}

        for key, value in all_defaults.items():
            if key not in st.session_state:
                st.session_state[key] = value

        self._initialized = True

    def get(self, key: str, default: Any = None) -> Any:
        """Get a value from session state."""
        return st.session_state.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Set a value in session state."""
        st.session_state[key] = value

    def get_preference(self, key: str, default: Any = None) -> Any:
        """Get a user preference."""
        prefs = st.session_state.get('preferences', {})
        return prefs.get(key, default)

    def set_preference(self, key: str, value: Any) -> None:
        """Set a user preference."""
        if 'preferences' not in st.session_state:
            st.session_state['preferences'] = {}
        st.session_state['preferences'][key] = value
        self._save_preferences()

    def get_tool_setting(self, tool_id: str, key: str, default: Any = None) -> Any:
        """Get a setting for a specific tool."""
        settings = st.session_state.get('tool_settings', {})
        tool_settings = settings.get(tool_id, {})
        return tool_settings.get(key, default)

    def set_tool_setting(self, tool_id: str, key: str, value: Any) -> None:
        """Set a setting for a specific tool."""
        if 'tool_settings' not in st.session_state:
            st.session_state['tool_settings'] = {}
        if tool_id not in st.session_state['tool_settings']:
            st.session_state['tool_settings'][tool_id] = {}
        st.session_state['tool_settings'][tool_id][key] = value

    def _save_preferences(self) -> None:
        """Save preferences to disk."""
        prefs_file = DATA_DIR / "preferences.json"
        try:
            DATA_DIR.mkdir(exist_ok=True)
            with open(prefs_file, 'w') as f:
                json.dump(st.session_state.get('preferences', {}), f, indent=2)
        except Exception:
            logger.warning("Failed to save preferences to %s", prefs_file, exc_info=True)

    def load_preferences(self) -> None:
        """Load preferences from disk."""
        prefs_file = DATA_DIR / "preferences.json"
        if prefs_file.exists():
            try:
                with open(prefs_file, 'r') as f:
                    prefs = json.load(f)
                    st.session_state['preferences'] = prefs
            except Exception:
                logger.warning("Failed to load preferences from %s", prefs_file, exc_info=True)


class ToolResultCache:
    """
    Cache for tool calculation results.

    Stores results to avoid re-running expensive calculations.
    """

    def __init__(self):
        self._cache: dict[str, dict] = {}

    def _make_key(self, tool_id: str, scenario_hash: str, params: dict) -> str:
        """Create a cache key."""
        param_str = json.dumps(params, sort_keys=True)
        return f"{tool_id}:{scenario_hash}:{hashlib.md5(param_str.encode()).hexdigest()}"

    def get(
        self,
        tool_id: str,
        scenario: "Scenario",
        params: dict = None,
    ) -> Optional[dict]:
        """Get cached result if available."""
        scenario_hash = self._get_scenario_hash(scenario)
        key = self._make_key(tool_id, scenario_hash, params or {})
        return self._cache.get(key)

    def set(
        self,
        tool_id: str,
        scenario: "Scenario",
        result: dict,
        params: dict = None,
    ) -> None:
        """Cache a result."""
        scenario_hash = self._get_scenario_hash(scenario)
        key = self._make_key(tool_id, scenario_hash, params or {})
        self._cache[key] = {
            'result': result,
            'timestamp': datetime.now().isoformat(),
        }

    def invalidate(self, tool_id: str = None) -> None:
        """Invalidate cached results."""
        if tool_id:
            # Remove entries for specific tool
            self._cache = {
                k: v for k, v in self._cache.items()
                if not k.startswith(f"{tool_id}:")
            }
        else:
            # Clear all
            self._cache.clear()

    def _get_scenario_hash(self, scenario: "Scenario") -> str:
        """Get a hash of scenario parameters that affect calculations."""
        if scenario is None:
            return ""  # No scenario, no hash
        key_params = {
            'age': scenario.primary.current_age,
            'retire': scenario.primary.retirement_age,
            'life': scenario.primary.life_expectancy,
            'balance': scenario.total_balance,
            'expenses': scenario.annual_expenses,
            'wr': scenario.withdrawal_rate,
            'return': scenario.expected_return,
            'ss': scenario.primary.estimated_ss_benefit,
        }
        return hashlib.md5(
            json.dumps(key_params, sort_keys=True).encode()
        ).hexdigest()[:12]


# Global instances
_state_manager: Optional[StateManager] = None
_result_cache: Optional[ToolResultCache] = None


def get_state_manager() -> StateManager:
    """Get the global state manager."""
    global _state_manager
    if _state_manager is None:
        _state_manager = StateManager()
    return _state_manager


def get_result_cache() -> ToolResultCache:
    """Get the global result cache."""
    global _result_cache
    if _result_cache is None:
        _result_cache = ToolResultCache()
    return _result_cache


def init_app_state() -> None:
    """Initialize all application state."""
    manager = get_state_manager()
    manager.load_preferences()
    manager.init_session_state()
