"""Income stream modeling for retirement planning."""

from decimal import Decimal
from enum import Enum
from typing import Optional
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_DECIMAL_ZERO = Decimal("0")


def _coerce_decimal(v: object) -> Decimal:
    if isinstance(v, Decimal):
        return v
    return Decimal(str(v))  # type: ignore[arg-type]


class IncomeType(str, Enum):
    """Types of retirement income streams."""

    PENSION = "pension"
    ANNUITY = "annuity"
    PART_TIME_WORK = "part_time_work"
    RENTAL_INCOME = "rental_income"
    CONSULTING = "consulting"
    ROYALTIES = "royalties"
    TRUST_DISTRIBUTION = "trust_distribution"
    OTHER = "other"


class COLAType(str, Enum):
    """Cost of Living Adjustment types."""

    NONE = "none"  # No inflation adjustment
    FIXED = "fixed"  # Fixed percentage increase annually
    CPI = "cpi"  # Full CPI adjustment
    PARTIAL_CPI = "partial_cpi"  # Partial CPI adjustment (e.g., 50% of CPI)


class IncomeTaxTreatment(str, Enum):
    """Tax treatment for income streams."""

    ORDINARY = "ordinary"  # Taxed as ordinary income
    CAPITAL_GAINS = "capital_gains"  # Taxed at capital gains rates
    TAX_FREE = "tax_free"  # Not subject to federal income tax


class IncomeStream(BaseModel):
    """A single income stream during retirement."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    # Basic identification
    id: str = Field(default_factory=lambda: str(uuid4()))
    name: str
    income_type: IncomeType
    owner: str = "primary"  # "primary" or "spouse"

    # Amount — Decimal at the Pydantic boundary; accepts float/int/str at input.
    annual_amount: Decimal = Field(description="Annual income amount in today's dollars")

    # Timing
    start_age: int = Field(ge=0, le=120, description="Age when income starts")
    end_age: Optional[int] = Field(
        default=None, ge=0, le=120, description="Age when income ends (None for lifetime)"
    )

    # Cost of Living Adjustments
    cola_type: COLAType = COLAType.NONE
    cola_rate: float = Field(
        default=0.0,
        ge=0,
        le=0.20,
        description="COLA rate for FIXED or PARTIAL_CPI (e.g., 0.02 for 2%)",
    )

    # Tax treatment
    tax_treatment: IncomeTaxTreatment = IncomeTaxTreatment.ORDINARY

    # Survivor benefits (primarily for pensions)
    survivor_benefit_percent: float = Field(
        default=0.0,
        ge=0,
        le=1.0,
        description="Percentage of benefit continuing to survivor (0-1)",
    )

    # Certainty/Risk assessment
    is_guaranteed: bool = Field(
        default=True, description="Whether income is guaranteed (e.g., pension vs consulting)"
    )
    probability: float = Field(
        default=1.0,
        ge=0,
        le=1.0,
        description="Probability of receiving this income (for Monte Carlo)",
    )

    # ── Decimal coercion ───────────────────────────────────────────
    @field_validator("annual_amount", mode="before")
    @classmethod
    def _coerce_annual_amount(cls, v: object) -> Decimal:
        """Accept float/int/str; coerce to Decimal."""
        return _coerce_decimal(v)

    # ── Domain validators ───────────────────────────────────────────
    @field_validator("annual_amount")
    @classmethod
    def _validate_annual_amount_nonneg(cls, v: Decimal) -> Decimal:
        if v < _DECIMAL_ZERO:
            raise ValueError("annual_amount must be >= 0")
        return v

    @field_validator("end_age")
    @classmethod
    def validate_end_age(cls, v: Optional[int], info) -> Optional[int]:
        """Validate end_age is after start_age if provided."""
        if v is not None:
            start_age = info.data.get("start_age")
            if start_age is not None and v <= start_age:
                raise ValueError(
                    f"end_age ({v}) must be greater than start_age ({start_age})"
                )
        return v

    @model_validator(mode="after")
    def validate_cola_consistency(self) -> "IncomeStream":
        """Ensure COLA settings are consistent."""
        if self.cola_type == COLAType.NONE and self.cola_rate > 0:
            raise ValueError("cola_rate should be 0 when cola_type is NONE")
        if self.cola_type in (COLAType.FIXED, COLAType.PARTIAL_CPI) and self.cola_rate == 0:
            raise ValueError(
                f"cola_rate must be > 0 when cola_type is {self.cola_type.value}"
            )
        return self

    def get_amount_at_age(self, age: int, cumulative_inflation: float = 0.0) -> float:
        """
        Calculate income amount at a specific age, adjusted for COLA.

        Args:
            age: The age to calculate income for
            cumulative_inflation: Cumulative inflation from start (e.g., 0.15 for 15%)

        Returns:
            Income amount at the specified age, or 0 if outside income period
        """
        # Check if income is active at this age
        if age < self.start_age:
            return 0.0
        if self.end_age is not None and age > self.end_age:
            return 0.0

        years_since_start = age - self.start_age
        base_amount = float(self.annual_amount)

        # Apply COLA based on type
        if self.cola_type == COLAType.NONE:
            return base_amount
        elif self.cola_type == COLAType.FIXED:
            return base_amount * ((1 + self.cola_rate) ** years_since_start)
        elif self.cola_type == COLAType.CPI:
            return base_amount * (1 + cumulative_inflation)
        elif self.cola_type == COLAType.PARTIAL_CPI:
            partial_inflation = cumulative_inflation * self.cola_rate
            return base_amount * (1 + partial_inflation)

        return base_amount

    def is_active_at_age(self, age: int) -> bool:
        """Check if this income stream is active at the given age."""
        if age < self.start_age:
            return False
        if self.end_age is not None and age > self.end_age:
            return False
        return True


class SurvivorOption(str, Enum):
    """Pension survivor benefit options."""

    SINGLE_LIFE = "single_life"  # 100% benefit, no survivor
    JOINT_50 = "joint_50"  # Reduced benefit, 50% to survivor
    JOINT_75 = "joint_75"  # Reduced benefit, 75% to survivor
    JOINT_100 = "joint_100"  # Reduced benefit, 100% to survivor


# Typical reduction factors for joint & survivor options
SURVIVOR_OPTION_FACTORS: dict[SurvivorOption, float] = {
    SurvivorOption.SINGLE_LIFE: 1.00,
    SurvivorOption.JOINT_50: 0.90,
    SurvivorOption.JOINT_75: 0.85,
    SurvivorOption.JOINT_100: 0.80,
}


class PensionDetails(BaseModel):
    """Detailed pension calculation model."""

    # Service and salary info
    years_of_service: float = Field(ge=0, description="Years of credited service")
    final_average_salary: float = Field(ge=0, description="Final average salary (often 3-5 year avg)")
    multiplier: float = Field(
        default=0.02, ge=0, le=0.05, description="Benefit multiplier per year (typically 1.5-2.5%)"
    )

    # Lump sum option
    lump_sum_available: bool = Field(default=False, description="Whether lump sum option is available")
    lump_sum_amount: Optional[float] = Field(
        default=None, ge=0, description="Lump sum amount if available"
    )
    lump_sum_interest_rate: Optional[float] = Field(
        default=None,
        ge=0,
        le=0.15,
        description="Interest rate used in lump sum calculation",
    )

    # Survivor options and their monthly amounts
    survivor_option: SurvivorOption = SurvivorOption.SINGLE_LIFE
    custom_survivor_factor: Optional[float] = Field(
        default=None,
        ge=0,
        le=1.0,
        description="Custom reduction factor if not using standard options",
    )

    # Early retirement
    early_retirement_reduction_per_year: float = Field(
        default=0.05,
        ge=0,
        le=0.10,
        description="Reduction per year for early retirement (e.g., 5%)",
    )
    normal_retirement_age: int = Field(default=65, ge=50, le=75)
    actual_retirement_age: Optional[int] = Field(default=None, ge=50, le=75)

    @field_validator("lump_sum_amount")
    @classmethod
    def validate_lump_sum(cls, v: Optional[float], info) -> Optional[float]:
        """Validate lump sum amount is provided if available."""
        lump_sum_available = info.data.get("lump_sum_available", False)
        if lump_sum_available and v is None:
            raise ValueError("lump_sum_amount must be provided when lump_sum_available is True")
        return v

    def calculate_benefit(self) -> float:
        """
        Calculate the annual pension benefit.

        Formula: Years of Service × Final Average Salary × Multiplier × Survivor Factor × Early Retirement Factor

        Returns:
            Annual pension benefit amount
        """
        # Base benefit calculation
        base_benefit = self.years_of_service * self.final_average_salary * self.multiplier

        # Apply survivor option factor
        if self.custom_survivor_factor is not None:
            survivor_factor = self.custom_survivor_factor
        else:
            survivor_factor = SURVIVOR_OPTION_FACTORS.get(self.survivor_option, 1.0)
        benefit = base_benefit * survivor_factor

        # Apply early retirement reduction if applicable
        if self.actual_retirement_age is not None:
            years_early = self.normal_retirement_age - self.actual_retirement_age
            if years_early > 0:
                reduction = years_early * self.early_retirement_reduction_per_year
                benefit *= 1 - min(reduction, 0.50)  # Cap reduction at 50%

        return benefit

    def get_single_life_benefit(self) -> float:
        """Calculate the single life benefit (no survivor).

        Uses a copy to avoid mutating self (thread-safety).
        """
        copy = self.model_copy(update={"survivor_option": SurvivorOption.SINGLE_LIFE})
        return copy.calculate_benefit()

    def get_joint_benefit(self, option: SurvivorOption) -> float:
        """Calculate benefit for a specific joint & survivor option.

        Uses a copy to avoid mutating self (thread-safety).
        """
        copy = self.model_copy(update={"survivor_option": option})
        return copy.calculate_benefit()

    def compare_options(self) -> dict[SurvivorOption, float]:
        """Compare all survivor options and their annual benefits."""
        return {option: self.get_joint_benefit(option) for option in SurvivorOption}


class IncomeProjection(BaseModel):
    """Income projection for a single year."""

    year: int
    age: int
    total_income: float = Field(default=0.0, ge=0)
    guaranteed_income: float = Field(default=0.0, ge=0)
    non_guaranteed_income: float = Field(default=0.0, ge=0)
    income_by_source: dict[str, float] = Field(default_factory=dict)
    income_by_type: dict[str, float] = Field(default_factory=dict)
    tax_breakdown: dict[str, float] = Field(default_factory=dict)


class IncomeProjector:
    """Aggregate and project income streams over retirement years."""

    def __init__(self, income_streams: list[IncomeStream]):
        """
        Initialize the projector with income streams.

        Args:
            income_streams: List of IncomeStream objects to project
        """
        self.income_streams = income_streams

    def add_stream(self, stream: IncomeStream) -> None:
        """Add an income stream to the projector."""
        self.income_streams.append(stream)

    def remove_stream(self, stream_id: str) -> bool:
        """Remove an income stream by ID. Returns True if found and removed."""
        for i, stream in enumerate(self.income_streams):
            if stream.id == stream_id:
                self.income_streams.pop(i)
                return True
        return False

    def get_income_at_age(
        self,
        age: int,
        cumulative_inflation: float = 0.0,
        owner: Optional[str] = None,
    ) -> float:
        """
        Get total income at a specific age.

        Args:
            age: Age to calculate income for
            cumulative_inflation: Cumulative inflation from retirement start
            owner: Filter by owner ("primary", "spouse", or None for all)

        Returns:
            Total income amount at the specified age
        """
        total = 0.0
        for stream in self.income_streams:
            if owner is not None and stream.owner != owner:
                continue
            total += stream.get_amount_at_age(age, cumulative_inflation)
        return total

    def get_guaranteed_income_at_age(
        self,
        age: int,
        cumulative_inflation: float = 0.0,
        owner: Optional[str] = None,
    ) -> float:
        """Get only guaranteed income at a specific age."""
        total = 0.0
        for stream in self.income_streams:
            if owner is not None and stream.owner != owner:
                continue
            if stream.is_guaranteed:
                total += stream.get_amount_at_age(age, cumulative_inflation)
        return total

    def project_income(
        self,
        start_age: int,
        end_age: int,
        start_year: int,
        annual_inflation_rates: Optional[list[float]] = None,
        owner: Optional[str] = None,
    ) -> list[IncomeProjection]:
        """
        Project income over a range of years.

        Args:
            start_age: Starting age for projection
            end_age: Ending age for projection (inclusive)
            start_year: Calendar year corresponding to start_age
            annual_inflation_rates: List of annual inflation rates for each year
                If None, assumes 0% inflation
            owner: Filter by owner or None for all

        Returns:
            List of IncomeProjection objects, one per year
        """
        projections = []
        cumulative_inflation = 0.0

        for i, age in enumerate(range(start_age, end_age + 1)):
            year = start_year + i

            # Update cumulative inflation
            # i is 0-based loop index; for i>0 we use annual_inflation_rates[i-1],
            # so valid when i-1 < len(annual_inflation_rates), i.e. i <= len().
            if annual_inflation_rates and i > 0 and i <= len(annual_inflation_rates):
                rate = annual_inflation_rates[i - 1]
                cumulative_inflation = (1 + cumulative_inflation) * (1 + rate) - 1

            # Calculate income from each stream
            income_by_source: dict[str, float] = {}
            income_by_type: dict[str, float] = {}
            tax_breakdown: dict[str, float] = {
                IncomeTaxTreatment.ORDINARY.value: 0.0,
                IncomeTaxTreatment.CAPITAL_GAINS.value: 0.0,
                IncomeTaxTreatment.TAX_FREE.value: 0.0,
            }
            total_income = 0.0
            guaranteed_income = 0.0
            non_guaranteed_income = 0.0

            for stream in self.income_streams:
                if owner is not None and stream.owner != owner:
                    continue

                amount = stream.get_amount_at_age(age, cumulative_inflation)
                if amount > 0:
                    income_by_source[stream.name] = amount
                    type_key = stream.income_type.value
                    income_by_type[type_key] = income_by_type.get(type_key, 0.0) + amount
                    tax_breakdown[stream.tax_treatment.value] += amount
                    total_income += amount

                    if stream.is_guaranteed:
                        guaranteed_income += amount
                    else:
                        non_guaranteed_income += amount

            projection = IncomeProjection(
                year=year,
                age=age,
                total_income=total_income,
                guaranteed_income=guaranteed_income,
                non_guaranteed_income=non_guaranteed_income,
                income_by_source=income_by_source,
                income_by_type=income_by_type,
                tax_breakdown=tax_breakdown,
            )
            projections.append(projection)

        return projections

    def get_lifetime_income_summary(
        self,
        start_age: int,
        end_age: int,
        discount_rate: float = 0.03,
    ) -> dict[str, float]:
        """
        Calculate summary statistics for lifetime income.

        Args:
            start_age: Starting age
            end_age: Ending age
            discount_rate: Discount rate for present value calculation

        Returns:
            Dictionary with total nominal, present value, and averages
        """
        total_nominal = 0.0
        total_pv = 0.0
        years = end_age - start_age + 1

        for i, age in enumerate(range(start_age, end_age + 1)):
            annual_income = self.get_income_at_age(age)
            total_nominal += annual_income
            total_pv += annual_income / ((1 + discount_rate) ** i)

        return {
            "total_nominal": total_nominal,
            "present_value": total_pv,
            "average_annual": total_nominal / years if years > 0 else 0.0,
            "years_projected": years,
        }
