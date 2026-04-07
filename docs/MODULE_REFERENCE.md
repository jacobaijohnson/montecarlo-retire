# Module Reference

Detailed module-by-module reference for the Retirement Planning Simulator engine, models, and UI pages.

For architecture overview see [ARCHITECTURE.md](ARCHITECTURE.md). For API signatures see [API_REFERENCE.md](API_REFERENCE.md).

---

## Table of Contents

### UI Pages (`ui_pages/`)
- [overview.py](#ui_pagesoverviewpy) — Dashboard metrics and charts
- [scenario_editor.py](#ui_pagesscenario_editorpy) — Scenario CRUD with validation
- [simulation_runner.py](#ui_pagessimulation_runnerpy) — Monte Carlo execution
- [advanced_analytics.py](#ui_pagesadvanced_analyticspy) — Sensitivity, tornado, scenarios
- [advanced_planning.py](#ui_pagesadvanced_planningpy) — 28-tool registry with workflow wizard
- [planning.py](#ui_pagesplanningpy) — Core planning calculators
- [stress_test.py](#ui_pagesstress_testpy) — Historical crisis stress tests
- [real_estate.py](#ui_pagesreal_estatepy) — Property portfolio management
- [historical_tracking.py](#ui_pageshistorical_trackingpy) — Annual check-ins and variance
- [parallel_compare.py](#ui_pagesparallel_comparepy) — Multi-scenario parallel comparison
- [ai_advisor.py](#ui_pagesai_advisorpy) — Ollama AI analysis
- [report.py](#ui_pagesreportpy) — Printable report generation
- [onboarding.py](#ui_pagesonboardingpy) — 7-step new user wizard
- [mobile_css.py](#ui_pagesmobile_csspy) — Responsive CSS injection
- [auto_save.py](#ui_pagesauto_savepy) — Debounced auto-save drafts

### Engine Modules (`src/retire/engine/`)
- [simulator.py](#simulatorpy) — Main orchestrator
- [monte_carlo.py](#monte_carlopy) — Core MC return generator
- [historical.py](#historicalpy) — Historical & projection returns
- [enhanced_monte_carlo.py](#enhanced_monte_carlopy) — Advanced MC techniques
- [asset_allocation.py](#asset_allocationpy) — Correlated multi-asset returns
- [stochastic_inflation.py](#stochastic_inflationpy) — AR(1) inflation model
- [tax_engine.py](#tax_enginepy) — Federal/state tax calculation
- [withdrawal.py](#withdrawalpy) — 5 withdrawal strategies
- [rmd.py](#rmdpy) — Required Minimum Distributions
- [social_security.py](#social_securitypy) — SS benefit calculations
- [rebalancing.py](#rebalancingpy) — Portfolio rebalancing
- [dividend_yield.py](#dividend_yieldpy) — Dividend income modeling
- [sequence_risk.py](#sequence_riskpy) — Sequence-of-returns risk
- [fica.py](#ficapy) — FICA payroll taxes
- [protocols.py](#protocolspy) — Sub-engine Protocol interfaces

### Model Modules (`src/retire/models/`)
- [scenario.py](#scenariopy) — Root scenario configuration
- [person.py](#personpy) — Person demographics
- [account.py](#accountpy) — Investment accounts
- [simulation.py](#simulationpy) — Simulation results

---

## UI Pages (`ui_pages/`)

All tab renderers follow the **module contract**: `render_*(scenario=None, result=None, **kwargs) -> None`. Imports are lazy (inside the function body). No module imports from `streamlit_app.py`.

### `ui_pages/overview.py`
Dashboard with key metrics (success rate, median balance, years funded), sparkline charts, and quick status cards. Extra kwarg: `show_real_dollars`.

### `ui_pages/scenario_editor.py`
Full scenario CRUD — personal info, accounts, Social Security, withdrawal strategy, equity settings, **form validation** (wired from `utils/validation.py`). Extra kwarg: `db`.

### `ui_pages/simulation_runner.py`
Monte Carlo execution with progress bar, background simulation support, and result caching. Extra kwarg: `show_real_dollars`.

### `ui_pages/advanced_analytics.py`
Sensitivity analysis, tornado diagrams, Sobol indices, and percentile bands. Extra kwarg: `sensitivity`.

### `ui_pages/advanced_planning.py`
28-tool registry across 8 categories with searchable sidebar navigation and workflow wizard. Tools imported from `ui.components.advanced_planning` (24) and `ui.components.equity_planning` (4).

### `ui_pages/planning.py`
Core planning calculators — 4% rule, savings target, contribution planner, Social Security optimizer. Extra kwarg: `show_real_dollars`.

### `ui_pages/stress_test.py`
Historical crisis stress tests (2008, dot-com, 1970s, COVID) and risk matrix generation.

### `ui_pages/real_estate.py`
Property portfolio management using `models/real_estate.py`. Property CRUD (value, mortgage, costs, rental, sale planning) and portfolio summary dashboard.

### `ui_pages/historical_tracking.py`
Annual check-in system using `models/checkpoint.py`. Three sub-tabs: checkpoint entry form, projection vs actual chart, and variance analysis with alerts.

### `ui_pages/parallel_compare.py`
Multi-scenario parallel comparison using `engine/parallel.py`. Select 2-6 scenarios, run simultaneously, view side-by-side metrics and overlaid portfolio trajectory charts.

### `ui_pages/ai_advisor.py`
Ollama-powered AI analysis — scenario review, quick questions, suggestions, document extraction (vision models).

### `ui_pages/report.py`
Thin wrapper around `ui/report.py` — printable ELI5 report with charts and tables.

### `ui_pages/onboarding.py`
7-step guided wizard for first-time users. Uses `models/onboarding.py` for risk assessment. Creates scenario on completion. No `scenario`/`result` params — runs when DB is empty.

### `ui_pages/mobile_css.py`
Responsive CSS injection — mobile column stacking, scrollable tabs, 44px touch targets, tablet breakpoints, focus indicators. Called once via `inject_mobile_css()`.

### `ui_pages/auto_save.py`
Debounced auto-save (5s interval) using `utils/persistence.py`. Call `auto_save_check()` each rerun. Sidebar status via `render_auto_save_status()`.

---

## Engine Modules

---

### `simulator.py`

**Purpose**: Main simulation orchestrator. Coordinates all sub-engines, runs the year-by-year simulation loop, and aggregates results.

**Location**: `src/retire/engine/simulator.py` (~1,900 lines)

#### Key Classes

##### `SimulationConfig`

```python
@dataclass
class SimulationConfig:
    num_simulations: int = 1000
    random_seed: Optional[int] = None
    progress_callback: Optional[ProgressCallback] = None
    use_antithetic_variates: bool = False
    calculate_modern_metrics: bool = True
    use_parallel: bool = True
    chunk_size: int = 100_000
    dynamics_model: str = "none"
    use_evt: bool = False
    use_historical: bool = False
```

##### `Simulator`

```python
class Simulator:
    def __init__(self, scenario: Scenario, config: SimulationConfig): ...
    def run(self) -> SimulationResult: ...
```

**Constructor Parameters**:
- `scenario` — Complete retirement scenario configuration
- `config` — Simulation run configuration

**Raises**: `AgeValidationError` if `life_expectancy <= current_age`

#### Usage Example

```python
from datetime import date
from retire.engine.simulator import Simulator, SimulationConfig
from retire.models.scenario import Scenario
from retire.models.person import Person
from retire.models.account import Account

scenario = Scenario(
    name="Test Plan",
    primary=Person(name="Alice", birth_date=date(1985, 6, 15), retirement_age=65),
    accounts=[
        Account(name="401k", account_type="traditional_401k", balance=500_000,
                annual_contribution=23_000),
        Account(name="Roth IRA", account_type="roth_ira", balance=100_000,
                annual_contribution=7_000),
    ],
    expected_return=0.07,
    withdrawal_rate=0.04,
)

config = SimulationConfig(num_simulations=10_000, random_seed=42)
result = Simulator(scenario, config).run()

print(f"Success: {result.success_rate:.1%}")
print(f"Median balance: ${result.median_final_balance:,.0f}")
```

#### Integration Points
- Imports and orchestrates: `MonteCarloEngine`, `HistoricalEngine`, `EnhancedMonteCarloEngine`
- Uses: `TaxEngine`, `RMDCalculator`, `SocialSecurityCalculator` (all cached via `@lru_cache`)
- Calls: `rebalance_vectorized()`, `calculate_dividend_income_vectorized()`, `identify_risk_zone()`
- Produces: `SimulationResult` with percentiles, time series, and modern metrics

#### Helper Functions

```python
def clear_engine_caches() -> None:
    """Clear all @lru_cache sub-engines and simulation result cache."""
```

---

### `monte_carlo.py`

**Purpose**: Core Monte Carlo return generator using log-normal distribution with optional regime switching and multi-asset correlation.

**Location**: `src/retire/engine/monte_carlo.py`

#### Key Class: `MonteCarloEngine`

```python
class MonteCarloEngine:
    def __init__(
        self,
        mean: float = 0.07,
        std_dev: float = 0.15,
        seed: Optional[int] = None,
    ) -> None: ...

    def generate_returns(
        self, n_simulations: int, n_years: int,
    ) -> NDArray[np.float64]: ...

    def generate_correlated_returns(
        self,
        n_simulations: int, n_years: int,
        asset_means: list[float],
        asset_stds: list[float],
        correlation_matrix: NDArray[np.float64],
    ) -> NDArray[np.float64]: ...

    def generate_with_regime_switching(
        self,
        n_simulations: int, n_years: int,
        bull_mean: float = 0.12, bull_std: float = 0.12,
        bear_mean: float = -0.05, bear_std: float = 0.25,
        p_bull_to_bear: float = 0.1,
        p_bear_to_bull: float = 0.3,
    ) -> NDArray[np.float64]: ...
```

#### Usage Example

```python
from retire.engine.monte_carlo import MonteCarloEngine

engine = MonteCarloEngine(mean=0.07, std_dev=0.15, seed=42)

# Basic log-normal returns
returns = engine.generate_returns(n_simulations=10_000, n_years=30)
# returns.shape == (10_000, 30)

# Regime-switching returns (bull/bear markets)
regime_returns = engine.generate_with_regime_switching(
    n_simulations=10_000, n_years=30,
    bull_mean=0.12, bear_mean=-0.05,
)
```

#### Implementation Details
- Log-normal conversion: `μ_log = ln(1+r) - 0.5 * ln(1 + σ²/(1+r)²)`
- Cholesky decomposition for multi-asset correlation
- Regime switching uses Markov chain transition probabilities

---

### `historical.py`

**Purpose**: Generate returns from historical S&P 500 data (1928-2023) via block bootstrap, or from provided 2000-2070 market projections.

**Location**: `src/retire/engine/historical.py`

#### Key Class: `HistoricalEngine`

```python
class HistoricalEngine:
    def __init__(self, use_provided_data: bool = True) -> None: ...

    def generate_returns(
        self, n_simulations: int, n_years: int, start_year: int = 2025,
    ) -> NDArray[np.float64]: ...

    def get_bear_market_years(
        self, start_year: int = 2025, n_years: int = 50,
    ) -> list[int]: ...

    def get_market_phase(self, year: int) -> str: ...
```

#### Usage Example

```python
from retire.engine.historical import HistoricalEngine

# Deterministic projections (2000-2070 data)
engine = HistoricalEngine(use_provided_data=True)
returns = engine.generate_returns(1000, 30, start_year=2025)

# Historical bootstrap (random sampling from 1928-2023)
bootstrap = HistoricalEngine(use_provided_data=False)
returns = bootstrap.generate_returns(10_000, 30)

# Check bear market years
bears = engine.get_bear_market_years(2025, 30)
# [2031, 2038, 2050]
```

#### Data Coverage
- **Projections**: 71 years (2000-2070) with market phase labels and bear market flags
- **Historical**: 96 annual S&P 500 returns (1928-2023) using block bootstrap (block_size=5)

---

### `enhanced_monte_carlo.py`

**Purpose**: State-of-the-art Monte Carlo techniques for maximum simulation realism. Contains 15+ advanced techniques organized in 4 implementation tiers.

**Location**: `src/retire/engine/enhanced_monte_carlo.py` (~4,500 lines)

#### Technique Tiers

| Tier | Techniques | Benefit |
|------|-----------|---------|
| **Tier 1** — Quick Wins | Antithetic Variates, Control Variates, Neyman Allocation | 50-90% variance reduction |
| **Tier 2** — Medium | Importance Sampling, Enhanced Sobol, Mixture Distribution | 2-10× efficiency |
| **Tier 3** — Advanced | Enhanced Regime Switching, Hamiltonian MC | Full market dynamics |
| **Tier 4** — Gen3 | Brownian Bridge, Heston SV, Vine Copula, Merton Jump Diffusion, EVT | Research-grade |

#### Key Classes

- `EnhancedMonteCarloEngine` — Main entry point with `dynamics_model` selector
- `MertonJumpDiffusion` — Sudden price gap modeling
- `HestonStochasticVolatility` — Time-varying volatility (continuous)
- `VineCopula` — Flexible multi-asset dependency structure
- `ImportanceSampling` — Oversamples failure paths
- `BrownianBridge` — Optimal QMC dimension assignment

#### Integration

The `Simulator` uses this module when `SimulationConfig.dynamics_model` is set to a value other than `"none"`.

---

### `asset_allocation.py`

**Purpose**: Per-account asset allocation with Cholesky-correlated multi-asset-class returns across 6 asset classes.

**Location**: `src/retire/engine/asset_allocation.py`

#### Asset Classes

| Class | Key | Mean | Std Dev |
|-------|-----|------|---------|
| US Equity | `us_equity` | 7.0% | 16.0% |
| Int'l Equity | `intl_equity` | 6.0% | 18.0% |
| US Bond | `us_bond` | 2.5% | 5.0% |
| TIPS | `tips` | 2.0% | 6.0% |
| Cash | `cash` | 1.0% | 1.0% |
| REIT | `reit` | 6.0% | 20.0% |

#### Key Classes

##### `AssetAllocation`

```python
@dataclass
class AssetAllocation:
    weights: dict[str, float]  # Must sum to ~1.0

    @property
    def expected_return(self) -> float: ...

    @property
    def expected_volatility(self) -> float: ...
```

##### `CorrelatedReturnGenerator`

```python
class CorrelatedReturnGenerator:
    def __init__(self, seed: Optional[int] = None) -> None: ...
    def generate(self, n_simulations: int, n_years: int) -> dict[str, NDArray]: ...
    def generate_portfolio_returns(self, allocation: AssetAllocation, n_simulations: int, n_years: int) -> NDArray: ...
    def generate_account_returns(self, allocations: list[AssetAllocation], n_simulations: int, n_years: int) -> list[NDArray]: ...
```

#### Presets & Functions

```python
ALLOCATION_AGGRESSIVE  = AssetAllocation({"us_equity": 0.70, "intl_equity": 0.15, "us_bond": 0.10, "reit": 0.05})
ALLOCATION_MODERATE    = AssetAllocation({"us_equity": 0.45, "intl_equity": 0.10, "us_bond": 0.35, "tips": 0.05, "reit": 0.05})
ALLOCATION_CONSERVATIVE = AssetAllocation({"us_equity": 0.25, "intl_equity": 0.05, "us_bond": 0.50, "tips": 0.15, "cash": 0.05})

def glide_path(current_age: int, retirement_age: int, life_expectancy: int, year_offset: int = 0) -> AssetAllocation:
    """Target-date style glide path: 90% equity at 25, linearly decreasing to 30% at life_expectancy."""
```

#### Usage Example

```python
from retire.engine.asset_allocation import CorrelatedReturnGenerator, ALLOCATION_MODERATE, glide_path

gen = CorrelatedReturnGenerator(seed=42)

# Portfolio returns for moderate allocation
returns = gen.generate_portfolio_returns(ALLOCATION_MODERATE, n_simulations=10_000, n_years=30)

# Age-appropriate allocation
alloc = glide_path(current_age=45, retirement_age=65, life_expectancy=95, year_offset=10)
print(alloc.weights)
# {'us_equity': 0.51, 'intl_equity': 0.17, 'us_bond': 0.22, 'tips': 0.10}
```

---

### `stochastic_inflation.py`

**Purpose**: Models inflation as an AR(1) process with realistic autocorrelation, replacing deterministic constant-inflation assumptions.

**Location**: `src/retire/engine/stochastic_inflation.py`

#### Key Class: `StochasticInflationModel`

```python
class StochasticInflationModel:
    def __init__(
        self,
        mean: float = 0.03,           # Long-run CPI average
        std: float = 0.035,           # Historical CPI volatility
        autocorrelation: float = 0.65, # AR(1) persistence
        floor: float = -0.03,         # Deflation cap
        ceiling: float = 0.15,        # Hyperinflation cap
        seed: Optional[int] = None,
    ) -> None: ...

    def generate(self, n_simulations: int, n_years: int, initial_inflation: Optional[float] = None) -> NDArray: ...
    def generate_cumulative(self, n_simulations: int, n_years: int, initial_inflation: Optional[float] = None) -> NDArray: ...
```

#### Helper Function

```python
def adjust_brackets_for_stochastic_inflation(
    bracket_amounts: list[float],
    inflation_path: NDArray,
    year_idx: int,
) -> list[float]:
    """Adjust tax bracket thresholds using actual stochastic inflation path."""
```

#### Usage Example

```python
from retire.engine.stochastic_inflation import StochasticInflationModel

model = StochasticInflationModel(seed=42)
annual = model.generate(n_simulations=10_000, n_years=30)
cumulative = model.generate_cumulative(n_simulations=10_000, n_years=30)

# Year 20 cumulative inflation factor (price level relative to year 0)
print(f"Median 20-year inflation factor: {np.median(cumulative[:, 19]):.2f}")
# ~1.81 (prices roughly double in 20 years at ~3%)
```

---

### `tax_engine.py`

**Purpose**: Comprehensive federal and state income tax calculator with progressive brackets, capital gains stacking, NIIT, SS taxation, and inflation-adjusted brackets using Decimal precision.

**Location**: `src/retire/engine/tax_engine.py`

#### Key Class: `TaxEngine`

```python
class TaxEngine:
    def __init__(
        self,
        filing_status: str = "married_filing_jointly",  # "single" | "head_of_household"
        state: str = "CA",
        inflation_rate: float = 0.03,
    ) -> None: ...

    @classmethod
    def from_scenario(cls, scenario) -> "TaxEngine": ...

    def calculate_federal_tax(self, ordinary_income: float, capital_gains: float = 0, year_offset: int = 0) -> float: ...
    def calculate_federal_tax_vectorized(self, ordinary_incomes: NDArray, capital_gains: NDArray, year_offset: int = 0) -> NDArray: ...
    def calculate_state_tax(self, taxable_income: float, year_offset: int = 0) -> float: ...
    def calculate_state_tax_vectorized(self, taxable_incomes: NDArray, year_offset: int = 0) -> NDArray: ...
    def calculate_ss_taxation(self, ss_income: float, other_income: float, year_offset: int = 0) -> float: ...
    def calculate_ss_taxation_vectorized(self, ss_income: NDArray, other_income: NDArray, year_offset: int = 0) -> NDArray: ...
    def get_bracket_space(self, current_income: float, year_offset: int = 0) -> float: ...
    def get_marginal_rate(self, taxable_income: float, year_offset: int = 0) -> float: ...
```

#### Tax Features
- **Federal**: 7 brackets (10%–37%) for Single, MFJ, Head of Household
- **Capital gains**: 3 brackets (0%/15%/20%) properly stacked on ordinary income
- **NIIT**: 3.8% on investment income above $200K/$250K MAGI
- **Additional Medicare**: 0.9% on earned income above thresholds
- **SS taxation**: Provisional income formula with two-tier thresholds (up to 85% taxable)
- **State**: 50 states + DC, with progressive brackets where available
- **Inflation**: All brackets inflation-adjusted via `year_offset`

#### Usage Example

```python
from retire.engine.tax_engine import TaxEngine

tax = TaxEngine(filing_status="married_filing_jointly", state="CA")

# Federal tax on $150K ordinary income + $50K capital gains, 10 years out
federal = tax.calculate_federal_tax(150_000, capital_gains=50_000, year_offset=10)

# How much room in current tax bracket?
space = tax.get_bracket_space(current_income=80_000, year_offset=5)

# Marginal rate for Roth conversion planning
rate = tax.get_marginal_rate(taxable_income=120_000)
```

---

### `withdrawal.py`

**Purpose**: Implements 5 withdrawal strategies for the distribution phase, plus IRMAA modeling and tax-efficient withdrawal ordering.

**Location**: `src/retire/engine/withdrawal.py`

#### Withdrawal Strategies

##### 1. `FixedPercentageStrategy` — Classic 4% Rule

```python
class FixedPercentageStrategy(WithdrawalStrategy):
    def __init__(self, withdrawal_rate: float = 0.04): ...
    def calculate_withdrawal(self, portfolio_balance, initial_balance, year, inflation_cumulative, prior_withdrawal) -> float: ...
    def calculate_withdrawal_vectorized(self, portfolio_balance: NDArray, initial_balance: NDArray, year: int, inflation_cumulative: float, **kwargs) -> NDArray: ...
```

Withdraws `rate × initial_balance × inflation_cumulative`. Capped at portfolio balance.

##### 2. `FixedDollarStrategy` — Fixed Dollar Amount

```python
class FixedDollarStrategy(WithdrawalStrategy):
    def __init__(self, annual_amount: float): ...
```

Withdraws a fixed dollar amount, inflation-adjusted each year.

##### 3. `DynamicPercentageStrategy` — Guyton-Klinger

```python
class DynamicPercentageStrategy(WithdrawalStrategy):
    def __init__(
        self,
        initial_rate: float = 0.05,
        floor_rate: float = 0.04,
        ceiling_rate: float = 0.06,
        adjustment_threshold: float = 0.20,
        adjustment_amount: float = 0.10,
        inflation_rate: float = 0.03,
    ): ...
```

Adjusts withdrawals based on portfolio performance: reduce by 10% if rate exceeds ceiling, increase by 10% if below floor.

##### 4. `GuardrailsStrategy` — Spending Guardrails

```python
class GuardrailsStrategy(WithdrawalStrategy):
    def __init__(
        self,
        initial_rate: float = 0.05,
        upper_guardrail: float = 0.06,
        lower_guardrail: float = 0.04,
        adjustment_to_rate: float = 0.045,
        inflation_rate: float = 0.03,
    ): ...
```

When the implied withdrawal rate breaches upper or lower guardrails, spending adjusts to the target rate.

##### 5. `VariablePercentageStrategy` — VPW

```python
class VariablePercentageStrategy(WithdrawalStrategy):
    def __init__(self, life_expectancy: int = 95): ...
```

Uses annuity factor formula: `rate = 1 / annuity_pv_factor` where `annuity_pv_factor = (1 - (1+r)^-n) / r`. Rate increases as years remaining decreases. Floor 3%, ceiling 15%.

#### Factory Function

```python
def get_withdrawal_strategy(strategy_type: WithdrawalStrategyType, **kwargs) -> WithdrawalStrategy:
    """Create strategy from enum type and keyword arguments."""
```

#### `WithdrawalOptimizer`

Tax-efficient withdrawal ordering across account types:

```python
class WithdrawalOptimizer:
    def __init__(self, pretax_balance, roth_balance, taxable_balance, taxable_cost_basis): ...

    def calculate_optimal_withdrawal(
        self, target_amount, rmd_amount, tax_engine, year_offset=0, ss_income=0.0,
    ) -> dict:
        """Order: RMDs → Taxable → Pre-tax (fill brackets) → Roth"""
```

#### IRMAA Functions

```python
def get_irmaa_threshold(is_married: bool = False) -> float: ...
def get_irmaa_surcharge(magi: float, is_married: bool = False) -> float: ...
def get_irmaa_safe_income(current_income: float, is_married: bool = False) -> tuple[float, float]: ...
def get_irmaa_impact_analysis(proposed_income: float, is_married: bool = False, current_age: int = 63) -> dict: ...
```

---

### `rmd.py`

**Purpose**: Required Minimum Distribution calculator using IRS Uniform Lifetime Table with SECURE 2.0 Act age rules.

**Location**: `src/retire/engine/rmd.py`

#### Key Class: `RMDCalculator`

```python
class RMDCalculator:
    def __init__(self, birth_year: int = 1960, expected_return: float = None, inflation_rate: float = None) -> None: ...

    @classmethod
    def from_scenario(cls, scenario) -> "RMDCalculator": ...

    def calculate(self, age: int, pretax_balance: float) -> float: ...
    def calculate_vectorized(self, age: int, pretax_balances: NDArray) -> NDArray: ...
    def calculate_lifetime_rmds(self, start_age: int, initial_balance: float, annual_return: float = None, inflation_rate: float = None) -> list[dict]: ...
    def get_distribution_period(self, age: int) -> float: ...
    def years_until_rmd(self, current_age: int) -> int: ...
    def rmd_as_percentage(self, age: int) -> float: ...
```

#### SECURE 2.0 RMD Start Ages

| Birth Year | RMD Start Age |
|-----------|---------------|
| ≤ 1950 | 72 |
| 1951–1959 | 73 |
| ≥ 1960 | 75 |

#### Usage Example

```python
from retire.engine.rmd import RMDCalculator

calc = RMDCalculator(birth_year=1960)

# No RMD before age 75
assert calc.calculate(74, 1_000_000) == 0.0

# RMD at age 75 (divisor = 24.6)
rmd = calc.calculate(75, 1_000_000)
print(f"RMD at 75: ${rmd:,.0f}")  # $40,650

# Lifetime RMD projection
projections = calc.calculate_lifetime_rmds(start_age=70, initial_balance=1_000_000)
for p in projections[:5]:
    print(f"Age {p['age']}: RMD ${p['rmd']:,.0f} ({p['rmd_rate']:.1%})")
```

---

### `social_security.py`

**Purpose**: Full Social Security benefit calculation including AIME, PIA, early/late claiming adjustments, spousal benefits, survivor benefits, and lifetime NPV analysis.

**Location**: `src/retire/engine/social_security.py`

#### Key Class: `SocialSecurityCalculator`

```python
class SocialSecurityCalculator:
    def __init__(
        self, birth_year: int = 1960, life_expectancy: int = 95,
        discount_rate: float = 0.03, cola_rate: float = 0.02,
        wage_growth_rate: float = 0.035, bend_point_cola: float = 0.025,
    ) -> None: ...

    @classmethod
    def from_scenario(cls, scenario) -> "SocialSecurityCalculator": ...

    def calculate_aime(self, earnings_history: list[EarningsRecord], reference_year: int = 2024) -> float: ...
    def calculate_pia(self, aime: float, reference_year: int = 2024) -> float: ...
    def calculate_benefit_at_age(self, pia: float, claiming_age: int) -> float: ...
    def calculate_full_benefit(self, earnings_history=None, estimated_pia=None) -> SSBenefit: ...
    def calculate_spousal_benefit(self, higher_earner_pia, lower_earner_pia, claiming_age) -> float: ...
    def calculate_survivor_benefit(self, deceased_pia, survivor_claiming_age) -> float: ...
    def estimate_benefit_from_income(self, current_annual_income: float, years_worked: int = 35) -> float: ...
```

#### Data Types

```python
@dataclass
class SSBenefit:
    aime: float                          # Average Indexed Monthly Earnings
    pia: float                           # Primary Insurance Amount (monthly at FRA)
    benefit_at_age: dict[int, float]     # Monthly benefit by claiming age (62-70)
    optimal_claiming_age: int            # Highest NPV claiming age
    optimal_monthly_benefit: float
    lifetime_value: dict[int, float]     # NPV of benefits by claiming age
```

#### Usage Example

```python
from retire.engine.social_security import SocialSecurityCalculator

calc = SocialSecurityCalculator(birth_year=1965, life_expectancy=90)

# Quick estimate from current income
pia = calc.estimate_benefit_from_income(current_annual_income=150_000, years_worked=30)
print(f"Estimated PIA: ${pia:,.0f}/month")

# Benefit at different claiming ages
for age in [62, 67, 70]:
    benefit = calc.calculate_benefit_at_age(pia, claiming_age=age)
    print(f"  Age {age}: ${benefit:,.0f}/month")

# Full analysis with optimal claiming
result = calc.calculate_full_benefit(estimated_pia=pia)
print(f"Optimal claiming age: {result.optimal_claiming_age}")
print(f"Lifetime NPV at optimal: ${result.lifetime_value[result.optimal_claiming_age]:,.0f}")
```

---

### `rebalancing.py`

**Purpose**: Portfolio rebalancing with periodic and threshold-based triggers, tax-aware execution, and vectorized multi-simulation support.

**Location**: `src/retire/engine/rebalancing.py`

#### Key Classes & Functions

```python
class RebalanceFrequency(str, Enum):
    NEVER = "never"
    ANNUAL = "annual"
    SEMI_ANNUAL = "semi_annual"
    QUARTERLY = "quarterly"
    THRESHOLD = "threshold"

class RebalanceConfig:
    def __init__(self, frequency=ANNUAL, drift_threshold=0.05, tax_aware=True): ...
    def should_rebalance(self, year: int) -> bool: ...

def calculate_drift(current_weights: dict, target_weights: dict) -> float: ...

def rebalance_accounts(
    pretax_balance, roth_balance, taxable_balance, hsa_balance,
    target_pretax_pct, target_roth_pct, target_taxable_pct, target_hsa_pct,
    config: RebalanceConfig,
) -> tuple[float, float, float, float, float]:
    """Returns (pretax, roth, taxable, hsa, realized_gains)."""

def rebalance_vectorized(
    pretax: NDArray, roth: NDArray, taxable: NDArray, hsa: NDArray,
    target_equity_pct: float = 0.60, drift_threshold: float = 0.05,
) -> tuple[NDArray, NDArray, NDArray, NDArray]: ...
```

#### Usage Example

```python
from retire.engine.rebalancing import RebalanceConfig, RebalanceFrequency

config = RebalanceConfig(
    frequency=RebalanceFrequency.THRESHOLD,
    drift_threshold=0.05,
    tax_aware=True,
)

if config.should_rebalance(year=5):
    new_balances = rebalance_accounts(
        pretax_balance=600_000, roth_balance=200_000,
        taxable_balance=150_000, hsa_balance=50_000,
        target_pretax_pct=0.60, target_roth_pct=0.20,
        target_taxable_pct=0.15, target_hsa_pct=0.05,
        config=config,
    )
```

---

### `dividend_yield.py`

**Purpose**: Models dividend and interest income separately from capital appreciation, enabling accurate tax treatment of qualified vs. ordinary dividends.

**Location**: `src/retire/engine/dividend_yield.py`

#### Yield Parameters

| Asset Class | Yield | Qualified % |
|-------------|-------|-------------|
| US Equity | 1.5% | 95% |
| Int'l Equity | 2.5% | 70% |
| US Bond | 4.0% | 0% (interest) |
| TIPS | 2.0% | 0% (interest) |
| Cash | 4.5% | 0% (interest) |
| REIT | 4.0% | 0% (ordinary) |

#### Key Functions

```python
def calculate_dividend_income(balance: float, asset_class: str = "us_equity", yield_override: Optional[float] = None) -> DividendIncome: ...
def calculate_portfolio_dividend_income(balances: dict[str, float]) -> DividendIncome: ...
def calculate_dividend_income_vectorized(balances: NDArray, dividend_yield: float = 0.02, qualified_pct: float = 0.60) -> tuple[NDArray, NDArray, NDArray]: ...
```

#### Data Types

```python
@dataclass
class DividendIncome:
    qualified_dividends: float     # Taxed at capital gains rates
    ordinary_dividends: float      # Taxed as ordinary income
    interest_income: float         # Taxed as ordinary income
    total_income: float

    @property
    def capital_gains_eligible(self) -> float: ...  # == qualified_dividends

    @property
    def ordinary_taxable(self) -> float: ...  # ordinary_dividends + interest_income
```

---

### `sequence_risk.py`

**Purpose**: Sequence-of-returns risk analysis based on Kitces/Pfau research. Identifies the critical "risk zone" around retirement and adjusts withdrawals accordingly.

**Location**: `src/retire/engine/sequence_risk.py`

#### Constants

- `RISK_ZONE_PRE_RETIREMENT_YEARS = 5`
- `RISK_ZONE_POST_RETIREMENT_YEARS = 10`

#### Key Functions

```python
def identify_risk_zone(current_age: int, retirement_age: int) -> dict[str, bool | int]:
    """Returns: in_risk_zone, in_pre_retirement_zone, in_post_retirement_zone,
       years_to_retirement, years_in_retirement, risk_zone_years_remaining"""

def apply_sequence_risk_adjustment(
    withdrawal_rate: float, risk_info: dict, base_reduction: float = 0.005,
) -> float:
    """Reduce withdrawal rate by up to 0.5% during risk zone. Min 2%."""

def sequence_risk_adjusted_returns(
    returns: NDArray, years_since_retirement: int, risk_premium: float = 0.01,
) -> NDArray:
    """Apply conservative return adjustment during risk zone."""

def calculate_sequence_risk_score(
    returns: NDArray, withdrawal_rates: NDArray, years_in_retirement: int = 0,
) -> NDArray:
    """Per-simulation risk score using exponentially decaying weights (τ=7)."""
```

#### Usage Example

```python
from retire.engine.sequence_risk import identify_risk_zone, apply_sequence_risk_adjustment

risk = identify_risk_zone(current_age=63, retirement_age=65)
# {'in_risk_zone': True, 'in_pre_retirement_zone': True, ...}

adjusted_rate = apply_sequence_risk_adjustment(
    withdrawal_rate=0.04, risk_info=risk,
)
print(f"Adjusted rate: {adjusted_rate:.3f}")  # ~0.037
```

---

### `fica.py`

**Purpose**: FICA payroll tax modeling (Social Security + Medicare) for the accumulation phase, including Additional Medicare Tax.

**Location**: `src/retire/engine/fica.py`

#### 2024 Parameters

| Component | Employee Rate | Employer Rate | Cap / Threshold |
|-----------|-------------|---------------|-----------------|
| OASDI (Social Security) | 6.2% | 6.2% | $168,600 wage base |
| Medicare | 1.45% | 1.45% | No cap |
| Additional Medicare | 0.9% | — | $200K single / $250K MFJ |

#### Key Functions

```python
def calculate_fica(
    gross_wages: float, ytd_wages: float = 0.0,
    filing_status: str = "single", year_offset: int = 0,
    inflation_rate: float = 0.03,
) -> FICAResult: ...

def effective_fica_rate(
    gross_wages: float, filing_status: str = "single",
    year_offset: int = 0, inflation_rate: float = 0.03,
) -> float: ...
```

#### Data Types

```python
@dataclass(frozen=True)
class FICAResult:
    employee_oasdi: float
    employee_medicare: float
    employee_additional_medicare: float
    employer_oasdi: float
    employer_medicare: float
    total_employee: float
    total_employer: float
    total_fica: float
```

#### Usage Example

```python
from retire.engine.fica import calculate_fica, effective_fica_rate

result = calculate_fica(gross_wages=200_000, filing_status="married_filing_jointly")
print(f"Employee FICA: ${result.total_employee:,.2f}")
print(f"Employer FICA: ${result.total_employer:,.2f}")

rate = effective_fica_rate(200_000, filing_status="single")
print(f"Effective employee rate: {rate:.2%}")  # ~7.45%
```

---

### `protocols.py`

**Purpose**: Defines 6 runtime-checkable Protocol interfaces for all pluggable sub-engines, enabling type-safe duck typing without inheritance.

**Location**: `src/retire/engine/protocols.py`

#### Protocol Definitions

| Protocol | Key Methods | Implementors |
|----------|------------|--------------|
| `ReturnEngine` | `generate_returns(n_sims, n_years) → NDArray` | `MonteCarloEngine`, `HistoricalEngine`, `EnhancedMonteCarloEngine` |
| `TaxCalculator` | `calculate_federal_tax()`, `calculate_state_tax()`, `get_bracket_space()`, `get_marginal_rate()` | `TaxEngine` |
| `RMDEngine` | `calculate(age, balance)`, `calculate_vectorized(age, balances)` | `RMDCalculator` |
| `SocialSecurityEngine` | `calculate_monthly_benefit(claiming_age, pia)` | `SocialSecurityCalculator` |
| `WithdrawalEngine` | `calculate_withdrawal(balance, initial, year, inflation, prior)` | All 5 strategy classes |
| `InflationEngine` | `generate(n_sims, n_years) → NDArray` | `StochasticInflationModel` |

All protocols use `@runtime_checkable` for `isinstance()` verification.

---

## Model Modules

---

### `scenario.py`

**Purpose**: Root configuration model containing all parameters for a retirement simulation.

**Location**: `src/retire/models/scenario.py`

#### Enums

```python
class FilingStatus(str, Enum):
    SINGLE = "single"
    MARRIED_FILING_JOINTLY = "married_filing_jointly"
    MARRIED_FILING_SEPARATELY = "married_filing_separately"
    HEAD_OF_HOUSEHOLD = "head_of_household"
    QUALIFYING_WIDOW = "qualifying_widow"

class WithdrawalStrategy(str, Enum):
    FIXED_PERCENTAGE = "fixed_percentage"
    FIXED_DOLLAR = "fixed_dollar"
    DYNAMIC_PERCENTAGE = "dynamic_percentage"
    GUARDRAILS = "guardrails"
    VARIABLE_PERCENTAGE = "variable_percentage"

class ReturnModel(str, Enum):
    MONTE_CARLO = "monte_carlo"
    HISTORICAL_SEQUENCE = "historical_sequence"
    PROVIDED_PROJECTIONS = "provided_projections"
```

#### Validators
- `expected_return` — must be in [-0.5, 0.5]
- `withdrawal_rate` — must be in [0.01, 0.15]
- `name` — must not be empty
- Model validator: spouse accounts require a spouse

#### Caching
Balance properties (`total_balance`, `pretax_balance`, etc.) use an internal `_balance_cache` dict that clears on model changes.

---

### `person.py`

**Purpose**: Person demographics, Social Security claiming parameters, and SSA Full Retirement Age calculation.

**Location**: `src/retire/models/person.py`

#### Validators
- `name` — not empty
- `ss_claiming_age` — [62, 70]
- `retirement_age` — [50, 80]
- `life_expectancy` — [70, 120]
- Model validator: `life_expectancy > retirement_age`

#### Computed Fields

| Field | Description |
|-------|-------------|
| `current_age` | Calculated from `birth_date` and today |
| `years_to_retirement` | `max(0, retirement_age - current_age)` |
| `full_retirement_age` | SSA FRA by birth year (65/66/67) |
| `full_retirement_age_months` | Precise FRA in total months |

---

### `account.py`

**Purpose**: Investment account model with 10 account types, tax treatment classification, contribution limits, and expense ratio tracking.

**Location**: `src/retire/models/account.py`

#### Account Types (10)

| Type | Tax Treatment | 2024 Limit (< 50) | 2024 Limit (≥ 50) |
|------|---------------|-------|-------|
| `traditional_401k` | Pre-tax | $23,000 | $30,500 |
| `roth_401k` | Tax-free | $23,000 | $30,500 |
| `traditional_ira` | Pre-tax | $7,000 | $8,000 |
| `roth_ira` | Tax-free | $7,000 | $8,000 |
| `taxable_brokerage` | Taxable | ∞ | ∞ |
| `hsa` | Tax-free | $4,150 | $5,150 |
| `traditional_403b` | Pre-tax | — | — |
| `roth_403b` | Tax-free | — | — |
| `traditional_457b` | Pre-tax | — | — |
| `roth_457b` | Tax-free | — | — |

#### Expense Ratio Constants

```python
EXPENSE_RATIO_ULTRA_LOW   = 0.0003  # 0.03% — Fidelity ZERO
EXPENSE_RATIO_INDEX_FUND  = 0.0004  # 0.04% — Vanguard VTSAX
EXPENSE_RATIO_TARGET_DATE = 0.0015  # 0.15% — Target Retirement
EXPENSE_RATIO_ACTIVE_LOW  = 0.005   # 0.50% — Low-cost active
EXPENSE_RATIO_ACTIVE_HIGH = 0.01    # 1.00% — Typical active
EXPENSE_RATIO_MAX         = 0.05    # 5.00% — Maximum allowed
```

---

### `simulation.py`

**Purpose**: Result models for simulation output, including yearly snapshots, individual runs, and aggregated statistics.

**Location**: `src/retire/models/simulation.py`

#### `YearlySnapshot`

Per-year financial state for a single simulation run:

| Category | Fields |
|----------|--------|
| **Balances** | `pretax_balance`, `roth_balance`, `taxable_balance`, `hsa_balance` |
| **Cash flows** | `contributions`, `employer_match`, `withdrawals`, `rmd_amount`, `roth_conversion` |
| **Income** | `social_security_primary`, `social_security_spouse` |
| **Taxes** | `federal_tax`, `state_tax`, `capital_gains_tax`, `fica_tax` |
| **Market** | `investment_return_rate`, `inflation_rate` |
| **Derived** | `real_balance`, `spending_power` |

#### `SimulationRun`

A single MC path (one possible future):
- `run_id`, `success`, `years_lasted`, `final_balance`, `legacy_amount`
- `yearly_snapshots: list[YearlySnapshot]`

#### `SimulationResult`

Aggregated results with 40+ metrics. Key metric groups:
- **Core**: `success_rate`, `median_final_balance`, `mean_final_balance`
- **Percentiles**: p5 through p95 for final balances and yearly time series
- **Modern**: `mortality_weighted_success_rate`, `expected_shortfall`, `sequence_risk_score`, `spending_flexibility_score`
- **Graduated**: `average_funded_ratio`, `median_funded_ratio`, `partial_success_rate`
- **Legacy**: `probability_leave_inheritance`, `median_inheritance`
- **Safe withdrawal**: `safe_withdrawal_rate_90`, `safe_withdrawal_rate_95`

---

## Related Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) — System architecture and design decisions
- [API_REFERENCE.md](API_REFERENCE.md) — REST & Python API reference
- [README.md](../README.md) — Quick start guide
