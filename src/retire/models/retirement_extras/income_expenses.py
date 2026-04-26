"""Expenses and debt analysis models."""

from enum import Enum

from pydantic import BaseModel


class ExpenseCategory(str, Enum):
    """Category of one-time expense."""

    HOME = "home"
    VEHICLE = "vehicle"
    FAMILY = "family"
    MEDICAL = "medical"
    TRAVEL = "travel"
    OTHER = "other"


class OneTimeExpense(BaseModel):
    """A one-time expense at a specific age or year."""

    name: str
    amount: float
    age_or_year: int
    is_age: bool = True
    category: ExpenseCategory = ExpenseCategory.OTHER
    inflation_adjusted: bool = True
    recurring_years: int = 0

    def get_expense_at_age(
        self, current_age: int, target_age: int, inflation_rate: float = 0.03
    ) -> float:
        trigger_age = self.age_or_year if self.is_age else None
        if trigger_age is None:
            return 0
        if self.recurring_years > 0:
            if target_age >= trigger_age:
                years_since_first = target_age - trigger_age
                if years_since_first % self.recurring_years == 0:
                    if self.inflation_adjusted:
                        years = target_age - current_age
                        return self.amount * (1 + inflation_rate) ** years
                    return self.amount
        else:
            if target_age == trigger_age:
                if self.inflation_adjusted:
                    years = target_age - current_age
                    return self.amount * (1 + inflation_rate) ** years
                return self.amount
        return 0


class BridgeIncome(BaseModel):
    """Part-time or bridge income during early retirement."""

    name: str = "Part-time Work"
    annual_amount: float = 30_000
    start_age: int = 62
    end_age: int = 67
    inflation_adjusted: bool = False
    tax_rate: float = 0.15

    def get_income_at_age(self, age: int) -> float:
        if self.start_age <= age < self.end_age:
            return self.annual_amount
        return 0

    def get_after_tax_income(self, age: int) -> float:
        gross = self.get_income_at_age(age)
        return gross * (1 - self.tax_rate)


class PensionType(str, Enum):
    """Type of pension."""

    DEFINED_BENEFIT = "defined_benefit"
    GOVERNMENT = "government"
    MILITARY = "military"
    CORPORATE = "corporate"


class PensionIncome(BaseModel):
    """Pension income configuration."""

    name: str = "Pension"
    monthly_benefit: float = 2000
    start_age: int = 65
    pension_type: PensionType = PensionType.DEFINED_BENEFIT
    has_cola: bool = False
    cola_rate: float = 0.02
    survivor_benefit_pct: float = 0.50

    def get_annual_benefit(self, age: int, years_receiving: int = 0) -> float:
        if age < self.start_age:
            return 0
        base_annual = self.monthly_benefit * 12
        if self.has_cola and years_receiving > 0:
            return base_annual * (1 + self.cola_rate) ** years_receiving
        return base_annual
