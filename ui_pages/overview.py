"""Overview dashboard tab.

Extracted from streamlit_app.py tab_overview(). Renders the main
dashboard with key metrics, success gauge, balance distribution,
and accounts table.
"""

from __future__ import annotations

from typing import Any, Optional

import streamlit as st

from ui_pages.help_tooltips import (
    show_help_expander,
    show_contextual_help,
    show_first_time_banner,
    TOOLTIPS,
)


def render_overview(
    scenario: Any,
    result: Optional[Any] = None,
    show_real_dollars: bool = False,
) -> None:
    """Render the overview dashboard tab.

    Args:
        scenario: Current Scenario object
        result: SimulationResult or None
        show_real_dollars: Whether to inflation-adjust displayed values
    """
    if not scenario:
        st.info("👈 Create a scenario in the sidebar to start!")
        _render_workflow_guide()
        return

    # Show first-time user banner
    show_first_time_banner()

    st.header(f"📊 {scenario.name}")

    dollar_type = "Today's $" if show_real_dollars else "Future $"
    st.caption(f"💵 Showing values in {dollar_type}")

    # Safe withdrawal rate
    swr = (
        result.safe_withdrawal_rate_90
        if result and hasattr(result, "safe_withdrawal_rate_90") and result.safe_withdrawal_rate_90
        else None
    )

    # Metrics row
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Portfolio", f"${scenario.total_balance:,.0f}")
    c2.metric("Age", scenario.primary.current_age)
    c3.metric("Retire", scenario.primary.retirement_age)
    c4.metric("Life Exp", scenario.primary.life_expectancy)

    if swr:
        wr_delta = (scenario.withdrawal_rate - swr) * 100
        wr_help = f"Your rate: {scenario.withdrawal_rate*100:.1f}% | Safe rate (90%): {swr*100:.1f}%"
        if scenario.withdrawal_rate > swr:
            c5.metric(
                "Your WR", f"{scenario.withdrawal_rate*100:.1f}%",
                delta=f"{wr_delta:+.1f}% vs safe", delta_color="inverse", help=wr_help,
            )
        else:
            c5.metric(
                "Your WR", f"{scenario.withdrawal_rate*100:.1f}%",
                delta=f"{wr_delta:+.1f}% vs safe", help=wr_help,
            )
    else:
        c5.metric("Your WR", f"{scenario.withdrawal_rate*100:.1f}%", help="Run simulation to see safe withdrawal rate")

    c6.metric(
        "Success",
        f"{result.success_rate*100:.1f}%" if result else "--",
        help="Run simulation in Monte Carlo tab",
    )

    st.divider()

    if result:
        _render_result_details(scenario, result, show_real_dollars)
    else:
        st.warning("🎲 Run a simulation in the Monte Carlo tab!")

    # Accounts table
    _render_accounts_table(scenario)


def _render_result_details(scenario: Any, result: Any, show_real: bool) -> None:
    """Render result gauge, balance distribution, and summary."""
    from ui.components.charts import create_success_gauge

    c1, c2, c3 = st.columns(3)

    with c1:
        fig = create_success_gauge(result.success_rate, "Success Rate")
        st.plotly_chart(fig, width="stretch")

    with c2:
        st.subheader("Balance Distribution")
        inflation_rate = scenario.inflation_rate

        if show_real:
            years_to_end = scenario.primary.life_expectancy - scenario.primary.current_age
            deflator = (1 + inflation_rate) ** -years_to_end
            vals = [
                result.percentile_95_balance * deflator,
                result.percentile_75_balance * deflator,
                result.median_final_balance * deflator,
                result.percentile_25_balance * deflator,
                result.percentile_5_balance * deflator,
            ]
        else:
            vals = [
                result.percentile_95_balance,
                result.percentile_75_balance,
                result.median_final_balance,
                result.percentile_25_balance,
                result.percentile_5_balance,
            ]

        labels = ["95th %ile", "75th %ile", "Median", "25th %ile", "5th %ile"]
        for label, val in zip(labels, vals):
            st.markdown(f"**{label}:** ${val:,.0f}")

    with c3:
        st.subheader("Summary")
        st.markdown(f"**Simulations:** {result.num_simulations:,}")
        st.markdown(f"**Success:** {int(result.success_rate * result.num_simulations):,}")
        st.markdown(f"**Failed:** {int((1 - result.success_rate) * result.num_simulations):,}")

        avg_withdrawal = result.average_withdrawal
        if show_real:
            avg_years = (scenario.primary.life_expectancy - scenario.primary.retirement_age) / 2
            avg_withdrawal = avg_withdrawal * (1 + inflation_rate) ** -avg_years

        st.markdown(f"**Avg Withdrawal:** ${avg_withdrawal:,.0f}")


def _render_accounts_table(scenario: Any) -> None:
    """Render the accounts summary table."""
    import pandas as pd

    st.subheader("💼 Accounts")
    df = pd.DataFrame([
        {
            "Account": a.name,
            "Type": a.account_type.value.replace("_", " ").title(),
            "Balance": f"${a.balance:,.0f}",
            "Annual Contrib": f"${a.annual_contribution:,.0f}",
        }
        for a in scenario.accounts
    ])
    st.dataframe(df, width="stretch", hide_index=True)


def _render_workflow_guide() -> None:
    """Render the new-user workflow guide."""
    st.markdown("---")
    st.markdown("### 🗺️ How to Use This App")
    st.markdown("""
    **Step 1: Create a Scenario** (sidebar)
    - Enter your basic info: age, savings, expected expenses

    **Step 2: Review & Edit Settings** (⚙️ Scenario Settings tab)
    - Add/modify accounts (401k, IRA, Roth, HSA, etc.)
    - Adjust investment assumptions
    - Set retirement age and Social Security details

    **Step 3: Run Simulation** (🎲 Monte Carlo tab)
    - Choose number of simulations (more = more accurate)
    - Click "Run Simulation" to see your success rate

    **Step 4: Review Results** (📊 Overview & 📈 Advanced tabs)
    - See success rate, safe withdrawal rate, balance projections
    - Understand what the numbers mean for YOUR situation

    **Step 5: Test & Refine** (⚡ Stress Test & 📋 Planning tabs)
    - Test against historical market crashes
    - Adjust parameters and re-run until you're confident
    """)
