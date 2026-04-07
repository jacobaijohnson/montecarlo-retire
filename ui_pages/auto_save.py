"""Auto-save drafts — debounced persistence of the active scenario.

Saves the current scenario to disk whenever it changes, with a
configurable debounce interval to avoid thrashing I/O. Uses the
existing utils/persistence.py infrastructure.

Usage in main app:
    from ui_pages.auto_save import auto_save_check
    auto_save_check()  # call each rerun
"""

from __future__ import annotations

import time
from typing import Any

import streamlit as st


# Debounce interval in seconds — don't save more often than this
_AUTO_SAVE_INTERVAL_SECONDS = 5.0


def auto_save_check() -> None:
    """Check if the active scenario has changed and auto-save if needed.

    Compares a lightweight hash of the current scenario against the
    last saved version. If different and enough time has elapsed,
    saves to disk.

    Safe to call on every Streamlit rerun — returns immediately
    if nothing changed or debounce hasn't elapsed.
    """
    from utils.persistence import save_scenarios

    scenario = st.session_state.get("scenario")
    if scenario is None:
        return

    db: dict[str, Any] = st.session_state.get("db", {})
    if not db:
        return

    # Only auto-save if enabled (default True)
    if not st.session_state.get("auto_save_enabled", True):
        return

    # Get current scenario data
    try:
        current_data = scenario.model_dump()
    except Exception:
        return

    scenario_id = current_data.get("id") or getattr(scenario, "id", None)
    if not scenario_id:
        return

    # Compare against what's in the db
    saved_data = db.get(scenario_id)
    if saved_data == current_data:
        return  # No changes

    # Debounce: check time since last save
    now = time.monotonic()
    last_save_time = st.session_state.get("_auto_save_last_time", 0.0)
    if now - last_save_time < _AUTO_SAVE_INTERVAL_SECONDS:
        return  # Too soon

    # Save
    db[scenario_id] = current_data
    if save_scenarios(db):
        st.session_state.db = db
        st.session_state._auto_save_last_time = now
        st.session_state._auto_save_count = st.session_state.get("_auto_save_count", 0) + 1


def render_auto_save_status() -> None:
    """Show a small auto-save status indicator in the sidebar."""
    count = st.session_state.get("_auto_save_count", 0)
    enabled = st.session_state.get("auto_save_enabled", True)

    if enabled and count > 0:
        st.caption(f"💾 Auto-saved ({count}×)")
    elif not enabled:
        st.caption("💾 Auto-save off")
