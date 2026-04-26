"""Account types and tax treatment models."""

from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

_DECIMAL_ZERO = Decimal("0")


def _coerce_decimal(v: object) -> Decimal:
    """Coerce any numeric input to Decimal via str() to avoid float artifacts."""
    if isinstance(v, Decimal):
        return v
    return Decimal(str(v))  # type: ignore[arg-type]


class AccountType(str, Enum):
    """Types of retirement and investment accounts."""

    TRADITIONAL_401K = "traditional_401k"
    ROTH_401K = "roth_401k"
    TRADITIONAL_IRA = "traditional_ira"
    ROTH_IRA = "roth_ira"
    TAXABLE_BROKERAGE = "taxable_brokerage"
    HSA = "hsa"
    TRADITIONAL_403B = "traditional_403b"
    ROTH_403B = "roth_403b"
    TRADITIONAL_457B = "traditional_457b"
    ROTH_457B = "roth_457b"


class TaxTreatment(str, Enum):
    """Tax treatment categories."""

    PRE_TAX = "pre_tax"  # Traditional 401k, IRA - taxed on withdrawal
    TAX_FREE = "tax_free"  # Roth, HSA qualified - no tax on withdrawal
    TAXABLE = "taxable"  # Brokerage - capital gains treatment


# Mapping from account type to tax treatment
ACCOUNT_TAX_TREATMENT: dict[AccountType, TaxTreatment] = {
    AccountType.TRADITIONAL_401K: TaxTreatment.PRE_TAX,
    AccountType.TRADITIONAL_IRA: TaxTreatment.PRE_TAX,
    AccountType.TRADITIONAL_403B: TaxTreatment.PRE_TAX,
    AccountType.TRADITIONAL_457B: TaxTreatment.PRE_TAX,
    AccountType.ROTH_401K: TaxTreatment.TAX_FREE,
    AccountType.ROTH_IRA: TaxTreatment.TAX_FREE,
    AccountType.ROTH_403B: TaxTreatment.TAX_FREE,
    AccountType.ROTH_457B: TaxTreatment.TAX_FREE,
    AccountType.TAXABLE_BROKERAGE: TaxTreatment.TAXABLE,
    AccountType.HSA: TaxTreatment.TAX_FREE,
}

# 2024 contribution limits
CONTRIBUTION_LIMITS_2024: dict[AccountType, tuple[float, float]] = {
    # (under_50_limit, over_50_limit including catch-up)
    AccountType.TRADITIONAL_401K: (23000, 30500),
    AccountType.ROTH_401K: (23000, 30500),
    AccountType.TRADITIONAL_IRA: (7000, 8000),
    AccountType.ROTH_IRA: (7000, 8000),
    AccountType.HSA: (4150, 5150),  # Self-only; family is higher
    AccountType.TAXABLE_BROKERAGE: (float("inf"), float("inf")),
}

# Common expense ratios for reference (as decimals)
# These represent typical annual fund fees that reduce returns
EXPENSE_RATIO_ULTRA_LOW = 0.0003  # 0.03% - Fidelity ZERO funds
EXPENSE_RATIO_INDEX_FUND = 0.0004  # 0.04% - Vanguard Total Stock Market (VTSAX)
EXPENSE_RATIO_TARGET_DATE = 0.0015  # 0.15% - Vanguard Target Retirement funds
EXPENSE_RATIO_ACTIVE_LOW = 0.005  # 0.50% - Low-cost active funds
EXPENSE_RATIO_ACTIVE_HIGH = 0.01  # 1.00% - Typical active mutual funds
EXPENSE_RATIO_MAX = 0.05  # 5.00% - Maximum allowed (anything higher is a scam)


class CostBasisLot(BaseModel):
    """A single acquisition lot for FIFO/LIFO/specific-lot cost-basis tracking."""

    acquired_date: date
    quantity: Decimal
    cost_per_share: Decimal

    @property
    def total_cost(self) -> Decimal:
        """Total cost basis of this lot."""
        return self.quantity * self.cost_per_share


class Account(BaseModel):
    """A single investment account."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    id: Optional[str] = None
    name: str
    account_type: AccountType
    owner: str = "primary"  # "primary" or "spouse"

    # Provider information (for provider-specific guidance)
    provider: Optional[str] = Field(
        default=None,
        description="Financial service provider (e.g., 'fidelity_netbenefits', 'vanguard'). Used for provider-specific guidance.",
    )
    provider_account_id: Optional[str] = Field(
        default=None,
        description="Optional account identifier for user reference (not sent anywhere)",
    )

    # Balances — Decimal at the Pydantic boundary; engine converts to float64.
    # Accepts float/int/str at input; coerced to Decimal via field_validator.
    balance: Decimal
    cost_basis: Decimal = Field(default=_DECIMAL_ZERO)

    # Per-lot cost basis tracking (FIFO / LIFO / AVERAGE).
    # When non-empty, these lots take precedence over the scalar ``cost_basis``
    # for capital-gains computations.  Defaults to an empty list for full
    # backward compatibility — existing code that only sets ``cost_basis``
    # continues to work unchanged.
    lots: list[CostBasisLot] = Field(default_factory=list)
    cost_basis_method: Literal["FIFO", "LIFO", "AVERAGE"] = Field(
        default="FIFO",
        description="Method used to determine which shares are sold first.",
    )

    # Contributions (accumulation phase) — same Decimal policy
    annual_contribution: Decimal = Field(default=_DECIMAL_ZERO)
    contribution_start_age: Optional[int] = Field(
        default=None,
        description="Age at which contributions start. If None, contributions start immediately.",
    )
    contribution_end_age: Optional[int] = Field(
        default=None,
        description="Age at which contributions stop. If None, contributions continue until retirement.",
    )
    employer_match_percent: float = Field(default=0, ge=0, le=1)
    employer_match_limit: Decimal = Field(default=_DECIMAL_ZERO)  # Max employer contribution

    # Fund fees — rate, stays float (not a dollar amount)
    expense_ratio: float = Field(
        default=0.0,
        ge=0.0,
        le=0.05,
        description="Annual fund expense ratio as decimal (e.g., 0.002 = 0.20%, 0.01 = 1%). Common values: Index funds 0.03-0.20%, Active funds 0.50-1.50%",
    )

    # ── Decimal coercion validators ────────────────────────────────────────
    @field_validator("balance", "cost_basis", "annual_contribution", "employer_match_limit", mode="before")
    @classmethod
    def _coerce_to_decimal(cls, v: object) -> Decimal:
        """Accept float/int/str at input; coerce to Decimal via str() conversion."""
        return _coerce_decimal(v)

    # ── Domain validators ──────────────────────────────────────────────────
    @field_validator("balance")
    @classmethod
    def validate_balance(cls, v: Decimal) -> Decimal:
        """Validate balance is non-negative."""
        if v < _DECIMAL_ZERO:
            raise ValueError(f"Account balance must be non-negative (>= 0). Received: ${v:,.2f}")
        return v

    @field_validator("name")
    @classmethod
    def validate_name_not_empty(cls, v: str) -> str:
        """Validate name is not empty."""
        if not v.strip():
            raise ValueError("Account name must not be empty.")
        return v

    @field_validator("annual_contribution")
    @classmethod
    def validate_annual_contribution(cls, v: Decimal, info) -> Decimal:
        """Validate annual contribution is non-negative."""
        if v < _DECIMAL_ZERO:
            raise ValueError(f"Annual contribution must be non-negative. Received: {v}")
        # Note: We don't enforce IRS limits here because:
        # - Backdoor Roth conversions can exceed normal Roth IRA limits
        # - Mega backdoor Roth (after-tax 401k) can add ~$46k more
        # - Users may be modeling future contribution strategies
        # - The simulation will work correctly regardless of amounts
        return v

    @field_validator("cost_basis")
    @classmethod
    def validate_cost_basis(cls, v: Decimal, info) -> Decimal:
        """Validate cost basis is non-negative and doesn't exceed balance."""
        if v < _DECIMAL_ZERO:
            raise ValueError(f"Cost basis must be non-negative (>= 0). Received: ${v:,.2f}")

        balance = info.data.get("balance", _DECIMAL_ZERO)
        if v > balance:
            raise ValueError(
                f"Cost basis (${v:,.2f}) cannot exceed account balance (${balance:,.2f})"
            )
        return v

    @computed_field
    @property
    def tax_treatment(self) -> TaxTreatment:
        """Get tax treatment for this account type."""
        return ACCOUNT_TAX_TREATMENT[self.account_type]

    @computed_field
    @property
    def is_pretax(self) -> bool:
        """Is this a pre-tax account subject to RMDs?"""
        return self.tax_treatment == TaxTreatment.PRE_TAX

    @computed_field
    @property
    def is_roth(self) -> bool:
        """Is this a Roth account?"""
        return self.account_type in (
            AccountType.ROTH_401K,
            AccountType.ROTH_IRA,
            AccountType.ROTH_403B,
            AccountType.ROTH_457B,
        )

    @computed_field
    @property
    def unrealized_gains(self) -> Decimal:
        """Unrealized gains for taxable accounts."""
        if self.account_type == AccountType.TAXABLE_BROKERAGE:
            return max(_DECIMAL_ZERO, self.balance - self.cost_basis)
        return _DECIMAL_ZERO

    @computed_field
    @property
    def annual_expense_cost(self) -> float:
        """Calculate annual fee cost based on current balance.

        expense_ratio is a dimensionless rate (float); cast balance to float
        for this mixed-type multiplication. The result is informational only.
        """
        return float(self.balance) * self.expense_ratio

    def calculate_employer_match(self) -> Decimal:
        """Calculate employer match based on contribution."""
        if self.employer_match_percent <= 0:
            return _DECIMAL_ZERO
        match = self.annual_contribution * Decimal(str(self.employer_match_percent))
        return min(match, self.employer_match_limit)

    def realized_gains_for_sale(self, shares_sold: Decimal) -> Decimal:
        """Compute realized capital gains when selling ``shares_sold`` shares.

        Applies ``cost_basis_method`` (FIFO / LIFO / AVERAGE) against ``lots``.
        Falls back to the scalar ``cost_basis`` proportional-gains approach when
        no lots are defined (backward-compatible path).

        Args:
            shares_sold: Number of shares to sell (must be <= total lot quantity).

        Returns:
            Realized gain (positive) or loss (negative) in dollar terms.
        """
        if not self.lots:
            # Backward-compat: proportion of total balance is gain
            # balance and cost_basis are already Decimal
            gain_per_share = self.balance - self.cost_basis
            return gain_per_share * shares_sold

        ordered_lots: list[CostBasisLot]
        if self.cost_basis_method == "FIFO":
            ordered_lots = sorted(self.lots, key=lambda lot: lot.acquired_date)
        elif self.cost_basis_method == "LIFO":
            ordered_lots = sorted(
                self.lots, key=lambda lot: lot.acquired_date, reverse=True
            )
        else:  # AVERAGE
            total_qty = sum(lot.quantity for lot in self.lots)
            total_cost = sum(lot.total_cost for lot in self.lots)
            avg_cost = total_cost / total_qty if total_qty else Decimal(0)
            # For AVERAGE, current market price per share is needed; use balance/qty
            price_per_share = self.balance / total_qty if total_qty else Decimal(0)
            return (price_per_share - avg_cost) * shares_sold

        realized = Decimal(0)
        remaining_to_sell = shares_sold
        for lot in ordered_lots:
            if remaining_to_sell <= 0:
                break
            qty_from_lot = min(lot.quantity, remaining_to_sell)
            total_qty = sum(lot_item.quantity for lot_item in self.lots)
            price_per_share = (
                self.balance / total_qty if total_qty else Decimal(0)
            )
            realized += (price_per_share - lot.cost_per_share) * qty_from_lot
            remaining_to_sell -= qty_from_lot
        return realized
