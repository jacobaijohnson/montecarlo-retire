"""Parallel multi-scenario comparison UI.

Wires the existing ParallelSimulator (ProcessPoolExecutor) into a
Streamlit interface that lets users select multiple saved scenarios,
run them all simultaneously, and view a side-by-side comparison.
"""

from __future__ import annotations

from typing import Any, Optional

import streamlit as st


def render_parallel_comparison(
    scenario: Any = None,  # noqa: ARG001 — standard render_* interface
    result: Optional[Any] = None,  # noqa: ARG001 — standard render_* interface
) -> None:
    """Render the multi-scenario parallel comparison UI."""
    from retire.engine.parallel import compare_scenarios
    from retire.models.scenario import Scenario

    st.header("⚡ Scenario Comparison")
    st.markdown("""
    Run **multiple scenarios in parallel** and compare results side-by-side.
    Select scenarios from your saved library, then click Run.
    """)

    db: dict[str, Any] = st.session_state.get("db", {})
    scenario_keys = [k for k in db.keys() if not k.endswith("_equity")]

    if len(scenario_keys) < 2:
        st.info("📝 Save at least 2 scenarios to use the comparison tool.")
        return

    names = {k: db[k].get("name", k) for k in scenario_keys}

    # Scenario selection
    selected_ids = st.multiselect(
        "Select scenarios to compare",
        scenario_keys,
        default=scenario_keys[:2],
        format_func=lambda k: names.get(k, k),
        max_selections=6,
    )

    if len(selected_ids) < 2:
        st.warning("⚠️ Select at least 2 scenarios to compare.")
        return

    col1, col2 = st.columns(2)
    num_sims = col1.select_slider(
        "Simulations per scenario",
        options=[100, 500, 1000, 2500, 5000],
        value=1000,
    )
    use_parallel = col2.checkbox("Use parallel execution", True,
                                  help="Run scenarios on multiple CPU cores")

    if st.button("🚀 Run Comparison", type="primary"):
        scenarios = []
        for sid in selected_ids:
            try:
                scenarios.append(Scenario(**db[sid]))
            except Exception as e:
                st.error(f"❌ Failed to load '{names.get(sid, sid)}': {e}")
                return

        progress_bar = st.progress(0, text="Starting simulations...")
        status_text = st.empty()

        def on_progress(completed: int, total: int, name: str) -> None:
            pct = completed / total
            progress_bar.progress(pct, text=f"Completed {completed}/{total}: {name}")
            status_text.caption(f"⏱️ Running scenario: {name}")

        try:
            comparison = compare_scenarios(
                scenarios,
                num_simulations=num_sims,
                parallel=use_parallel,
            )
            progress_bar.progress(1.0, text="✅ All simulations complete!")
            status_text.empty()

            st.session_state["parallel_comparison"] = comparison
            st.session_state["parallel_scenario_names"] = {
                sid: names.get(sid, sid) for sid in selected_ids
            }
        except Exception as e:
            st.error(f"❌ Comparison failed: {e}")
            return

    # Display results
    comparison = st.session_state.get("parallel_comparison")
    scenario_names = st.session_state.get("parallel_scenario_names", {})

    if not comparison:
        return

    st.divider()
    _render_comparison_table(comparison, scenario_names)
    _render_comparison_charts(comparison, scenario_names)


def _render_comparison_table(comparison: dict, names: dict) -> None:
    """Side-by-side metrics table."""
    import pandas as pd

    st.subheader("📊 Side-by-Side Results")

    rows = []
    for sid, result in comparison.items():
        name = names.get(sid, sid)
        rows.append({
            "Scenario": name,
            "Success Rate": f"{result.success_rate*100:.1f}%",
            "Median Balance": f"${result.balance_p50[-1]:,.0f}" if result.balance_p50 else "N/A",
            "10th %ile": f"${result.balance_p10[-1]:,.0f}" if result.balance_p10 else "N/A",
            "90th %ile": f"${result.balance_p90[-1]:,.0f}" if result.balance_p90 else "N/A",
            "Median Yrs Funded": f"{result.years_funded_median:.1f}" if hasattr(result, 'years_funded_median') else "—",
        })

    df = pd.DataFrame(rows)
    st.dataframe(df, width="stretch", hide_index=True)


def _render_comparison_charts(comparison: dict, names: dict) -> None:
    """Overlay chart of portfolio trajectories."""
    import plotly.graph_objects as go

    st.subheader("📈 Portfolio Trajectory Comparison")

    fig = go.Figure()
    colors = [
        "rgb(59, 130, 246)",
        "rgb(34, 197, 94)",
        "rgb(239, 68, 68)",
        "rgb(168, 85, 247)",
        "rgb(234, 179, 8)",
        "rgb(14, 165, 233)",
    ]

    for i, (sid, result) in enumerate(comparison.items()):
        name = names.get(sid, sid)
        color = colors[i % len(colors)]

        if result.balance_p50:
            years = list(range(len(result.balance_p50)))
            fig.add_trace(go.Scatter(
                x=years, y=result.balance_p50,
                mode="lines", name=f"{name} (P50)",
                line=dict(color=color, width=2),
            ))

            if result.balance_p10 and result.balance_p90:
                fig.add_trace(go.Scatter(
                    x=years + years[::-1],
                    y=list(result.balance_p90) + list(result.balance_p10)[::-1],
                    fill="toself",
                    fillcolor=color.replace("rgb", "rgba").replace(")", ", 0.08)"),
                    line=dict(color="rgba(0,0,0,0)"),
                    name=f"{name} (P10-P90)",
                    showlegend=False,
                ))

    fig.update_layout(
        title="Median Portfolio Balance with P10-P90 Band",
        xaxis_title="Years in Retirement",
        yaxis_title="Portfolio Value ($)",
        height=500,
        showlegend=True,
    )
    st.plotly_chart(fig, width="stretch")

    # Success rate bar chart
    st.subheader("🎯 Success Rate Comparison")
    fig_bar = go.Figure()
    scenario_names_list = [names.get(sid, sid) for sid in comparison]
    success_rates = [comparison[sid].success_rate * 100 for sid in comparison]
    bar_colors = [colors[i % len(colors)] for i in range(len(comparison))]

    fig_bar.add_trace(go.Bar(
        x=scenario_names_list, y=success_rates,
        marker_color=bar_colors,
        text=[f"{r:.1f}%" for r in success_rates],
        textposition="auto",
    ))

    fig_bar.update_layout(
        yaxis_title="Success Rate (%)",
        yaxis=dict(range=[0, 105]),
        height=350,
        showlegend=False,
    )
    st.plotly_chart(fig_bar, width="stretch")


# Same-Scenario Run Comparison (Nested Sampling / Different Sim Counts)

def render_run_comparison(
    scenario: Any = None,
) -> None:
    """Render comparison of multiple runs for the same scenario.

    This allows comparing:
    - Different simulation counts (e.g., 10M vs 5M vs 2M)
    - Different timestamps (re-runs over time)
    """
    from datetime import datetime
    from retire.models.simulation import SimulationResult
    from utils.persistence import get_all_cached_runs, get_cached_simulation_by_key
    import plotly.graph_objects as go
    import pandas as pd

    s = scenario if scenario is not None else st.session_state.get("scenario")
    if not s:
        st.info("👈 Create or load a scenario first.")
        return

    st.header("📊 Compare Simulation Runs")
    st.markdown("""
    Compare **multiple runs** of the same scenario to see how results vary by:
    - **Simulation count** (10M vs 5M vs 2M — nested sampling)
    - **Different timestamps** (track changes over time)
    """)

    # Get all cached runs for this scenario
    scenario_data = s.model_dump()
    cached_runs = get_all_cached_runs(s.id, scenario_data)

    if not cached_runs or len(cached_runs) < 1:
        st.info("📝 No cached simulation runs found. Run a simulation first!")
        return

    if len(cached_runs) < 2:
        st.info("📝 Only 1 cached run found. Run more simulations (different sizes) to compare!")

    # Build selection options
    run_options = []
    for run in cached_runs:
        n_sims = run['num_simulations']
        ts = run['timestamp']
        try:
            dt = datetime.fromisoformat(ts)
            time_str = dt.strftime("%b %d, %I:%M %p")
        except Exception:
            time_str = ts[:16] if ts else "unknown"

        label = f"{n_sims:,} sims — {time_str}"
        run_options.append({
            'label': label,
            'cache_key': run['cache_key'],
            'num_sims': n_sims,
            'timestamp': ts,
        })

    # Multi-select for runs to compare
    st.subheader("🗂️ Select Runs to Compare")

    selected_indices = st.multiselect(
        "Choose 2-6 runs",
        range(len(run_options)),
        default=list(range(min(3, len(run_options)))),  # Default first 3
        format_func=lambda i: run_options[i]['label'],
        max_selections=6,
    )

    if len(selected_indices) < 2:
        st.warning("⚠️ Select at least 2 runs to compare.")
        return

    # Load selected runs
    selected_runs = [run_options[i] for i in selected_indices]
    results = {}

    with st.spinner("Loading cached results..."):
        for run in selected_runs:
            cached_data = get_cached_simulation_by_key(run['cache_key'])
            if cached_data:
                results[run['cache_key']] = {
                    'result': SimulationResult(**cached_data),
                    'label': run['label'],
                    'num_sims': run['num_sims'],
                    'timestamp': run['timestamp'],
                }

    if len(results) < 2:
        st.error("❌ Could not load enough cached runs.")
        return

    st.divider()

    # Comparison table
    st.subheader("📊 Side-by-Side Metrics")

    rows = []
    for key, data in results.items():
        r = data['result']
        rows.append({
            "Run": data['label'],
            "Simulations": f"{data['num_sims']:,}",
            "Success Rate": f"{r.success_rate*100:.2f}%",
            "Final Median": f"${r.balance_p50[-1]:,.0f}" if r.balance_p50 else "N/A",
            "Final P5": f"${r.balance_p5[-1]:,.0f}" if r.balance_p5 else "N/A",
            "Final P95": f"${r.balance_p95[-1]:,.0f}" if r.balance_p95 else "N/A",
        })

    df = pd.DataFrame(rows)
    st.dataframe(df, hide_index=True, width="stretch")

    # Statistical convergence analysis
    if len(results) >= 2:
        st.subheader("📈 Convergence Analysis")

        # Sort by num_sims to see convergence
        sorted_results = sorted(results.values(), key=lambda x: x['num_sims'])
        sim_counts = [r['num_sims'] for r in sorted_results]
        success_rates = [r['result'].success_rate * 100 for r in sorted_results]

        # Check convergence (how much do results change as sims increase)
        if len(success_rates) >= 2:
            max_diff = max(success_rates) - min(success_rates)
            if max_diff < 0.5:
                st.success(f"✅ **Excellent convergence!** Success rates vary by only {max_diff:.2f}%")
            elif max_diff < 1.0:
                st.info(f"📊 **Good convergence.** Success rates vary by {max_diff:.2f}%")
            else:
                st.warning(f"⚠️ **Results vary by {max_diff:.2f}%** — consider running more simulations for stability")

    # Portfolio trajectory comparison chart
    st.subheader("📈 Portfolio Trajectories")

    fig = go.Figure()
    colors = [
        "rgb(59, 130, 246)",
        "rgb(34, 197, 94)",
        "rgb(239, 68, 68)",
        "rgb(168, 85, 247)",
        "rgb(234, 179, 8)",
        "rgb(14, 165, 233)",
    ]

    for i, (key, data) in enumerate(results.items()):
        r = data['result']
        label = f"{data['num_sims']:,} sims"
        color = colors[i % len(colors)]

        if r.balance_p50:
            years = list(range(len(r.balance_p50)))
            fig.add_trace(go.Scatter(
                x=years, y=r.balance_p50,
                mode="lines", name=f"{label} (P50)",
                line=dict(color=color, width=2),
            ))

            # Add confidence band
            if r.balance_p25 and r.balance_p75:
                fig.add_trace(go.Scatter(
                    x=years + years[::-1],
                    y=list(r.balance_p75) + list(r.balance_p25)[::-1],
                    fill="toself",
                    fillcolor=color.replace("rgb", "rgba").replace(")", ", 0.1)"),
                    line=dict(color="rgba(0,0,0,0)"),
                    name=f"{label} (P25-P75)",
                    showlegend=False,
                ))

    fig.update_layout(
        title="Portfolio Balance by Simulation Count",
        xaxis_title="Years",
        yaxis_title="Portfolio Value ($)",
        height=500,
        showlegend=True,
    )
    st.plotly_chart(fig, width="stretch")

    # Success rate bar chart
    st.subheader("🎯 Success Rate by Run")

    fig_bar = go.Figure()
    labels = [f"{data['num_sims']:,}" for data in results.values()]
    rates = [data['result'].success_rate * 100 for data in results.values()]
    bar_colors = [colors[i % len(colors)] for i in range(len(results))]

    fig_bar.add_trace(go.Bar(
        x=labels, y=rates,
        marker_color=bar_colors,
        text=[f"{r:.2f}%" for r in rates],
        textposition="auto",
    ))

    fig_bar.update_layout(
        xaxis_title="Simulation Count",
        yaxis_title="Success Rate (%)",
        yaxis=dict(range=[0, 105]),
        height=350,
        showlegend=False,
    )
    st.plotly_chart(fig_bar, width="stretch")
