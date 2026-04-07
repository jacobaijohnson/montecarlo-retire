"""Advanced planning tab — 28 specialized retirement planning tools.

Extracted from streamlit_app.py tab_advanced_planning(). Provides:
- Guided workflow wizard with personalized recommendations
- 8 tool categories with searchable navigation sidebar
- 28 specialized tools (healthcare, tax, income, spending, family, equity, etc.)
"""

from __future__ import annotations

from typing import Any, Optional

import streamlit as st


def render_advanced_planning(
    scenario: Any = None,
    result: Optional[Any] = None,
) -> None:
    """Render the advanced planning tab with 28 specialized tools.

    Args:
        scenario: Current Scenario object (falls back to session_state)
        result: SimulationResult or None (falls back to session_state)
    """
    s = scenario if scenario is not None else st.session_state.get("scenario")
    if not s:
        st.info("👈 Create or load a scenario to get started!")
        return

    r = result if result is not None else st.session_state.get("result")

    st.header("🎯 Advanced Planning")

    if r:
        st.success(f"✅ **Using Monte Carlo results** ({r.num_simulations:,} sims, {r.success_rate*100:.1f}% success)")
    else:
        st.caption("⚠️ Run Monte Carlo simulation for probabilistic projections")

    # Lazy imports — all tools come from their own modules
    from ui.tools.workflow_wizard import (
        render_workflow_wizard,
        render_wizard_trigger_button,
        render_personalized_insights,
    )
    from ui.components.advanced_planning import (
        render_healthcare_calculator,
        render_spending_phases,
        render_ss_optimizer,
        render_one_time_expenses,
        render_bridge_income,
        render_pension_income,
        render_ltc_planning,
        render_state_tax_comparison,
        render_asset_location_optimizer,
        render_spouse_mortality_analysis,
        render_irmaa_withdrawal_optimizer,
        render_retirement_readiness_analyzer,
        render_target_retirement_calculator,
        render_early_retirement_roadmap,
        render_rmd_planning,
        render_tax_bracket_optimizer,
        render_bucket_strategy,
        render_sepp_72t_calculator,
        render_hsa_optimizer,
        render_emergency_fund_planner,
        render_estate_planning,
        render_inflation_stress_test,
        render_debt_payoff_analyzer,
        render_catch_up_calculator,
        render_roth_conversion_ladder,
        render_401k_optimizer,
    )
    from ui.components.equity_planning import (
        render_rsu_dashboard,
        render_price_simulator,
        render_total_compensation,
        render_equity_settings,
    )

    # Workflow wizard or trigger button
    _render_wizard_section(
        s, render_workflow_wizard, render_wizard_trigger_button, render_personalized_insights,
    )

    # Tool registry with categories
    tools = _build_tool_registry(
        render_retirement_readiness_analyzer=render_retirement_readiness_analyzer,
        render_target_retirement_calculator=render_target_retirement_calculator,
        render_early_retirement_roadmap=render_early_retirement_roadmap,
        render_ss_optimizer=render_ss_optimizer,
        render_bridge_income=render_bridge_income,
        render_pension_income=render_pension_income,
        render_sepp_72t_calculator=render_sepp_72t_calculator,
        render_healthcare_calculator=render_healthcare_calculator,
        render_irmaa_withdrawal_optimizer=render_irmaa_withdrawal_optimizer,
        render_ltc_planning=render_ltc_planning,
        render_hsa_optimizer=render_hsa_optimizer,
        render_rmd_planning=render_rmd_planning,
        render_tax_bracket_optimizer=render_tax_bracket_optimizer,
        render_roth_conversion_ladder=render_roth_conversion_ladder,
        render_state_tax_comparison=render_state_tax_comparison,
        render_asset_location_optimizer=render_asset_location_optimizer,
        render_spending_phases=render_spending_phases,
        render_one_time_expenses=render_one_time_expenses,
        render_bucket_strategy=render_bucket_strategy,
        render_emergency_fund_planner=render_emergency_fund_planner,
        render_debt_payoff_analyzer=render_debt_payoff_analyzer,
        render_spouse_mortality_analysis=render_spouse_mortality_analysis,
        render_estate_planning=render_estate_planning,
        render_401k_optimizer=render_401k_optimizer,
        render_catch_up_calculator=render_catch_up_calculator,
        render_inflation_stress_test=render_inflation_stress_test,
        render_rsu_dashboard=render_rsu_dashboard,
        render_price_simulator=render_price_simulator,
        render_total_compensation=render_total_compensation,
        render_equity_settings=render_equity_settings,
    )

    # Default selection
    if "selected_planning_tool" not in st.session_state:
        st.session_state.selected_planning_tool = "retirement_timing"

    # Two-column layout: nav (left) + content (right)
    nav_col, content_col = st.columns([1, 3])

    with nav_col:
        _render_navigation(tools)

    with content_col:
        _render_selected_tool(s, r, tools)


# Wizard section

def _render_wizard_section(s, render_workflow_wizard, render_wizard_trigger_button, render_personalized_insights):
    """Render the guided workflow wizard or the collapsed trigger button."""
    if not st.session_state.get("wizard_dismissed"):
        wizard_tool_id = render_workflow_wizard(s)
        if wizard_tool_id:
            st.rerun()
        st.divider()
    else:
        col1, col2 = st.columns([1, 5])
        with col1:
            if render_wizard_trigger_button():
                st.rerun()
        with col2:
            st.caption("🧭 Need guidance? Click 'Help Me Choose' for personalized recommendations")

        render_personalized_insights(s)
        st.divider()


# Tool registry

TOOLS_THAT_ACCEPT_RESULT = {
    "retirement_timing",
    "target_calculator",
    "early_roadmap",
    "bucket",
    "estate",
    "401k_optimizer",
}


def _build_tool_registry(**funcs):
    """Build the categorized tool registry dict.

    Accepts all render functions as keyword args to keep the registry
    self-contained without module-level imports.
    """
    return {
        "🎯 Timing & Readiness": {
            "description": "When can you retire?",
            "tools": {
                "retirement_timing": ("🎯 Retirement Timing", "Find your earliest safe retirement age", funcs["render_retirement_readiness_analyzer"]),
                "target_calculator": ("🎯 Target Calculator", "Set income goals, find when you'll reach them", funcs["render_target_retirement_calculator"]),
                "early_roadmap": ("🗺️ Early Retirement Roadmap", "Map your journey from early retirement through SS", funcs["render_early_retirement_roadmap"]),
            },
        },
        "💰 Income Sources": {
            "description": "Optimize your retirement income",
            "tools": {
                "ss_optimizer": ("📅 Social Security", "Find optimal SS claiming age", funcs["render_ss_optimizer"]),
                "bridge_income": ("💼 Bridge Income", "Part-time work in early retirement", funcs["render_bridge_income"]),
                "pension": ("🏛️ Pension", "Configure pension income", funcs["render_pension_income"]),
                "sepp_72t": ("🔓 SEPP/72(t)", "Penalty-free early IRA access", funcs["render_sepp_72t_calculator"]),
            },
        },
        "🏥 Healthcare": {
            "description": "Plan for healthcare costs",
            "tools": {
                "healthcare": ("🏥 Healthcare Costs", "Pre-65 and Medicare planning", funcs["render_healthcare_calculator"]),
                "irmaa": ("💰 IRMAA Optimizer", "Avoid Medicare surcharges", funcs["render_irmaa_withdrawal_optimizer"]),
                "ltc": ("🏥 Long-Term Care", "70% of people 65+ need LTC", funcs["render_ltc_planning"]),
                "hsa": ("💊 HSA Optimizer", "Triple tax advantage strategy", funcs["render_hsa_optimizer"]),
            },
        },
        "💵 Tax Planning": {
            "description": "Minimize taxes in retirement",
            "tools": {
                "rmd": ("📊 RMD Planning", "Required Minimum Distributions", funcs["render_rmd_planning"]),
                "tax_brackets": ("💵 Tax Brackets", "Fill lower brackets strategically", funcs["render_tax_bracket_optimizer"]),
                "roth_ladder": ("🪜 Roth Conversion Ladder", "5-year seasoning for early retirement access", funcs["render_roth_conversion_ladder"]),
                "state_taxes": ("🗺️ State Taxes", "Compare tax-friendly states", funcs["render_state_tax_comparison"]),
                "asset_location": ("🎯 Asset Location", "Right assets in right accounts", funcs["render_asset_location_optimizer"]),
            },
        },
        "📊 Spending & Budget": {
            "description": "Plan your retirement spending",
            "tools": {
                "spending_phases": ("📉 Spending Phases", "Go-Go, Slow-Go, No-Go phases", funcs["render_spending_phases"]),
                "one_time": ("💸 One-Time Expenses", "Major non-recurring expenses", funcs["render_one_time_expenses"]),
                "bucket": ("🪣 Bucket Strategy", "Segment portfolio for protection", funcs["render_bucket_strategy"]),
                "emergency": ("🛡️ Emergency Fund", "Cash buffer planning", funcs["render_emergency_fund_planner"]),
                "debt": ("💳 Debt Payoff", "Avalanche vs Snowball strategy", funcs["render_debt_payoff_analyzer"]),
            },
        },
        "👨‍👩‍👧 Family & Legacy": {
            "description": "Plan for family scenarios",
            "tools": {
                "spouse": ("👫 Spouse Scenarios", "What if one spouse dies early?", funcs["render_spouse_mortality_analysis"]),
                "estate": ("🏛️ Estate Planning", "SECURE Act & inheritance", funcs["render_estate_planning"]),
            },
        },
        "⚡ Growth & Risk": {
            "description": "Savings and stress testing",
            "tools": {
                "401k_optimizer": ("💼 401k Optimizer", "Maximize 401k contributions across all buckets", funcs["render_401k_optimizer"]),
                "catch_up": ("🚀 Catch-Up Contributions", "Maximize savings at 50+", funcs["render_catch_up_calculator"]),
                "inflation": ("📈 Inflation Stress", "Test high inflation scenarios", funcs["render_inflation_stress_test"]),
            },
        },
        "📈 Equity & RSU": {
            "description": "Track stock equity and RSU grants",
            "tools": {
                "rsu_dashboard": ("📊 RSU Dashboard", "Track RSUs with live prices", funcs["render_rsu_dashboard"]),
                "price_sim": ("🎮 Price Simulator", "What-if analysis at different stock prices", funcs["render_price_simulator"]),
                "rsu_income": ("💰 RSU Income by Year", "RSU income breakdown by year", funcs["render_total_compensation"]),
                "equity_settings": ("⚙️ Equity Settings", "Configure ticker, grants, vest schedule", funcs["render_equity_settings"]),
            },
        },
    }


# Navigation sidebar

def _render_navigation(tools):
    """Render the searchable navigation sidebar."""
    search = st.text_input("🔍 Search tools", "", placeholder="Type to filter...")
    st.divider()

    # Build flat index for search
    all_tools = {}
    for cat_name, cat_data in tools.items():
        for tool_id, (tool_name, tool_desc, _) in cat_data["tools"].items():
            all_tools[tool_id] = {
                "name": tool_name,
                "desc": tool_desc,
                "category": cat_name,
            }

    if search:
        search_lower = search.lower()
        filtered = {
            tid: tdata for tid, tdata in all_tools.items()
            if search_lower in tdata["name"].lower() or search_lower in tdata["desc"].lower()
        }

        if filtered:
            st.markdown("**Search Results:**")
            for tool_id, tool_data in filtered.items():
                if st.button(
                    tool_data["name"],
                    key=f"search_{tool_id}",
                    help=tool_data["desc"],
                    width="stretch",
                ):
                    st.session_state.selected_planning_tool = tool_id
                    st.rerun()
        else:
            st.caption("No matching tools found")
    else:
        for cat_name, cat_data in tools.items():
            with st.expander(cat_name, expanded=False):
                st.caption(cat_data["description"])
                for tool_id, (tool_name, tool_desc, _) in cat_data["tools"].items():
                    is_selected = st.session_state.selected_planning_tool == tool_id
                    btn_type = "primary" if is_selected else "secondary"

                    if st.button(
                        tool_name.split(" ", 1)[1] if " " in tool_name else tool_name,
                        key=f"nav_{tool_id}",
                        help=tool_desc,
                        width="stretch",
                        type=btn_type,
                    ):
                        st.session_state.selected_planning_tool = tool_id
                        st.rerun()


# Tool renderer

def _render_selected_tool(s, r, tools):
    """Find and render the currently selected tool."""
    selected_id = st.session_state.selected_planning_tool

    for cat_name, cat_data in tools.items():
        if selected_id in cat_data["tools"]:
            tool_name, tool_desc, render_func = cat_data["tools"][selected_id]

            st.caption(f"{cat_name} › {tool_name}")

            if selected_id in TOOLS_THAT_ACCEPT_RESULT:
                render_func(s, r)
            else:
                render_func(s)
            return

    st.warning(f"Tool '{selected_id}' not found. Select a tool from the sidebar.")
