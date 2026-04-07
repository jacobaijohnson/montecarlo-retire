"""Planning tools tab — What-If, Income Breakdown, FIRE, Coast FIRE, Savings Analyzer.

Extracted from streamlit_app.py tab_planning(). Contains 5 sub-tabs:
1. What-If Optimizer — retirement age / WR / savings / return sliders
2. Income Breakdown — interactive SS claiming & withdrawal rate adjustments
3. FIRE Calculator — FIRE number, progress, variants table
4. Coast FIRE — coast number, by-age table
5. Savings Rate Analyzer — savings metrics, years-to-FI, impact analysis
"""

from __future__ import annotations

from typing import Any, Optional

import numpy as np
import pandas as pd
import streamlit as st


def render_planning(
    scenario: Any = None,
    result: Optional[Any] = None,
    show_real_dollars: bool = False,
) -> None:
    """Render the planning tools tab.

    Args:
        scenario: Current Scenario object (falls back to session_state)
        result: SimulationResult or None (falls back to session_state)
        show_real_dollars: Whether to inflation-adjust displayed values
    """
    s = scenario if scenario is not None else st.session_state.get("scenario")
    if not s:
        st.info("👈 Create or load a scenario to get started!")
        return

    r = result if result is not None else st.session_state.get("result")
    show_real = show_real_dollars or st.session_state.get('show_real_dollars', False)

    st.header("📋 Planning Tools")

    if r:
        st.success(f"✅ **Using Monte Carlo simulation results** ({r.num_simulations:,} scenarios, {r.success_rate*100:.1f}% success)")
    else:
        st.warning("""
        ⚠️ **No simulation results available** - projections use deterministic estimates with volatility drag.

        👉 Run a Monte Carlo simulation in the **🎲 Monte Carlo** tab for probabilistic projections.
        """)

    dollar_type = "Today's $" if show_real else "Future $"
    st.caption(f"💵 Showing values in {dollar_type}")

    t1, t2, t3, t4, t5 = st.tabs([
        "🎯 What-If Optimizer",
        "📊 Income Breakdown",
        "🔥 FIRE Calculator",
        "⛵ Coast FIRE",
        "💰 Savings Analyzer",
    ])

    with t1:
        _render_what_if(s, r, show_real)
    with t2:
        _render_income_breakdown(s, r)
    with t3:
        _render_fire_calculator(s)
    with t4:
        _render_coast_fire(s)
    with t5:
        _render_savings_analyzer(s)


# Sub-tabs

def _render_what_if(s, r, show_real):
    """What-If Optimizer with simulation-aware projections."""
    c1, c2 = st.columns(2)
    with c1:
        new_retire = st.slider("Retirement Age", 50, 75, s.primary.retirement_age)
        new_wr = st.slider("Withdrawal Rate %", 2.0, 8.0, s.withdrawal_rate * 100, 0.25) / 100
        current_annual = sum(a.annual_contribution for a in s.accounts)
        new_contrib = st.slider("Yearly Savings (pre-retirement) $", 0, 250000, int(current_annual), 1000,
                                help="How much you save per year while working")
        new_ret = st.slider("Expected Return %", 3.0, 12.0, s.expected_return * 100, 0.25) / 100

    with c2:
        st.markdown("### ⚡ Projections")
        yrs = new_retire - s.primary.current_age

        use_simulation = False
        if r and new_retire == s.primary.retirement_age and new_ret == s.expected_return:
            if hasattr(r, 'balance_p50') and r.balance_p50 and yrs < len(r.balance_p50):
                proj = r.balance_p50[yrs]
                proj_p5 = r.balance_p5[yrs] if r.balance_p5 else None
                proj_p95 = r.balance_p95[yrs] if r.balance_p95 else None
                use_simulation = True

        if not use_simulation:
            std_dev = s.return_std_dev
            volatility_drag = (std_dev ** 2) / 2
            geometric_return = new_ret - volatility_drag

            if geometric_return != 0:
                g = (1 + geometric_return) ** yrs
                proj = s.total_balance * g + new_contrib * ((g - 1) / geometric_return)
            else:
                proj = s.total_balance + new_contrib * yrs
            proj_p5 = None
            proj_p95 = None

        ss = (s.primary.estimated_ss_benefit or 0) * 12
        income = proj * new_wr + ss
        cov = (income / s.annual_expenses * 100) if s.annual_expenses > 0 else 100

        if show_real:
            inflation_rate = s.inflation_rate
            deflator = (1 + inflation_rate) ** -yrs
            proj_display = proj * deflator
            income_display = income * deflator
            gap = (s.annual_expenses - income) * deflator if cov < 100 else 0
            proj_p5_display = proj_p5 * deflator if proj_p5 else None
            proj_p95_display = proj_p95 * deflator if proj_p95 else None
        else:
            proj_display = proj
            income_display = income
            gap = s.annual_expenses - income if cov < 100 else 0
            proj_p5_display = proj_p5
            proj_p95_display = proj_p95

        st.metric("Portfolio at Retirement", f"${proj_display:,.0f}")

        if use_simulation and proj_p5_display and proj_p95_display:
            st.caption(f"📊 Range: ${proj_p5_display:,.0f} (5th) - ${proj_p95_display:,.0f} (95th)")
        elif not use_simulation:
            st.caption(f"⚠️ Deterministic (geometric return: {(new_ret - (s.return_std_dev**2)/2)*100:.2f}%)")

        st.metric("Annual Income", f"${income_display:,.0f}")

        if cov >= 100:
            st.success(f"✅ {cov:.0f}% covered")
        else:
            st.warning(f"⚠️ {cov:.0f}% covered (${gap:,.0f} gap)")


def _render_income_breakdown(s, r):
    """Interactive income breakdown with SS claiming & WR adjustments."""
    from ui.components.charts import create_income_pie

    st.markdown("### 📊 Interactive Income Breakdown")
    st.markdown("Adjust parameters below to see how changes affect your retirement income.")

    col_params, col_results = st.columns([1, 1])

    with col_params:
        st.markdown("#### ⚙️ Adjust Parameters")
        adj_wr = st.slider(
            "Withdrawal Rate %", min_value=2.0, max_value=8.0,
            value=s.withdrawal_rate * 100, step=0.25, key="income_wr",
            help="Annual withdrawal as % of portfolio",
        ) / 100

        adj_ss_age = st.slider(
            "SS Claiming Age", min_value=62, max_value=70,
            value=s.primary.ss_claiming_age, key="income_ss_age",
            help="Earlier = lower benefit, Later = higher benefit",
        )

        fra = 67
        if adj_ss_age < fra:
            ss_adjustment = 1 - (fra - adj_ss_age) * 0.0667
        else:
            ss_adjustment = 1 + (adj_ss_age - fra) * 0.08

        base_ss = s.primary.estimated_ss_benefit or 0
        adjusted_ss_monthly = base_ss * ss_adjustment
        adjusted_ss = adjusted_ss_monthly * 12

        spouse_ss = 0
        if s.spouse and s.spouse.estimated_ss_benefit:
            spouse_ss = s.spouse.estimated_ss_benefit * 12

    yrs_to_retire = s.primary.retirement_age - s.primary.current_age

    if r and hasattr(r, 'balance_p50') and r.balance_p50 and yrs_to_retire < len(r.balance_p50):
        retirement_portfolio = r.balance_p50[yrs_to_retire]
    else:
        std_dev = s.return_std_dev
        volatility_drag = (std_dev ** 2) / 2
        geometric_return = s.expected_return - volatility_drag
        if geometric_return != 0 and yrs_to_retire > 0:
            g = (1 + geometric_return) ** yrs_to_retire
            annual_contrib = sum(a.annual_contribution for a in s.accounts)
            retirement_portfolio = s.total_balance * g + annual_contrib * ((g - 1) / geometric_return)
        else:
            retirement_portfolio = s.total_balance + sum(a.annual_contribution for a in s.accounts) * max(0, yrs_to_retire)

    port_withdrawal = retirement_portfolio * adj_wr
    total = port_withdrawal + adjusted_ss + spouse_ss

    with col_results:
        st.markdown("#### 📈 Projected Income")
        if adj_wr != s.withdrawal_rate:
            st.caption(f"📊 WR changed: {s.withdrawal_rate*100:.1f}% → {adj_wr*100:.1f}%")
        if adj_ss_age != s.primary.ss_claiming_age:
            st.caption(f"📅 SS age changed: {s.primary.ss_claiming_age} → {adj_ss_age} ({ss_adjustment*100-100:+.0f}%)")

        st.metric("Retirement Portfolio", f"${retirement_portfolio:,.0f}",
                  help=f"Portfolio value at age {s.primary.retirement_age}")
        st.metric("Portfolio Withdrawals", f"${port_withdrawal:,.0f}/yr",
                  delta=f"{(adj_wr - s.withdrawal_rate)*100:+.2f}%" if adj_wr != s.withdrawal_rate else None,
                  help=f"{adj_wr*100:.1f}% of ${retirement_portfolio:,.0f}")
        st.metric("Social Security (Adjusted)", f"${adjusted_ss:,.0f}/yr",
                  delta=f"{ss_adjustment*100-100:+.0f}% from FRA" if adj_ss_age != fra else "At FRA",
                  help=f"Claiming at age {adj_ss_age}")

    st.divider()

    c1, c2 = st.columns(2)
    with c1:
        fig = create_income_pie(port_withdrawal, adjusted_ss, spouse_ss)
        st.plotly_chart(fig, width="stretch")

    with c2:
        st.metric("**Total Annual Income**", f"${total:,.0f}/yr")
        st.metric("**Monthly Income**", f"${total/12:,.0f}/mo")
        st.metric("**Annual Expenses**", f"${s.annual_expenses:,.0f}/yr")

        gap = total - s.annual_expenses
        coverage = (total / s.annual_expenses * 100) if s.annual_expenses > 0 else 100

        if gap >= 0:
            st.success(f"✅ **{coverage:.0f}% covered** (+${gap:,.0f}/yr surplus)")
            if gap > s.annual_expenses * 0.2:
                st.info("💡 Large surplus - consider retiring earlier or spending more!")
        else:
            st.error(f"❌ **{coverage:.0f}% covered** (-${abs(gap):,.0f}/yr shortfall)")
            st.markdown("""
            **Ways to close the gap:**
            - ⬆️ Increase savings rate
            - ⬆️ Delay retirement
            - ⬆️ Delay Social Security claiming
            - ⬇️ Reduce planned expenses
            """)


def _render_fire_calculator(s):
    """FIRE Calculator with variants table."""
    st.markdown("### 🔥 FIRE Calculator")
    st.markdown("**Financial Independence, Retire Early (FIRE)** — Calculate your FIRE number.")

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("#### Your Numbers")
        fire_expenses = st.number_input(
            "Annual Expenses in Retirement $", min_value=10000, max_value=500000,
            value=int(s.annual_expenses), step=5000, key="fire_expenses",
        )
        fire_wr = st.slider(
            "Safe Withdrawal Rate %", min_value=2.5, max_value=5.0, value=4.0, step=0.25,
            key="fire_wr", help="4% is traditional, 3.5% is more conservative",
        ) / 100
        include_ss = st.checkbox("Include Social Security", value=True, key="fire_include_ss")

        fire_ss = 0
        if include_ss:
            fire_ss = (s.primary.estimated_ss_benefit or 0) * 12
            if s.spouse:
                fire_ss += (s.spouse.estimated_ss_benefit or 0) * 12

    with col2:
        st.markdown("#### 🎯 Your FIRE Number")
        net_expenses = max(0, fire_expenses - fire_ss)
        fire_number = net_expenses / fire_wr

        st.metric("FIRE Number", f"${fire_number:,.0f}")
        if include_ss and fire_ss > 0:
            st.caption(f"💰 SS covers ${fire_ss:,.0f}/yr, you need ${net_expenses:,.0f}/yr from portfolio")

        current_progress = (s.total_balance / fire_number * 100) if fire_number > 0 else 0
        st.progress(min(1.0, current_progress / 100))
        st.metric("Progress to FIRE", f"{current_progress:.1f}%")

        gap_to_fire = fire_number - s.total_balance
        if gap_to_fire > 0:
            st.warning(f"💪 ${gap_to_fire:,.0f} more to go!")
            annual_savings = sum(a.annual_contribution for a in s.accounts)
            if annual_savings > 0 and s.expected_return > 0:
                years_to_fire = 0
                projected = s.total_balance
                while projected < fire_number and years_to_fire < 50:
                    projected = projected * (1 + s.expected_return) + annual_savings
                    years_to_fire += 1
                if years_to_fire < 50:
                    fire_age = s.primary.current_age + years_to_fire
                    st.info(f"📅 ~{years_to_fire} years to FIRE (age {fire_age})")
        else:
            st.success("🎉 **You've reached FIRE!** You could retire today.")

    st.divider()
    st.markdown("#### 🔥 FIRE Variants")

    fire_types = {
        "Lean FIRE": fire_expenses * 0.6,
        "Regular FIRE": fire_expenses,
        "Fat FIRE": fire_expenses * 1.5,
        "Obese FIRE": fire_expenses * 2.0,
    }

    fire_df = []
    for fire_type, expenses in fire_types.items():
        net = max(0, expenses - fire_ss)
        number = net / fire_wr
        progress = (s.total_balance / number * 100) if number > 0 else 100
        fire_df.append({
            "Type": fire_type,
            "Annual Expenses": f"${expenses:,.0f}",
            "FIRE Number": f"${number:,.0f}",
            "Your Progress": f"{min(100, progress):.0f}%",
        })

    st.dataframe(pd.DataFrame(fire_df), width="stretch", hide_index=True)


def _render_coast_fire(s):
    """Coast FIRE calculator with by-age table."""
    st.markdown("### ⛵ Coast FIRE Calculator")
    st.markdown("**Coast FIRE**: Save enough NOW, then let compound growth do the rest.")

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("#### Parameters")
        coast_target_age = st.number_input(
            "Target Retirement Age", min_value=s.primary.current_age + 5, max_value=80,
            value=s.primary.retirement_age, key="coast_target_age",
        )
        coast_fire_number = st.number_input(
            "Your FIRE Number $", min_value=100000, max_value=20000000,
            value=int(s.annual_expenses / 0.04), step=50000, key="coast_fire_number",
        )
        coast_return = st.slider(
            "Expected Return %", min_value=4.0, max_value=12.0,
            value=s.expected_return * 100, step=0.5, key="coast_return",
        ) / 100

    with col2:
        st.markdown("#### 🎯 Coast FIRE Number")
        years_to_retire = coast_target_age - s.primary.current_age
        coast_number = coast_fire_number / ((1 + coast_return) ** years_to_retire)

        st.metric("Coast FIRE Number", f"${coast_number:,.0f}")
        st.caption(f"💡 ${coast_number:,.0f} today grows to ${coast_fire_number:,.0f} in {years_to_retire} years at {coast_return*100:.0f}% returns")

        if s.total_balance >= coast_number:
            surplus = s.total_balance - coast_number
            st.success(f"🎉 **You've hit Coast FIRE!** You have ${surplus:,.0f} MORE than needed. You could stop saving entirely and still retire at {coast_target_age}.")
        else:
            gap = coast_number - s.total_balance
            st.warning(f"💪 ${gap:,.0f} more to reach Coast FIRE")
            annual_savings = sum(a.annual_contribution for a in s.accounts)
            if annual_savings > 0:
                years_to_coast = 0
                projected = s.total_balance
                while projected < coast_number and years_to_coast < 30:
                    projected = projected * (1 + coast_return) + annual_savings
                    years_to_coast += 1
                if years_to_coast < 30:
                    coast_age = s.primary.current_age + years_to_coast
                    st.info(f"📅 ~{years_to_coast} years to Coast FIRE (age {coast_age})")

    st.divider()
    st.markdown("#### 📊 Coast FIRE by Retirement Age")

    coast_df = []
    for ret_age in range(55, 76, 5):
        if ret_age <= s.primary.current_age:
            continue
        years = ret_age - s.primary.current_age
        coast_num = coast_fire_number / ((1 + coast_return) ** years)
        status = "✅ Achieved" if s.total_balance >= coast_num else f"${coast_num - s.total_balance:,.0f} to go"
        coast_df.append({
            "Retire At": ret_age,
            "Years Away": years,
            "Coast Number": f"${coast_num:,.0f}",
            "Status": status,
        })

    st.dataframe(pd.DataFrame(coast_df), width="stretch", hide_index=True)


def _render_savings_analyzer(s):
    """Savings rate analyzer with years-to-FI and impact tables."""
    st.markdown("### 💰 Savings Rate Analyzer")
    st.markdown("Your savings rate is the single most important factor in building wealth.")

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("#### Your Income & Savings")
        gross_income = st.number_input(
            "Gross Annual Income $", min_value=10000, max_value=2000000,
            value=150000, step=5000, key="savings_income",
        )
        current_savings = sum(a.annual_contribution for a in s.accounts)
        annual_savings = st.number_input(
            "Annual Savings $", min_value=0, max_value=500000,
            value=int(current_savings), step=1000, key="savings_annual",
        )
        tax_rate = st.slider(
            "Effective Tax Rate %", min_value=10, max_value=45, value=25, key="savings_tax",
            help="Combined federal + state + FICA",
        ) / 100

    with col2:
        st.markdown("#### 📊 Your Savings Metrics")
        after_tax_income = gross_income * (1 - tax_rate)
        gross_savings_rate = (annual_savings / gross_income * 100) if gross_income > 0 else 0
        net_savings_rate = (annual_savings / after_tax_income * 100) if after_tax_income > 0 else 0

        st.metric("Gross Savings Rate", f"{gross_savings_rate:.1f}%")
        st.metric("Net Savings Rate", f"{net_savings_rate:.1f}%")

        if net_savings_rate >= 50:
            st.success("🔥 **Exceptional!** You're on the fast track to FIRE.")
        elif net_savings_rate >= 30:
            st.success("💪 **Great!** You're saving aggressively.")
        elif net_savings_rate >= 20:
            st.info("👍 **Good.** Above average savings rate.")
        elif net_savings_rate >= 10:
            st.warning("⚠️ **Fair.** Consider increasing if possible.")
        else:
            st.error("❌ **Low.** Try to save at least 10-15%.")

    st.divider()
    st.markdown("#### 📅 Years to Financial Independence by Savings Rate")
    st.caption("Assumes 7% real returns and 4% withdrawal rate")

    sr_data = []
    for sr in [10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70]:
        if sr < 100:
            years = np.log((sr / 100 * (1 / 0.04) + 1)) / np.log(1.07)
            years = max(0, min(50, years))
        else:
            years = 0
        is_you = abs(sr - net_savings_rate) < 2.5
        sr_data.append({
            "Savings Rate": f"{sr}%",
            "Years to FI": f"{years:.0f}" if years < 50 else "50+",
            "": "👈 You're here!" if is_you else "",
        })

    st.dataframe(pd.DataFrame(sr_data), width="stretch", hide_index=True)

    st.divider()
    st.markdown("#### 💡 Impact of Increasing Savings")

    impact_data = []
    for increase in [100, 250, 500, 1000]:
        new_annual = annual_savings + increase * 12
        new_rate = (new_annual / gross_income * 100) if gross_income > 0 else 0
        current_proj = s.total_balance * (1.07 ** 10) + annual_savings * ((1.07 ** 10 - 1) / 0.07)
        new_proj = s.total_balance * (1.07 ** 10) + new_annual * ((1.07 ** 10 - 1) / 0.07)
        extra = new_proj - current_proj
        impact_data.append({
            "Save Extra": f"+${increase}/mo",
            "New Annual": f"${new_annual:,.0f}",
            "New Rate": f"{new_rate:.1f}%",
            "Extra in 10 Yrs": f"+${extra:,.0f}",
        })

    st.dataframe(pd.DataFrame(impact_data), width="stretch", hide_index=True)
