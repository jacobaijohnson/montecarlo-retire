# API Reference

REST API for the Monte Carlo Retire. See [README.md](../README.md) for quick start.

**Base URL**: `http://localhost:8000/api`

---

## Contents

| Section | Description |
|---------|-------------|
| [Scenarios](#scenarios) | CRUD operations for retirement plans |
| [Simulations](#simulations) | Monte Carlo analysis endpoints |
| [AI Advisor](#ai-advisor) | Ollama-powered analysis |
| [Health](#health--status) | Service status checks |
| [Data Types](#data-types) | Enums and schema reference |
| [Errors](#error-handling) | Error codes and formats |

> **Auth**: Currently no authentication required. See [ENTERPRISE_ROADMAP.md](ENTERPRISE_ROADMAP.md) for multi-tenant auth plans.

---

## Scenarios

### List All Scenarios

Retrieve all saved retirement scenarios.

```http
GET /api/scenarios
```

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

### Get Scenario by ID

Retrieve a single scenario with full details.

```http
GET /api/scenarios/{id}
```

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
  "created_at": "2024-01-01T12:00:00Z",
  "updated_at": "2024-01-15T10:30:00Z"
}
```

**Response** `404 Not Found`
```json
{
  "detail": "Scenario not found: invalid_id"
}
```

---

### Create Scenario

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
      "name": "Jane's 401(k)",
      "account_type": "traditional_401k",
      "balance": 300000,
      "annual_contribution": 15000,
      "expense_ratio": 0.0004,
      "owner": "spouse"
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

### Update Scenario

Update an existing scenario.

```http
PUT /api/scenarios/{id}
Content-Type: application/json
```

**Request Body**: Same structure as Create Scenario

**Response** `200 OK`
```json
{
  "id": "20240101_120000",
  "message": "Scenario updated successfully"
}
```

---

### Delete Scenario

Delete a scenario by ID.

```http
DELETE /api/scenarios/{id}
```

**Response** `204 No Content`

**Response** `404 Not Found`
```json
{
  "detail": "Scenario not found: invalid_id"
}
```

---

### Duplicate Scenario

Create a copy of an existing scenario.

```http
POST /api/scenarios/{id}/duplicate
```

**Request Body** (optional)
```json
{
  "name": "My Plan - Copy"
}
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

## Simulations

### Run Simulation

Execute Monte Carlo simulation on a scenario.

```http
POST /api/simulations/{scenario_id}
Content-Type: application/json
```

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
| `sampling_method` | string | `latin_hypercube` | See [Sampling Methods](#sampling-methods) |
| `return_distribution` | string | `log_normal` | See [Distributions](#return-distributions) |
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

  "years": [0, 1, 2, ...],
  "balance_p5": [750000, 780000, ...],
  "balance_p25": [750000, 820000, ...],
  "balance_p50": [750000, 875000, ...],
  "balance_p75": [750000, 945000, ...],
  "balance_p95": [750000, 1050000, ...],

  "ruin_probability_by_year": [0, 0, 0.001, 0.003, ...],

  "sample_runs": [
    {
      "run_id": 0,
      "success": true,
      "final_balance": 1250000,
      "years_lasted": 51,
      "yearly_snapshots": [...]
    }
  ]
}
```

---

### Get Simulation Status

Check status of a running simulation (for async runs).

```http
GET /api/simulations/{scenario_id}/status
```

**Response** `200 OK`
```json
{
  "scenario_id": "20240101_120000",
  "status": "running",
  "progress": 0.45,
  "phase": "simulating",
  "current_year": 23,
  "total_years": 51,
  "eta_seconds": 12
}
```

---

### Run Sensitivity Analysis

Perform tornado analysis on scenario parameters.

```http
POST /api/simulations/{scenario_id}/sensitivity
Content-Type: application/json
```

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
    "Reducing withdrawal rate from 4% to 3.5% increases success by 8%",
    "Expected returns between 5-9% show moderate sensitivity"
  ]
}
```

---

## AI Advisor

### Get AI Analysis

Request AI-powered analysis of a scenario.

```http
POST /api/advisor/{scenario_id}/analyze
Content-Type: application/json
```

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
| `stream` | boolean | true/false | Stream response tokens |
| `question` | string | - | Required if type is `question` |

**Response** `200 OK` (non-streaming)
```json
{
  "analysis": "## Retirement Plan Analysis\n\nYour plan shows...",
  "model": "llama3.2:3b",
  "tokens_used": 450
}
```

**Response** (streaming) - Server-Sent Events
```
data: {"token": "##"}
data: {"token": " Retirement"}
data: {"token": " Plan"}
data: {"done": true, "tokens_used": 450}
```

---

### Ask Question

Ask a specific question about a scenario.

```http
POST /api/advisor/{scenario_id}/question
Content-Type: application/json
```

**Request Body**
```json
{
  "question": "Should I delay Social Security to age 70?",
  "model": "llama3.2:3b"
}
```

**Response** `200 OK`
```json
{
  "answer": "Based on your scenario, delaying Social Security...",
  "model": "llama3.2:3b"
}
```

---

### Check Ollama Status

Verify AI service availability.

```http
GET /api/advisor/status
```

**Response** `200 OK`
```json
{
  "connected": true,
  "models": ["llama3.2:3b", "mistral:7b", "codellama:13b"],
  "default_model": "llama3.2:3b"
}
```

**Response** `503 Service Unavailable`
```json
{
  "connected": false,
  "error": "Connection refused"
}
```

---

## Health & Status

### Health Check

Basic health check endpoint.

```http
GET /health
```

**Response** `200 OK`
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "timestamp": "2024-01-15T10:30:00Z"
}
```

---

### Detailed Status

Extended status with component health.

```http
GET /api/status
```

**Response** `200 OK`
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "components": {
    "database": "healthy",
    "ollama": "healthy",
    "cache": "healthy"
  },
  "scenarios_count": 5,
  "uptime_seconds": 3600
}
```

---

## Data Types

### Account Types

| Value | Description | Tax Treatment |
|-------|-------------|---------------|
| `traditional_401k` | Pre-tax employer plan | Taxed on withdrawal |
| `roth_401k` | After-tax employer plan | Tax-free withdrawal |
| `traditional_ira` | Pre-tax individual account | Taxed on withdrawal |
| `roth_ira` | After-tax individual account | Tax-free withdrawal |
| `taxable_brokerage` | Taxable investment account | Capital gains on gains |
| `hsa` | Health Savings Account | Tax-free for medical |

### Withdrawal Strategies

| Value | Description |
|-------|-------------|
| `fixed_percentage` | Classic 4% rule — fixed % of initial, inflation-adjusted |
| `fixed_dollar` | Fixed annual amount, inflation-adjusted |
| `guardrails` | Dynamic with 80% floor and 120% ceiling |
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

### Validation Error Format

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

## Rate Limiting

Currently no rate limiting is applied. For production deployments, consider:

- 100 requests/minute for scenario CRUD
- 10 requests/minute for simulations
- 5 requests/minute for AI endpoints

---

## Versioning

API version is included in the health check response. Breaking changes will increment the major version.

Current version: `1.0.0`
