"""Advanced analytics tab — risk metrics, glide path, Roth optimizer, sequence risk.

Extracted from streamlit_app.py tab_advanced(). Contains 4 sub-tabs:
1. Risk Metrics — success gauge, SWR analysis, inheritance, worst-case
2. Glide Path — rising/declining/bond-tent/static comparison chart
3. Roth Optimizer — optimal conversion calculator
4. Sequence Risk — ruin probability chart, 15-year critical period analysis
"""

from __future__ import annotations

from typing import Any, Optional

import pandas as pd
import plotly.graph_objects as go
import streamlit as st


def render_advanced_analytics(
    scenario: Any = None,
    result: Optional[Any] = None,
    sensitivity: Optional[Any] = None,
) -> None:
    """Render the advanced analytics tab.

    Args:
        scenario: Current Scenario object (falls back to session_state)
        result: SimulationResult or None (falls back to session_state)
        sensitivity: Sensitivity analysis results (unused here, kept for API compat)
    """
    from retire.engine.modern_techniques import (
        calculate_optimal_roth_conversion,
        calculate_rising_glide_path,
        GlidePathConfig,
        GlidePathType,
        calculate_glide_path,
        calculate_declining_glide_path,
        calculate_bond_tent_glide_path,
        compare_glide_path_strategies,
    )
    from ui.components.charts import create_success_gauge

    s = scenario if scenario is not None else st.session_state.get("scenario")
    if not s:
        st.info("👈 Create or load a scenario to get started!")
        return

    r = result if result is not None else st.session_state.get("result")

    st.header("📈 Advanced Analytics")
    st.markdown("*Modern retirement planning techniques (post-2020)*")

    if not r:
        st.warning("🎲 Run a simulation in the Monte Carlo tab first!")
        return

    t1, t2, t3, t4 = st.tabs(["📊 Risk Metrics", "📈 Glide Path", "💰 Roth Optimizer", "📉 Sequence Risk"])

    with t1:
        _render_risk_metrics(s, r, create_success_gauge)
    with t2:
        _render_glide_path(s, GlidePathConfig, GlidePathType, calculate_glide_path)
    with t3:
        _render_roth_optimizer(s, calculate_optimal_roth_conversion)
    with t4:
        _render_sequence_risk(s, r)


# Risk Metrics

def _render_risk_metrics(s, r, create_success_gauge):
    """Risk metrics with success gauge, SWR, inheritance, worst-case."""
    st.subheader("🎯 Risk Metrics - The Hard Truth")

    st.warning("""
    ⚠️ **Reality Check**: These numbers show what you can *actually* expect, not optimistic projections.
    Monte Carlo simulations account for market crashes, inflation spikes, and bad timing.
    If these numbers concern you, **that's the point** - better to know now than at 75.
    """)

    swr = r.safe_withdrawal_rate_90 if hasattr(r, 'safe_withdrawal_rate_90') and r.safe_withdrawal_rate_90 else 0
    current_wr = s.withdrawal_rate

    col1, col2, col3 = st.columns(3)

    with col1:
        fig = create_success_gauge(r.success_rate, "Success Rate")
        st.plotly_chart(fig, width="stretch", key="advanced_success_gauge")

        if r.success_rate >= 0.95:
            st.success("✅ **Excellent** - Very low risk of running out of money")
        elif r.success_rate >= 0.90:
            st.info("👍 **Good** - Acceptable risk, but not bulletproof")
        elif r.success_rate >= 0.80:
            st.warning("⚠️ **Marginal** - 1 in 5 chance of failure. Consider changes.")
        elif r.success_rate >= 0.70:
            st.warning("🔶 **Risky** - Nearly 1 in 3 chance of running out of money")
        else:
            st.error("❌ **Dangerous** - More likely to fail than succeed. Major changes needed.")

    with col2:
        st.metric("Safe Withdrawal Rate", f"{swr*100:.2f}%")
        st.metric("Your Withdrawal Rate", f"{current_wr*100:.1f}%")

        if swr > 0:
            if current_wr > swr:
                excess_pct = ((current_wr - swr) / swr) * 100
                excess_dollars = (current_wr - swr) * s.total_balance
                st.error(f"❌ **You're withdrawing {excess_pct:.0f}% MORE than is safe.**\n\n"
                         f"**The gap:** ${excess_dollars:,.0f}/yr too much.")
            elif current_wr < swr:
                buffer_pct = ((swr - current_wr) / swr) * 100
                buffer_dollars = (swr - current_wr) * s.total_balance
                st.success(f"✅ **You have a {buffer_pct:.0f}% safety buffer.**\n\n"
                           f"**Extra cushion:** ${buffer_dollars:,.0f}/yr of margin.")

    with col3:
        final_balance = r.median_final_balance
        p5_balance = r.percentile_5_balance

        if p5_balance > 100_000:
            prob_inherit = 0.95
        elif r.percentile_10_balance > 100_000:
            prob_inherit = 0.90
        elif r.percentile_25_balance > 100_000:
            prob_inherit = 0.75
        elif final_balance > 100_000:
            prob_inherit = 0.50
        elif r.percentile_75_balance > 100_000:
            prob_inherit = 0.25
        else:
            prob_inherit = 0.10

        st.metric("Chance of Leaving >$100k", f"{prob_inherit*100:.0f}%")
        st.metric("Median Ending Balance", f"${final_balance:,.0f}")

        is_withdrawing_too_much = swr > 0 and current_wr > swr
        if is_withdrawing_too_much:
            st.warning(f"⚠️ **Conflicting signals** — high inheritance in good markets, but also above safe WR.")
        elif prob_inherit > 0.80 and final_balance > 500_000:
            st.info(f"💰 **Potentially over-saving?** {prob_inherit*100:.0f}% chance of leaving significant money behind.")
        elif prob_inherit < 0.30:
            st.warning(f"⚠️ **Tight budget** — only {prob_inherit*100:.0f}% chance of leaving >$100k.")

    st.divider()

    # Worst-case
    st.subheader("📉 Worst-Case Scenarios")
    col1, col2 = st.columns(2)
    with col1:
        st.metric("5th Percentile Balance", f"${r.percentile_5_balance:,.0f}")
        if r.percentile_5_balance < 0:
            st.error("❌ **CRITICAL: In bad scenarios, you RUN OUT OF MONEY.**")
        elif r.percentile_5_balance < 50_000:
            st.warning("⚠️ **Thin margin in bad scenarios.**")
        else:
            st.success(f"✅ Even in bad scenarios, you'd have ${r.percentile_5_balance:,.0f} left.")

    with col2:
        spread = r.percentile_95_balance - r.percentile_5_balance
        st.metric("Outcome Uncertainty", f"${spread:,.0f}")
        st.caption(f"**Best case (95th):** ${r.percentile_95_balance:,.0f} | **Worst (5th):** ${r.percentile_5_balance:,.0f}")

    st.divider()

    # Metrics table
    st.subheader("📋 All Metrics Explained")
    metrics_data = {
        "Metric": ["Success Rate", "Safe WR (90%)", "Your WR", "Annual Withdrawal ($)",
                    "Median Final Balance", "5th Percentile", "95th Percentile", "Simulations"],
        "Value": [f"{r.success_rate*100:.1f}%", f"{swr*100:.2f}%", f"{current_wr*100:.1f}%",
                  f"${current_wr * s.total_balance:,.0f}/yr", f"${r.median_final_balance:,.0f}",
                  f"${r.percentile_5_balance:,.0f}", f"${r.percentile_95_balance:,.0f}", f"{r.num_simulations:,}"],
        "What It Means": [
            f"{int((1-r.success_rate)*100)}% chance you run out before age {s.primary.life_expectancy}",
            "Max safe withdrawal at 90% confidence",
            f"{'⚠️ ABOVE SAFE' if current_wr > swr else '✅ Within limits'}",
            f"Based on ${s.total_balance:,.0f} portfolio",
            "Typical outcome — half better, half worse",
            "1 in 20 worst case", "1 in 20 best case", "More = more reliable (1M+ recommended)",
        ],
    }
    st.dataframe(pd.DataFrame(metrics_data), width="stretch", hide_index=True)


# Glide Path

def _render_glide_path(s, GlidePathConfig, GlidePathType, calculate_glide_path):
    """Glide path strategy comparison with interactive chart."""
    st.subheader("📈 Glide Path Strategy Comparison")
    st.markdown("**Glide paths** determine how your stock/bond allocation changes throughout retirement.")

    strategy_options = {
        "📈 Rising Equity (Recommended)": GlidePathType.RISING_EQUITY,
        "📉 Declining Equity (Traditional)": GlidePathType.DECLINING_EQUITY,
        "⛺ Bond Tent": GlidePathType.BOND_TENT,
        "📊 Static 60/40": GlidePathType.STATIC,
    }

    selected_strategy = st.radio("Select Strategy to Explore", list(strategy_options.keys()), horizontal=True)
    strategy_type = strategy_options[selected_strategy]

    col1, col2 = st.columns([1, 2])

    with col1:
        st.markdown("**Configure Parameters**")
        if strategy_type == GlidePathType.RISING_EQUITY:
            initial_equity = st.slider("Initial Equity %", 20, 60, 30, 5)
            final_equity = st.slider("Final Equity %", 40, 80, 60, 5)
            transition_years = st.slider("Transition Years", 5, 25, 15)
            config = GlidePathConfig(strategy_type=GlidePathType.RISING_EQUITY,
                                     initial_equity_pct=initial_equity/100, final_equity_pct=final_equity/100,
                                     transition_years=transition_years)
        elif strategy_type == GlidePathType.DECLINING_EQUITY:
            start_eq = st.slider("Starting Equity %", 50, 80, 70, 5)
            end_eq = st.slider("Ending Equity %", 20, 50, 30, 5)
            decline_yrs = st.slider("Decline Over Years", 10, 30, 20)
            config = GlidePathConfig(strategy_type=GlidePathType.DECLINING_EQUITY,
                                     decline_start_equity=start_eq/100, decline_end_equity=end_eq/100,
                                     decline_years=decline_yrs)
        elif strategy_type == GlidePathType.BOND_TENT:
            tent_eq = st.slider("Minimum Equity (at retirement) %", 20, 50, 30, 5)
            recovery = st.slider("Recovery Years", 5, 15, 10)
            final_eq = st.slider("Final Equity %", 40, 70, 50, 5)
            config = GlidePathConfig(strategy_type=GlidePathType.BOND_TENT,
                                     tent_equity_at_peak=tent_eq/100, tent_recovery_years=recovery,
                                     final_equity_pct=final_eq/100)
        else:
            static_eq = st.slider("Fixed Equity %", 30, 80, 60, 5)
            config = GlidePathConfig(strategy_type=GlidePathType.STATIC, initial_equity_pct=static_eq/100)

        st.markdown("**Your Allocation at Key Points:**")
        for yr_label, yr in [("Retirement (Yr 0)", 0), ("Year 5", 5), ("Year 15", 15), ("Year 25", 25)]:
            eq, bd = calculate_glide_path(yr, config)
            st.caption(f"{yr_label}: {eq*100:.0f}% stocks / {bd*100:.0f}% bonds")

    with col2:
        years_retired = list(range(-5, 35))
        fig = go.Figure()

        strategies_to_plot = [
            ("Rising Equity", GlidePathConfig(strategy_type=GlidePathType.RISING_EQUITY,
                initial_equity_pct=0.30, final_equity_pct=0.60, transition_years=15),
                'rgb(59, 130, 246)', strategy_type == GlidePathType.RISING_EQUITY),
            ("Declining Equity", GlidePathConfig(strategy_type=GlidePathType.DECLINING_EQUITY,
                decline_start_equity=0.70, decline_end_equity=0.30, decline_years=20),
                'rgb(239, 68, 68)', strategy_type == GlidePathType.DECLINING_EQUITY),
            ("Bond Tent", GlidePathConfig(strategy_type=GlidePathType.BOND_TENT,
                tent_equity_at_peak=0.30, tent_recovery_years=10, final_equity_pct=0.50),
                'rgb(34, 197, 94)', strategy_type == GlidePathType.BOND_TENT),
            ("Static 60/40", GlidePathConfig(strategy_type=GlidePathType.STATIC,
                initial_equity_pct=0.60),
                'rgb(168, 85, 247)', strategy_type == GlidePathType.STATIC),
        ]

        for name, strat_config, color, is_selected in strategies_to_plot:
            equity_pcts = [calculate_glide_path(yr, strat_config)[0] * 100 for yr in years_retired]
            fig.add_trace(go.Scatter(
                x=years_retired, y=equity_pcts, name=name,
                line=dict(color=color, width=4 if is_selected else 2, dash='solid' if is_selected else 'dot'),
                opacity=1.0 if is_selected else 0.5,
            ))

        # Retirement vertical line with label at top
        fig.add_vline(x=0, line_dash="dash", line_color="gray")
        fig.add_annotation(x=0, y=100, text="🎉 Retire", showarrow=False,
                          yanchor="bottom", font=dict(size=12))

        # Critical 15 years zone with label positioned clearly
        fig.add_vrect(x0=0, x1=15, fillcolor="rgba(239, 68, 68, 0.1)", line_width=0)
        fig.add_annotation(x=7.5, y=10, text="⚠️ Sequence Risk Zone (First 15 Years)",
                          showarrow=False, font=dict(size=10, color="rgba(239, 68, 68, 0.8)"))

        fig.update_layout(
            title="Equity Allocation by Strategy",
            xaxis_title="Years Relative to Retirement",
            yaxis_title="Equity Allocation %",
            yaxis_range=[0, 105],
            xaxis=dict(
                tickmode='array',
                tickvals=[-5, 0, 5, 10, 15, 20, 25, 30],
                ticktext=['-5', 'Retire', '5', '10', '15', '20', '25', '30'],
            ),
            hovermode="x unified",
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=1.02,
                xanchor="center",
                x=0.5,
            ),
        )
        st.plotly_chart(fig, width="stretch", key="glide_path_comparison")


# Roth Optimizer

def _render_roth_optimizer(s, calculate_optimal_roth_conversion):
    """Roth conversion optimizer."""
    st.subheader("💰 Roth Conversion Optimizer")
    st.markdown("Strategic Roth conversions can reduce lifetime taxes.")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**Your Situation**")
        pretax_bal = st.number_input("Pre-tax Balance (401k/IRA) $", 0, 10_000_000, int(s.pretax_balance), 10000)
        current_income = st.number_input("Current Taxable Income $", 0, 1_000_000, 80000, 5000)
        years_to_retire = s.primary.retirement_age - s.primary.current_age
        st.metric("Years to Retirement", years_to_retire)

    with col2:
        st.markdown("**Tax Assumptions**")
        current_bracket = st.selectbox("Current Tax Bracket", [
            ("10%", 0.10, 11600), ("12%", 0.12, 47150), ("22%", 0.22, 100525),
            ("24%", 0.24, 191950), ("32%", 0.32, 243725), ("35%", 0.35, 609350),
        ], index=2, format_func=lambda x: x[0])
        retirement_rate = st.slider("Expected Retirement Tax Rate %", 10, 35, 22) / 100

    if st.button("📊 Calculate Optimal Conversion", type="primary"):
        result = calculate_optimal_roth_conversion(
            pretax_balance=pretax_bal, current_taxable_income=current_income,
            years_to_retirement=years_to_retire,
            years_in_retirement=s.primary.life_expectancy - s.primary.retirement_age,
            expected_retirement_tax_rate=retirement_rate,
            current_bracket_ceiling=current_bracket[2], current_bracket_rate=current_bracket[1],
        )
        st.divider()
        if result.recommended:
            st.success("✅ **Conversion Recommended!**")
            c1, c2, c3 = st.columns(3)
            c1.metric("Convert This Year", f"${result.optimal_conversion_amount:,.0f}")
            c2.metric("Tax Cost Now", f"${result.tax_cost:,.0f}")
            c3.metric("Projected Savings", f"${result.projected_tax_savings:,.0f}")
            st.markdown(f"**Strategy:** {result.reason}")
        else:
            st.warning("⚠️ **Conversion Not Recommended**")
            st.markdown(f"**Reason:** {result.reason}")


# Sequence Risk

def _render_sequence_risk(s, r):
    """Sequence-of-returns risk analysis with ruin probability chart."""
    st.subheader("📉 Sequence-of-Returns Risk Analysis")
    st.markdown("""
    **Sequence risk** is the danger that poor returns early in retirement can permanently
    damage your portfolio, even if returns average out over time.

    ⚠️ **The Critical 15 Years:** Research shows the first 10-15 years of retirement are
    the "danger zone."
    """)

    if not (hasattr(r, 'ruin_probability_by_year') and r.ruin_probability_by_year):
        st.info("Run a simulation to see sequence risk analysis")
        return

    years = list(range(len(r.ruin_probability_by_year)))
    ages = [s.primary.current_age + y for y in years]
    probs = [p * 100 for p in r.ruin_probability_by_year]

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=ages, y=probs, mode='lines+markers',
                              line=dict(color='rgb(239, 68, 68)', width=2),
                              fill='tozeroy', fillcolor='rgba(239, 68, 68, 0.2)', name='Ruin Probability'))

    # Retirement line with separated annotation
    fig.add_vline(x=s.primary.retirement_age, line_dash="dash", line_color="green")
    fig.add_annotation(x=s.primary.retirement_age, y=max(probs) * 0.95 if probs else 50,
                      text="🎉 Retire", showarrow=False, yanchor="bottom", font=dict(size=11, color="green"))

    # Critical 15 years zone with annotation at bottom
    critical_end_age = s.primary.retirement_age + 15
    fig.add_vrect(x0=s.primary.retirement_age, x1=min(critical_end_age, s.primary.life_expectancy),
                  fillcolor="rgba(239, 68, 68, 0.1)", layer="below", line_width=0)
    fig.add_annotation(x=(s.primary.retirement_age + min(critical_end_age, s.primary.life_expectancy)) / 2,
                      y=5, text="⚠️ Critical 15 Years", showarrow=False,
                      font=dict(size=10, color="rgba(239, 68, 68, 0.8)"))

    fig.update_layout(
        title="Cumulative Probability of Running Out of Money",
        xaxis_title="Age",
        yaxis_title="Probability (%)",
        yaxis_range=[0, max(100, max(probs) * 1.1) if probs else 100],
        hovermode="x unified",
        xaxis=dict(
            tickmode='linear',
            dtick=5,
        ),
    )
    st.plotly_chart(fig, width="stretch")

    retirement_year = s.primary.retirement_age - s.primary.current_age

    risk_5yr = r.ruin_probability_by_year[retirement_year + 5] if retirement_year + 5 < len(r.ruin_probability_by_year) else 0
    risk_10yr = r.ruin_probability_by_year[retirement_year + 10] if retirement_year + 10 < len(r.ruin_probability_by_year) else 0
    risk_15yr = r.ruin_probability_by_year[retirement_year + 15] if retirement_year + 15 < len(r.ruin_probability_by_year) else 0

    st.markdown("### 📊 Risk at Key Checkpoints")
    c1, c2, c3 = st.columns(3)

    with c1:
        st.metric("5-Year Risk", f"{risk_5yr*100:.1f}%")
        if risk_5yr > 0.05: st.warning("⚠️ High early risk")
        elif risk_5yr > 0.02: st.info("📊 Moderate early risk")
        else: st.success("✅ Low early risk")

    with c2:
        st.metric("10-Year Risk", f"{risk_10yr*100:.1f}%")
        if risk_10yr > 0.10: st.warning("⚠️ Elevated mid-period risk")
        elif risk_10yr > 0.05: st.info("📊 Moderate mid-period risk")
        else: st.success("✅ Low mid-period risk")

    with c3:
        st.metric("15-Year Risk (Critical)", f"{risk_15yr*100:.1f}%")
        if risk_15yr > 0.15: st.error("❌ Critical period at high risk")
        elif risk_15yr > 0.08: st.warning("⚠️ Elevated critical period risk")
        else: st.success("✅ Critical period looks safe")

    st.divider()

    # Action items
    st.markdown("### ✅ Action Items to Reduce Sequence Risk")
    recommendations = []
    if risk_15yr > 0.10:
        recommendations.extend([
            "🔴 **HIGH PRIORITY:** Reduce withdrawal rate or increase savings before retiring",
            "🔴 **HIGH PRIORITY:** Use Rising Equity or Bond Tent glide path",
            "🔴 **HIGH PRIORITY:** Build 2-3 years of expenses in cash/short-term bonds",
        ])
    if risk_15yr > 0.05:
        recommendations.extend([
            "🟡 Consider delaying retirement by 1-2 years to build buffer",
            "🟡 Plan for 10-20% spending flexibility in early retirement",
            "🟡 Review the Guardrails strategy in Stress Test tab",
        ])
    if risk_15yr <= 0.05:
        recommendations.extend([
            "🟢 Your plan has good sequence risk protection",
            "🟢 Consider maintaining 1-2 years expenses in cash as buffer",
            "🟢 Still use Rising Equity glide path for additional protection",
        ])
    recommendations.append("📊 Run Historical Scenarios in Stress Test tab to see how your plan performs in real crashes")

    for rec in recommendations:
        st.markdown(f"- {rec}")
