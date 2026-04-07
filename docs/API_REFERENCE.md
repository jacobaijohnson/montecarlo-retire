# API Reference

Complete API reference for Monte Carlo Retire, covering REST endpoints, Python library API, and engine module interfaces.

**Base URL**: `http://localhost:8000/api`

---

## Table of Contents

- [REST API Endpoints](#rest-api-endpoints)
  - [Scenarios](#scenarios)
  - [Simulations](#simulations)
  - [AI Advisor](#ai-advisor)
  - [Health & Status](#health--status)
- [Python API](#python-api)
  - [Simulator](#simulator)
  - [SimulationConfig](#simulationconfig)
  - [Core Models](#core-models)
- [Engine Module APIs](#engine-module-apis)
- [Data Types Reference](#data-types-reference)
- [Error Handling](#error-handling)

> **Auth**: All API endpoints require a valid JWT issued by Better Auth. Include the token in the `Authorization: Bearer <token>` header. In `local` auth mode, authentication is bypassed for development.

---

## REST API Endpoints

### Scenarios

#### `GET /api/scenarios` — List All Scenarios

Retrieve all saved retirement scenarios.

**Response** `200 OK`
```json
{
  "scenarios": [
    {
      "id": "20240101_120000",
      "name": "My Retirement Plan",
      "total_balance": 1500000,
      "primary_age": 45,
      "retirement_age": 65,
      "created_at": "2024-01-01T12:00:00Z"
    }
  ],
  "count": 1
}
```

---

#### `GET /api/scenarios/{id}` — Get Scenario

Retrieve a single scenario with full details.

**Parameters**

| Name | Type | Description |
|------|------|-------------|
| `id` | string | Scenario ID (e.g., `20240101_120000`) |

**Response** `200 OK`
```json
{
  "id": "20240101_120000",
  "name": "My Retirement Plan",
  "primary": {
    "name": "John Doe",
    "birth_date": "1980-01-15",
    "current_age": 44,
    "retirement_age": 65,
    "life_expectancy": 95,
    "ss_claiming_age": 67,
    "estimated_ss_benefit": 2500,
    "state_of_residence": "CA"
  },
  "spouse": null,
  "accounts": [
    {
      "name": "401(k)",
      "account_type": "traditional_401k",
      "balance": 500000,
      "annual_contribution": 23000,
      "expense_ratio": 0.0004,
      "owner": "primary"
    }
  ],
  "expected_return": 0.07,
  "return_std_dev": 0.15,
  "inflation_rate": 0.03,
  "withdrawal_rate": 0.04,
  "withdrawal_strategy": "fixed_percentage",
  "annual_expenses": 80000,
  "filing_status": "single",
  "income_streams": [],
  "real_estate": [],
  "debts": [],
  "created_at": "2024-01-01T12:00:00Z",
  "updated_at": "2024-01-15T10:30:00Z"
}
```

**Response** `404 Not Found`
```json
{ "detail": "Scenario not found: invalid_id" }
```

---

#### `POST /api/scenarios` — Create Scenario

Create a new retirement scenario.

```http
POST /api/scenarios
Content-Type: application/json
```

**Request Body**
```json
{
  "name": "My Retirement Plan",
  "primary": {
    "name": "John Doe",
    "birth_date": "1980-01-15",
    "retirement_age": 65,
    "life_expectancy": 95,
    "ss_claiming_age": 67,
    "estimated_ss_benefit": 2500,
    "state_of_residence": "CA"
  },
  "spouse": {
    "name": "Jane Doe",
    "birth_date": "1982-06-20",
    "retirement_age": 65,
    "life_expectancy": 95,
    "ss_claiming_age": 67,
    "estimated_ss_benefit": 2000,
    "state_of_residence": "CA"
  },
  "accounts": [
    {
      "name": "John's 401(k)",
      "account_type": "traditional_401k",
      "balance": 500000,
      "annual_contribution": 23000,
      "expense_ratio": 0.0004,
      "owner": "primary"
    },
    {
      "name": "Roth IRA",
      "account_type": "roth_ira",
      "balance": 150000,
      "annual_contribution": 7000,
      "expense_ratio": 0.0003,
      "owner": "primary"
    }
  ],
  "expected_return": 0.07,
  "return_std_dev": 0.15,
  "inflation_rate": 0.03,
  "withdrawal_rate": 0.04,
  "withdrawal_strategy": "fixed_percentage",
  "annual_expenses": 100000,
  "filing_status": "married_filing_jointly"
}
```

**Response** `201 Created`
```json
{
  "id": "20240115_103000",
  "name": "My Retirement Plan",
  "message": "Scenario created successfully"
}
```

**Response** `422 Validation Error`
```json
{
  "detail": [
    {
      "loc": ["body", "withdrawal_rate"],
      "msg": "Withdrawal rate must be between 0.01 and 0.15",
      "type": "value_error"
    }
  ]
}
```

---

#### `PUT /api/scenarios/{id}` — Update Scenario

Update an existing scenario. Request body is the same structure as Create.

**Response** `200 OK`
```json
{ "id": "20240101_120000", "message": "Scenario updated successfully" }
```

---

#### `DELETE /api/scenarios/{id}` — Delete Scenario

**Response** `204 No Content`

**Response** `404 Not Found`
```json
{ "detail": "Scenario not found: invalid_id" }
```

---

#### `POST /api/scenarios/{id}/duplicate` — Clone Scenario

Create a copy of an existing scenario.

**Request Body** (optional)
```json
{ "name": "My Plan - Copy" }
```

**Response** `201 Created`
```json
{
  "id": "20240115_103001",
  "name": "My Retirement Plan - Copy",
  "message": "Scenario duplicated successfully"
}
```

---

### Simulations

#### `POST /api/simulations/{scenario_id}` — Run Simulation

Execute Monte Carlo simulation on a scenario.

**Request Body**
```json
{
  "num_simulations": 1000000,
  "random_seed": 42,
  "sampling_method": "latin_hypercube",
  "return_distribution": "log_normal",
  "calculate_modern_metrics": true
}
```

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `num_simulations` | integer | 1000000 | Number of simulations (50K-10M) |
| `random_seed` | integer | null | Seed for reproducibility |
| `sampling_method` | string | `latin_hypercube` | Sampling method (see [Sampling Methods](#sampling-methods)) |
| `return_distribution` | string | `log_normal` | Return distribution (see [Return Distributions](#return-distributions)) |
| `calculate_modern_metrics` | boolean | true | Include MWPS, CVaR, etc. |

**Response** `200 OK`
```json
{
  "scenario_id": "20240101_120000",
  "scenario_name": "My Retirement Plan",
  "num_simulations": 1000000,
  "simulation_years": 51,

  "success_rate": 0.923,
  "median_final_balance": 1250000,
  "mean_final_balance": 1450000,

  "percentile_5_balance": 150000,
  "percentile_10_balance": 350000,
  "percentile_25_balance": 750000,
  "percentile_75_balance": 1850000,
  "percentile_90_balance": 2500000,
  "percentile_95_balance": 2950000,

  "safe_withdrawal_rate_90": 0.038,
  "average_withdrawal": 85000,
  "average_effective_tax_rate": 0.18,

  "mortality_weighted_success_rate": 0.945,
  "expected_shortfall": -125000,
  "sequence_risk_score": 0.32,
  "spending_flexibility_score": 0.78,

  "years": [0, 1, 2, "..."],
  "balance_p5":  [750000, 780000, "..."],
  "balance_p25": [750000, 820000, "..."],
  "balance_p50": [750000, 875000, "..."],
  "balance_p75": [750000, 945000, "..."],
  "balance_p95": [750000, 1050000, "..."],

  "ruin_probability_by_year": [0, 0, 0.001, 0.003, "..."],

  "average_funded_ratio": 1.23,
  "median_funded_ratio": 1.15,
  "partial_success_rate": 0.95,

  "sample_runs": [
    {
      "run_id": 0,
      "success": true,
      "final_balance": 1250000,
      "years_lasted": 51,
      "yearly_snapshots": ["..."]
    }
  ]
}
```

---

#### `POST /api/simulations/{scenario_id}/sensitivity` — Sensitivity Analysis

Perform tornado analysis on scenario parameters.

**Request Body**
```json
{
  "num_simulations": 10000,
  "variables": [
    "expected_return",
    "withdrawal_rate",
    "inflation_rate",
    "retirement_age"
  ]
}
```

**Response** `200 OK`
```json
{
  "base_success_rate": 0.923,
  "tornado_data": {
    "variables": ["withdrawal_rate", "expected_return", "inflation_rate", "retirement_age"],
    "low_impacts": [-0.15, -0.12, -0.08, -0.05],
    "high_impacts": [0.08, 0.14, 0.06, 0.10]
  },
  "insights": [
    "Withdrawal rate has the highest impact on success rate",
    "Reducing withdrawal rate from 4% to 3.5% increases success by 8%"
  ]
}
```

---

### AI Advisor

#### `POST /api/advisor/{scenario_id}/analyze` — AI Analysis

Request AI-powered analysis of a scenario using local Ollama LLM.

**Request Body**
```json
{
  "analysis_type": "full",
  "model": "llama3.2:3b",
  "stream": false
}
```

| Parameter | Type | Options | Description |
|-----------|------|---------|-------------|
| `analysis_type` | string | `full`, `improvements`, `beginner`, `question` | Type of analysis |
| `model` | string | Any Ollama model | AI model to use |
| `stream` | boolean | true/false | Stream response tokens via SSE |
| `question` | string | — | Required if type is `question` |

**Response** `200 OK` (non-streaming)
```json
{
  "analysis": "## Retirement Plan Analysis\n\nYour plan shows...",
  "model": "llama3.2:3b",
  "tokens_used": 450
}
```

**Response** (streaming) — Server-Sent Events
```
data: {"token": "##"}
data: {"token": " Retirement"}
data: {"token": " Plan"}
data: {"done": true, "tokens_used": 450}
```

---

#### `POST /api/advisor/upload` — Upload Document

Upload a financial document for AI-assisted analysis. Documents are sanitized before processing.

**Request** `multipart/form-data`

| Field | Type | Description |
|-------|------|-------------|
| `file` | file | PDF, CSV, or text file to analyze |
| `scenario_id` | string | Associated scenario ID |

**Response** `200 OK`
```json
{
  "message": "Document processed successfully",
  "summary": "Extracted 3 accounts totaling $1.2M..."
}
```

---

#### `GET /api/advisor/status` — Ollama Status

Verify AI service availability.

**Response** `200 OK`
```json
{
  "connected": true,
  "models": ["llama3.2:3b", "mistral:7b"],
  "default_model": "llama3.2:3b"
}
```

---

### Health & Status

#### `GET /health` — Health Check

```json
{ "status": "healthy", "version": "1.0.0", "timestamp": "2024-01-15T10:30:00Z" }
```

#### `GET /api/status` — Detailed Status

```json
{
  "status": "healthy",
  "version": "1.0.0",
  "components": { "database": "healthy", "ollama": "healthy", "cache": "healthy" },
  "scenarios_count": 5,
  "uptime_seconds": 3600
}
```

---

## Python API

### Simulator

The primary entry point for running simulations programmatically.

```python
from retire.engine.simulator import Simulator, SimulationConfig
from retire.models.scenario import Scenario

# Create scenario
scenario = Scenario(
    name="My Plan",
    primary=Person(name="John", birth_date=date(1980, 1, 15)),
    accounts=[Account(name="401k", account_type="traditional_401k", balance=500000)],
    expected_return=0.07,
    return_std_dev=0.15,
    inflation_rate=0.03,
    withdrawal_rate=0.04,
)

# Configure simulation
config = SimulationConfig(
    num_simulations=100_000,
    random_seed=42,
    calculate_modern_metrics=True,
)

# Run
sim = Simulator(scenario, config)
result = sim.run()

print(f"Success rate: {result.success_rate:.1%}")
print(f"Median final balance: ${result.median_final_balance:,.0f}")
print(f"MWPS: {result.mortality_weighted_success_rate:.1%}")
```

**Constructor**: `Simulator(scenario: Scenario, config: SimulationConfig)`

Raises `AgeValidationError` if life expectancy ≤ current age.

**Methods**:
- `run() → SimulationResult` — Execute full Monte Carlo simulation
- Results are cached when `random_seed` is set (deterministic)

---

### SimulationConfig

```python
@dataclass
class SimulationConfig:
    num_simulations: int = 1000          # Number of MC paths
    random_seed: Optional[int] = None    # Seed for reproducibility
    progress_callback: Optional[ProgressCallback] = None  # Progress reporting
    use_antithetic_variates: bool = False # Variance reduction
    calculate_modern_metrics: bool = True # MWPS, CVaR, etc.
    use_parallel: bool = True            # Chunked parallel processing
    chunk_size: int = 100_000            # Chunk size for parallelism
    dynamics_model: str = "none"         # "none"|"mixture"|"jump_diffusion"|
                                         # "stochastic_vol"|"regime_switching"|
                                         # "filtered_historical"
    use_evt: bool = False                # Extreme Value Theory
    use_historical: bool = False         # Historical bootstrap returns
```

---

### Core Models

#### Scenario

Root configuration model for a retirement simulation.

```python
class Scenario(BaseModel):
    id: Optional[str]
    name: str
    description: str = ""

    # People
    primary: Person
    spouse: Optional[Person] = None

    # Accounts
    accounts: list[Account] = []

    # Returns
    return_model: ReturnModel = ReturnModel.MONTE_CARLO  # monte_carlo|historical_sequence|provided_projections
    expected_return: float = 0.07      # [-0.5, 0.5]
    return_std_dev: float = 0.15       # [0, 0.5]
    inflation_rate: float = 0.03       # [0, 0.2]

    # Withdrawal
    withdrawal_strategy: WithdrawalStrategy = WithdrawalStrategy.FIXED_PERCENTAGE
    withdrawal_rate: float = 0.04      # [0.01, 0.15]
    annual_expenses: float = 80000     # In today's dollars

    # Tax
    filing_status: FilingStatus = FilingStatus.MARRIED_FILING_JOINTLY
    include_state_tax: bool = True

    # Roth conversion
    roth_conversion_strategy: bool = False
    roth_conversion_limit: float = 50000
    roth_conversion_start_age: Optional[int] = None
    roth_conversion_end_age: Optional[int] = None

    # Additional modeling
    income_streams: list[IncomeStream] = []
    real_estate: list[RealEstateAsset] = []
    debts: list[Debt] = []
    healthcare_config: Optional[HealthcareConfig] = None
```

**Computed Properties**:
- `has_spouse → bool`
- `total_balance → float` (cached)
- `pretax_balance → float` (cached)
- `roth_balance → float` (cached)
- `taxable_balance → float` (cached)
- `hsa_balance → float` (cached)
- `weighted_expense_ratio → float` (cached)
- `net_worth → float` (accounts + real estate - debts)

---

#### Person

```python
class Person(BaseModel):
    name: str
    birth_date: date
    retirement_age: int = 65           # [50, 80]
    life_expectancy: int = 95          # [70, 120]
    ss_claiming_age: int = 67          # [62, 70]
    earnings_history: list[EarningsRecord] = []
    estimated_ss_benefit: Optional[float] = None  # Monthly at FRA
    state_of_residence: str = "CA"     # 2-letter state code
```

**Computed Fields**:
- `current_age → int`
- `years_to_retirement → int`
- `full_retirement_age → int` (SSA FRA by birth year)
- `full_retirement_age_months → int` (precise FRA in months)

---

#### Account

```python
class Account(BaseModel):
    name: str
    account_type: AccountType
    owner: str = "primary"             # "primary" or "spouse"
    balance: float                     # >= 0
    cost_basis: float = 0              # >= 0, <= balance
    annual_contribution: float = 0
    contribution_start_age: Optional[int] = None
    contribution_end_age: Optional[int] = None
    employer_match_percent: float = 0  # [0, 1]
    employer_match_limit: float = 0
    expense_ratio: float = 0.0         # [0, 0.05]
    provider: Optional[str] = None
```

**AccountType Enum**:

| Value | Tax Treatment |
|-------|---------------|
| `traditional_401k` | Pre-tax (taxed on withdrawal) |
| `roth_401k` | Tax-free (no tax on qualified withdrawal) |
| `traditional_ira` | Pre-tax |
| `roth_ira` | Tax-free |
| `taxable_brokerage` | Taxable (capital gains treatment) |
| `hsa` | Tax-free (for qualified medical) |
| `traditional_403b` | Pre-tax |
| `roth_403b` | Tax-free |
| `traditional_457b` | Pre-tax |
| `roth_457b` | Tax-free |

**Computed Fields**:
- `tax_treatment → TaxTreatment` (PRE_TAX / TAX_FREE / TAXABLE)
- `is_pretax → bool`
- `is_roth → bool`
- `unrealized_gains → float`
- `annual_expense_cost → float`

---

#### SimulationResult

```python
class SimulationResult(BaseModel):
    # Identity
    scenario_id: Optional[str]
    scenario_name: str
    num_simulations: int
    simulation_years: int

    # Core metrics
    success_rate: float                     # [0, 1]
    median_final_balance: float
    mean_final_balance: float

    # Percentile bands
    percentile_5_balance: float
    percentile_10_balance: float
    percentile_25_balance: float
    percentile_75_balance: float
    percentile_90_balance: float
    percentile_95_balance: float

    # Yearly time series (for charts)
    years: list[int]
    balance_p5: list[float]
    balance_p10: list[float]
    balance_p25: list[float]
    balance_p50: list[float]
    balance_p75: list[float]
    balance_p90: list[float]
    balance_p95: list[float]

    # Modern metrics
    mortality_weighted_success_rate: float   # MWPS
    expected_shortfall: float                # CVaR
    sequence_risk_score: float               # 0-100
    spending_flexibility_score: float        # 0-100
    safe_withdrawal_rate_90: float
    safe_withdrawal_rate_95: float

    # Graduated success (non-binary)
    average_funded_ratio: float
    median_funded_ratio: float
    partial_success_rate: float

    # Sample runs for visualization
    sample_runs: list[SimulationRun]
```

---

## Engine Module APIs

### CorrelatedReturnGenerator (`asset_allocation.py`)

```python
class CorrelatedReturnGenerator:
    def __init__(self, seed: Optional[int] = None) -> None: ...

    def generate(
        self,
        n_simulations: int,
        n_years: int,
    ) -> dict[str, NDArray]:
        """Returns dict mapping asset_class → (n_sims, n_years) array."""

    def generate_portfolio_returns(
        self,
        allocation: AssetAllocation,
        n_simulations: int,
        n_years: int,
    ) -> NDArray:
        """Returns (n_sims, n_years) weighted portfolio returns."""

    def generate_account_returns(
        self,
        allocations: list[AssetAllocation],
        n_simulations: int,
        n_years: int,
    ) -> list[NDArray]:
        """Returns list of (n_sims, n_years) per account."""
```

**Helper Functions**:
- `glide_path(current_age, retirement_age, life_expectancy, year_offset) → AssetAllocation`

---

### StochasticInflationModel (`stochastic_inflation.py`)

```python
class StochasticInflationModel:
    def __init__(
        self,
        mean: float = 0.03,
        std: float = 0.035,
        autocorrelation: float = 0.65,
        floor: float = -0.03,
        ceiling: float = 0.15,
        seed: Optional[int] = None,
    ) -> None: ...

    def generate(
        self,
        n_simulations: int,
        n_years: int,
        initial_inflation: Optional[float] = None,
    ) -> NDArray:
        """Returns (n_sims, n_years) annual inflation rates."""

    def generate_cumulative(
        self,
        n_simulations: int,
        n_years: int,
        initial_inflation: Optional[float] = None,
    ) -> NDArray:
        """Returns (n_sims, n_years) cumulative price index factors."""
```

---

### RebalanceConfig (`rebalancing.py`)

```python
class RebalanceConfig:
    def __init__(
        self,
        frequency: RebalanceFrequency = RebalanceFrequency.ANNUAL,
        drift_threshold: float = 0.05,
        tax_aware: bool = True,
    ) -> None: ...

    def should_rebalance(self, year: int) -> bool: ...

def rebalance_vectorized(
    pretax: NDArray, roth: NDArray, taxable: NDArray, hsa: NDArray,
    target_equity_pct: float = 0.60,
    drift_threshold: float = 0.05,
) -> tuple[NDArray, NDArray, NDArray, NDArray]: ...
```

---

### Dividend Functions (`dividend_yield.py`)

```python
def calculate_dividend_income(
    balance: float,
    asset_class: str = "us_equity",
    yield_override: Optional[float] = None,
) -> DividendIncome: ...

def calculate_portfolio_dividend_income(
    balances: dict[str, float],
) -> DividendIncome: ...

def calculate_dividend_income_vectorized(
    balances: NDArray,
    dividend_yield: float = 0.02,
    qualified_pct: float = 0.60,
) -> tuple[NDArray, NDArray, NDArray]:
    """Returns (total, qualified, ordinary) dividend arrays."""
```

---

### Sequence Risk Functions (`sequence_risk.py`)

```python
def identify_risk_zone(
    current_age: int,
    retirement_age: int,
) -> dict[str, bool | int]:
    """Returns dict with in_risk_zone, years_to_retirement, etc."""

def apply_sequence_risk_adjustment(
    withdrawal_rate: float,
    risk_info: dict,
    base_reduction: float = 0.005,
) -> float:
    """Returns adjusted withdrawal rate (min 2%)."""

def sequence_risk_adjusted_returns(
    returns: NDArray,
    years_since_retirement: int,
    risk_premium: float = 0.01,
) -> NDArray:
    """Returns adjusted (n_sims,) returns array."""
```

---

### FICA Functions (`fica.py`)

```python
def calculate_fica(
    gross_wages: float,
    ytd_wages: float = 0.0,
    filing_status: str = "single",
    year_offset: int = 0,
    inflation_rate: float = 0.03,
) -> FICAResult:
    """Returns FICAResult with employee/employer components."""

def effective_fica_rate(
    gross_wages: float,
    filing_status: str = "single",
    year_offset: int = 0,
    inflation_rate: float = 0.03,
) -> float:
    """Returns effective employee FICA rate as decimal."""
```

---

### Protocol Definitions (`protocols.py`)

Six runtime-checkable protocols for sub-engine interfaces:

```python
@runtime_checkable
class ReturnEngine(Protocol):
    def generate_returns(self, n_simulations: int, n_years: int) -> NDArray: ...

@runtime_checkable
class TaxCalculator(Protocol):
    def calculate_federal_tax(self, ordinary_income: float, capital_gains: float = 0, year_offset: int = 0) -> float: ...
    def calculate_federal_tax_vectorized(self, ordinary_incomes: NDArray, capital_gains: NDArray, year_offset: int = 0) -> NDArray: ...
    def calculate_state_tax(self, taxable_income: float, year_offset: int = 0) -> float: ...
    def calculate_state_tax_vectorized(self, taxable_incomes: NDArray, year_offset: int = 0) -> NDArray: ...
    def get_bracket_space(self, current_income: float, year_offset: int = 0) -> float: ...
    def get_marginal_rate(self, taxable_income: float, year_offset: int = 0) -> float: ...

@runtime_checkable
class RMDEngine(Protocol):
    def calculate(self, age: int, balance: float) -> float: ...
    def calculate_vectorized(self, age: int, balances: NDArray) -> NDArray: ...

@runtime_checkable
class SocialSecurityEngine(Protocol):
    def calculate_monthly_benefit(self, claiming_age: int, pia: float) -> float: ...

@runtime_checkable
class WithdrawalEngine(Protocol):
    def calculate_withdrawal(self, portfolio_balance: float, initial_balance: float, year: int, inflation_cumulative: float, prior_withdrawal: float) -> float: ...

@runtime_checkable
class InflationEngine(Protocol):
    def generate(self, n_simulations: int, n_years: int) -> NDArray: ...
```

---

## Data Types Reference

### Withdrawal Strategies

| Value | Description |
|-------|-------------|
| `fixed_percentage` | Classic 4% rule — fixed % of initial, inflation-adjusted |
| `fixed_dollar` | Fixed annual amount, inflation-adjusted |
| `guardrails` | Dynamic with floor and ceiling guardrails |
| `variable_percentage` | VPW — rate increases as horizon shortens |
| `dynamic_percentage` | Guyton-Klinger prosperity/preservation rules |

### Filing Status

| Value | Description |
|-------|-------------|
| `single` | Single filer |
| `married_filing_jointly` | Married filing together (MFJ) |
| `married_filing_separately` | Married filing separate (MFS) |
| `head_of_household` | Head of household |
| `qualifying_widow` | Qualifying surviving spouse |

### Sampling Methods

| Value | Description |
|-------|-------------|
| `latin_hypercube` | Stratified sampling (default, recommended) |
| `sobol` | Quasi-random low-discrepancy sequences |
| `historical` | Bootstrap from actual S&P 500 returns |
| `simple` | Pure random Monte Carlo |
| `median_latin_hypercube` | Conservative interval midpoints |

### Return Distributions

| Value | Description |
|-------|-------------|
| `log_normal` | Standard industry assumption (default) |
| `normal` | Symmetric Gaussian distribution |
| `student_t` | Fat-tailed (df=5) for stress testing |
| `historical` | Actual market return distribution |

---

## Error Handling

### HTTP Status Codes

| Code | Description |
|------|-------------|
| `200` | Success |
| `201` | Created |
| `204` | No Content (successful deletion) |
| `400` | Bad Request — invalid parameters |
| `404` | Not Found — resource doesn't exist |
| `422` | Validation Error — invalid data format |
| `500` | Internal Server Error |
| `503` | Service Unavailable — external service down |

### Error Response Format

```json
{
  "detail": "Human-readable error message",
  "error_code": "SCENARIO_NOT_FOUND",
  "timestamp": "2024-01-15T10:30:00Z"
}
```

### Validation Error Format (Pydantic)

```json
{
  "detail": [
    {
      "loc": ["body", "accounts", 0, "balance"],
      "msg": "Balance must be non-negative",
      "type": "value_error.number.not_ge",
      "ctx": {"limit_value": 0}
    }
  ]
}
```

---

## Related Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) — System architecture and design decisions
- [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) — Docker deployment guide
- [README.md](../README.md) — Quick start guide
