"""Sidebar navigation and scenario management.

Extracted from streamlit_app.py for modularity.
Can be used standalone or as a drop-in replacement.
"""

from __future__ import annotations

from typing import Any, Callable, Optional

import streamlit as st


def render_sidebar(
    scenarios: dict[str, Any],
    current_scenario_id: Optional[str] = None,
    on_select: Optional[Callable[[str], None]] = None,
    on_new: Optional[Callable[[], None]] = None,
    on_delete: Optional[Callable[[str], None]] = None,
    on_clone: Optional[Callable[[str], None]] = None,
) -> Optional[str]:
    """Render the sidebar with scenario navigation.

    Args:
        scenarios: Dict of {scenario_id: scenario_data}
        current_scenario_id: Currently selected scenario ID
        on_select: Callback when scenario is selected
        on_new: Callback to create new scenario
        on_delete: Callback to delete scenario
        on_clone: Callback to clone scenario

    Returns:
        Selected scenario ID or None.
    """
    st.sidebar.title("📊 Monte Carlo Retire")

    # Scenario list
    if not scenarios:
        st.sidebar.info("No scenarios yet. Create one to get started!")
        if st.sidebar.button("➕ New Scenario", key="sidebar_new_empty"):
            if on_new:
                on_new()
        return None

    # Build scenario options
    scenario_names = {}
    for sid, sdata in scenarios.items():
        name = sdata.get("name", sid) if isinstance(sdata, dict) else getattr(sdata, "name", sid)
        scenario_names[sid] = name

    # Scenario selector
    scenario_ids = list(scenario_names.keys())
    current_idx = 0
    if current_scenario_id and current_scenario_id in scenario_ids:
        current_idx = scenario_ids.index(current_scenario_id)

    selected_id = st.sidebar.selectbox(
        "Select Scenario",
        options=scenario_ids,
        index=current_idx,
        format_func=lambda x: scenario_names.get(x, x),
        key="sidebar_scenario_select",
    )

    # Action buttons
    col1, col2, col3 = st.sidebar.columns(3)
    with col1:
        if st.button("➕ New", key="sidebar_new"):
            if on_new:
                on_new()
    with col2:
        if st.button("📋 Clone", key="sidebar_clone"):
            if on_clone and selected_id:
                on_clone(selected_id)
    with col3:
        if st.button("🗑️ Delete", key="sidebar_delete"):
            if on_delete and selected_id:
                on_delete(selected_id)

    # Display settings
    st.sidebar.divider()
    st.sidebar.checkbox(
        "Show real (inflation-adjusted) dollars",
        key="show_real_dollars",
    )

    # Trigger selection callback
    if selected_id and selected_id != current_scenario_id:
        if on_select:
            on_select(selected_id)

    return selected_id
