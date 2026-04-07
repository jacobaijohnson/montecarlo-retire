"""Simulation execution with background jobs and results display.

Extracted from streamlit_app.py tab_simulation(). Handles:
- Model selection (7 return models: log-normal through filtered-historical)
- Background simulation execution with progress tracking
- Job cancellation with confirmation
- Cache loading & persistence
- Projection chart rendering with inflation adjustment
- Sensitivity analysis (tornado chart)
- Method reference guide when no results exist
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

import streamlit as st

from ui_pages.help_tooltips import (
    show_help_expander,
    show_contextual_help,
    TOOLTIPS,
)


# Simulation count options for the slider
SIMULATION_OPTIONS = [50_000, 100_000, 250_000, 500_000, 1_000_000, 2_000_000, 5_000_000, 10_000_000]


def render_simulation(
    scenario: Any = None,
    show_real_dollars: bool = False,
) -> None:
    """Render the full simulation tab with settings, execution, and results.

    This is the complete extraction of tab_simulation() from streamlit_app.py.
    Reads/writes st.session_state for scenario, result, sensitivity, and
    background job management.

    Args:
        scenario: Current Scenario object (falls back to session_state)
        show_real_dollars: Whether to inflation-adjust values
    """
    from utils.background_simulation import (
        start_simulation as start_background_simulation,
        get_job_progress,
        get_job_result,
        cancel_job,
        get_active_job_for_scenario,
        cleanup_old_jobs,
    )
    from utils.persistence import save_cached_simulation
    from ui.components.charts import create_projection_chart, create_tornado_chart

    s = scenario if scenario is not None else st.session_state.get("scenario")
    if not s:
        st.info("👈 Create or load a scenario to get started!")
        return

    show_real = show_real_dollars or st.session_state.get('show_real_dollars', False)

    st.header("🎲 Monte Carlo Simulation")

    # Contextual help
    show_contextual_help("simulation")

    # Quick start guidance
    if not st.session_state.result:
        st.info("""
        💡 **Monte Carlo simulation runs thousands of scenarios to test your retirement plan.**

        - **Higher simulation count** = more accurate results (but slower)
        - **Success rate** = % of scenarios where you don't run out of money
        - **Safe Withdrawal Rate** = maximum % you can withdraw with 90% confidence

        👉 Click **Run Simulation** below to see your results!
        """)

    c1, c2 = st.columns([1, 2])

    with c1:
        num_sims, dynamics, use_evt, use_historical, run_sens = _render_settings(s)
        _render_job_controls(
            s, num_sims, dynamics, use_evt, use_historical, run_sens,
            start_background_simulation, get_job_progress, get_job_result,
            cancel_job, get_active_job_for_scenario, cleanup_old_jobs,
            save_cached_simulation,
        )

    with c2:
        _render_results_panel(s, show_real, create_projection_chart)

    # Sensitivity tornado
    sens = st.session_state.sensitivity
    if sens:
        st.divider()
        st.subheader("🌪️ Sensitivity Analysis")
        tornado = sens.get('tornado_data', {})
        if tornado:
            r = st.session_state.result
            fig = create_tornado_chart(
                variables=tornado.get('variables', []),
                low_impacts=tornado.get('low_impacts', []),
                high_impacts=tornado.get('high_impacts', []),
                base_success_rate=r.success_rate if r else 0.5,
            )
            st.plotly_chart(fig, width="stretch")


# Settings column

def _render_settings(s):
    """Render model selection & configuration. Returns (num_sims, dynamics, use_evt, use_historical, run_sens)."""
    st.subheader("⚙️ Settings")

    num_sims = st.select_slider(
        "Simulations", SIMULATION_OPTIONS,
        1_000_000, format_func=lambda x: f"{x:,}",
    )

    # Memory estimate for selected simulation count with transparency
    from retire.engine.memory_guardrails import estimate_simulation_memory, check_memory_budget, get_available_memory
    n_years = s.primary.life_expectancy - s.primary.current_age + 1
    est = estimate_simulation_memory(num_sims, n_years, 1)

    # Show memory breakdown for transparency
    available = get_available_memory()
    available_gb = available / (1024**3)
    needed_gb = est.total_gb
    headroom = available_gb - needed_gb
    st.caption(
        f"Memory: {needed_gb:.1f} GB needed, "
        f"{available_gb:.1f} GB available "
        f"({headroom:+.1f} GB headroom)"
    )

    ok, msg, max_safe = check_memory_budget(num_sims, n_years, 1)
    if not ok:
        st.warning(f"⚠️ {msg}. Maximum safe: {max_safe:,} simulations.")

    # Unified Return Model Selection
    st.markdown("##### 📊 Return Model")

    model_options = {
        "log_normal": ("📈 Log-Normal (Industry Standard)", "simple",
            "Classic retirement planning model. Returns follow log-normal distribution. Fast, well-understood baseline."),
        "historical": ("📜 Historical Bootstrap (Real Data)", "simple",
            "Uses actual S&P 500 returns from 1928-2023. See how your plan performs against real market history."),
        "mixture": ("🎯 Mixture Distribution (Recommended)", "gen3",
            "90% Normal + 10% Student-t for realistic fat tails. Includes automatic variance reduction (~50%) via antithetic variates + Sobol."),
        "jump_diffusion": ("💥 Jump Diffusion (Crash Modeling)", "gen3",
            "Merton model with Poisson-driven sudden price gaps. Models overnight crashes, flash crashes, market discontinuities."),
        "stochastic_vol": ("🌊 Stochastic Volatility (Heston)", "gen3",
            "Mean-reverting volatility that changes over time. Captures leverage effect (volatility rises when prices fall)."),
        "regime_switching": ("🔄 Regime Switching (Market Cycles)", "gen3",
            "Bull/Bear/Crisis market states with Markov transitions. Different return distributions per regime."),
        "filtered_historical": ("📊 Filtered Historical (FHS)", "gen3",
            "GARCH volatility filtering + bootstrap. Respects current volatility conditions while using empirical returns."),
    }

    simple_models = [k for k, v in model_options.items() if v[1] == "simple"]
    gen3_models = [k for k, v in model_options.items() if v[1] == "gen3"]
    all_models = gen3_models + simple_models

    selected_model = st.selectbox(
        "Select Model", all_models, index=0,
        format_func=lambda x: model_options[x][0],
        help="Choose how market returns are simulated",
    )

    model_info = model_options[selected_model]
    is_gen3 = model_info[1] == "gen3"

    if is_gen3:
        st.success(f"🚀 **Gen3 Model**: {model_info[2]}")
    else:
        st.info(f"**Simple Model**: {model_info[2]}")

    # EVT option
    use_evt = False
    if is_gen3 and selected_model != "filtered_historical":
        use_evt = st.checkbox(
            "🦢 Add Extreme Value Theory (EVT)", value=False,
            help="Model Black Swan events using Generalized Pareto Distribution for extreme tails beyond historical experience",
        )
        if use_evt:
            st.caption("EVT models rare catastrophic events using GPD tail modeling.")

    dynamics_map = {
        "log_normal": "none",
        "historical": "none",
        "mixture": "mixture",
        "jump_diffusion": "jump_diffusion",
        "stochastic_vol": "stochastic_vol",
        "regime_switching": "regime_switching",
        "filtered_historical": "filtered_historical",
    }
    dynamics = dynamics_map[selected_model]
    use_historical = selected_model == "historical"

    run_sens = st.checkbox("📊 Sensitivity Analysis", help="Adds ~30s - shows which factors matter most")

    # Cache controls
    from utils.persistence import get_cache_stats, clear_all_cache

    stats = get_cache_stats()
    if stats["total_runs"] > 0:
        st.caption(f"Cache: {stats['total_runs']} runs, {stats['total_mb']:.1f} MB")
        if st.button("Clear Cache"):
            clear_all_cache()
            st.success("Cache cleared.")
            st.rerun()

    return num_sims, dynamics, use_evt, use_historical, run_sens


# Background job controls

def _render_job_controls(
    s, num_sims, dynamics, use_evt, use_historical, run_sens,
    start_background_simulation, get_job_progress, get_job_result,
    cancel_job, get_active_job_for_scenario, cleanup_old_jobs,
    save_cached_simulation,
):
    """Render the background-job progress, cancel, and run controls."""
    current_job_id = st.session_state.get('background_job_id')
    job_progress = get_job_progress(current_job_id) if current_job_id else None

    # Check for orphaned running jobs for this scenario
    if not job_progress or job_progress.get('is_complete'):
        existing_job = get_active_job_for_scenario(s.id)
        if existing_job:
            current_job_id = existing_job
            st.session_state.background_job_id = existing_job
            job_progress = get_job_progress(existing_job)

    if job_progress and not job_progress.get('is_complete'):
        _render_running_job(job_progress, current_job_id, cancel_job)

    elif job_progress and job_progress.get('is_complete'):
        _render_completed_job(
            s, job_progress, current_job_id, num_sims, run_sens,
            get_job_result, start_background_simulation, cleanup_old_jobs,
            save_cached_simulation,
        )

    else:
        # No simulation running — show Run button
        if st.button("🚀 Run Simulation", type="primary", width="stretch"):
            job_id = start_background_simulation(
                scenario_dict=s.model_dump(),
                num_simulations=num_sims,
                random_seed=42,
                run_sensitivity=run_sens,
                dynamics_model=dynamics,
                use_evt=use_evt,
                use_historical=use_historical,
            )
            st.session_state.background_job_id = job_id
            st.rerun()


def _render_running_job(job_progress, current_job_id, cancel_job):
    """Render progress bar and cancel controls for a running simulation."""
    from streamlit_autorefresh import st_autorefresh

    # Auto-refresh every 5 seconds while simulation is running
    # This only refreshes the Streamlit app, not a full browser reload
    # so session state is preserved
    st_autorefresh(interval=5000, limit=None, key="simulation_autorefresh")

    elapsed = job_progress.get('elapsed_seconds', 0)

    # Main progress bar
    percent = job_progress.get('percent', 0)
    phase = job_progress.get('phase', 'initializing')
    message = job_progress.get('message', 'Running...')

    st.progress(
        max(1, min(99, int(percent))),
        text=f"🔧 {message}",
    )

    eta = job_progress.get('eta_seconds')
    n_sims = job_progress.get('num_simulations', 0)

    # Chunk progress for large simulations
    chunk_current = job_progress.get('chunk_current', 0)
    chunk_total = job_progress.get('chunk_total', 1)

    if chunk_total > 1:
        # Show chunk progress bar
        chunk_pct = (chunk_current / chunk_total) if chunk_total > 0 else 0
        st.progress(chunk_pct, text=f"📦 Chunk {chunk_current}/{chunk_total}")
        chunk_str = f"Chunk {chunk_current}/{chunk_total} • "
    elif n_sims > 1_000_000:
        n_chunks = (n_sims + 499_999) // 500_000
        chunk_num = max(1, int((percent / 80) * n_chunks) + 1)
        chunk_str = f"Chunk {min(chunk_num, n_chunks)}/{n_chunks} • "
    else:
        chunk_str = ""

    # Show phase-specific info
    if phase == "aggregating":
        st.caption("📊 Aggregating results from parallel chunks...")
    elif phase == "sensitivity":
        st.caption("🌪️ Running sensitivity analysis...")

    eta_str = ""
    if eta and eta > 0:
        eta_str = f" • ETA: {eta:.0f}s" if eta < 120 else f" • ETA: {eta/60:.1f}m"

    st.caption(f"{chunk_str}Elapsed: {elapsed:.1f}s{eta_str} • {n_sims:,} simulations")

    # Cancel with confirmation
    if st.session_state.get('confirm_cancel_sim'):
        st.warning("⚠️ **Are you sure you want to cancel?** This simulation cannot be resumed.")
        col_yes, col_no = st.columns(2)
        with col_yes:
            if st.button("✅ Yes, Cancel", type="primary", width="stretch"):
                cancel_job(current_job_id)
                st.session_state.pop('background_job_id', None)
                st.session_state.pop('confirm_cancel_sim', None)
                st.warning("🛑 Simulation cancelled")
                st.rerun()
        with col_no:
            if st.button("↩️ No, Continue", type="secondary", width="stretch"):
                st.session_state.pop('confirm_cancel_sim', None)
                st.rerun()
    else:
        # Show status info and controls
        st.info(f"🔄 **Simulation running** — {elapsed:.0f}s elapsed (auto-updates every 5s)")

        if st.button("✖️ Cancel Simulation", type="secondary"):
            st.session_state.confirm_cancel_sim = True
            st.rerun()


def _render_completed_job(
    s, job_progress, current_job_id, num_sims, run_sens,
    get_job_result, start_background_simulation, cleanup_old_jobs,
    save_cached_simulation,
):
    """Handle a completed (success/fail/cancel) background job."""
    if job_progress.get('status') == 'completed':
        job_result = get_job_result(current_job_id)
        if job_result:
            from retire.models.simulation import SimulationResult
            result = SimulationResult(**job_result['simulation_result'])

            st.session_state.result = result
            st.session_state.result_from_cache = False
            st.session_state.result_num_sims = job_progress.get('num_simulations', 0)
            st.session_state.result_timestamp = job_result.get('run_timestamp', datetime.now().isoformat())

            elapsed = job_progress.get('elapsed_seconds', 0)
            n_sims = job_progress.get('num_simulations', 1)
            st.success(
                f"✅ {result.success_rate*100:.1f}% success in {elapsed:.1f}s "
                f"({n_sims/max(1,elapsed):,.0f} sims/sec)"
            )

    elif job_progress.get('status') == 'failed':
        st.error(f"❌ Simulation failed: {job_progress.get('error', 'Unknown error')}")

    elif job_progress.get('status') == 'cancelled':
        st.warning("🛑 Simulation was cancelled")

    st.session_state.pop('background_job_id', None)
    cleanup_old_jobs(300)

    if st.session_state.get('result'):
        st.rerun()

    if st.button("🚀 Run New Simulation", type="primary", width="stretch"):
        job_id = start_background_simulation(
            scenario_dict=s.model_dump(),
            num_simulations=num_sims,
            random_seed=42,
            run_sensitivity=run_sens,
        )
        st.session_state.background_job_id = job_id
        st.rerun()


# Results panel

def _render_results_panel(s, show_real, create_projection_chart):
    """Render the right-column results chart or method reference."""
    from utils.persistence import get_all_cached_runs, get_cached_simulation_by_key

    r = st.session_state.result

    # Show cached runs selector if we have runs
    scenario_data = s.model_dump()
    cached_runs = get_all_cached_runs(s.id, scenario_data)

    if cached_runs and len(cached_runs) > 0:
        st.subheader("📈 Portfolio Projection")

        # Build dropdown options
        run_options = []
        run_keys = []
        for run in cached_runs:
            n_sims = run['num_simulations']
            ts = run['timestamp']
            try:
                dt = datetime.fromisoformat(ts)
                time_str = dt.strftime("%b %d, %I:%M %p")
            except Exception:
                time_str = ts[:16] if ts else "unknown"

            label = f"{n_sims:,} sims — {time_str}"
            run_options.append(label)
            run_keys.append(run['cache_key'])

        # Add "Current (unsaved)" option if we have a non-cached result
        current_result = st.session_state.result
        if current_result and not st.session_state.get('result_from_cache'):
            current_sims = st.session_state.get('result_num_sims', 0)
            current_ts = st.session_state.get('result_timestamp', '')
            try:
                dt = datetime.fromisoformat(current_ts)
                time_str = dt.strftime("%b %d, %I:%M %p")
            except Exception:
                time_str = "just now"
            run_options.insert(0, f"🆕 Current: {current_sims:,} sims — {time_str}")
            run_keys.insert(0, "__current__")

        # Selector for cached runs
        if len(run_options) > 1:
            col1, col2 = st.columns([3, 1])
            with col1:
                selected_idx = st.selectbox(
                    "📦 Select Cached Run",
                    range(len(run_options)),
                    format_func=lambda i: run_options[i],
                    key="cached_run_selector",
                    help="Choose a previous simulation run to display",
                )
            with col2:
                st.markdown("")  # Spacer
                st.caption(f"{len(cached_runs)} runs cached")

            # Load selected run if changed
            selected_key = run_keys[selected_idx]
            if selected_key != "__current__" and selected_key != st.session_state.get('_loaded_cache_key'):
                cached_result = get_cached_simulation_by_key(selected_key)
                if cached_result:
                    from retire.models.simulation import SimulationResult
                    r = SimulationResult(**cached_result)
                    st.session_state.result = r
                    st.session_state.result_from_cache = True
                    st.session_state.result_num_sims = cached_runs[selected_idx - (1 if run_keys[0] == "__current__" else 0)]['num_simulations']
                    st.session_state.result_timestamp = cached_runs[selected_idx - (1 if run_keys[0] == "__current__" else 0)]['timestamp']
                    st.session_state._loaded_cache_key = selected_key
            elif selected_key == "__current__":
                st.session_state._loaded_cache_key = "__current__"

        # Cache status info
        if st.session_state.get('result_from_cache'):
            cached_sims = st.session_state.get('result_num_sims', 0)
            cached_time = st.session_state.get('result_timestamp', '')
            if cached_time:
                try:
                    dt = datetime.fromisoformat(cached_time)
                    time_str = dt.strftime("%b %d, %I:%M %p")
                except Exception:
                    time_str = cached_time[:16]
            else:
                time_str = "unknown"
            st.info(f"📦 **Loaded from cache** ({cached_sims:,} sims from {time_str})")

        # Per-run delete buttons
        _render_cached_run_delete_buttons(cached_runs)

        dollar_type = "Today's $" if show_real else "Future $"
        st.caption(f"💵 Showing values in {dollar_type}")

        if r:
            fig = create_projection_chart(
                years=r.years,
                balance_p5=r.balance_p5,
                balance_p25=r.balance_p25,
                balance_p50=r.balance_p50,
                balance_p75=r.balance_p75,
                balance_p95=r.balance_p95,
                current_age=s.primary.current_age,
                retirement_age=s.primary.retirement_age,
                show_real=show_real,
                inflation_rate=s.inflation_rate,
            )
            st.plotly_chart(fig, width="stretch")
        else:
            # Try to auto-load the best cached run into session state
            from retire.models.simulation import SimulationResult as _SR
            best_run = cached_runs[0]  # sorted by num_sims DESC
            cached_result = get_cached_simulation_by_key(best_run['cache_key'])
            if cached_result:
                try:
                    r = _SR(**cached_result)
                    st.session_state.result = r
                    st.session_state.result_from_cache = True
                    st.session_state.result_num_sims = best_run['num_simulations']
                    st.session_state.result_timestamp = best_run['timestamp']
                    st.rerun()
                except Exception:
                    st.warning("⚠️ Cached run exists but could not be loaded. Run a new simulation.")
            else:
                st.warning("⚠️ Cache metadata exists but result data is missing. Run a new simulation.")
    elif r:
        # Have result but no cached runs (e.g., first run)
        st.subheader("📈 Portfolio Projection")

        dollar_type = "Today's $" if show_real else "Future $"
        st.caption(f"💵 Showing values in {dollar_type}")

        fig = create_projection_chart(
            years=r.years,
            balance_p5=r.balance_p5,
            balance_p25=r.balance_p25,
            balance_p50=r.balance_p50,
            balance_p75=r.balance_p75,
            balance_p95=r.balance_p95,
            current_age=s.primary.current_age,
            retirement_age=s.primary.retirement_age,
            show_real=show_real,
            inflation_rate=s.inflation_rate,
        )
        st.plotly_chart(fig, width="stretch")
    else:
        _render_method_reference()


def _render_method_reference():
    """Render the model reference guide when no results exist."""
    st.subheader("📚 Method Reference Guide")

    st.markdown("### 📊 Return Models")
    st.markdown("""
**Choose the model that best fits your planning needs:**

#### 🟢 Simple Models (Fast & Familiar)

| Model | Description | Best For |
|-------|-------------|----------|
| **📈 Log-Normal** | Industry standard. Returns follow log-normal distribution (can't go below -100%). | Standard retirement planning, comparing with other tools |
| **📜 Historical Bootstrap** | Uses actual S&P 500 returns from 1928-2023. Shows real crashes and recoveries. | Seeing how your plan performs against real market history |

#### 🔵 Advanced Models (Gen3 - Research-Grade)

| Model | Description | Best For |
|-------|-------------|----------|
| **🎯 Mixture Distribution** | 90% Normal + 10% Student-t for realistic fat tails. Auto-applies variance reduction. | **Recommended** - Best balance of realism and efficiency |
| **💥 Jump Diffusion** | Merton model with Poisson-driven sudden price gaps. | Modeling sudden crashes, overnight gaps, flash crashes |
| **📈 Stochastic Volatility** | Heston model with mean-reverting volatility. | Capturing volatility clustering and leverage effect |
| **🔄 Regime Switching** | Bull/Bear/Crisis market states with Markov transitions. | Modeling market cycles with different return distributions |
| **📜 Filtered Historical** | GARCH volatility filtering + bootstrap. | Respecting current volatility while using empirical data |

**🦢 Extreme Value Theory (EVT)**: Optional add-on for Gen3 models. Models "Black Swan" events beyond historical experience using Generalized Pareto Distribution.
""")

    st.markdown("### ⚡ Gen3 Automatic Optimizations")
    st.markdown("""
When you select a Gen3 model, these optimizations are applied **automatically**:

| Optimization | Benefit | Applied To |
|--------------|---------|------------|
| **Scrambled Sobol Sequences** | Better coverage, faster convergence | All Gen3 models |
| **Antithetic Variates** | ~50% variance reduction | Mixture only (symmetric distribution) |
| **Brownian Bridge** | Optimal dimension assignment for QMC | GBM, Mixture |

*You don't need to configure these - they're built into the Gen3 models!*
""")

    st.markdown("### 💡 Recommendations")
    st.info("""
**Just starting?** → **Log-Normal** (industry standard baseline)

**Want historical realism?** → **Historical Bootstrap** (actual market data)

**Want modern best practices?** → **🎯 Mixture Distribution** (recommended)
- Includes realistic fat tails (captures crash scenarios)
- Automatic 50% variance reduction
- Fast Sobol sampling built-in

**Stress testing extreme scenarios?** → **Jump Diffusion** + **EVT**
- Models sudden crashes like 2008, 2020
- EVT adds Black Swan events beyond history

**Modeling current market conditions?** → **Filtered Historical (FHS)**
- Uses your expected volatility state
- Bootstrap from empirical returns
""")


def _render_cached_run_delete_buttons(cached_runs: list[dict]) -> None:
    """Render per-run delete buttons (❌) with confirmation for each cached run.

    Each run shows a compact line with sim count, timestamp, and a red X button.
    Clicking the X toggles a confirm/cancel pair before actually deleting.
    Also provides a "Merge Runs" button when 2+ runs exist.
    """
    from utils.persistence import (
        load_simulation_results,
        save_simulation_results,
        aggregate_simulation_results,
    )

    if not cached_runs:
        return

    # Show merge result/error OUTSIDE the expander so it survives reruns
    if st.session_state.get('_merge_success_msg'):
        st.success(st.session_state.pop('_merge_success_msg'))
    if st.session_state.get('_merge_error_msg'):
        st.error(st.session_state.pop('_merge_error_msg'))

    # Merge Runs button OUTSIDE the expander (only when 2+ runs exist)
    if len(cached_runs) >= 2:
        total_sims = sum(r['num_simulations'] for r in cached_runs)
        capped = min(total_sims, 50_000_000)
        label = f"🔗 Merge {len(cached_runs)} runs ({capped:,} sims)"
        if total_sims > 50_000_000:
            label += " (capped at 50M)"

        if st.button(label, help="Combine all runs into aggregated statistics"):
            try:
                scenario = st.session_state.get("scenario")
                if scenario:
                    scenario_data = scenario.model_dump()
                    merged = aggregate_simulation_results(scenario.id, scenario_data)
                    if merged:
                        from retire.models.simulation import SimulationResult
                        from utils.persistence import clear_all_cached_runs, save_cached_simulation

                        merged_total = merged['num_simulations']

                        # 1. Clear ALL cached runs for this scenario
                        clear_all_cached_runs(scenario.id)

                        # 2. Save just the merged result as a single cache entry
                        save_cached_simulation(scenario.id, scenario_data, merged, merged_total)

                        # 3. Update session state so charts refresh
                        result = SimulationResult(**merged)
                        st.session_state.result = result
                        st.session_state.result_from_cache = True
                        st.session_state.result_num_sims = merged_total
                        st.session_state.result_timestamp = datetime.now().isoformat()
                        st.session_state.pop('_loaded_cache_key', None)

                        st.session_state._merge_success_msg = (
                            f"✅ Merged {len(cached_runs)} runs → {merged_total:,} effective simulations"
                        )

                        # 4. Clear Streamlit function caches to bust stale chart data
                        st.cache_data.clear()

                        # 5. Rerun AFTER all state is set
                        st.rerun()
                    else:
                        st.session_state._merge_error_msg = "Could not merge — need at least 2 runs with matching parameters."
                        st.rerun()
                else:
                    st.session_state._merge_error_msg = "No active scenario found."
                    st.rerun()
            except Exception as e:
                st.session_state._merge_error_msg = f"Merge failed: {e}"
                st.rerun()

    with st.expander(f"🗑️ Manage Cached Runs ({len(cached_runs)})", expanded=False):
        # Info and time-span warning inside the expander
        if len(cached_runs) >= 2:
            st.caption(f"✓ All {len(cached_runs)} runs have identical parameters (verified by hash)")

            # Warn if runs span a long time period
            timestamps = []
            for run in cached_runs:
                ts = run.get('timestamp', '')
                if ts:
                    try:
                        timestamps.append(datetime.fromisoformat(ts))
                    except (ValueError, TypeError):
                        pass
            if len(timestamps) >= 2:
                span = max(timestamps) - min(timestamps)
                if span.days > 7:
                    st.info(f"Runs span {span.days} days. All parameters match, but consider if your assumptions have changed.")

        for run in cached_runs:
            cache_key = run['cache_key']
            num_sims = run['num_simulations']
            ts = run.get('timestamp', '')
            try:
                dt = datetime.fromisoformat(ts)
                display_time = dt.strftime("%b %d, %I:%M %p")
            except Exception:
                display_time = ts[:16].replace('T', ' ') if ts else 'unknown'

            confirm_key = f"confirm_delete_{cache_key}"

            if st.session_state.get(confirm_key, False):
                # Confirmation state: show label + ✓ confirm / ✗ cancel
                st.caption(f"Delete **{num_sims:,} sims** from {display_time}?")
                btn_yes, btn_no = st.columns(2)
                if btn_yes.button("✅ Yes, delete", key=f"yes_{cache_key}"):
                    all_results = load_simulation_results()
                    if cache_key in all_results:
                        del all_results[cache_key]
                        save_simulation_results(all_results)
                    st.session_state[confirm_key] = False
                    # Clear loaded-key if we just deleted the active run
                    if st.session_state.get('_loaded_cache_key') == cache_key:
                        st.session_state.pop('_loaded_cache_key', None)
                    st.rerun()
                if btn_no.button("↩️ Cancel", key=f"no_{cache_key}"):
                    st.session_state[confirm_key] = False
                    st.rerun()
            else:
                # Normal state: label + ❌ button
                col_label, col_btn = st.columns([5, 1])
                col_label.caption(f"**{num_sims:,}** sims — {display_time}")
                if col_btn.button("❌", key=f"del_{cache_key}", help="Delete this cached run"):
                    st.session_state[confirm_key] = True
                    st.rerun()
