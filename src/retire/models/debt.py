"""Debt tracking and payoff modeling."""

from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Optional
from uuid import UUID, uuid4

from dateutil.relativedelta import relativedelta
from pydantic import BaseModel, Field, field_validator, model_validator


class DebtType(str, Enum):
    """Types of debt instruments."""

    MORTGAGE = "mortgage"
    AUTO_LOAN = "auto_loan"
    STUDENT_LOAN = "student_loan"
    CREDIT_CARD = "credit_card"
    PERSONAL_LOAN = "personal_loan"
    HELOC = "heloc"
    OTHER = "other"


class PayoffStrategy(str, Enum):
    """Debt payoff strategies."""

    MINIMUM_PAYMENT = "minimum_payment"
    AVALANCHE = "avalanche"
    SNOWBALL = "snowball"
    ACCELERATED = "accelerated"


class Debt(BaseModel):
    """Model representing a debt instrument with payoff calculations."""

    # Basic info
    id: UUID = Field(default_factory=uuid4)
    name: str = Field(..., min_length=1, max_length=255)
    debt_type: DebtType
    owner: str = Field(..., min_length=1)

    # Balance fields
    original_balance: Decimal = Field(..., ge=0, description="Original loan amount")
    current_balance: Decimal = Field(..., ge=0, description="Current outstanding balance")

    # Terms
    interest_rate: Decimal = Field(
        ..., ge=0, le=100, description="Annual Percentage Rate (APR)"
    )
    minimum_payment: Decimal = Field(
        ..., ge=0, description="Monthly minimum payment amount"
    )

    # Timeline
    origination_date: date = Field(..., description="Date the debt was originated")
    payoff_date: Optional[date] = Field(
        None, description="Projected or actual payoff date"
    )

    # Extra payment fields
    extra_monthly_payment: Decimal = Field(
        default=Decimal("0"), ge=0, description="Additional monthly payment amount"
    )
    extra_annual_payment: Decimal = Field(
        default=Decimal("0"), ge=0, description="Additional annual lump sum payment"
    )

    # Flags
    is_tax_deductible: bool = Field(
        default=False, description="Whether interest is tax deductible"
    )
    can_be_refinanced: bool = Field(
        default=True, description="Whether the debt can be refinanced"
    )

    model_config = {"str_strip_whitespace": True}

    @field_validator("current_balance")
    @classmethod
    def validate_current_balance(cls, v: Decimal, info) -> Decimal:
        """Ensure current balance doesn't exceed original balance."""
        if "original_balance" in info.data and v > info.data["original_balance"]:
            raise ValueError("Current balance cannot exceed original balance")
        return v

    @model_validator(mode="after")
    def validate_dates(self) -> "Debt":
        """Ensure payoff date is after origination date."""
        if self.payoff_date and self.payoff_date < self.origination_date:
            raise ValueError("Payoff date must be after origination date")
        return self

    @property
    def monthly_interest_rate(self) -> Decimal:
        """Calculate monthly interest rate from APR."""
        return self.interest_rate / Decimal("12") / Decimal("100")

    @property
    def annual_payment(self) -> Decimal:
        """Calculate total annual payment amount."""
        monthly_total = self.minimum_payment + self.extra_monthly_payment
        return (monthly_total * Decimal("12")) + self.extra_annual_payment

    @property
    def annual_interest(self) -> Decimal:
        """Estimate annual interest based on current balance."""
        return self.current_balance * (self.interest_rate / Decimal("100"))

    @property
    def total_monthly_payment(self) -> Decimal:
        """Calculate total monthly payment including extra payments."""
        return self.minimum_payment + self.extra_monthly_payment

    def _simulate_payoff_months(
        self,
        extra_monthly: Decimal = Decimal("0"),
    ) -> tuple[Decimal, Decimal, int]:
        """
        Simulate payoff and return results.

        This is the core amortization calculation shared by other methods.

        Args:
            extra_monthly: Additional monthly payment beyond minimum

        Returns:
            Tuple of (final_balance, total_interest, months)

        Raises:
            ValueError: If payment is invalid or insufficient
        """
        balance = self.current_balance
        monthly_payment = self.total_monthly_payment + extra_monthly
        monthly_rate = self.monthly_interest_rate

        if monthly_payment <= 0:
            raise ValueError("Monthly payment must be greater than zero")

        if monthly_rate > 0 and monthly_payment <= balance * monthly_rate:
            raise ValueError(
                "Monthly payment is less than monthly interest - debt will never be paid off"
            )

        total_interest = Decimal("0")
        months = 0
        max_months = 1200  # 100 years cap

        while balance > 0 and months < max_months:
            interest = balance * monthly_rate
            total_interest += interest
            principal = min(monthly_payment - interest, balance)
            balance -= principal
            months += 1

            # Apply annual extra payment at year end
            if months % 12 == 0 and self.extra_annual_payment > 0:
                balance -= min(self.extra_annual_payment, balance)

        return balance, total_interest, months

    def calculate_payoff_date(
        self,
        extra_monthly: Decimal = Decimal("0"),
        start_date: Optional[date] = None,
    ) -> date:
        """
        Calculate the projected payoff date given current payment schedule.

        Args:
            extra_monthly: Additional monthly payment beyond minimum
            start_date: Starting date for calculation (defaults to today)

        Returns:
            Projected payoff date
        """
        if start_date is None:
            start_date = date.today()

        _, _, months = self._simulate_payoff_months(extra_monthly)
        return start_date + relativedelta(months=months)

    def calculate_total_interest_to_payoff(
        self,
        extra_monthly: Decimal = Decimal("0"),
    ) -> Decimal:
        """
        Calculate total interest paid from now until payoff.

        Args:
            extra_monthly: Additional monthly payment beyond minimum

        Returns:
            Total interest that will be paid
        """
        _, total_interest, _ = self._simulate_payoff_months(extra_monthly)
        return total_interest.quantize(Decimal("0.01"))

    def get_payoff_summary(
        self,
        extra_monthly: Decimal = Decimal("0"),
        start_date: Optional[date] = None,
    ) -> dict:
        """
        Get comprehensive payoff summary in a single call.

        This is more efficient than calling multiple methods separately.

        Args:
            extra_monthly: Additional monthly payment beyond minimum
            start_date: Starting date for calculation (defaults to today)

        Returns:
            Dict with payoff_date, total_interest, months, and monthly_payment
        """
        if start_date is None:
            start_date = date.today()

        _, total_interest, months = self._simulate_payoff_months(extra_monthly)

        return {
            "payoff_date": start_date + relativedelta(months=months),
            "total_interest": total_interest.quantize(Decimal("0.01")),
            "months_to_payoff": months,
            "monthly_payment": self.total_monthly_payment + extra_monthly,
        }


class PayoffTimeline(BaseModel):
    """Represents a debt payoff timeline with monthly projections."""

    debt_id: UUID
    debt_name: str
    start_balance: Decimal
    payoff_date: date
    total_interest_paid: Decimal
    total_paid: Decimal
    months_to_payoff: int


class DebtPayoffOptimizer:
    """Optimizer for calculating debt payoff strategies and timelines."""

    @staticmethod
    def calculate_avalanche_order(debts: list[Debt]) -> list[Debt]:
        """
        Order debts by highest interest rate first (avalanche method).

        The avalanche method targets the highest interest rate debt first,
        minimizing total interest paid over time.

        Args:
            debts: List of debt objects to order

        Returns:
            List of debts ordered by interest rate descending
        """
        return sorted(debts, key=lambda d: d.interest_rate, reverse=True)

    @staticmethod
    def calculate_snowball_order(debts: list[Debt]) -> list[Debt]:
        """
        Order debts by smallest balance first (snowball method).

        The snowball method targets the smallest balance first,
        providing psychological wins to maintain motivation.

        Args:
            debts: List of debt objects to order

        Returns:
            List of debts ordered by current balance ascending
        """
        return sorted(debts, key=lambda d: d.current_balance)

    @classmethod
    def simulate_payoff(
        cls,
        debts: list[Debt],
        strategy: PayoffStrategy,
        extra_monthly: Decimal = Decimal("0"),
    ) -> list[PayoffTimeline]:
        """
        Simulate debt payoff using the specified strategy.

        Args:
            debts: List of debts to pay off
            strategy: Payoff strategy to use
            extra_monthly: Extra monthly amount to apply to targeted debt

        Returns:
            List of PayoffTimeline objects showing payoff progression
        """
        if not debts:
            return []

        # Order debts based on strategy
        if strategy == PayoffStrategy.AVALANCHE:
            ordered_debts = cls.calculate_avalanche_order(debts)
        elif strategy == PayoffStrategy.SNOWBALL:
            ordered_debts = cls.calculate_snowball_order(debts)
        else:
            ordered_debts = list(debts)

        timelines: list[PayoffTimeline] = []
        freed_payment = Decimal("0")
        start_date = date.today()

        for i, debt in enumerate(ordered_debts):
            # For targeted strategies, apply extra + freed payment to current target
            if strategy in (PayoffStrategy.AVALANCHE, PayoffStrategy.SNOWBALL):
                current_extra = extra_monthly + freed_payment
            elif strategy == PayoffStrategy.ACCELERATED:
                current_extra = extra_monthly + freed_payment
            else:
                current_extra = Decimal("0")

            # Calculate payoff for this debt
            balance = debt.current_balance
            monthly_payment = debt.total_monthly_payment + current_extra
            monthly_rate = debt.monthly_interest_rate

            if monthly_payment <= 0:
                continue

            total_interest = Decimal("0")
            total_paid = Decimal("0")
            months = 0
            max_months = 1200

            while balance > 0 and months < max_months:
                interest = balance * monthly_rate
                total_interest += interest
                payment = min(monthly_payment, balance + interest)
                total_paid += payment
                principal = payment - interest
                balance -= principal
                months += 1

                if months % 12 == 0 and debt.extra_annual_payment > 0:
                    extra = min(debt.extra_annual_payment, balance)
                    balance -= extra
                    total_paid += extra

            payoff_date = start_date + relativedelta(months=months)

            timeline = PayoffTimeline(
                debt_id=debt.id,
                debt_name=debt.name,
                start_balance=debt.current_balance,
                payoff_date=payoff_date,
                total_interest_paid=total_interest.quantize(Decimal("0.01")),
                total_paid=total_paid.quantize(Decimal("0.01")),
                months_to_payoff=months,
            )
            timelines.append(timeline)

            # Add freed payment for next debt in sequence
            freed_payment += debt.minimum_payment

            # Update start date for sequential payoff visualization
            if i < len(ordered_debts) - 1:
                start_date = payoff_date

        return timelines

    @classmethod
    def calculate_total_interest(
        cls,
        debts: list[Debt],
        strategy: PayoffStrategy,
        extra_monthly: Decimal = Decimal("0"),
    ) -> Decimal:
        """
        Calculate total interest paid across all debts using the specified strategy.

        Args:
            debts: List of debts
            strategy: Payoff strategy to use
            extra_monthly: Extra monthly amount to apply

        Returns:
            Total interest paid across all debts
        """
        timelines = cls.simulate_payoff(debts, strategy, extra_monthly)
        return sum(
            (t.total_interest_paid for t in timelines),
            start=Decimal("0"),
        )
