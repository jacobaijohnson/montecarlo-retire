# Architecture Overview

> Comprehensive technical documentation for the Retirement Planning Simulator.

See [README.md](../README.md) for quick start and feature overview.

---

## Table of Contents

- [System Overview](#system-overview)
- [Directory Structure](#directory-structure)
- [UI Architecture — `ui_pages/`](#ui-architecture--ui_pages)
- [Engine Architecture](#engine-architecture)
- [Data Flow](#data-flow)
- [Plugin System](#plugin-system)
- [State Management](#state-management)
- [Key Design Decisions](#key-design-decisions)
- [Testing](#testing)
- [Performance Considerations](#performance-considerations)

---

## System Overview

The Retirement Planning Simulator is an **enterprise-grade Monte Carlo simulation engine** for comprehensive retirement planning. It combines:

- **Monte Carlo simulation** with advanced variance-reduction techniques (antithetic variates, Latin Hypercube, Sobol sequences) capable of running **10M+ simulations**
- **Local AI advisor** via Ollama (complete privacy — financial data never leaves the machine)
- **Comprehensive tax modeling** — federal progressive brackets, 50-state tax support, capital gains stacking, NIIT, IRMAA, FICA, SS taxation
- **Modular plugin architecture** — dynamic tool registry with singleton pattern
- **REST API** via FastAPI for programmatic access
- **Interactive UI** via Streamlit with fully modular page decomposition

```
┌─────────────────────────────────────────────────────────────────┐
│                     PRESENTATION LAYER                          │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │ ui_pages/ — 10 Fully Extracted Tab Modules                │  │
│  │ overview · scenario_editor · simulation_runner · planning │  │
│  │ stress_test · advanced_analytics · advanced_planning      │  │
│  │ ai_advisor · report                                       │  │
│  └───────────────────────────────────────────────────────────┘  │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────────┐ │
│  │ streamlit   │  │ Report      │  │ State Manager           │ │
│  │ _app.py     │  │ Generator   │  │ (Session + Disk)        │ │
│  │ (479 lines) │  │ (ui/report) │  │                         │ │
│  └─────────────┘  └─────────────┘  └─────────────────────────┘ │
└───────────────────────────┬─────────────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────────────┐
│                   REST API LAYER (FastAPI)                       │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐            │
│  │ /scenarios   │ │ /simulations │ │ /advisor     │            │
│  └──────────────┘ └──────────────┘ └──────────────┘            │
└───────────────────────────┬─────────────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────────────┐
│                      BUSINESS LOGIC LAYER                       │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │                    Tool Registry                            ││
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐      ││
│  │  │ Core     │ │ Tax      │ │ Account  │ │ Risk     │ ...  ││
│  │  │ Planning │ │ Optimize │ │ Strategy │ │ Analysis │      ││
│  │  └──────────┘ └──────────┘ └──────────┘ └──────────┘      ││
│  └─────────────────────────────────────────────────────────────┘│
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────────┐ │
│  │ Simulator   │  │ AI Advisor  │  │ ui/components/          │ │
│  │ Engine      │  │ (Ollama)    │  │ (28 tool render funcs)  │ │
│  └─────────────┘  └─────────────┘  └─────────────────────────┘ │
└───────────────────────────┬─────────────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────────────┐
│                       DATA LAYER                                │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────────┐ │
│  │ Pydantic v2 │  │ JSON        │  │ SQLAlchemy + SQLite     │ │
│  │ Models      │  │ Persistence │  │ (optional DB)           │ │
│  └─────────────┘  └─────────────┘  └─────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
```

---

## Directory Structure

```
retire/
├── streamlit_app.py              # Entry point (479 lines) — sidebar, session init, tab dispatch
│
├── ui_pages/                     # 10 fully extracted tab modules (zero monolith imports)
│   ├── __init__.py               # Lazy imports for all render_* functions
│   ├── overview.py               # 📊 Overview — key metrics, projection chart, success gauge
│   ├── scenario_editor.py        # ⚙️ Scenario Settings — accounts, persons, providers, equity
│   ├── simulation_runner.py      # 🎲 Monte Carlo — run/background sim, sensitivity, results
│   ├── advanced_analytics.py     # 📈 Advanced Analytics — risk metrics, glide path, Roth, sequence
│   ├── advanced_planning.py      # 🎯 Advanced Planning — 28 tools, wizard, searchable nav
│   ├── planning.py               # 📋 Planning Tools — What-If, FIRE, Coast FIRE, savings
│   ├── stress_test.py            # ⚡ Stress Test — 7 historical crises, age-risk heatmap, guardrails
│   ├── ai_advisor.py             # 🤖 AI Advisor — Ollama connection, 6 analysis types, streaming
│   ├── report.py                 # 📄 Report — printable ELI5 report (delegates to ui/report.py)
│   ├── charts.py                 # Reusable chart components
│   ├── data_service.py           # Data aggregation helpers
│   └── sidebar.py                # Sidebar navigation helpers
│
├── src/retire/
│   ├── engine/                   # 25 simulation engine modules
│   │   ├── simulator.py          # Main orchestrator — year-by-year loop, chunked parallelism
│   │   ├── asset_allocation.py   # Cholesky-correlated 6-asset-class returns, glide path
│   │   ├── stochastic_inflation.py # AR(1) inflation modeling with autocorrelation
│   │   ├── rebalancing.py        # Periodic + threshold-based portfolio rebalancing
│   │   ├── dividend_yield.py     # Qualified/ordinary dividend tax treatment
│   │   ├── sequence_risk.py      # Risk zone identification + withdrawal adjustment
│   │   ├── fica.py               # FICA payroll tax (OASDI + Medicare + Additional Medicare)
│   │   ├── protocols.py          # Runtime-checkable Protocol interfaces for sub-engines
│   │   ├── tax_engine.py         # Federal/state progressive tax, capital gains, NIIT, SS taxation
│   │   ├── withdrawal.py         # 5 withdrawal strategies + IRMAA modeling
│   │   ├── rmd.py                # Required Minimum Distribution (SECURE 2.0 tables)
│   │   ├── social_security.py    # AIME, PIA, bend points, spousal/survivor benefits
│   │   ├── monte_carlo.py        # Core MC return generator (log-normal, regime switching)
│   │   ├── historical.py         # Historical S&P 500 bootstrap + 2000-2070 projections
│   │   ├── enhanced_monte_carlo.py # Advanced MC: Sobol, Brownian Bridge, Jump Diffusion,
│   │   │                           # Heston SV, Vine Copula, Importance Sampling, HMC
│   │   ├── advanced_monte_carlo.py # Additional advanced techniques
│   │   ├── beyond_monte_carlo.py # Beyond-MC approaches
│   │   ├── modern_techniques.py  # MWPS, CVaR, sequence risk score, antithetic variates
│   │   ├── ollama_advisor.py     # Local LLM integration via Ollama with streaming
│   │   ├── document_processor.py # Document upload + sanitization for AI advisor
│   │   ├── recommendations.py    # Automated financial recommendations
│   │   ├── parallel.py           # Parallel/chunked simulation execution
│   │   ├── rsu_withholding.py    # RSU vesting and tax withholding
│   │   ├── tax_optimizer.py      # Roth conversion + tax optimization strategies
│   │   └── tax_year_config.py    # Year-specific tax parameter configuration
│   │
│   ├── models/                   # 14 Pydantic v2 data models
│   │   ├── scenario.py           # Root container: Scenario, FilingStatus, WithdrawalStrategy
│   │   ├── person.py             # Person demographics, computed FRA, SS claiming
│   │   ├── account.py            # Account, AccountType (10 types), TaxTreatment
│   │   ├── simulation.py         # SimulationResult, SimulationRun, YearlySnapshot
│   │   ├── income.py             # IncomeStream (pension, annuity, part-time, rental)
│   │   ├── real_estate.py        # RealEstateAsset with equity calculations
│   │   ├── debt.py               # Debt modeling (mortgage, student loans, credit cards)
│   │   ├── healthcare.py         # HealthcareConfig for cost projections
│   │   ├── tax.py                # TaxBracket model
│   │   ├── provider.py           # Financial service provider metadata
│   │   ├── retirement_401k.py    # 401(k)-specific modeling
│   │   ├── onboarding.py         # Guided onboarding data models
│   │   ├── checkpoint.py         # Simulation checkpoint/resume support
│   │   └── retirement_extras/    # Decomposed calculation package
│   │       ├── healthcare_models.py
│   │       └── income_expenses.py
│   │
│   ├── api/                      # FastAPI REST endpoints
│   │   ├── scenarios.py          # CRUD for retirement scenarios
│   │   ├── simulations.py        # Run simulations + sensitivity analysis
│   │   ├── advisor.py            # AI advisor endpoints
│   │   └── comparisons.py        # Scenario comparison endpoints
│   │
│   └── db/                       # SQLAlchemy + SQLite persistence
│       └── (repository, models, migrations)
│
├── ui/                           # Shared UI components (imported by ui_pages/)
│   ├── state.py                  # Centralized session state + disk persistence
│   ├── report.py                 # ELI5 printable reports with CSS (889 lines)
│   ├── components/               # Reusable UI components
│   │   ├── charts.py             # Chart creation helpers (success gauge, projection, pie)
│   │   ├── advanced_planning.py  # 24 planning tool render functions
│   │   └── equity_planning.py    # RSU/equity render functions
│   └── tools/                    # Plugin tool system
│       ├── registry.py           # Singleton ToolRegistry
│       ├── base.py               # BaseTool with namespaced session state
│       ├── planning.py           # Planning tool class implementations
│       └── workflow_wizard.py    # Guided workflow wizard
│
├── tests/                        # pytest test suite (1333 tests)
│   ├── conftest.py               # Shared fixtures (scenarios, engines)
│   ├── test_simulator.py         # Core simulator tests
│   ├── test_tax_engine.py        # Tax calculation tests
│   ├── test_withdrawal_strategies.py # All 5 strategies
│   ├── test_rmd.py               # RMD calculation tests
│   ├── test_social_security.py   # SS benefit tests
│   ├── test_models.py            # Pydantic model validation
│   ├── test_api_*.py             # REST API integration tests
│   ├── test_e2e_simulation.py    # End-to-end simulation tests
│   ├── test_monte_carlo.py       # Monte Carlo engine tests
│   ├── test_historical.py        # Historical data tests
│   └── ... (30+ test files)
│
├── utils/                        # Shared utilities
│   ├── constants.py              # System-wide constants
│   ├── calculations.py           # Shared calculation helpers
│   ├── validation.py             # Input validation
│   ├── error_handling.py         # Standardized error handling
│   ├── simulation_utils.py       # Simulation helper functions
│   ├── persistence.py            # JSON serialization/deserialization
│   ├── conversation_history.py   # AI conversation persistence
│   ├── background_simulation.py  # Background simulation runner
│   └── stock_prices.py           # Real-time stock price fetching
│
├── data/                         # Runtime data
│   ├── scenarios.json            # Saved scenario configurations
│   ├── simulation_results.json   # Cached simulation results
│   └── tax_brackets_progressive.py # Progressive state tax brackets
│
├── run.py                        # Quick start script (API + UI launcher)
├── pyproject.toml                # Project configuration + dependencies
├── Dockerfile                    # Docker containerization
└── docker-compose.yml            # Docker Compose for services
```

---

## UI Architecture — `ui_pages/`

The Streamlit UI follows a **fully modular page decomposition** pattern where `streamlit_app.py` is a thin 479-line shell that dispatches to self-contained tab modules.

### Entry Point Flow

```
streamlit_app.py::main_modular()
    ├── sidebar()           — scenario CRUD, display settings, Ollama status
    ├── init_state()        — session state defaults, auto-load last scenario
    └── st.tabs([10 tabs])
        ├── ui_pages.overview.render_overview()
        ├── ui_pages.scenario_editor.render_scenario_editor()
        ├── ui_pages.simulation_runner.render_simulation()
        ├── ui_pages.advanced_analytics.render_advanced_analytics()
        ├── ui_pages.advanced_planning.render_advanced_planning()
        ├── ui_pages.planning.render_planning()
        ├── ui_pages.stress_test.render_stress_test()
        ├── ui_pages.ai_advisor.render_ai_advisor()
        └── ui_pages.report.render_report()
```

### Module Contract

Every `ui_pages/` module exports a single `render_*()` function with:

```python
def render_*(
    scenario: Any = None,      # Falls back to st.session_state.scenario
    result: Optional[Any] = None,  # Falls back to st.session_state.result
    **kwargs,                  # Tab-specific params (show_real_dollars, etc.)
) -> None:
```

**Key principles:**
- **Zero monolith imports** — no `from streamlit_app import` in any module
- **Lazy imports** — heavy dependencies imported inside function bodies
- **Private sub-functions** — each tab decomposes into `_render_*()` helpers
- **Session-state fallback** — explicit params or auto-read from session state

### Tab Modules Summary

| Module | Lines | Sub-tabs / Features |
|--------|-------|---------------------|
| `overview.py` | 176 | Key metrics, projection chart, success gauge |
| `scenario_editor.py` | 476 | Accounts, persons, providers, equity settings |
| `simulation_runner.py` | 442 | Run/background sim, sensitivity, detailed results |
| `advanced_analytics.py` | 411 | Risk metrics, glide path, Roth optimizer, sequence risk |
| `advanced_planning.py` | 329 | 28 tools across 8 categories, workflow wizard, search |
| `planning.py` | 475 | What-If, income breakdown, FIRE, Coast FIRE, savings |
| `stress_test.py` | 440 | 7 historical crises, age-risk heatmap, guardrails |
| `ai_advisor.py` | 305 | Ollama connection, 6 analysis types, streaming |
| `report.py` | 30 | Wrapper → `ui/report.py` (889-line report generator) |

### What Remains in `streamlit_app.py` (479 lines)

| Section | Purpose |
|---------|---------|
| Imports & page config | `st.set_page_config()`, path setup |
| Cached functions | `run_cached_simulation()`, `run_cached_sensitivity()`, `get_cached_ollama_status()` |
| `init_state()` | Session state initialization with 25+ defaults, auto-load last scenario |
| `sidebar()` | Scenario CRUD, display toggle, Ollama status |
| `main_modular()` | 10-tab dispatch via `ui_pages/` imports |
| `main()` | Legacy entry point delegating to `main_modular()` |

---

## Engine Architecture

The simulation engine follows a **modular orchestrator pattern** where `simulator.py` coordinates specialized sub-engines via Protocol interfaces.

### Core Orchestrator — `simulator.py`

The `Simulator` class is the main entry point. It:

1. **Initializes sub-engines** — TaxEngine, RMDCalculator, SocialSecurityCalculator (all cached via `@lru_cache`)
2. **Generates returns** — MonteCarloEngine, HistoricalEngine, or EnhancedMonteCarloEngine based on config
3. **Runs year-by-year simulation** — vectorized across all simulations simultaneously
4. **Aggregates results** — percentiles, success rate, modern metrics (MWPS, CVaR)

```python
# Core simulation loop (simplified)
for year in range(n_years):
    # 1. Apply investment returns (vectorized across N simulations)
    balances *= (1 + returns[:, year])

    # 2. Calculate RMDs (if age >= 75 for born 1960+)
    rmds = rmd_calc.calculate_vectorized(age, pretax_balances)

    # 3. Add Social Security income (if age >= claiming_age)
    ss_income = ss_calc.calculate_benefit_at_age(pia, claiming_age) * 12

    # 4. Apply withdrawal strategy (5 strategies available)
    withdrawals = strategy.calculate_withdrawal_vectorized(...)

    # 5. Calculate taxes (federal + state, vectorized)
    federal_tax = tax_engine.calculate_federal_tax_vectorized(...)
    state_tax = tax_engine.calculate_state_tax_vectorized(...)

    # 6. Rebalance portfolios (if configured)
    if rebalance_config.should_rebalance(year):
        balances = rebalance_vectorized(...)
```

### Sub-Engines

| Engine | Module | Purpose |
|--------|--------|---------|
| Asset Allocation | `asset_allocation.py` | Cholesky-correlated 6-asset returns, glide path |
| Stochastic Inflation | `stochastic_inflation.py` | AR(1) inflation: μ=3%, ρ=0.65, σ=3.5% |
| Rebalancing | `rebalancing.py` | Periodic + threshold-based, tax-aware |
| Dividend Yield | `dividend_yield.py` | Qualified/ordinary dividend tax treatment |
| Sequence Risk | `sequence_risk.py` | Kitces/Pfau risk zone, τ=7yr decay |
| FICA | `fica.py` | OASDI + Medicare + Additional Medicare Tax |
| Tax Engine | `tax_engine.py` | 7 federal brackets, 50 states, NIIT, IRMAA |
| Withdrawal | `withdrawal.py` | 5 strategies: Fixed %, Fixed $, Dynamic, Guardrails, VPW |
| RMD | `rmd.py` | SECURE 2.0 tables, ages 72–120 |
| Social Security | `social_security.py` | AIME, PIA, bend points, spousal/survivor |

### Protocol Interfaces — `protocols.py`

6 runtime-checkable Protocol interfaces for sub-engine duck typing:

| Protocol | Methods | Purpose |
|----------|---------|---------|
| `ReturnEngine` | `generate_returns()` | Investment return generators |
| `TaxCalculator` | `calculate_federal_tax()`, `calculate_state_tax()` | Tax calculation engines |
| `RMDEngine` | `calculate()`, `calculate_vectorized()` | RMD calculators |
| `SocialSecurityEngine` | `calculate_monthly_benefit()` | SS benefit calculators |
| `WithdrawalEngine` | `calculate_withdrawal()` | Withdrawal strategies |
| `InflationEngine` | `generate()` | Inflation generators |

---

## Data Flow

### Simulation Pipeline

```mermaid
graph TD
    A[Scenario] --> B[Simulator Constructor]
    B --> C{Return Model?}
    C -->|Monte Carlo| D[MonteCarloEngine]
    C -->|Historical| E[HistoricalEngine]
    C -->|Enhanced| F[EnhancedMonteCarloEngine]
    D --> G["Returns Matrix (N×Y)"]
    E --> G
    F --> G

    B --> H[StochasticInflationModel]
    H --> I["Inflation Matrix (N×Y)"]

    G --> J[Year-by-Year Loop]
    I --> J

    J --> K[Apply Returns]
    K --> L[Calculate RMDs]
    L --> M[Social Security Income]
    M --> N[Withdrawal Strategy]
    N --> O[Tax Calculation]
    O --> P[Rebalance]
    P --> Q[Next Year]
    Q --> J

    J --> R[Aggregation]
    R --> S[SimulationResult]
    S --> T[Percentiles & Metrics]
    S --> U[Sample Runs]
    S --> V[Modern Metrics]
    V --> V1[MWPS]
    V --> V2[CVaR / Expected Shortfall]
    V --> V3[Sequence Risk Score]
    V --> V4[Spending Flexibility]
```

### Request Flow (API)

```
HTTP Request → FastAPI Router → Pydantic Validation → Service Layer
    → Simulator.run() → SimulationResult → JSON Response
```

---

## Plugin System

### Tool Registry Pattern

The tool registry uses a **singleton pattern** for dynamic tool discovery:

```python
class ToolRegistry:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._tools = {}
        return cls._instance

    def register(self, tool: BaseTool) -> None:
        self._tools[tool.get_config().id] = tool

    def get_tools_by_category(self, category: ToolCategory) -> List[BaseTool]:
        return [t for t in self._tools.values()
                if t.get_config().category == category]
```

Each tool extends `BaseTool` with:
- `get_config()` → `ToolConfig` with id, name, icon, description, category, order
- `render(scenario)` → Streamlit UI rendering
- Namespaced session state via `get_session_key()`

---

## State Management

```
┌─────────────────────────────────────────────────────────────┐
│                    Streamlit Session State                  │
│  ┌─────────────────┐  ┌─────────────────────────────────┐  │
│  │ Core State      │  │ Tool-Namespaced State           │  │
│  │ • scenario      │  │ • tool_{id}_{key}               │  │
│  │ • result        │  │ (isolated per tool)             │  │
│  │ • sensitivity   │  │                                 │  │
│  │ • ollama_ok     │  │                                 │  │
│  └─────────────────┘  └─────────────────────────────────┘  │
└───────────────────────────┬─────────────────────────────────┘
                            ▼ (Periodic Sync)
┌─────────────────────────────────────────────────────────────┐
│                    Disk Persistence                         │
│  data/scenarios.json    data/simulation_results.json        │
│  data/preferences.json  retire.db (SQLite, optional)        │
└─────────────────────────────────────────────────────────────┘
```

---

## Key Design Decisions

### 1. Fully Modular UI (`ui_pages/`)

**Decision:** All 10 tabs are self-contained modules in `ui_pages/` with zero imports from `streamlit_app.py`. The monolith was reduced from 3,856 → 479 lines (87.6% reduction).

**Rationale:**
- Each tab is independently testable and modifiable
- No circular import issues — `ui_pages/` imports only from `ui/`, `retire/`, and `utils/`
- Consistent `render_*(scenario, result)` interface for all tabs
- Lazy imports avoid loading unnecessary dependencies

### 2. Vectorized NumPy for Performance

**Decision:** All simulation math uses NumPy array operations across N simulations simultaneously — no Python loops over simulations.

**Rationale:**
- Enables **10M simulations** on consumer hardware
- NumPy operations leverage BLAS/LAPACK for near-C performance
- Memory-efficient via chunked processing (`chunk_size = 100,000`)

### 3. Decimal Precision for Currency (`money.py`)

**Decision:** Tax calculations use Python `Decimal` for cent-accurate rounding.

**Rationale:**
- IEEE 754 floating-point accumulates rounding errors over 50+ year simulations
- Tax brackets and dollar amounts need exact cent precision
- `money_round()` and `to_decimal()` ensure deterministic results

### 4. Thread-Safe Caching

**Decision:** Sub-engines (TaxEngine, RMDCalculator, etc.) are cached via `@lru_cache` with a `threading.Lock` for simulation result caching.

**Rationale:**
- Sub-engines are immutable after construction — safe to share
- Avoids re-creating engines for identical scenario parameters
- Thread-safe for concurrent API requests and Streamlit re-runs

### 5. Local-First AI

**Decision:** All AI features run locally via Ollama — no cloud API calls.

**Rationale:**
- **Complete privacy** — financial data never leaves the machine
- No API costs or rate limits
- Works fully offline
- User controls model selection (llama3.2, mistral, etc.)

### 6. Protocol-Based Sub-Engine Architecture

**Decision:** Sub-engines implement `typing.Protocol` interfaces with `@runtime_checkable`.

**Rationale:**
- Type-safe duck typing without inheritance coupling
- Easy to swap implementations (e.g., different tax models)
- Static type checkers (mypy) verify interface conformance
- Runtime `isinstance()` checks available for debugging

---

## Testing

### Test Coverage

- **1,333 tests** across 30+ test files
- Framework: **pytest** with fixtures in `conftest.py`
- Run: `pytest tests/` or `pytest tests/ -x --tb=short`

### Test Categories

| Category | Files | Description |
|----------|-------|-------------|
| **Unit** | `test_tax_engine.py`, `test_rmd.py`, `test_social_security.py` | Individual engine modules |
| **Integration** | `test_e2e_simulation.py`, `test_phase4_integration.py` | Multi-module workflows |
| **API** | `test_api_endpoints.py`, `test_api_scenarios.py`, `test_api_simulations.py` | REST endpoint testing |
| **Model** | `test_models.py` | Pydantic validation, serialization |
| **Strategy** | `test_withdrawal_strategies.py` | All 5 withdrawal strategies |
| **Regression** | `test_critical_fixes.py`, `test_phase2_3_4_fixes.py`, `test_phase5_fixes.py` | Bug fix verification |

### Key Fixtures (`conftest.py`)

- `sample_scenario` — Standard MFJ couple, $1.5M portfolio
- `single_scenario` — Single filer, basic setup
- `simulator_config` — Default `SimulationConfig` with seed=42
- `tax_engine` — Pre-configured TaxEngine for testing

---

## Performance Considerations

### Monte Carlo Optimization

```python
# Vectorized — processes all simulations at once
returns = np.random.lognormal(mean, std, (n_sims, n_years))

# Latin Hypercube Sampling for better coverage
from scipy.stats import qmc
sampler = qmc.LatinHypercube(d=n_years)
samples = sampler.random(n=n_sims)
```

### Chunked Memory Management

```python
CHUNK_SIZE = 100_000
for chunk_start in range(0, n_sims, CHUNK_SIZE):
    chunk_end = min(chunk_start + CHUNK_SIZE, n_sims)
    chunk_results = simulate_chunk(chunk_start, chunk_end)
    aggregate_results(chunk_results)
    # Chunk memory freed after each iteration
```

### Cached Sub-Engines

```python
@lru_cache(maxsize=32)
def _get_cached_tax_engine(filing_status, state, inflation_rate):
    return TaxEngine(filing_status=filing_status, state=state, ...)
```

---

## Security Considerations

### Current Status
The application is designed for **single-user local deployment**. The following security measures should be implemented before any multi-user or production deployment:

### Authentication & Authorization
- **API Layer**: FastAPI endpoints at `/api/*` currently have no authentication. CORS middleware restricts origins to localhost.
- **TODO**: Add OAuth2/JWT authentication for API access. See `SE-003` in the code review remediation.

### Data Protection
- **PII Handled**: Birth dates, Social Security benefit estimates, account balances, income data, healthcare information.
- **At Rest**: Financial data is stored in plaintext JSON (`data/scenarios.json`) and SQLite (`retire.db`).
- **TODO**: Implement field-level encryption for sensitive data using `cryptography` library (AES-256).

### Input Validation
- Pydantic v2 models provide type validation on all data structures.
- API endpoints validate request bodies via Pydantic schemas.
- **TODO**: Add rate limiting (`slowapi`) and scenario ID format validation.

### Container Security
- Docker containers run as non-root user (`appuser`).
- Network isolation via dedicated `retire-net` bridge network.
- Resource limits configured for both app and Ollama containers.

### AI/LLM Security
- Document text is sanitized before inclusion in LLM prompts (basic injection defense).
- **TODO**: Implement structured extraction without free-form LLM prompting for document processing.

---

## Related Documentation

- [README.md](../README.md) — Quick start and overview
- [API_REFERENCE.md](API_REFERENCE.md) — REST & Python API reference
- [MODULE_REFERENCE.md](MODULE_REFERENCE.md) — Module-by-module reference
- [IMPROVEMENTS.md](IMPROVEMENTS.md) — Future roadmap
- [ENTERPRISE_ROADMAP.md](ENTERPRISE_ROADMAP.md) — Enterprise features
