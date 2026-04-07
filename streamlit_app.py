"""
Monte Carlo Retire - Streamlit Application

Run with: streamlit run streamlit_app.py
Or via Docker: docker-compose up
"""

from __future__ import annotations

import asyncio
import sys
from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import streamlit as st

# Add src to path before importing local modules
sys.path.insert(0, str(Path(__file__).parent / "src"))

# Page config MUST be first Streamlit command
st.set_page_config(
    page_title="Monte Carlo Retire",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Local utility imports
from utils.constants import (
    DEFAULT_EXPECTED_RETURN,
    DEFAULT_LIFE_EXPECTANCY,
    DEFAULT_RETIREMENT_AGE,
    DEFAULT_SS_BENEFIT,
    DEFAULT_SS_CLAIMING_AGE,
    DEFAULT_WITHDRAWAL_RATE,
    DEFAULT_401K_ALLOCATION,
    DEFAULT_ROTH_ALLOCATION,
    DEFAULT_TAXABLE_ALLOCATION,
    SIMULATION_OPTIONS,
)
from utils.persistence import (
    get_last_scenario_id,
    load_scenarios,
    save_last_scenario_id,
    save_scenarios,
    get_cached_simulation,
    save_cached_simulation,
    get_cache_info,
)
from utils.background_simulation import (
    start_simulation as start_background_simulation,
    get_job_progress,
    get_job_result,
    cancel_job,
    has_running_simulation,
    get_active_job_for_scenario,
    cleanup_old_jobs,
)

# Equity planning — set_equity_data is used by sidebar/init_state
from ui.components.equity_planning import (
    render_equity_section_for_scenario_settings,
    get_equity_data,
    set_equity_data,
)

from ui.state import init_app_state

# Retirement engine imports
from retire.models.scenario import Scenario
from retire.models.person import Person
from retire.models.account import Account, AccountType
from retire.engine.simulator import Simulator, SimulationConfig
from retire.engine.advanced_monte_carlo import SensitivityAnalyzer
from retire.engine.ollama_advisor import check_ollama_status

if TYPE_CHECKING:
    from retire.engine.simulator import SimulationResult


# Cached Functions for Expensive Operations


@st.cache_data(ttl=3600, show_spinner=False)
def run_cached_simulation(
    scenario_dict: dict,
    num_simulations: int,
    random_seed: int = 42
) -> dict:
    """Run simulation with caching based on scenario parameters.

    Results are cached for 1 hour (3600 seconds) to avoid re-running
    identical simulations.
    """
    scenario = Scenario(**scenario_dict)
    config = SimulationConfig(
        num_simulations=num_simulations,
        random_seed=random_seed,
    )
    simulator = Simulator(scenario, config)
    result = simulator.run()
    # Convert to dict for caching (Pydantic models aren't hashable)
    return result.model_dump()


@st.cache_data(ttl=3600, show_spinner=False)
def run_cached_sensitivity(scenario_dict: dict) -> dict | None:
    """Run sensitivity analysis with caching."""
    try:
        from retire.models.scenario import Scenario
        from retire.engine.simulator import Simulator, SimulationConfig
        from retire.engine.advanced_monte_carlo import SensitivityAnalyzer

        scenario = Scenario(**scenario_dict)

        # Create a simulator function for sensitivity analysis
        def run_sim_for_sensitivity(params: dict, n_sims: int = 1000) -> float:
            """Run a quick simulation with modified parameters and return success rate."""
            modified_dict = scenario_dict.copy()
            for key, value in params.items():
                if key in modified_dict:
                    modified_dict[key] = value
            try:
                mod_scenario = Scenario(**modified_dict)
                config = SimulationConfig(num_simulations=n_sims, random_seed=42)
                sim = Simulator(mod_scenario, config)
                result = sim.run()
                return result.success_rate
            except Exception:
                return 0.5

        analyzer = SensitivityAnalyzer(run_sim_for_sensitivity)

        # Build base params and variable ranges from scenario
        base_params = {
            'expected_return': scenario.expected_return,
            'return_std_dev': scenario.return_std_dev,
            'withdrawal_rate': scenario.withdrawal_rate,
            'inflation_rate': scenario.inflation_rate,
            'annual_expenses': scenario.annual_expenses,
        }

        variable_ranges = {
            'expected_return': (0.04, 0.10, 'Expected Return'),
            'return_std_dev': (0.10, 0.22, 'Volatility'),
            'withdrawal_rate': (0.03, 0.05, 'Withdrawal Rate'),
            'inflation_rate': (0.02, 0.04, 'Inflation Rate'),
            'annual_expenses': (
                scenario.annual_expenses * 0.8,
                scenario.annual_expenses * 1.2,
                'Annual Expenses'
            ),
        }

        sens_result = analyzer.run_tornado_analysis(
            base_params=base_params,
            variable_ranges=variable_ranges,
            n_simulations=1000,
        )

        return {
            'tornado_data': {
                'variables': sens_result.variables,
                'base_success_rate': sens_result.base_success_rate,
                'low_impacts': sens_result.low_impacts,
                'high_impacts': sens_result.high_impacts,
                'sorted_indices': sens_result.sorted_indices,
            }
        }
    except Exception:
        return None


@st.cache_data(ttl=300, show_spinner=False)
def get_cached_ollama_status() -> dict:
    """Check Ollama status with short cache (5 minutes)."""
    try:
        return asyncio.run(check_ollama_status())
    except Exception as e:
        return {"connected": False, "error": str(e), "models": []}


# Helper Functions


def load_cached_result(scenario_id: str, scenario_data: dict) -> bool:
    """
    Load cached simulation result into session state.

    This eliminates duplicate cache loading code throughout the app.

    Args:
        scenario_id: The scenario identifier
        scenario_data: The scenario data dictionary

    Returns:
        True if result was loaded, False otherwise
    """
    from retire.models.simulation import SimulationResult

    cached_result = get_cached_simulation(scenario_id, scenario_data)
    if not cached_result:
        return False

    try:
        st.session_state.result = SimulationResult(**cached_result)
        cache_info = get_cache_info(scenario_id)
        st.session_state.result_from_cache = True
        st.session_state.result_num_sims = cache_info.get('num_simulations', 0) if cache_info else 0
        st.session_state.result_timestamp = cache_info.get('timestamp', '') if cache_info else ''
        return True
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(
            f"Failed to deserialize cached result for {scenario_id}: {e}"
        )
        return False


# Import portfolio projection helpers from centralized module
from utils.simulation_utils import (
    calculate_portfolio_projection,
    apply_inflation_adjustment,
    get_inflation_deflator,
    find_years_to_target,
)


# Session State Initialization


def init_state() -> None:
    """Initialize session state with default values."""
    defaults: dict[str, Any] = {
        'scenario': None,
        'result': None,
        'sensitivity': None,
        'whatif': None,
        'whatif_test_age': None,
        'whatif_portfolio': None,
        'ollama_ok': None,
        'ollama_host': 'http://localhost:11434',
        'ollama_models': [],  # List of available Ollama models
        'detected_servers': [],  # Detected Ollama servers from scan
        'db': load_scenarios(),
        'editing_account': None,
        'show_real_dollars': False,  # Toggle for inflation adjustment
        # Simulation state for robust background running
        'simulation_running': False,
        'simulation_progress': 0,
        'simulation_status': "",
        'simulation_start_time': None,
        'background_job_id': None,  # Background simulation job ID
        'confirm_cancel_sim': False,  # Confirmation for cancelling simulation
        # Cache metadata
        'result_from_cache': False,
        'result_num_sims': 0,
        'result_timestamp': None,
        # Stress testing state
        'risk_matrix': None,
        'risk_matrix_ages': None,
        'risk_matrix_scenarios': None,
        # Advanced planning state
        'selected_planning_tool': 'retirement_timing',
        # AI quick question state
        'quick_question': None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

    # Auto-load last scenario on first run
    if st.session_state.scenario is None and st.session_state.db:
        last_id = get_last_scenario_id()
        if last_id and last_id in st.session_state.db:
            try:
                scenario_data = st.session_state.db[last_id]
                st.session_state.scenario = Scenario(**scenario_data)

                # Restore equity data if saved with this scenario
                equity_key = f"{last_id}_equity"
                if equity_key in st.session_state.db:
                    set_equity_data(st.session_state.db[equity_key])

                # Also try to load cached simulation results
                load_cached_result(last_id, scenario_data)
            except Exception as e:
                import logging
                logging.getLogger(__name__).warning(
                    f"Failed to load scenario/cache on startup: {e}"
                )


init_state()
init_app_state()

# Sidebar

def sidebar():
    st.sidebar.title("📊 Monte Carlo Retire")

    # Show background simulation status at the top
    current_job_id = st.session_state.get('background_job_id')
    if current_job_id:
        job_progress = get_job_progress(current_job_id)
        if job_progress and not job_progress.get('is_complete'):
            st.sidebar.info(f"🔄 **Simulation running** ({job_progress['percent']:.0f}%)")
            st.sidebar.progress(max(1, min(99, int(job_progress['percent']))))
            st.sidebar.caption(f"📊 {job_progress.get('num_simulations', 0):,} sims • {job_progress.get('elapsed_seconds', 0):.0f}s")
            st.sidebar.divider()

    # Load existing scenarios
    st.sidebar.header("📁 Scenarios")
    db = st.session_state.db

    if db:
        # Filter out equity data keys from scenario list
        scenario_keys = [k for k in db.keys() if not k.endswith("_equity")]
        names = {k: v.get('name', k) for k, v in db.items() if not k.endswith("_equity")}
        sel = st.sidebar.selectbox(
            "Load Scenario",
            ["New"] + scenario_keys,
            format_func=lambda x: "➕ New" if x == "New" else names.get(x, x)
        )
        col1, col2 = st.sidebar.columns(2)
        if sel != "New":
            if col1.button("📂 Load"):
                scenario_data = db[sel]
                st.session_state.scenario = Scenario(**scenario_data)
                st.session_state.result = None
                st.session_state.result_from_cache = False

                # Restore equity data if saved with this scenario
                equity_key = f"{sel}_equity"
                if equity_key in db:
                    set_equity_data(db[equity_key])

                # Try to load cached simulation results
                load_cached_result(sel, scenario_data)

                save_last_scenario_id(sel)  # Remember last used scenario
                st.rerun()
            if col2.button("📋 Duplicate"):
                # Create a copy with new ID and modified name
                original = db[sel]
                new_id = datetime.now().strftime("%Y%m%d_%H%M%S")
                new_scenario_data = original.copy()
                new_scenario_data['id'] = new_id
                new_scenario_data['name'] = f"{original.get('name', 'Scenario')} (Copy)"
                db[new_id] = new_scenario_data
                save_scenarios(db)
                st.session_state.db = db
                st.session_state.scenario = Scenario(**new_scenario_data)
                st.session_state.result = None
                save_last_scenario_id(new_id)
                st.success(f"✅ Duplicated as '{new_scenario_data['name']}'")
                st.rerun()

    st.sidebar.divider()

    # Quick create
    with st.sidebar.expander("⚡ Create New", expanded=not st.session_state.scenario):
        name = st.text_input("Name", "My Retirement Plan", max_chars=100)
        c1, c2 = st.columns(2)
        age = c1.number_input("Age", 25, 80, 35)
        retire = c2.number_input("Retire", age+1, 90, 65)
        life = c1.number_input("Life Exp", retire+1, 110, 95)
        ss_age = c2.number_input("SS Age", 62, 70, 67)

        savings = st.number_input("Total Savings $", 0, 50_000_000, 500_000, 10000)
        contrib = st.number_input("Yearly Savings (pre-retirement) $", 0, 500_000, 30000, 1000,
                                   help="How much you save per year to retirement accounts while working")
        expenses = st.number_input("Yearly Spending (in retirement) $", 0, 1_000_000, 80000, 5000,
                                   help="How much you'll need per year to live on after you retire")
        ss = st.number_input("Monthly SS $", 0, 10000, 2500, 100)
        wr = st.slider("Withdrawal %", 2.0, 8.0, 4.0, 0.25) / 100
        ret = st.slider("Expected Return %", 3.0, 12.0, 7.0, 0.25) / 100
        expense_ratio = st.number_input(
            "Expense Ratio %",
            min_value=0.0,
            max_value=5.0,
            value=0.10,
            step=0.01,
            help="Annual fund fee as percentage. Index funds: 0.03-0.20%, Active funds: 0.50-1.50%"
        ) / 100

        if st.button("✨ Create", type="primary"):
            # Calculate birth_date from current_age
            today = date.today()
            birth_year = today.year - age
            birth_date = date(birth_year, today.month, today.day)

            person = Person(
                name="Primary", birth_date=birth_date, retirement_age=retire,
                life_expectancy=life, ss_claiming_age=ss_age, estimated_ss_benefit=ss
            )
            accounts = [
                Account(name="401(k)", account_type=AccountType.TRADITIONAL_401K,
                        balance=savings*0.6, annual_contribution=contrib*0.7, owner="primary",
                        expense_ratio=expense_ratio),
                Account(name="Roth IRA", account_type=AccountType.ROTH_IRA,
                        balance=savings*0.25, annual_contribution=contrib*0.2, owner="primary",
                        expense_ratio=expense_ratio),
                Account(name="Brokerage", account_type=AccountType.TAXABLE_BROKERAGE,
                        balance=savings*0.15, annual_contribution=contrib*0.1, owner="primary",
                        expense_ratio=expense_ratio),
            ]
            scenario = Scenario(
                id=datetime.now().strftime("%Y%m%d_%H%M%S"),
                name=name, primary=person, accounts=accounts,
                withdrawal_rate=wr, expected_return=ret, annual_expenses=expenses
            )
            db[scenario.id] = scenario.model_dump()
            save_scenarios(db)
            st.session_state.db = db
            st.session_state.scenario = scenario
            st.session_state.result = None
            st.success(f"✅ Created '{name}'")
            st.rerun()

    # Display settings toggle
    st.sidebar.divider()
    st.sidebar.header("⚙️ Display")
    st.session_state.show_real_dollars = st.sidebar.toggle(
        "Show Today's Dollars",
        value=st.session_state.get('show_real_dollars', False),
        help="Toggle between future (nominal) dollars and today's (real/inflation-adjusted) dollars"
    )

    # Ollama status
    st.sidebar.divider()
    st.sidebar.header("🤖 AI Status")
    if st.sidebar.button("Check Ollama"):
        try:
            status = asyncio.run(check_ollama_status())
            st.session_state.ollama_ok = status.get('connected', False)
            if status.get('connected'):
                st.sidebar.success(f"✅ {len(status.get('models', []))} models")
            else:
                st.sidebar.warning("⚠️ Not running")
        except Exception as e:
            st.sidebar.error(f"❌ {e}")


# Entry Points

def main():
    """Legacy entry point — delegates to main_modular().

    Kept for backward compatibility with any deployment configs
    or tests that call main() directly.
    """
    main_modular()

def main_modular():
    """Primary entry point using modular ui_pages/ components.

    All tabs are imported from the ui_pages/ package. Each module is
    fully self-contained with no imports from this file.

    When no scenario exists, the onboarding wizard is shown instead
    of the main tab layout.
    """
    from ui_pages.overview import render_overview
    from ui_pages.scenario_editor import render_scenario_editor
    from ui_pages.simulation_runner import render_simulation
    from ui_pages.planning import render_planning
    from ui_pages.stress_test import render_stress_test
    from ui_pages.advanced_analytics import render_advanced_analytics
    from ui_pages.advanced_planning import render_advanced_planning
    from ui_pages.ai_advisor import render_ai_advisor
    from ui_pages.report import render_report
    from ui_pages.historical_tracking import render_historical_tracking
    from ui_pages.real_estate import render_real_estate
    from ui_pages.onboarding import render_onboarding_wizard
    from ui_pages.parallel_compare import render_parallel_comparison
    from ui_pages.mobile_css import inject_mobile_css
    from ui_pages.auto_save import auto_save_check

    # Inject responsive CSS (idempotent)
    inject_mobile_css()

    sidebar()

    # Auto-save on every rerun (debounced)
    auto_save_check()

    s = st.session_state.scenario
    r = st.session_state.result
    show_real = st.session_state.get("show_real_dollars", False)

    # Show onboarding wizard for first-time users with no scenario
    if s is None and not st.session_state.db:
        render_onboarding_wizard()
        return

    tabs = st.tabs([
        "📊 Overview",
        "⚙️ Settings",
        "🎲 Monte Carlo",
        "📈 Analytics",
        "🎯 Planning+",
        "📋 Tools",
        "⚡ Stress Test",
        "🏠 Real Estate",
        "📅 Check-Ins",
        "🔀 Compare",
        "🤖 AI Advisor",
        "📄 Report",
    ])

    with tabs[0]:
        render_overview(scenario=s, result=r, show_real_dollars=show_real)

    with tabs[1]:
        render_scenario_editor(scenario=s, db=st.session_state.db)

    with tabs[2]:
        render_simulation(scenario=s, show_real_dollars=show_real)

    with tabs[3]:
        render_advanced_analytics(scenario=s, result=r, sensitivity=st.session_state.sensitivity)

    with tabs[4]:
        render_advanced_planning(scenario=s, result=r)

    with tabs[5]:
        render_planning(scenario=s, result=r, show_real_dollars=show_real)

    with tabs[6]:
        render_stress_test(scenario=s, result=r)

    with tabs[7]:
        render_real_estate(scenario=s, result=r)

    with tabs[8]:
        render_historical_tracking(scenario=s, result=r)

    with tabs[9]:
        render_parallel_comparison(scenario=s, result=r)

    with tabs[10]:
        render_ai_advisor(scenario=s, result=r)

    with tabs[11]:
        render_report(scenario=s, result=r)


if __name__ == "__main__":
    main_modular()
