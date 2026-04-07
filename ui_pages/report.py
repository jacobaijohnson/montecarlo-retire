"""Report tab — printable retirement planning report.

Thin ui_pages wrapper around ui.report.render_report_tab, providing the
standard render_*() interface with session-state fallback used by
main_modular().
"""

from __future__ import annotations

from typing import Any, Optional

import streamlit as st


def render_report(
    scenario: Any = None,
    result: Optional[Any] = None,
) -> None:
    """Render the printable report tab.

    Args:
        scenario: Current Scenario object (falls back to session_state)
        result: SimulationResult or None (falls back to session_state)
    """
    from ui.report import render_report_tab

    s = scenario if scenario is not None else st.session_state.get("scenario")
    if not s:
        st.info("👈 Create or load a scenario to get started!")
        return

    r = result if result is not None else st.session_state.get("result")

    render_report_tab(s, r)
