# Simulation Methodology

This document describes the data sources, mathematical assumptions, and
financial models used by Monte Carlo Retire.  It is intended for users who
want to understand how projections are generated and what limitations apply.

---

## 1. Historical Return Data

### 1.1 Equities — U.S. Stock Market (S&P 500 / CRSP)

| Property | Value |
| :------- | :---- |
| **Series** | Annual total returns (price appreciation + dividends reinvested) for the S&P 500 composite index and its precursors |
| **Coverage** | **1928 – 2023** (96 years) |
| **Source** | Aswath Damodaran's annual dataset (*Annual Returns on Stock, T.Bonds and T.Bills: 1928 – Current*), cross-referenced against CRSP / Ibbotson SBBI data |
| **Disagreements** | Where the two series differ (most notably 1939 total return), the Damodaran figure is used as primary; the discrepancy is logged as a data quality note |
| **Last refresh** | **2026-04-25** (covers calendar year 2023) |

### 1.2 Bonds — 10-Year U.S. Treasury

| Property | Value |
| :------- | :---- |
| **Series** | Annual total returns on 10-year constant-maturity U.S. Treasury bonds |
| **Coverage** | 1928 – 2023 |
| **Source** | Damodaran dataset (same as equities) |
| **Last refresh** | 2026-04-25 |

### 1.3 Inflation — CPI-U

| Property | Value |
| :------- | :---- |
| **Series** | Year-over-year change in the U.S. Consumer Price Index for All Urban Consumers (CPI-U, not seasonally adjusted) |
| **Coverage** | 1928 – 2023 |
| **Source** | U.S. Bureau of Labor Statistics, retrieved via Damodaran dataset |
| **Last refresh** | 2026-04-25 |

> **Note:** Data for calendar year 2024 and beyond is **not yet incorporated**.
> The next scheduled refresh is Q1 2027 (after BLS releases the full-year 2024
> CPI and CRSP finalises 2024 equity returns).

---

## 2. Return Models

### 2.1 Default — Log-Normal (Moment-Matched)

Monte Carlo Retire uses a **log-normal return model** as the default for all
Monte Carlo simulations.

Given the sample mean (μ̂) and sample standard deviation (σ̂) of the
historical log-returns series, the simulation draws from:

```
R_t ~ LogNormal(μ_LN, σ_LN)
```

where the log-normal parameters are moment-matched to the arithmetic mean and
standard deviation of the *raw* (non-log) return series:

```
σ_LN² = ln(1 + (σ̂ / (1 + μ̂))²)
μ_LN  = ln(1 + μ̂) - σ_LN² / 2
```

This ensures the *expected* simulated portfolio value grows at the correct
arithmetic mean while the *median* path reflects the correct geometric (CAGR)
mean — the most common error in retirement simulation tools is omitting the
variance drag adjustment (`- σ_LN² / 2`).

**Default calibration parameters** (1928–2023 data):

| Asset class | Arithmetic mean return | Standard deviation |
| :---------- | :--------------------- | :----------------- |
| U.S. equities | ~11.5 % | ~19.6 % |
| 10-yr Treasury | ~5.0 % | ~8.3 % |
| Inflation (CPI-U) | ~3.1 % | ~4.1 % |

*(Exact values are computed at runtime from the embedded historical series.)*

### 2.2 Alternative Return Models

The following additional models are available via the `return_model` simulation
parameter:

| Model | Description |
| :---- | :---------- |
| `historical_bootstrap` | Block bootstrap re-samples from the empirical historical series; preserves autocorrelation and fat tails |
| `regime_switching` | Two-state Markov regime model (expansion / contraction) calibrated to NBER recession dates |
| `jump_diffusion` | Log-normal base with Poisson-distributed crash jumps (λ, μ_jump, σ_jump calibrated to monthly CRSP data) |
| `garch` | GARCH(1,1) volatility clustering model |

---

## 3. Tax Tables

### 3.1 Federal Income Tax

| Property | Value |
| :------- | :---- |
| **Brackets** | IRS 2024 and 2025 marginal rate tables (10 %, 12 %, 22 %, 24 %, 32 %, 35 %, 37 %) |
| **Standard deduction** | 2024: $14,600 (single) / $29,200 (MFJ); 2025: $15,000 / $30,000 |
| **Projection method** | Post-2025 brackets are indexed to CPI-U annually at the historical average inflation rate (3.1 %) unless `inflation_rate` is explicitly set in the scenario |
| **LTCG / QDI rates** | 0 %, 15 %, 20 % based on taxable income thresholds (2024/2025 indexed forward) |
| **Source** | IRS Revenue Procedures 2023-34 (2024 tables) and 2024-40 (2025 tables) |

### 3.2 Additional Medicare Tax

* **0.9 %** surcharge applies only to **wages and self-employment income**
  above $200,000 (single) / $250,000 (MFJ).
* Does **not** apply to pension income, RMDs, or Social Security benefits.

### 3.3 IRMAA (Medicare Part B/D Surcharges)

IRMAA thresholds and surcharge amounts are modelled for each applicable year
using the `IRMAA_THRESHOLDS_BY_YEAR` table in
`src/retire/engine/tax_year_config.py`.  The lookup requires a `year`
parameter; using a single year's thresholds across a 30-year projection is
a known simplification that will be addressed in a future release.

### 3.4 Social Security Wage Base

The SS OASDI wage base is tracked per year via `SS_WAGE_BASE_HISTORY`
(source: SSA).  Future years are projected using the SSA Average Wage Index
(AWI) growth rate.

### 3.5 State Income Tax

A simplified flat-rate model is used for state taxes.  Users specify their
state's effective rate; the tool does not model graduated state brackets or
state-specific deductions.

---

## 4. Limitations and Disclaimers

> **Monte Carlo Retire is a financial planning tool, not financial advice.**
>
> Projections are based on historical data and mathematical models that may not
> reflect future market conditions.  Past returns are not indicative of future
> results.  The models do not account for:
>
> * Sequence-of-returns risk mitigation strategies not modelled in the scenario
> * Longevity risk beyond the user-specified planning horizon
> * Changes in tax law (brackets, rates, deductions) after 2025
> * Unexpected large expenses (healthcare, long-term care, family obligations)
> * State-specific Social Security taxation rules
> * The Windfall Elimination Provision (WEP) or Government Pension Offset (GPO)
>   *(scheduled for Phase 3.2)*
>
> Always consult a licensed financial planner (CFP®) or tax advisor (CPA)
> before making significant retirement decisions.

---

## 5. Data Refresh Schedule

| Dataset | Last updated | Next scheduled update |
| :------ | :----------- | :-------------------- |
| S&P 500 / equity returns | 2026-04-25 (through 2023) | Q1 2027 |
| 10-yr Treasury returns | 2026-04-25 (through 2023) | Q1 2027 |
| CPI-U inflation | 2026-04-25 (through 2023) | Q1 2027 |
| IRS tax brackets | 2026-04-25 (2024 & 2025 tables) | After IRS Rev. Proc. for 2026 |
| SS wage base | 2026-04-25 (through 2025) | October 2026 (SSA announcement) |
| IRMAA thresholds | 2026-04-25 (through 2025) | November 2026 (CMS announcement) |

---

*This document is maintained alongside the simulation engine source code in
`src/retire/engine/`.  When adding or updating a data source, update the table
above and commit both changes in the same diff.*
