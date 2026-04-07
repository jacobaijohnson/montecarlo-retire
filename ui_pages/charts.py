"""Chart rendering component.

Extracted from the monolithic streamlit_app.py. Handles all visualization
using Plotly:
- Portfolio balance fan charts (percentile bands)
- Withdrawal amount projections
- Income breakdown stacked areas
- Tax efficiency visualizations
- Success/failure histograms
"""

from __future__ import annotations

from typing import Optional


def render_charts(results: Optional[dict] = None) -> None:
    """Render simulation result charts.

    Args:
        results: Simulation results dict with percentile bands, sample runs, etc.
    """
    if results is None:
        return

    import streamlit as st

    tabs = st.tabs(["📊 Balance Projection", "💸 Withdrawals", "📉 Detailed"])

    with tabs[0]:
        _render_balance_fan_chart(results)

    with tabs[1]:
        _render_withdrawal_chart(results)

    with tabs[2]:
        _render_detailed_charts(results)


def _render_balance_fan_chart(results: dict) -> None:
    """Render the portfolio balance fan chart with percentile bands."""
    import streamlit as st

    try:
        import plotly.graph_objects as go

        years = results.get("years", [])
        if not years:
            st.info("No projection data available.")
            return

        fig = go.Figure()

        # Add percentile bands (5-95, 10-90, 25-75)
        band_configs = [
            ("balance_p5", "balance_p95", "5th-95th", "rgba(0, 100, 200, 0.1)"),
            ("balance_p10", "balance_p90", "10th-90th", "rgba(0, 100, 200, 0.15)"),
            ("balance_p25", "balance_p75", "25th-75th", "rgba(0, 100, 200, 0.2)"),
        ]

        for low_key, high_key, name, color in band_configs:
            low = results.get(low_key, [])
            high = results.get(high_key, [])
            if low and high:
                fig.add_trace(go.Scatter(
                    x=years + years[::-1],
                    y=high + low[::-1],
                    fill="toself",
                    fillcolor=color,
                    line=dict(color="rgba(0,0,0,0)"),
                    name=name,
                    showlegend=True,
                ))

        # Median line
        median = results.get("balance_p50", [])
        if median:
            fig.add_trace(go.Scatter(
                x=years,
                y=median,
                mode="lines",
                name="Median",
                line=dict(color="blue", width=2),
            ))

        fig.update_layout(
            title="Portfolio Balance Projection",
            xaxis_title="Year",
            yaxis_title="Balance ($)",
            yaxis_tickformat="$,.0f",
            height=500,
        )

        st.plotly_chart(fig, width="stretch")

    except ImportError:
        st.warning("Plotly not installed. Install with: pip install plotly")


def _render_withdrawal_chart(results: dict) -> None:
    """Render withdrawal projections."""
    import streamlit as st

    years = results.get("years", [])
    median_wd = results.get("withdrawal_p50", [])

    if not years or not median_wd:
        st.info("No withdrawal data available.")
        return

    try:
        import plotly.graph_objects as go

        fig = go.Figure()

        fig.add_trace(go.Scatter(
            x=years,
            y=median_wd,
            mode="lines",
            name="Median Withdrawal",
            line=dict(color="green", width=2),
        ))

        wd_25 = results.get("withdrawal_p25", [])
        wd_75 = results.get("withdrawal_p75", [])
        if wd_25 and wd_75:
            fig.add_trace(go.Scatter(
                x=years + years[::-1],
                y=wd_75 + wd_25[::-1],
                fill="toself",
                fillcolor="rgba(0, 200, 0, 0.15)",
                line=dict(color="rgba(0,0,0,0)"),
                name="25th-75th Percentile",
            ))

        fig.update_layout(
            title="Annual Withdrawal Projection",
            xaxis_title="Year",
            yaxis_title="Withdrawal ($)",
            yaxis_tickformat="$,.0f",
            height=400,
        )

        st.plotly_chart(fig, width="stretch")

    except ImportError:
        st.warning("Plotly not installed.")


def _render_detailed_charts(results: dict) -> None:
    """Render additional detailed analysis charts."""
    import streamlit as st

    st.subheader("Detailed Analysis")

    col1, col2 = st.columns(2)
    with col1:
        avg_tax = results.get("average_effective_tax_rate")
        if avg_tax is not None:
            st.metric("Avg Effective Tax Rate", f"{avg_tax:.1%}")

    with col2:
        avg_wd = results.get("average_withdrawal")
        if avg_wd is not None:
            st.metric("Avg Annual Withdrawal", f"${avg_wd:,.0f}")
