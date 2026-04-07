"""Stress testing tab — historical scenario backtesting, age-based risk, guardrails.

Extracted from streamlit_app.py tab_stress(). Contains 3 sub-tabs:
1. Historical Scenarios — 7 preset market crises with portfolio trajectory charts
2. Age-Based Risk Analysis — comprehensive multi-age × multi-scenario risk heatmap
3. Guardrails Strategy — dynamic spending adjustment calculator
"""

from __future__ import annotations

from typing import Any, Optional

import pandas as pd
import plotly.graph_objects as go
import streamlit as st


def render_stress_test(
    scenario: Any = None,
    result: Optional[Any] = None,  # noqa: ARG001 - kept for consistent render_* API
) -> None:
    """Render the stress testing tab.

    Args:
        scenario: Current Scenario object (falls back to session_state)
        result: SimulationResult or None
    """
    from retire.engine.beyond_monte_carlo import (
        WhatIfAnalyzer,
        GuardrailsConfig,
        GuardrailsStrategy,
    )

    s = scenario if scenario is not None else st.session_state.get("scenario")
    if not s:
        st.info("👈 Create or load a scenario to get started!")
        return

    st.header("⚡ Stress Testing")
    st.markdown("""
    **What is Stress Testing?**

    Stress testing simulates how your retirement plan would perform during actual historical
    market crises. Unlike Monte Carlo (which uses random scenarios), this shows what would
    have happened if you retired just before famous crashes like 2008 or the 1970s stagflation.

    *This helps answer: "What if I'm unlucky enough to retire at the worst possible time?"*
    """)

    t1, t2, t3 = st.tabs(["📉 Historical Scenarios", "📅 Age-Based Risk Analysis", "🛡️ Guardrails"])

    with t1:
        _render_historical_scenarios(s, WhatIfAnalyzer)
    with t2:
        _render_age_risk_analysis(s, WhatIfAnalyzer)
    with t3:
        _render_guardrails(s, GuardrailsConfig, GuardrailsStrategy)


# Historical Scenarios

def _render_historical_scenarios(s, WhatIfAnalyzer):
    """Run and display 7 historical market crisis scenarios."""
    st.markdown("**Test your retirement plan against historical market crises.**")

    st.subheader("⚙️ Test Configuration")
    col1, col2 = st.columns(2)

    with col1:
        test_age = st.selectbox(
            "Test from age:", options=["Current", "At Retirement", "Custom"],
            help="Choose when to start the stress test",
        )
        if test_age == "Custom":
            custom_age = st.number_input(
                "Custom starting age", min_value=s.primary.current_age,
                max_value=s.primary.life_expectancy - 10, value=s.primary.retirement_age,
            )
            start_age = custom_age
        elif test_age == "At Retirement":
            start_age = s.primary.retirement_age
        else:
            start_age = s.primary.current_age

    with col2:
        use_projected = st.checkbox(
            "Use projected portfolio value",
            value=True if start_age > s.primary.current_age else False,
        )

    if use_projected and start_age > s.primary.current_age:
        years_to_test_age = start_age - s.primary.current_age
        if s.expected_return != 0:
            g = (1 + s.expected_return) ** years_to_test_age
            annual_contrib = sum(a.annual_contribution for a in s.accounts)
            test_portfolio = s.total_balance * g + annual_contrib * ((g - 1) / s.expected_return)
        else:
            test_portfolio = s.total_balance + sum(a.annual_contribution for a in s.accounts) * years_to_test_age
        st.info(f"📊 **Testing with projected portfolio at age {start_age}:** ${test_portfolio:,.0f}")
    else:
        test_portfolio = s.total_balance
        st.info(f"📊 **Testing with current portfolio:** ${test_portfolio:,.0f}")

    if start_age > s.primary.current_age:
        years_inflation = start_age - s.primary.current_age
        test_spending = s.annual_expenses * ((1 + s.inflation_rate) ** years_inflation)
    else:
        test_spending = s.annual_expenses

    if st.button("🚀 Run Historical Scenarios", type="primary"):
        with st.spinner("Testing against 7 historical scenarios..."):
            try:
                analyzer = WhatIfAnalyzer(
                    initial_portfolio=test_portfolio,
                    base_spending=test_spending,
                    use_guardrails=True,
                )
                results = analyzer.run_all_scenarios()
                st.session_state.whatif = results
                st.session_state.whatif_test_age = start_age
                st.session_state.whatif_portfolio = test_portfolio
                st.success("✅ Analysis complete!")
            except Exception as e:
                st.error(f"❌ {e}")
                import traceback
                st.code(traceback.format_exc())

    if st.session_state.get('whatif'):
        results = st.session_state.whatif
        test_age_used = st.session_state.get('whatif_test_age', s.primary.current_age)
        portfolio_used = st.session_state.get('whatif_portfolio', s.total_balance)

        st.subheader("📊 Summary")
        scenarios_passed = sum(1 for r in results.values() if not r.ran_out_of_money)
        total_scenarios = len(results)

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Scenarios Survived", f"{scenarios_passed}/{total_scenarios}")
        c2.metric("Test Starting Age", test_age_used)
        c3.metric("Portfolio at Test", f"${portfolio_used:,.0f}")
        c4.metric("Annual Spending", f"${test_spending:,.0f}")

        st.divider()
        st.subheader("📈 Scenario Results")

        sorted_results = sorted(results.items(), key=lambda x: x[1].ending_portfolio)
        for scenario_key, result in sorted_results:
            status_icon = "✅" if not result.ran_out_of_money else "❌"
            portfolio_change = ((result.ending_portfolio - result.starting_portfolio) / result.starting_portfolio) * 100

            with st.expander(f"{status_icon} **{result.scenario_name}** | End: ${result.ending_portfolio:,.0f} ({portfolio_change:+.1f}%)", expanded=False):
                scenario_info = WhatIfAnalyzer.PRESET_SCENARIOS.get(scenario_key)
                if scenario_info:
                    st.caption(scenario_info.description)

                c1, c2, c3, c4 = st.columns(4)
                c1.metric("Starting", f"${result.starting_portfolio:,.0f}")
                c2.metric("Ending", f"${result.ending_portfolio:,.0f}")
                c3.metric("Total Withdrawn", f"${result.total_withdrawals:,.0f}")
                c4.metric("Avg Spending", f"${result.average_spending:,.0f}/yr")

                if result.actions_taken:
                    st.markdown("**🔄 Guardrail Adjustments:**")
                    for action in result.actions_taken[:5]:
                        st.markdown(f"- {action}")
                    if len(result.actions_taken) > 5:
                        st.caption(f"...and {len(result.actions_taken) - 5} more adjustments")

                if result.portfolio_trajectory:
                    fig = go.Figure()
                    years = list(range(len(result.portfolio_trajectory)))
                    fig.add_trace(go.Scatter(
                        x=years, y=result.portfolio_trajectory, mode='lines+markers', name='Portfolio',
                        line=dict(color='rgb(59, 130, 246)' if not result.ran_out_of_money else 'rgb(239, 68, 68)'),
                    ))
                    fig.update_layout(height=250, margin=dict(l=0, r=0, t=20, b=0),
                                      xaxis_title="Year", yaxis_title="Portfolio Value ($)", showlegend=False)
                    st.plotly_chart(fig, width="stretch")

        # Key insights
        st.divider()
        st.subheader("💡 Key Insights")

        worst_scenario = min(results.values(), key=lambda x: x.ending_portfolio)
        best_scenario = max(results.values(), key=lambda x: x.ending_portfolio)
        failed_scenarios = [r for r in results.values() if r.ran_out_of_money]

        insights = []
        if scenarios_passed == total_scenarios:
            insights.append("✅ **Great news!** Your plan survived all historical scenarios, including major market crises.")
        elif scenarios_passed >= total_scenarios * 0.7:
            insights.append(f"⚠️ Your plan survived {scenarios_passed} of {total_scenarios} scenarios. Consider reducing spending or increasing savings.")
        else:
            insights.append(f"❌ **Warning:** Your plan only survived {scenarios_passed} of {total_scenarios} scenarios. Significant adjustments recommended.")

        insights.append(f"📉 **Worst performance:** {worst_scenario.scenario_name} - ending with ${worst_scenario.ending_portfolio:,.0f}")
        insights.append(f"📈 **Best performance:** {best_scenario.scenario_name} - ending with ${best_scenario.ending_portfolio:,.0f}")

        if failed_scenarios:
            failed_names = [f.scenario_name for f in failed_scenarios]
            insights.append(f"💸 **Failed in:** {', '.join(failed_names)}")

        avg_adjustments = sum(r.adjustments_count for r in results.values()) / len(results)
        if avg_adjustments > 5:
            insights.append(f"🔄 **High flexibility needed:** Average {avg_adjustments:.0f} spending adjustments per scenario with guardrails.")
        elif avg_adjustments > 2:
            insights.append(f"🔄 **Moderate flexibility:** Average {avg_adjustments:.0f} spending adjustments per scenario.")
        else:
            insights.append("✅ **Low flexibility needed:** Your plan requires few spending adjustments.")

        for insight in insights:
            st.markdown(insight)


# Age-Based Risk Analysis

def _render_age_risk_analysis(s, WhatIfAnalyzer):
    """Multi-age × multi-scenario comprehensive risk matrix."""
    st.subheader("📅 Comprehensive Risk Analysis")
    st.markdown("**Test ALL historical scenarios at MULTIPLE ages.**")

    col1, col2 = st.columns([1, 2])

    with col1:
        st.markdown("**Configure Analysis**")
        start_test_age = st.number_input(
            "Test From Age", min_value=s.primary.current_age,
            max_value=s.primary.retirement_age, value=min(55, s.primary.current_age),
        )
        end_test_age = st.number_input(
            "Test To Age", min_value=start_test_age,
            max_value=s.primary.life_expectancy - 10, value=min(80, s.primary.life_expectancy - 10),
        )
        test_interval = st.selectbox("Test Every N Years", [2, 5, 10], index=0)

        test_all_scenarios = st.checkbox("Test ALL scenarios", value=True)
        if not test_all_scenarios:
            scenario_to_test = st.selectbox(
                "Historical Scenario", list(WhatIfAnalyzer.PRESET_SCENARIOS.keys()),
                format_func=lambda x: WhatIfAnalyzer.PRESET_SCENARIOS[x].name,
            )
            scenarios_to_run = [scenario_to_test]
        else:
            scenarios_to_run = list(WhatIfAnalyzer.PRESET_SCENARIOS.keys())

    with col2:
        if st.button("🔍 Run Comprehensive Analysis", type="primary"):
            ages_to_test = list(range(start_test_age, end_test_age + 1, test_interval))
            total_tests = len(ages_to_test) * len(scenarios_to_run)

            with st.spinner(f"Running {total_tests} tests ({len(ages_to_test)} ages × {len(scenarios_to_run)} scenarios)..."):
                results_matrix = []
                progress = st.progress(0)
                test_count = 0

                for test_age in ages_to_test:
                    years_to_age = test_age - s.primary.current_age
                    if years_to_age > 0 and s.expected_return != 0:
                        g = (1 + s.expected_return) ** years_to_age
                        annual_contrib = sum(a.annual_contribution for a in s.accounts)
                        projected_portfolio = s.total_balance * g + annual_contrib * ((g - 1) / s.expected_return)
                    else:
                        projected_portfolio = s.total_balance + sum(a.annual_contribution for a in s.accounts) * max(0, years_to_age)

                    projected_spending = s.annual_expenses * ((1 + s.inflation_rate) ** max(0, years_to_age))

                    for scenario_key in scenarios_to_run:
                        analyzer = WhatIfAnalyzer(
                            initial_portfolio=projected_portfolio,
                            base_spending=projected_spending,
                            use_guardrails=True,
                        )
                        scenario = WhatIfAnalyzer.PRESET_SCENARIOS[scenario_key]
                        result = analyzer.run_scenario(scenario)

                        results_matrix.append({
                            "age": test_age,
                            "scenario": scenario.name,
                            "scenario_key": scenario_key,
                            "portfolio": projected_portfolio,
                            "spending": projected_spending,
                            "ending": result.ending_portfolio,
                            "survived": not result.ran_out_of_money,
                            "adjustments": result.adjustments_count,
                            "pct_change": ((result.ending_portfolio - projected_portfolio) / projected_portfolio * 100) if projected_portfolio > 0 else 0,
                        })

                        test_count += 1
                        progress.progress(test_count / total_tests)

                st.session_state.risk_matrix = results_matrix
                st.session_state.risk_matrix_ages = ages_to_test
                st.session_state.risk_matrix_scenarios = scenarios_to_run
                st.success(f"✅ Completed {total_tests} tests!")

        if st.session_state.get('risk_matrix'):
            results = st.session_state.risk_matrix
            ages = st.session_state.risk_matrix_ages
            scenarios = st.session_state.risk_matrix_scenarios

            # Risk heatmap
            st.markdown("### 🔥 Risk Heatmap")
            st.caption("Red = Failed, Yellow = Survived but stressed, Green = Strong")

            heatmap_data = []
            for age in ages:
                row = {"Age": age}
                for scenario_key in scenarios:
                    result = next((r for r in results if r["age"] == age and r["scenario_key"] == scenario_key), None)
                    if result:
                        if not result["survived"]:
                            row[WhatIfAnalyzer.PRESET_SCENARIOS[scenario_key].name] = -100
                        else:
                            row[WhatIfAnalyzer.PRESET_SCENARIOS[scenario_key].name] = result["pct_change"]
                heatmap_data.append(row)

            heatmap_df = pd.DataFrame(heatmap_data).set_index("Age")

            fig = go.Figure(data=go.Heatmap(
                z=heatmap_df.values, x=heatmap_df.columns, y=heatmap_df.index,
                colorscale=[
                    [0, 'rgb(220, 38, 38)'], [0.3, 'rgb(251, 191, 36)'],
                    [0.5, 'rgb(250, 250, 250)'], [1, 'rgb(34, 197, 94)'],
                ],
                zmid=0,
                text=[[f"{v:.0f}%" if v > -100 else "FAIL" for v in row] for row in heatmap_df.values],
                texttemplate="%{text}", textfont={"size": 10},
                hovertemplate="Age %{y}<br>%{x}<br>Change: %{z:.1f}%<extra></extra>",
            ))
            fig.update_layout(title="Portfolio Change by Age & Scenario", xaxis_title="Historical Scenario",
                              yaxis_title="Starting Age", height=400)
            st.plotly_chart(fig, width="stretch")

            # Summary statistics
            st.markdown("### 📊 Summary")
            total_tests = len(results)
            total_survived = sum(1 for r in results if r["survived"])
            total_failed = total_tests - total_survived

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Total Tests", total_tests)
            c2.metric("Survived", total_survived, delta=f"{total_survived/total_tests*100:.0f}%")
            c3.metric("Failed", total_failed, delta=f"-{total_failed/total_tests*100:.0f}%" if total_failed > 0 else None, delta_color="inverse")
            worst = min(results, key=lambda r: r["ending"] if r["survived"] else -1e12)
            c4.metric("Worst", f"Age {worst['age']}", delta=worst['scenario'][:20])

            # Risk by age
            st.markdown("### 📅 Risk by Age")
            age_summary = []
            for age in ages:
                age_results = [r for r in results if r["age"] == age]
                survived = sum(1 for r in age_results if r["survived"])
                total = len(age_results)
                worst_scenario = min(age_results, key=lambda r: r["ending"])
                age_summary.append({
                    "Age": age, "Survived": f"{survived}/{total}", "Success %": f"{survived/total*100:.0f}%",
                    "Worst Scenario": worst_scenario["scenario"][:25], "Worst Ending $": f"${worst_scenario['ending']:,.0f}",
                })
            st.dataframe(pd.DataFrame(age_summary), width="stretch", hide_index=True)

            # Risk by scenario
            st.markdown("### 📉 Risk by Scenario")
            scenario_summary = []
            for scenario_key in scenarios:
                scen_results = [r for r in results if r["scenario_key"] == scenario_key]
                survived = sum(1 for r in scen_results if r["survived"])
                total = len(scen_results)
                avg_change = sum(r["pct_change"] for r in scen_results) / total
                worst_age = min(scen_results, key=lambda r: r["ending"])
                scenario_summary.append({
                    "Scenario": WhatIfAnalyzer.PRESET_SCENARIOS[scenario_key].name[:25],
                    "Survived": f"{survived}/{total}", "Success %": f"{survived/total*100:.0f}%",
                    "Avg Change": f"{avg_change:+.1f}%", "Worst Age": worst_age["age"],
                })
            st.dataframe(pd.DataFrame(scenario_summary), width="stretch", hide_index=True)

            # Key insights
            st.divider()
            st.markdown("### 💡 Key Insights")
            failed_results = [r for r in results if not r["survived"]]

            if failed_results:
                failed_ages = set(r["age"] for r in failed_results)
                failed_scenarios_set = set(r["scenario"] for r in failed_results)
                st.error(f"❌ **{len(failed_results)} failure(s) detected!**\n\n"
                         f"**Vulnerable ages:** {', '.join(map(str, sorted(failed_ages)))}\n\n"
                         f"**Dangerous scenarios:** {', '.join(sorted(failed_scenarios_set))}")
                st.warning(f"⚠️ **Most dangerous combination:** Starting at age **{worst['age']}** during **{worst['scenario']}**")

                earliest_fail = min(r["age"] for r in failed_results)
                st.info(f"**💡 Recommendations:**\n"
                        f"- Build extra buffer before age **{earliest_fail}**\n"
                        f"- Consider delaying retirement past vulnerable ages\n"
                        f"- Have a spending reduction plan for crisis scenarios\n"
                        f"- The Guardrails strategy (next tab) can help automate adjustments")
            else:
                st.success(f"✅ **Great news!** Your plan survived ALL {total_tests} test combinations!")


# Guardrails

def _render_guardrails(s, GuardrailsConfig, GuardrailsStrategy):
    """Guardrails dynamic spending strategy calculator."""
    st.subheader("🛡️ Guardrails Strategy")
    c1, c2 = st.columns(2)

    with c1:
        st.markdown("**How Guardrails Work:**")
        st.markdown("- Floor: Min spending (80%)")
        st.markdown("- Ceiling: Max spending (120%)")
        st.markdown("- Auto-adjust based on market")
        port = st.number_input("Current Portfolio $", value=int(s.total_balance), step=10000, key="guardrails_port")
        ret = st.slider("Recent Return %", -50.0, 50.0, 0.0, 1.0, key="guardrails_ret")

    with c2:
        if st.button("Calculate Spending", key="guardrails_calc"):
            try:
                cfg = GuardrailsConfig()
                gr = GuardrailsStrategy(
                    initial_portfolio=s.total_balance,
                    base_spending=s.annual_expenses,
                    config=cfg,
                )
                result = gr.calculate_withdrawal(port, ret / 100)
                withdrawal_amount, action = result
                monthly = withdrawal_amount / 12

                st.metric("Recommended Spending", f"${withdrawal_amount:,.0f}/yr")
                st.metric("Monthly", f"${monthly:,.0f}")

                if action:
                    st.warning(f"⚠️ {action.reason}")
                else:
                    st.success("✅ No adjustment needed")
            except Exception as e:
                st.error(f"❌ {e}")
