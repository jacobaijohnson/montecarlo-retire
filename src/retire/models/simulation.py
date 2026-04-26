"""Simulation result models."""

from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

_DECIMAL_ZERO = Decimal("0")


def _coerce_decimal(v: object) -> Decimal:
    """Coerce any numeric input to Decimal via str() to avoid float artifacts."""
    if isinstance(v, Decimal):
        return v
    return Decimal(str(v))  # type: ignore[arg-type]


class YearlySnapshot(BaseModel):
    """Snapshot of financial state for a single year."""

    year: int
    age: int
    spouse_age: int | None = None

    # Account balances at end of year
    pretax_balance: float = 0
    roth_balance: float = 0
    taxable_balance: float = 0
    hsa_balance: float = 0

    @property
    def total_balance(self) -> float:
        """Total portfolio balance."""
        return self.pretax_balance + self.roth_balance + self.taxable_balance + self.hsa_balance

    # Cash flows during year
    contributions: float = 0
    employer_match: float = 0
    withdrawals: float = 0
    rmd_amount: float = 0
    roth_conversion: float = 0

    # Income sources
    social_security_primary: float = 0
    social_security_spouse: float = 0

    @property
    def total_social_security(self) -> float:
        """Combined SS income."""
        return self.social_security_primary + self.social_security_spouse

    # Taxes paid
    federal_tax: float = 0
    state_tax: float = 0
    capital_gains_tax: float = 0
    fica_tax: float = 0

    @property
    def total_tax(self) -> float:
        """Total taxes paid."""
        return self.federal_tax + self.state_tax + self.capital_gains_tax + self.fica_tax

    # Market performance
    investment_return_rate: float = 0
    inflation_rate: float = 0

    # Derived metrics
    real_balance: float = 0  # Inflation-adjusted total balance
    spending_power: float = 0  # After-tax income available


class SimulationRun(BaseModel):
    """A single simulation run (one possible future)."""

    run_id: int
    yearly_snapshots: list[YearlySnapshot]
    success: bool  # Did money last until end?
    years_lasted: int
    final_balance: float
    legacy_amount: float  # Balance at death


class SimulationResult(BaseModel):
    """Aggregated results from many simulation runs.

    Serialization note (Pydantic v2):
    Dollar-amount fields typed as Decimal are serialized as JSON strings by
    model_dump_json() / FastAPI response encoding — no custom json_encoders
    hook required (that API was removed in Pydantic v2.0).  Callers that
    previously expected JSON floats for balance fields should parse strings.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    scenario_id: Optional[str] = None
    scenario_name: str = ""
    num_simulations: int
    simulation_years: int

    # Success metrics — probabilities are dimensionless, stay float.
    success_rate: float = Field(ge=0, le=1)  # % of runs where money lasted
    median_years_lasted: float = 0

    # Final balance statistics — dollar amounts use Decimal.
    # Accepts float/int/str at input for back-compat with engine float64 output.
    median_final_balance: Decimal = _DECIMAL_ZERO
    mean_final_balance: Decimal = _DECIMAL_ZERO
    percentile_5_balance: Decimal = _DECIMAL_ZERO
    percentile_10_balance: Decimal = _DECIMAL_ZERO
    percentile_25_balance: Decimal = _DECIMAL_ZERO
    percentile_75_balance: Decimal = _DECIMAL_ZERO
    percentile_90_balance: Decimal = _DECIMAL_ZERO
    percentile_95_balance: Decimal = _DECIMAL_ZERO

    # Legacy statistics
    median_legacy: Decimal = _DECIMAL_ZERO
    mean_legacy: Decimal = _DECIMAL_ZERO

    # ── Decimal coercion: accept float/int/str for all dollar-amount fields ──
    @field_validator(
        "median_final_balance",
        "mean_final_balance",
        "percentile_5_balance",
        "percentile_10_balance",
        "percentile_25_balance",
        "percentile_75_balance",
        "percentile_90_balance",
        "percentile_95_balance",
        "median_legacy",
        "mean_legacy",
        mode="before",
    )
    @classmethod
    def _coerce_balance_fields(cls, v: object) -> Decimal:
        """Accept float64 from the engine; coerce to Decimal via str()."""
        return _coerce_decimal(v)

    # Yearly percentile bands for charts
    years: list[int] = Field(default_factory=list)
    balance_p5: list[float] = Field(default_factory=list)
    balance_p10: list[float] = Field(default_factory=list)
    balance_p25: list[float] = Field(default_factory=list)
    balance_p50: list[float] = Field(default_factory=list)
    balance_p75: list[float] = Field(default_factory=list)
    balance_p90: list[float] = Field(default_factory=list)
    balance_p95: list[float] = Field(default_factory=list)

    # Withdrawal percentiles
    withdrawal_p25: list[float] = Field(default_factory=list)
    withdrawal_p50: list[float] = Field(default_factory=list)
    withdrawal_p75: list[float] = Field(default_factory=list)

    # Sample runs for detailed visualization (e.g., 10 representative)
    sample_runs: list[SimulationRun] = Field(default_factory=list)

    # Additional analytics
    average_withdrawal: float = 0
    average_effective_tax_rate: float = 0
    rmd_stress_years: list[int] = Field(default_factory=list)  # Years RMD > needs

    # Modern metrics (post-2020 techniques)
    ruin_probability_by_year: list[float] = Field(default_factory=list)  # Sequence-of-returns risk
    safe_withdrawal_rate_90: float = 0  # WR that gives 90% success
    safe_withdrawal_rate_95: float = 0  # WR that gives 95% success

    # Mortality-Weighted Probability of Success (MWPS)
    mortality_weighted_success_rate: float = 0  # Success weighted by survival probability
    expected_shortfall: float = 0  # Average shortfall in failed scenarios (CVaR)

    # Spending Flexibility Score (0-100)
    spending_flexibility_score: float = 0  # How much spending can be cut if needed

    # Regime analysis
    worst_decade_return: float = 0
    best_decade_return: float = 0
    sequence_risk_score: float = 0  # 0-100, higher = more vulnerable to early losses

    # Legacy metrics
    probability_leave_inheritance: float = 0  # % chance of leaving > $100k
    median_inheritance: float = 0  # Median amount left at death

    # Graduated success metrics (Critical Fix #3 — replaces binary pass/fail)
    # Funded Ratio: how well-funded the retirement is on a continuous 0-∞ scale
    # 1.0 = exactly enough, >1.0 = surplus, <1.0 = shortfall
    average_funded_ratio: float = 0  # Mean funded ratio across all simulations
    median_funded_ratio: float = 0  # Median funded ratio
    funded_ratio_p10: float = 0  # 10th percentile (worst-case indicator)
    funded_ratio_p25: float = 0  # 25th percentile
    # Partial success rate: weighted 0–1 score per sim (not binary)
    # If money runs out at year 20 of 30, score = 20/30 = 0.667 instead of 0
    partial_success_rate: float = 0  # Average of per-simulation scores
    # Shortfall metrics
    average_shortfall_years: float = 0  # Avg years short in failed scenarios
    conditional_shortfall_pct: float = 0  # Avg % of retirement underfunded (failed only)

    # INSTITUTIONAL RISK METRICS (Vanguard/BlackRock/Fidelity style)

    # Value at Risk (VaR) - "What's the worst loss at X% confidence?"
    var_95_amount: float = 0  # Portfolio value at 5th percentile
    var_99_amount: float = 0  # Portfolio value at 1st percentile

    # Conditional VaR (CVaR/Expected Shortfall) - "Average loss in worst X% of cases"
    # This is preferred by institutions (BlackRock Aladdin) over VaR
    cvar_95_amount: float = 0  # Average portfolio value in worst 5%
    cvar_99_amount: float = 0  # Average portfolio value in worst 1%

    # CAPE-adjusted withdrawal rate
    cape_adjusted_withdrawal_rate: Optional[float] = None  # Adjusted based on CAPE ratio
    cape_adjustment_reason: str = ""  # Explanation for the adjustment

    # Comprehensive risk assessment
    risk_score: float = 0  # 0-100, higher = riskier
    risk_grade: str = ""  # A, B, C, D, F

    # Downside risk metrics
    max_drawdown: float = 0  # Largest peak-to-trough decline
    sortino_ratio: float = 0  # Return / downside deviation
    downside_deviation: float = 0  # Std dev of negative returns

    # Glide path information (if institutional glide path used)
    glide_path_philosophy: str = ""  # "to", "through", "extended_through", etc.
    equity_at_retirement: float = 0  # Equity allocation at retirement

    # Stress test results (if enabled)
    stress_test_survival: dict = Field(default_factory=dict)  # Scenario name → survives?
