"""Historical tracking tab — annual checkpoint entry, projection vs actual comparison.

Uses the existing CheckpointManager and AnnualCheckpoint models from
retire.models.checkpoint. Provides:
1. Create/edit annual checkpoints with actual balances
2. Lock checkpoints to prevent modification
3. Projection vs Actual comparison dashboard
4. Variance analysis and re-projection triggers
"""

from __future__ import annotations

from datetime import date
from typing import Any, Optional

import streamlit as st


def render_historical_tracking(
    scenario: Any = None,
    result: Optional[Any] = None,
) -> None:
    """Render the historical tracking / annual check-in tab."""
    from retire.models.checkpoint import (
        AnnualCheckpoint,
        CheckpointManager,
        LifeEventType,
    )

    s = scenario if scenario is not None else st.session_state.get("scenario")
    if not s:
        st.info("👈 Create or load a scenario to get started!")
        return

    r = result if result is not None else st.session_state.get("result")

    st.header("📅 Historical Tracking")
    st.markdown("""
    **Track your actual progress** against projected outcomes.
    Enter real balances at year-end to lock in actuals and see how your plan is evolving.
    """)

    # Initialize checkpoint manager in session state (clear stale instances)
    if "checkpoint_manager" not in st.session_state or not isinstance(
        st.session_state.checkpoint_manager, CheckpointManager
    ):
        st.session_state.checkpoint_manager = CheckpointManager()

    mgr: CheckpointManager = st.session_state.checkpoint_manager

    t1, t2, t3 = st.tabs(["📝 Enter Check-In", "📊 Projection vs Actual", "📈 Variance Analysis"])

    with t1:
        _render_checkpoint_form(s, mgr, AnnualCheckpoint, LifeEventType)

    with t2:
        _render_comparison_dashboard(s, r, mgr)

    with t3:
        _render_variance_analysis(s, r, mgr)


def _get_checkpoints_by_year(mgr, scenario_id: str) -> dict[int, Any]:
    """Build a year -> checkpoint mapping for a scenario using the real API."""
    checkpoints = mgr.get_checkpoints_for_scenario(scenario_id)
    return {ckpt.year: ckpt for ckpt in checkpoints}


def _render_checkpoint_form(s, mgr, _AnnualCheckpoint, LifeEventType):
    """Form to create or edit an annual checkpoint."""
    st.subheader("📝 Annual Check-In")

    current_year = date.today().year
    check_year = st.selectbox(
        "Year to check in",
        list(range(current_year, current_year - 10, -1)),
        key="checkpoint_year",
    )

    year_map = _get_checkpoints_by_year(mgr, s.id)
    existing = year_map.get(check_year)

    if existing and existing.is_locked:
        st.warning(f"🔒 {check_year} checkpoint is locked and cannot be edited.")
        st.json({
            "year": existing.year,
            "total_actual_balance": sum(existing.actual_balances.values()),
            "actual_return": f"{existing.actual_return*100:.1f}%",
            "locked": True,
        })
        return

    st.markdown("#### 💰 Actual Account Balances")
    actual_balances = {}
    total_actual = 0
    for acc in s.accounts:
        prev_val = existing.actual_balances.get(acc.name, acc.balance) if existing else acc.balance
        val = st.number_input(
            f"{acc.name} ($)",
            min_value=0, value=int(prev_val), step=1000,
            key=f"ckpt_{acc.name}_{check_year}",
        )
        actual_balances[acc.name] = val
        total_actual += val

    st.metric("Total Actual Portfolio", f"${total_actual:,.0f}")

    col1, col2 = st.columns(2)
    with col1:
        prev_return = existing.actual_return if existing else 0.07
        actual_return = st.slider(
            "Actual Return This Year %",
            -50.0, 50.0, prev_return * 100, 0.5,
            key=f"ckpt_return_{check_year}",
        ) / 100

    with col2:
        prev_inflation = existing.actual_inflation if existing else 0.03
        actual_inflation = st.slider(
            "Actual Inflation %",
            -2.0, 15.0, prev_inflation * 100, 0.25,
            key=f"ckpt_inflation_{check_year}",
        ) / 100

    actual_contributions_val = st.number_input(
        "Total Contributions This Year $",
        min_value=0, value=int(sum(a.annual_contribution for a in s.accounts)),
        step=1000, key=f"ckpt_contrib_{check_year}",
    )

    actual_withdrawals = st.number_input(
        "Total Withdrawals This Year $",
        min_value=0, value=0, step=1000,
        key=f"ckpt_withdraw_{check_year}",
    )

    # Life events
    st.markdown("#### 🎯 Life Events This Year")
    event_types = [e for e in LifeEventType]
    selected_events = st.multiselect(
        "Select any life events",
        event_types,
        format_func=lambda x: x.value.replace("_", " ").title(),
        key=f"ckpt_events_{check_year}",
    )

    life_event_notes = {}
    for evt in selected_events:
        note = st.text_input(
            f"Notes for {evt.value.replace('_', ' ').title()}",
            key=f"ckpt_evt_note_{evt.value}_{check_year}",
        )
        life_event_notes[evt] = note

    notes = st.text_area(
        "General Notes",
        value=existing.notes if existing else "",
        key=f"ckpt_notes_{check_year}",
        placeholder="Any observations about this year's finances...",
    )

    c1, c2 = st.columns(2)
    with c1:
        if st.button("💾 Save Check-In", type="primary", width="stretch"):
            if existing:
                # Update existing checkpoint
                try:
                    mgr.update_checkpoint(
                        existing.id,
                        actual_balances=actual_balances,
                        actual_contributions={"total": float(actual_contributions_val)},
                        actual_withdrawals=float(actual_withdrawals),
                        actual_return=actual_return,
                        actual_inflation=actual_inflation,
                        notes=notes,
                    )
                    st.success(f"✅ {check_year} check-in updated!")
                except ValueError as e:
                    st.error(f"❌ {e}")
            else:
                # Create new checkpoint
                checkpoint_date = date(check_year, 12, 31) if check_year < current_year else date.today()
                mgr.create_checkpoint(
                    scenario_id=s.id,
                    checkpoint_date=checkpoint_date,
                    actual_balances=actual_balances,
                    actual_contributions={"total": float(actual_contributions_val)},
                    actual_withdrawals=float(actual_withdrawals),
                    actual_return=actual_return,
                    actual_inflation=actual_inflation,
                    notes=notes,
                )
                st.success(f"✅ {check_year} check-in saved!")
            st.rerun()

    with c2:
        if existing and not existing.is_locked:
            if st.button("🔒 Lock This Year", type="secondary", width="stretch",
                         help="Lock to prevent future edits"):
                mgr.lock_checkpoint(existing.id)
                st.success(f"🔒 {check_year} locked!")
                st.rerun()

    # Show existing checkpoints
    all_checkpoints = mgr.get_checkpoints_for_scenario(s.id)
    if all_checkpoints:
        st.divider()
        st.markdown("#### 📋 Saved Checkpoints")
        import pandas as pd
        rows = []
        for ckpt in all_checkpoints:
            rows.append({
                "Year": ckpt.year,
                "Total Balance": f"${sum(ckpt.actual_balances.values()):,.0f}",
                "Return": f"{ckpt.actual_return*100:.1f}%",
                "Inflation": f"{ckpt.actual_inflation*100:.1f}%",
                "Locked": "🔒" if ckpt.is_locked else "✏️",
            })
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)


def _render_comparison_dashboard(s, r, mgr):
    """Show projection vs actual comparison."""
    import plotly.graph_objects as go

    st.subheader("📊 Projection vs Actual")

    all_checkpoints = mgr.get_checkpoints_for_scenario(s.id)
    if not all_checkpoints:
        st.info("📝 No checkpoints yet. Enter your first annual check-in to see comparisons.")
        return

    if not r:
        st.warning("⚠️ Run a simulation first to see projected values.")
        return

    years = [ckpt.year for ckpt in all_checkpoints]
    actuals = [sum(ckpt.actual_balances.values()) for ckpt in all_checkpoints]

    # Get projected values from simulation at those years
    projected = []
    for yr in years:
        year_idx = yr - date.today().year + (s.primary.life_expectancy - s.primary.current_age)
        if hasattr(r, 'balance_p50') and r.balance_p50 and 0 <= year_idx < len(r.balance_p50):
            projected.append(r.balance_p50[year_idx])
        else:
            projected.append(None)

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=years, y=actuals, mode='lines+markers', name='Actual',
        line=dict(color='rgb(34, 197, 94)', width=3),
        marker=dict(size=10),
    ))

    valid_projected = [(yr, p) for yr, p in zip(years, projected) if p is not None]
    if valid_projected:
        p_years, p_vals = zip(*valid_projected)
        fig.add_trace(go.Scatter(
            x=list(p_years), y=list(p_vals), mode='lines+markers', name='Projected (P50)',
            line=dict(color='rgb(59, 130, 246)', width=2, dash='dash'),
            marker=dict(size=8),
        ))

    fig.update_layout(
        title="Portfolio: Actual vs Projected",
        xaxis_title="Year", yaxis_title="Portfolio Value ($)",
        height=400, showlegend=True,
    )
    st.plotly_chart(fig, width="stretch")

    # Year-by-year table
    import pandas as pd
    rows = []
    for i, yr in enumerate(years):
        actual = actuals[i]
        proj = projected[i]
        variance = ((actual - proj) / proj * 100) if proj else None
        rows.append({
            "Year": yr,
            "Actual": f"${actual:,.0f}",
            "Projected": f"${proj:,.0f}" if proj else "N/A",
            "Variance": f"{variance:+.1f}%" if variance is not None else "N/A",
            "Status": "✅ Ahead" if (variance and variance > 0) else ("⚠️ Behind" if variance else "—"),
        })
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)


def _render_variance_analysis(s, r, mgr):
    """Analyze variance trends and generate alerts."""
    st.subheader("📈 Variance Analysis")

    all_checkpoints = mgr.get_checkpoints_for_scenario(s.id)
    if not all_checkpoints:
        st.info("📝 Enter checkpoints to see variance analysis.")
        return

    # Return comparison
    st.markdown("#### 📉 Actual vs Expected Returns")
    import pandas as pd
    return_rows = []
    for ckpt in all_checkpoints:
        return_rows.append({
            "Year": ckpt.year,
            "Actual Return": f"{ckpt.actual_return*100:.1f}%",
            "Expected Return": f"{s.expected_return*100:.1f}%",
            "Difference": f"{(ckpt.actual_return - s.expected_return)*100:+.1f}%",
            "Actual Inflation": f"{ckpt.actual_inflation*100:.1f}%",
        })
    st.dataframe(pd.DataFrame(return_rows), width="stretch", hide_index=True)

    # Cumulative performance
    if len(all_checkpoints) >= 2:
        cum_actual = 1.0
        cum_expected = 1.0
        for ckpt in all_checkpoints:
            cum_actual *= (1 + ckpt.actual_return)
            cum_expected *= (1 + s.expected_return)

        n_years = len(all_checkpoints)
        avg_actual = cum_actual ** (1 / n_years) - 1
        avg_expected = cum_expected ** (1 / n_years) - 1

        c1, c2, c3 = st.columns(3)
        c1.metric("Avg Actual Return", f"{avg_actual*100:.1f}%")
        c2.metric("Avg Expected Return", f"{avg_expected*100:.1f}%")
        c3.metric("Cumulative Difference", f"{(cum_actual - cum_expected)*100:+.1f}%")

    # Alerts
    st.divider()
    st.markdown("#### 🚨 Alerts")
    alerts = []

    latest = all_checkpoints[-1]

    if r and hasattr(r, 'success_rate'):
        if r.success_rate < 0.80:
            alerts.append(("🔴", "Success rate below 80%. Consider adjustments."))
        elif r.success_rate < 0.90:
            alerts.append(("🟡", "Success rate between 80-90%. Monitor closely."))

    if latest.actual_return < -0.10:
        alerts.append(("🔴", f"Last year return was {latest.actual_return*100:.1f}%. Review spending."))

    if latest.actual_inflation > 0.05:
        alerts.append(("🟡", f"Inflation was {latest.actual_inflation*100:.1f}%. Consider TIPS or I-Bonds."))

    if not alerts:
        st.success("✅ No alerts — your plan is tracking well!")
    else:
        for icon, msg in alerts:
            st.warning(f"{icon} {msg}")
