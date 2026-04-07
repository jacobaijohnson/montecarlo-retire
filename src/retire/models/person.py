"""Person demographics model."""

from datetime import date
from typing import Optional

from pydantic import BaseModel, Field, computed_field, field_validator, model_validator


class EarningsRecord(BaseModel):
    """A single year of earnings for Social Security calculation."""

    year: int
    earnings: float  # Nominal earnings for that year


class Person(BaseModel):
    """Person demographics and Social Security info."""

    name: str
    birth_date: date
    retirement_age: int = Field(default=65)
    life_expectancy: int = Field(default=95)

    # Social Security
    ss_claiming_age: int = Field(default=67)
    earnings_history: list[EarningsRecord] = Field(default_factory=list)
    # If no earnings history, use this as estimated monthly benefit at FRA
    estimated_ss_benefit: Optional[float] = None

    # Location for state taxes
    state_of_residence: str = Field(default="CA", min_length=2, max_length=2)

    @computed_field
    @property
    def current_age(self) -> int:
        """Calculate current age."""
        today = date.today()
        age = today.year - self.birth_date.year
        if (today.month, today.day) < (self.birth_date.month, self.birth_date.day):
            age -= 1
        return age

    @computed_field
    @property
    def years_to_retirement(self) -> int:
        """Years until retirement."""
        return max(0, self.retirement_age - self.current_age)

    @computed_field
    @property
    def full_retirement_age(self) -> int:
        """SSA Full Retirement Age based on birth year.

        NOTE: For birth years 1955-1959, FRA includes months (e.g., 66 and 2 months
        for 1955). We round to the nearest integer year. For precise month-level
        calculations, use full_retirement_age_months.
        """
        birth_year = self.birth_date.year
        if birth_year <= 1937:
            return 65
        elif birth_year <= 1942:
            return 66
        elif birth_year <= 1954:
            return 66
        elif birth_year <= 1959:
            # SSA FRA months: 1955=66+2mo, 1956=66+4mo, 1957=66+6mo, 1958=66+8mo, 1959=66+10mo
            months = (birth_year - 1954) * 2
            return 66 if months < 6 else 67
        else:
            return 67

    @computed_field
    @property
    def full_retirement_age_months(self) -> int:
        """SSA Full Retirement Age in total months for precise calculations."""
        birth_year = self.birth_date.year
        if birth_year <= 1937:
            return 65 * 12
        elif birth_year <= 1942:
            return 66 * 12
        elif birth_year <= 1954:
            return 66 * 12
        elif birth_year <= 1959:
            return 66 * 12 + (birth_year - 1954) * 2
        else:
            return 67 * 12

    @field_validator("name")
    @classmethod
    def validate_name_not_empty(cls, v: str) -> str:
        """Validate name is not empty."""
        if not v.strip():
            raise ValueError("Name must not be empty.")
        return v

    @field_validator("ss_claiming_age")
    @classmethod
    def validate_ss_claiming_age(cls, v: int) -> int:
        """Validate SS claiming age is within valid range."""
        if not 62 <= v <= 70:
            raise ValueError(
                f"Social Security claiming age must be between 62 and 70. "
                f"Received: {v}. "
                f"Age 62 is earliest claiming age, 70 is latest for maximum benefit."
            )
        return v

    @field_validator("retirement_age")
    @classmethod
    def validate_retirement_age_range(cls, v: int) -> int:
        """Validate retirement age is within reasonable range."""
        if not 50 <= v <= 80:
            raise ValueError(
                f"Retirement age must be between 50 and 80. Received: {v}"
            )
        return v

    @field_validator("life_expectancy")
    @classmethod
    def validate_life_expectancy_range(cls, v: int) -> int:
        """Validate life expectancy is within reasonable range."""
        if not 70 <= v <= 120:
            raise ValueError(
                f"Life expectancy must be between 70 and 120. Received: {v}"
            )
        return v

    @model_validator(mode="after")
    def validate_age_constraints(self) -> "Person":
        """Validate age-related constraints."""
        # Note: we don't reject retirement_age < current_age because
        # the person may already be retired, which is a valid state.

        # Life expectancy must be > retirement age
        if self.life_expectancy <= self.retirement_age:
            raise ValueError(
                f"Life expectancy ({self.life_expectancy}) must be greater than retirement age ({self.retirement_age})"
            )

        return self
