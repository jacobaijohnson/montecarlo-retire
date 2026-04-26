"""Scenario model - the main configuration for a retirement simulation."""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from retire.models.person import Person
from retire.models.account import Account
from retire.models.income import IncomeStream
from retire.models.real_estate import RealEstateAsset
from retire.models.debt import Debt
from retire.models.healthcare import HealthcareConfig

_DECIMAL_ZERO = Decimal("0")
_D = Decimal  # shorthand for inline literals


def _coerce_decimal(v: object) -> Decimal:
    """Coerce float/int/str to Decimal via str() to avoid float artefacts."""
    if isinstance(v, Decimal):
        return v
    return Decimal(str(v))  # type: ignore[arg-type]


class FilingStatus(str, Enum):
    """IRS tax filing status options."""

    SINGLE = "single"
    MARRIED_FILING_JOINTLY = "married_filing_jointly"
    MARRIED_FILING_SEPARATELY = "married_filing_separately"
    HEAD_OF_HOUSEHOLD = "head_of_household"
    QUALIFYING_WIDOW = "qualifying_widow"

    @classmethod
    def from_string(cls, value: str) -> "FilingStatus":
        """Convert string to FilingStatus, with fallback."""
        value = value.lower().replace(" ", "_")
        try:
            return cls(value)
        except ValueError:
            # Default to single if unknown
            return cls.SINGLE


class WithdrawalStrategy(str, Enum):
    """Withdrawal strategy types."""

    FIXED_PERCENTAGE = "fixed_percentage"  # Classic 4% rule
    FIXED_DOLLAR = "fixed_dollar"  # Inflation-adjusted fixed amount
    DYNAMIC_PERCENTAGE = "dynamic_percentage"  # Guyton-Klinger
    GUARDRAILS = "guardrails"  # Spending adjustments based on portfolio
    VARIABLE_PERCENTAGE = "variable_percentage"  # VPW


class ReturnModel(str, Enum):
    """How to generate investment returns."""

    MONTE_CARLO = "monte_carlo"  # Random log-normal
    HISTORICAL_SEQUENCE = "historical_sequence"  # Bootstrap from history
    PROVIDED_PROJECTIONS = "provided_projections"  # User's 2000-2070 data


class GlidePathPhilosophy(str, Enum):
    """
    Institutional glide path philosophies.

    Each represents a different approach to asset allocation over time:
    - TO: BlackRock style - reaches target allocation AT retirement
    - THROUGH: Vanguard style - continues de-risking 7 years THROUGH retirement
    - EXTENDED_THROUGH: Fidelity style - continues 10-19 years past retirement
    - RISING_EQUITY: Kitces/Pfau research - equity rises AFTER retirement
    - STATIC: No glide path - maintain constant allocation
    """
    TO = "to"
    THROUGH = "through"
    EXTENDED_THROUGH = "extended_through"
    RISING_EQUITY = "rising_equity"
    STATIC = "static"


class RiskToleranceLevel(str, Enum):
    """Risk tolerance levels for glide path selection."""
    CONSERVATIVE = "conservative"
    MODERATE = "moderate"
    AGGRESSIVE = "aggressive"
    GROWTH = "growth"


class AnnuityStrategy(str, Enum):
    """Annuity integration strategies."""
    NONE = "none"
    INCOME_FLOOR = "income_floor"
    LIFEPATH_PAYCHECK = "lifepath_paycheck"
    PARTIAL_ANNUITIZATION = "partial_annuitization"


class Scenario(BaseModel):
    """A complete retirement scenario configuration."""

    # Identity
    id: Optional[str] = None
    name: str
    description: str = ""
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    # People
    primary: Person
    spouse: Optional[Person] = None

    # Accounts
    accounts: list[Account] = Field(default_factory=list)

    # Return assumptions — rates stay float (used directly in NumPy vectorised math)
    return_model: ReturnModel = ReturnModel.MONTE_CARLO
    expected_return: float = Field(default=0.07)
    return_std_dev: float = Field(default=0.15, ge=0, le=0.5)
    inflation_rate: float = Field(default=0.03, ge=0, le=0.2)

    # Withdrawal configuration
    withdrawal_strategy: WithdrawalStrategy = WithdrawalStrategy.FIXED_PERCENTAGE
    withdrawal_rate: float = Field(default=0.04)
    # Dollar amounts use Decimal; accept float/int/str at input via coercion validator.
    annual_expenses: Decimal = Field(default=Decimal("80000"))  # In today's dollars

    # Target income settings (optional goals)
    target_monthly_income: Optional[Decimal] = Field(
        default=None,
        description="Target monthly retirement income in today's dollars",
    )
    target_annual_income: Optional[Decimal] = Field(
        default=None,
        description="Target annual retirement income in today's dollars",
    )

    # Tax settings
    filing_status: FilingStatus = Field(default=FilingStatus.MARRIED_FILING_JOINTLY)
    include_state_tax: bool = True

    # Roth conversion strategy
    roth_conversion_strategy: bool = False
    roth_conversion_limit: Decimal = Field(default=Decimal("50000"))  # Annual limit
    roth_conversion_start_age: Optional[int] = Field(
        default=None,
        description="Age to start Roth conversions. If None, uses retirement age."
    )
    roth_conversion_end_age: Optional[int] = Field(
        default=None,
        description="Age to stop Roth conversions. If None, uses RMD start age."
    )

    # Income streams (pension, annuities, part-time work, rental, etc.)
    income_streams: list[IncomeStream] = Field(default_factory=list)

    # Real estate assets
    real_estate: list[RealEstateAsset] = Field(default_factory=list)

    # Debts (mortgage, student loans, credit cards, etc.)
    debts: list[Debt] = Field(default_factory=list)

    # Healthcare cost configuration
    healthcare_config: Optional[HealthcareConfig] = None

    # INSTITUTIONAL MODEL CONFIGURATION

    # Glide Path Configuration
    glide_path_philosophy: GlidePathPhilosophy = Field(
        default=GlidePathPhilosophy.STATIC,
        description="Which institutional glide path philosophy to use"
    )
    risk_tolerance: RiskToleranceLevel = Field(
        default=RiskToleranceLevel.MODERATE,
        description="Risk tolerance for glide path asset allocation"
    )
    use_institutional_glide_path: bool = Field(
        default=False,
        description="Whether to use institutional glide paths instead of static allocation"
    )

    # CAPE-Based Withdrawal Adjustment
    use_cape_adjustment: bool = Field(
        default=False,
        description="Adjust withdrawal rate based on current CAPE valuation"
    )
    current_cape_ratio: Optional[float] = Field(
        default=None,
        description="Current Shiller CAPE ratio for withdrawal adjustment"
    )

    # Annuity Integration
    annuity_strategy: AnnuityStrategy = Field(
        default=AnnuityStrategy.NONE,
        description="Strategy for incorporating guaranteed lifetime income"
    )
    essential_expenses_ratio: float = Field(
        default=0.60,
        description="Fraction of spending that is 'essential' (non-negotiable)"
    )
    target_floor_coverage: float = Field(
        default=0.30,
        description="Target % of spending to cover with guaranteed income (for LifePath strategy)"
    )

    # Human Capital Configuration
    include_human_capital: bool = Field(
        default=False,
        description="Include human capital in total wealth calculation"
    )
    human_capital_discount_rate: float = Field(
        default=0.03,
        description="Discount rate for human capital NPV calculation"
    )

    # Risk Metrics Configuration
    calculate_risk_metrics: bool = Field(
        default=True,
        description="Calculate CVaR, VaR, and other institutional risk metrics"
    )
    run_stress_tests: bool = Field(
        default=False,
        description="Run historical stress scenario tests"
    )

    # Thread-safe balance cache using threading.Lock()
    # For multi-worker deployments, this ensures thread safety within each worker.
    _balance_cache: dict = {}
    _cache_lock: object = None  # Will be initialized in model_post_init

    model_config = ConfigDict(
        validate_assignment=True,
        arbitrary_types_allowed=True,
    )

    # ── Decimal coercion validators ──────────────────────────────────────
    @field_validator(
        "annual_expenses",
        "roth_conversion_limit",
        mode="before",
    )
    @classmethod
    def _coerce_dollar_fields(cls, v: object) -> Decimal:
        """Accept float/int/str; coerce to Decimal."""
        return _coerce_decimal(v)

    @field_validator("annual_expenses", "roth_conversion_limit")
    @classmethod
    def _validate_nonneg_dollar(cls, v: Decimal) -> Decimal:
        if v < _DECIMAL_ZERO:
            raise ValueError(f"Value must be non-negative (>= 0). Received: {v}")
        return v

    @field_validator("target_monthly_income", "target_annual_income", mode="before")
    @classmethod
    def _coerce_optional_dollar_fields(cls, v: object) -> Optional[Decimal]:
        """Accept None or numeric; coerce numeric to Decimal."""
        if v is None:
            return None
        return _coerce_decimal(v)

    def model_post_init(self, __context) -> None:
        """Initialize cache and lock after model creation."""
        import threading
        object.__setattr__(self, '_balance_cache', {})
        object.__setattr__(self, '_cache_lock', threading.Lock())

    def _clear_cache(self) -> None:
        """Clear the balance cache when accounts change."""
        if self._cache_lock:
            with self._cache_lock:
                self._balance_cache.clear()
        else:
            self._balance_cache.clear()

    @property
    def has_spouse(self) -> bool:
        """Check if this is a couples scenario."""
        return self.spouse is not None

    @property
    def primary_accounts(self) -> list[Account]:
        """Get accounts belonging to primary."""
        return [a for a in self.accounts if a.owner == "primary"]

    @property
    def spouse_accounts(self) -> list[Account]:
        """Get accounts belonging to spouse."""
        return [a for a in self.accounts if a.owner == "spouse"]

    @property
    def total_balance(self) -> float:
        """Sum of all account balances (cached)."""
        cache_key = "total"
        if cache_key not in self._balance_cache:
            self._balance_cache[cache_key] = sum(a.balance for a in self.accounts)
        return self._balance_cache[cache_key]

    @property
    def pretax_balance(self) -> float:
        """Sum of pre-tax account balances (cached)."""
        cache_key = "pretax"
        if cache_key not in self._balance_cache:
            self._balance_cache[cache_key] = sum(
                a.balance for a in self.accounts if a.is_pretax
            )
        return self._balance_cache[cache_key]

    @property
    def roth_balance(self) -> float:
        """Sum of Roth account balances (cached)."""
        cache_key = "roth"
        if cache_key not in self._balance_cache:
            self._balance_cache[cache_key] = sum(
                a.balance for a in self.accounts if a.is_roth
            )
        return self._balance_cache[cache_key]

    @property
    def taxable_balance(self) -> float:
        """Sum of taxable account balances (cached)."""
        from retire.models.account import AccountType

        cache_key = "taxable"
        if cache_key not in self._balance_cache:
            self._balance_cache[cache_key] = sum(
                a.balance
                for a in self.accounts
                if a.account_type == AccountType.TAXABLE_BROKERAGE
            )
        return self._balance_cache[cache_key]

    @property
    def hsa_balance(self) -> float:
        """Sum of HSA balances (cached)."""
        from retire.models.account import AccountType

        cache_key = "hsa"
        if cache_key not in self._balance_cache:
            self._balance_cache[cache_key] = sum(
                a.balance
                for a in self.accounts
                if a.account_type == AccountType.HSA
            )
        return self._balance_cache[cache_key]

    @property
    def weighted_expense_ratio(self) -> float:
        """Portfolio-weighted average expense ratio (cached).

        expense_ratio is a dimensionless rate (float); cast Decimal balance to
        float for this mixed-type multiplication so we don't hit TypeError.
        """
        cache_key = "expense_ratio"
        if cache_key not in self._balance_cache:
            total = float(self.total_balance)
            if total <= 0:
                self._balance_cache[cache_key] = 0.0
            else:
                weighted_sum = sum(
                    float(a.balance) * getattr(a, "expense_ratio", 0.0)
                    for a in self.accounts
                )
                self._balance_cache[cache_key] = weighted_sum / total
        return self._balance_cache[cache_key]

    @property
    def total_real_estate_equity(self) -> float:
        """Sum of equity across all real estate assets."""
        return sum(p.equity for p in self.real_estate)

    @property
    def total_debt_balance(self) -> float:
        """Sum of current balances across all debts."""
        return sum(float(d.current_balance) for d in self.debts)

    @property
    def total_annual_income_streams(self) -> float:
        """Sum of annual amounts from all income streams (nominal)."""
        return sum(s.annual_amount for s in self.income_streams)

    @property
    def net_worth(self) -> float:
        """Total net worth: accounts + real estate equity - debts."""
        return self.total_balance + self.total_real_estate_equity - self.total_debt_balance

    @field_validator("expected_return")
    @classmethod
    def validate_expected_return(cls, v: float) -> float:
        """Validate expected return is within reasonable bounds."""
        if not -0.5 <= v <= 0.5:
            raise ValueError(
                f"Expected return must be between -0.5 and 0.5 (-50% to 50%). "
                f"Received: {v:.2%}"
            )
        return v

    @field_validator("name")
    @classmethod
    def validate_name_not_empty(cls, v: str) -> str:
        """Validate name is not empty."""
        if not v.strip():
            raise ValueError("Scenario name must not be empty.")
        return v

    @field_validator("withdrawal_rate")
    @classmethod
    def validate_withdrawal_rate(cls, v: float) -> float:
        """Validate withdrawal rate is within reasonable bounds."""
        if not 0.01 <= v <= 0.15:
            raise ValueError(
                f"Withdrawal rate must be between 0.01 and 0.15 (1% to 15%). "
                f"Received: {v:.2%}. "
                f"Common safe withdrawal rates are 3-5%."
            )
        return v

    @model_validator(mode="after")
    def validate_spouse_accounts(self) -> "Scenario":
        """Validate spouse accounts only exist if spouse exists."""
        if not self.spouse:
            spouse_accounts = [a for a in self.accounts if a.owner == "spouse"]
            if spouse_accounts:
                raise ValueError(
                    f"Found {len(spouse_accounts)} account(s) with owner='spouse' but no spouse is defined. "
                    f"Either add a spouse or change account ownership to 'primary'."
                )
        # Clear cache after validation
        self._clear_cache()
        return self
