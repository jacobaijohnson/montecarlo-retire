"""Healthcare cost models for retirement planning."""

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator


class HealthcarePhase(str, Enum):
    """Life phases with different healthcare cost structures."""

    PRE_MEDICARE = "pre_medicare"  # Ages < 65: ACA/employer/COBRA coverage
    MEDICARE = "medicare"  # Ages 65+: Medicare coverage
    LONG_TERM_CARE = "long_term_care"  # Late retirement: potential LTC needs


class MedicarePlan(str, Enum):
    """Medicare coverage options."""

    ORIGINAL_ONLY = "original_only"  # Part A + B only, no supplement
    MEDIGAP_F = "medigap_f"  # Most comprehensive (closed to new enrollees post-2020)
    MEDIGAP_G = "medigap_g"  # Popular choice, covers Part B deductible
    MEDICARE_ADVANTAGE = "medicare_advantage"  # Part C, bundled coverage


class FilingStatus(str, Enum):
    """Tax filing status for IRMAA calculations."""

    SINGLE = "single"
    MARRIED_FILING_JOINTLY = "married_filing_jointly"


class HealthcareConfig(BaseModel):
    """
    Comprehensive healthcare cost configuration for retirement planning.

    Covers three phases:
    - Pre-Medicare (< 65): ACA marketplace or private insurance
    - Medicare (65+): Parts A, B, D plus optional supplemental coverage
    - Long-term care: Insurance and/or self-funding for assisted living/nursing

    All monetary values are in current-year dollars unless otherwise noted.
    """

    # Pre-Medicare configuration (ACA/private insurance)
    pre_medicare_monthly_premium: float = Field(
        default=800.0,
        ge=0,
        description="Monthly premium for pre-Medicare coverage (ACA silver plan benchmark)",
    )
    pre_medicare_annual_deductible: float = Field(
        default=3000.0,
        ge=0,
        description="Annual deductible for pre-Medicare coverage",
    )
    pre_medicare_out_of_pocket_max: float = Field(
        default=9450.0,
        ge=0,
        description="Maximum annual out-of-pocket for pre-Medicare (2024 ACA limit)",
    )
    pre_medicare_expected_utilization: float = Field(
        default=0.5,
        ge=0,
        le=1,
        description="Expected healthcare utilization (0-1, where 1 = hit OOP max)",
    )

    # Medicare Part B configuration
    medicare_part_b_base_premium: float = Field(
        default=174.70,
        ge=0,
        description="2024 standard Medicare Part B monthly premium",
    )
    medicare_part_b_deductible: float = Field(
        default=240.0,
        ge=0,
        description="2024 Medicare Part B annual deductible",
    )

    # Medicare Part D (prescription drug) configuration
    medicare_part_d_premium: float = Field(
        default=55.50,
        ge=0,
        description="Average Medicare Part D monthly premium",
    )
    medicare_part_d_deductible: float = Field(
        default=545.0,
        ge=0,
        description="2024 Medicare Part D annual deductible",
    )
    estimated_annual_drug_costs: float = Field(
        default=1500.0,
        ge=0,
        description="Estimated annual out-of-pocket drug costs",
    )

    # Medigap/supplemental coverage
    medicare_plan_type: MedicarePlan = Field(
        default=MedicarePlan.MEDIGAP_G,
        description="Type of Medicare supplemental coverage",
    )
    medigap_monthly_premium: float = Field(
        default=200.0,
        ge=0,
        description="Monthly Medigap supplemental insurance premium",
    )
    medicare_advantage_monthly_premium: float = Field(
        default=0.0,
        ge=0,
        description="Monthly Medicare Advantage premium (often $0 with tradeoffs)",
    )
    medicare_advantage_out_of_pocket_max: float = Field(
        default=8850.0,
        ge=0,
        description="Medicare Advantage annual out-of-pocket maximum",
    )

    # Long-term care configuration
    has_ltc_insurance: bool = Field(
        default=False,
        description="Whether the person has long-term care insurance",
    )
    ltc_insurance_monthly_premium: float = Field(
        default=250.0,
        ge=0,
        description="Monthly long-term care insurance premium",
    )
    ltc_insurance_daily_benefit: float = Field(
        default=200.0,
        ge=0,
        description="Daily benefit amount from LTC insurance",
    )
    ltc_insurance_benefit_period_years: int = Field(
        default=3,
        ge=1,
        le=10,
        description="Number of years LTC insurance will pay benefits",
    )
    ltc_expected_need_probability: float = Field(
        default=0.5,
        ge=0,
        le=1,
        description="Probability of needing long-term care (roughly 50% for 65+)",
    )
    ltc_expected_years_of_care: float = Field(
        default=2.5,
        ge=0,
        description="Expected years of long-term care if needed",
    )
    ltc_annual_cost: float = Field(
        default=100000.0,
        ge=0,
        description="Annual cost of long-term care (nursing home/assisted living)",
    )
    ltc_start_age: int = Field(
        default=85,
        ge=65,
        le=100,
        description="Age at which to start modeling potential LTC costs",
    )

    # Cost growth assumptions
    healthcare_inflation_rate: float = Field(
        default=0.05,
        ge=0,
        le=0.15,
        description="Annual healthcare cost inflation rate (historically ~5%)",
    )
    general_inflation_rate: float = Field(
        default=0.025,
        ge=0,
        le=0.10,
        description="General inflation rate for nominal projections",
    )

    @field_validator("pre_medicare_out_of_pocket_max")
    @classmethod
    def validate_oop_max(cls, v: float, info) -> float:
        """Validate out-of-pocket max is greater than deductible."""
        deductible = info.data.get("pre_medicare_annual_deductible", 0)
        if deductible and v < deductible:
            raise ValueError(f"Out-of-pocket maximum ({v}) must be >= deductible ({deductible})")
        return v

    @model_validator(mode="after")
    def validate_ltc_configuration(self) -> "HealthcareConfig":
        """Validate long-term care configuration consistency."""
        if self.has_ltc_insurance and self.ltc_insurance_monthly_premium <= 0:
            raise ValueError("LTC insurance premium must be > 0 when has_ltc_insurance is True")
        return self


class IRMAABracket(BaseModel):
    """A single IRMAA (Income-Related Monthly Adjustment Amount) bracket."""

    min_magi: float = Field(ge=0, description="Minimum MAGI for this bracket")
    max_magi: float = Field(description="Maximum MAGI for this bracket (inf for top)")
    part_b_adjustment: float = Field(ge=0, description="Monthly Part B premium increase")
    part_d_adjustment: float = Field(ge=0, description="Monthly Part D premium increase")


class IRMAACalculator:
    """
    Calculate Income-Related Monthly Adjustment Amounts for Medicare premiums.

    IRMAA increases Medicare Part B and Part D premiums for higher-income
    beneficiaries based on Modified Adjusted Gross Income (MAGI) from
    tax returns two years prior.

    2024 brackets are used as the baseline and can be adjusted for inflation.
    """

    # IRMAA brackets by year (CMS published). Thresholds are inflation-indexed annually.
    # Base Part B premium and IRMAA surcharges update each November for the following year.

    # 2024 IRMAA brackets for Single filers
    SINGLE_BRACKETS_2024: list[IRMAABracket] = [
        IRMAABracket(min_magi=0, max_magi=103000, part_b_adjustment=0.0, part_d_adjustment=0.0),
        IRMAABracket(
            min_magi=103000, max_magi=129000, part_b_adjustment=69.90, part_d_adjustment=12.90
        ),
        IRMAABracket(
            min_magi=129000, max_magi=161000, part_b_adjustment=174.70, part_d_adjustment=33.30
        ),
        IRMAABracket(
            min_magi=161000, max_magi=193000, part_b_adjustment=279.50, part_d_adjustment=53.80
        ),
        IRMAABracket(
            min_magi=193000, max_magi=500000, part_b_adjustment=384.30, part_d_adjustment=74.20
        ),
        IRMAABracket(
            min_magi=500000,
            max_magi=float("inf"),
            part_b_adjustment=419.30,
            part_d_adjustment=81.00,
        ),
    ]

    # 2024 IRMAA brackets for Married Filing Jointly
    MFJ_BRACKETS_2024: list[IRMAABracket] = [
        IRMAABracket(min_magi=0, max_magi=206000, part_b_adjustment=0.0, part_d_adjustment=0.0),
        IRMAABracket(
            min_magi=206000, max_magi=258000, part_b_adjustment=69.90, part_d_adjustment=12.90
        ),
        IRMAABracket(
            min_magi=258000, max_magi=322000, part_b_adjustment=174.70, part_d_adjustment=33.30
        ),
        IRMAABracket(
            min_magi=322000, max_magi=386000, part_b_adjustment=279.50, part_d_adjustment=53.80
        ),
        IRMAABracket(
            min_magi=386000, max_magi=750000, part_b_adjustment=384.30, part_d_adjustment=74.20
        ),
        IRMAABracket(
            min_magi=750000,
            max_magi=float("inf"),
            part_b_adjustment=419.30,
            part_d_adjustment=81.00,
        ),
    ]

    # 2025 IRMAA brackets for Single filers (CMS announced Nov 2024)
    SINGLE_BRACKETS_2025: list[IRMAABracket] = [
        IRMAABracket(min_magi=0, max_magi=106000, part_b_adjustment=0.0, part_d_adjustment=0.0),
        IRMAABracket(
            min_magi=106000, max_magi=133500, part_b_adjustment=69.90, part_d_adjustment=12.90
        ),
        IRMAABracket(
            min_magi=133500, max_magi=167000, part_b_adjustment=174.70, part_d_adjustment=33.30
        ),
        IRMAABracket(
            min_magi=167000, max_magi=200000, part_b_adjustment=279.50, part_d_adjustment=53.80
        ),
        IRMAABracket(
            min_magi=200000, max_magi=500000, part_b_adjustment=384.30, part_d_adjustment=74.20
        ),
        IRMAABracket(
            min_magi=500000,
            max_magi=float("inf"),
            part_b_adjustment=419.30,
            part_d_adjustment=81.00,
        ),
    ]

    # 2025 IRMAA brackets for Married Filing Jointly (CMS announced Nov 2024)
    MFJ_BRACKETS_2025: list[IRMAABracket] = [
        IRMAABracket(min_magi=0, max_magi=212000, part_b_adjustment=0.0, part_d_adjustment=0.0),
        IRMAABracket(
            min_magi=212000, max_magi=267000, part_b_adjustment=69.90, part_d_adjustment=12.90
        ),
        IRMAABracket(
            min_magi=267000, max_magi=334000, part_b_adjustment=174.70, part_d_adjustment=33.30
        ),
        IRMAABracket(
            min_magi=334000, max_magi=400000, part_b_adjustment=279.50, part_d_adjustment=53.80
        ),
        IRMAABracket(
            min_magi=400000, max_magi=750000, part_b_adjustment=384.30, part_d_adjustment=74.20
        ),
        IRMAABracket(
            min_magi=750000,
            max_magi=float("inf"),
            part_b_adjustment=419.30,
            part_d_adjustment=81.00,
        ),
    ]

    BRACKETS_BY_YEAR = {
        2024: {"single": SINGLE_BRACKETS_2024, "mfj": MFJ_BRACKETS_2024},
        2025: {"single": SINGLE_BRACKETS_2025, "mfj": MFJ_BRACKETS_2025},
    }

    def __init__(self, base_year: int = 2024):
        """
        Initialize IRMAA calculator.

        Args:
            base_year: The year for which brackets are defined (used for inflation adjustment)
        """
        self.base_year = base_year

    def get_brackets(self, filing_status: FilingStatus, year: int = 2024) -> list[IRMAABracket]:
        """
        Get IRMAA brackets for a given filing status and year.

        Args:
            filing_status: Tax filing status (single or married filing jointly)
            year: Tax year (defaults to 2024)

        Returns:
            List of IRMAA brackets for the specified filing status and year
        """
        if year not in self.BRACKETS_BY_YEAR:
            year = max(self.BRACKETS_BY_YEAR.keys())
        brackets = self.BRACKETS_BY_YEAR[year]
        if filing_status == FilingStatus.SINGLE:
            return brackets["single"]
        return brackets["mfj"]

    def calculate_irmaa(
        self,
        magi: float,
        filing_status: FilingStatus,
        projection_year: int | None = None,
        inflation_rate: float = 0.025,
    ) -> tuple[float, float]:
        """
        Calculate IRMAA adjustments for Part B and Part D premiums.

        Args:
            magi: Modified Adjusted Gross Income (from 2 years prior)
            filing_status: Tax filing status
            projection_year: Year to project brackets to (None = use base year)
            inflation_rate: Annual inflation rate for bracket adjustment

        Returns:
            Tuple of (Part B monthly adjustment, Part D monthly adjustment)
        """
        brackets = self.get_brackets(filing_status)

        # Adjust brackets for inflation if projecting to future year
        if projection_year and projection_year > self.base_year:
            years_ahead = projection_year - self.base_year
            inflation_factor = (1 + inflation_rate) ** years_ahead
            adjusted_brackets = []
            for bracket in brackets:
                adjusted_brackets.append(
                    IRMAABracket(
                        min_magi=bracket.min_magi * inflation_factor,
                        max_magi=(
                            bracket.max_magi * inflation_factor
                            if bracket.max_magi != float("inf")
                            else float("inf")
                        ),
                        part_b_adjustment=bracket.part_b_adjustment,
                        part_d_adjustment=bracket.part_d_adjustment,
                    )
                )
            brackets = adjusted_brackets

        # Find applicable bracket
        for bracket in brackets:
            if bracket.min_magi <= magi < bracket.max_magi:
                return (bracket.part_b_adjustment, bracket.part_d_adjustment)

        # Default to top bracket if MAGI exceeds all brackets
        top_bracket = brackets[-1]
        return (top_bracket.part_b_adjustment, top_bracket.part_d_adjustment)

    def get_annual_irmaa_cost(
        self,
        magi: float,
        filing_status: FilingStatus,
        projection_year: int | None = None,
    ) -> float:
        """
        Calculate total annual IRMAA cost (Part B + Part D adjustments).

        Args:
            magi: Modified Adjusted Gross Income
            filing_status: Tax filing status
            projection_year: Year to project brackets to

        Returns:
            Total annual IRMAA surcharge
        """
        part_b_adj, part_d_adj = self.calculate_irmaa(magi, filing_status, projection_year)
        return (part_b_adj + part_d_adj) * 12


class HealthcareCostEngine:
    """
    Engine for calculating and projecting healthcare costs throughout retirement.

    Handles three distinct phases:
    1. Pre-Medicare (ages < 65): ACA marketplace or private insurance costs
    2. Medicare (ages 65+): Part B, Part D, supplements, and IRMAA
    3. Long-term care (typically 80+): Insurance or self-pay for extended care

    All calculations support inflation-adjusted projections.
    """

    MEDICARE_ELIGIBILITY_AGE = 65

    def __init__(self, config: HealthcareConfig):
        """
        Initialize the healthcare cost engine.

        Args:
            config: Healthcare configuration with all cost parameters
        """
        self.config = config
        self.irmaa_calculator = IRMAACalculator()

    def get_healthcare_phase(self, age: int) -> HealthcarePhase:
        """
        Determine the healthcare phase for a given age.

        Args:
            age: Current age

        Returns:
            Applicable healthcare phase
        """
        if age < self.MEDICARE_ELIGIBILITY_AGE:
            return HealthcarePhase.PRE_MEDICARE
        elif age < self.config.ltc_start_age:
            return HealthcarePhase.MEDICARE
        return HealthcarePhase.LONG_TERM_CARE

    def _calculate_pre_medicare_cost(self, years_from_base: int = 0) -> float:
        """
        Calculate annual pre-Medicare healthcare costs.

        Args:
            years_from_base: Years from base year for inflation adjustment

        Returns:
            Annual pre-Medicare healthcare cost
        """
        inflation_factor = (1 + self.config.healthcare_inflation_rate) ** years_from_base

        # Premium costs
        annual_premium = self.config.pre_medicare_monthly_premium * 12

        # Expected out-of-pocket based on utilization
        max_oop_beyond_premium = (
            self.config.pre_medicare_out_of_pocket_max - self.config.pre_medicare_annual_deductible
        )
        expected_oop = (
            self.config.pre_medicare_annual_deductible
            + max_oop_beyond_premium * self.config.pre_medicare_expected_utilization
        )

        return (annual_premium + expected_oop) * inflation_factor

    def _calculate_medicare_cost(
        self,
        magi: float,
        filing_status: FilingStatus,
        years_from_base: int = 0,
        projection_year: int | None = None,
    ) -> float:
        """
        Calculate annual Medicare healthcare costs including IRMAA.

        Args:
            magi: Modified Adjusted Gross Income for IRMAA calculation
            filing_status: Tax filing status for IRMAA brackets
            years_from_base: Years from base year for inflation adjustment
            projection_year: Calendar year for IRMAA bracket adjustment

        Returns:
            Annual Medicare healthcare cost
        """
        inflation_factor = (1 + self.config.healthcare_inflation_rate) ** years_from_base

        # Base Part B costs
        part_b_annual = self.config.medicare_part_b_base_premium * 12
        part_b_annual += self.config.medicare_part_b_deductible

        # Part D costs
        part_d_annual = self.config.medicare_part_d_premium * 12
        part_d_annual += self.config.medicare_part_d_deductible
        part_d_annual += self.config.estimated_annual_drug_costs

        # IRMAA surcharges
        irmaa_annual = self.irmaa_calculator.get_annual_irmaa_cost(
            magi, filing_status, projection_year
        )

        # Supplemental coverage costs
        if self.config.medicare_plan_type == MedicarePlan.MEDICARE_ADVANTAGE:
            supplement_annual = self.config.medicare_advantage_monthly_premium * 12
            # Add expected OOP for Medicare Advantage (assume 30% of max)
            supplement_annual += self.config.medicare_advantage_out_of_pocket_max * 0.3
        elif self.config.medicare_plan_type in (MedicarePlan.MEDIGAP_F, MedicarePlan.MEDIGAP_G):
            supplement_annual = self.config.medigap_monthly_premium * 12
            # Medigap covers most OOP costs, minimal additional expected
            if self.config.medicare_plan_type == MedicarePlan.MEDIGAP_G:
                # Plan G doesn't cover Part B deductible
                supplement_annual += self.config.medicare_part_b_deductible
        else:
            # Original Medicare only - higher expected OOP
            supplement_annual = 2000.0  # Estimated annual OOP without supplement

        total = part_b_annual + part_d_annual + irmaa_annual + supplement_annual
        return total * inflation_factor

    def _calculate_ltc_cost(self, years_from_base: int = 0) -> float:
        """
        Calculate expected annual long-term care costs.

        This calculates the expected value of LTC costs, accounting for
        probability of needing care and any insurance coverage.

        Args:
            years_from_base: Years from base year for inflation adjustment

        Returns:
            Expected annual LTC cost (probability-weighted)
        """
        inflation_factor = (1 + self.config.healthcare_inflation_rate) ** years_from_base

        # LTC insurance premium (if applicable)
        insurance_premium = 0.0
        insurance_coverage = 0.0

        if self.config.has_ltc_insurance:
            insurance_premium = self.config.ltc_insurance_monthly_premium * 12
            # Daily benefit coverage
            insurance_coverage = min(
                self.config.ltc_insurance_daily_benefit * 365,
                self.config.ltc_annual_cost,
            )

        # Expected self-pay LTC costs (probability-weighted)
        expected_annual_need = self.config.ltc_annual_cost - insurance_coverage
        probability_weighted_cost = expected_annual_need * self.config.ltc_expected_need_probability

        total = insurance_premium + max(0, probability_weighted_cost)
        return total * inflation_factor

    def calculate_annual_cost(
        self,
        age: int,
        filing_status: FilingStatus = FilingStatus.MARRIED_FILING_JOINTLY,
        magi: float = 100000.0,
        base_year: int = 2024,
    ) -> dict[str, float]:
        """
        Calculate total annual healthcare costs for a given age.

        Args:
            age: Current age
            filing_status: Tax filing status for IRMAA calculation
            magi: Modified Adjusted Gross Income (from 2 years prior for IRMAA)
            base_year: Base year for calculations (costs expressed in this year's dollars)

        Returns:
            Dictionary with cost breakdown:
            - phase: Current healthcare phase
            - premiums: Annual premium costs
            - out_of_pocket: Expected out-of-pocket costs
            - irmaa: IRMAA surcharges (Medicare only)
            - ltc_component: Long-term care costs (if applicable)
            - total: Total annual healthcare cost
        """
        phase = self.get_healthcare_phase(age)
        years_from_base = 0  # For single-year calculation, no inflation adjustment
        projection_year = base_year

        result = {
            "phase": phase.value,
            "premiums": 0.0,
            "out_of_pocket": 0.0,
            "irmaa": 0.0,
            "ltc_component": 0.0,
            "total": 0.0,
        }

        if phase == HealthcarePhase.PRE_MEDICARE:
            result["premiums"] = self.config.pre_medicare_monthly_premium * 12
            max_oop = (
                self.config.pre_medicare_out_of_pocket_max
                - self.config.pre_medicare_annual_deductible
            )
            result["out_of_pocket"] = (
                self.config.pre_medicare_annual_deductible
                + max_oop * self.config.pre_medicare_expected_utilization
            )

        elif phase == HealthcarePhase.MEDICARE:
            # Premiums
            result["premiums"] = (
                self.config.medicare_part_b_base_premium * 12
                + self.config.medicare_part_d_premium * 12
            )
            if self.config.medicare_plan_type == MedicarePlan.MEDICARE_ADVANTAGE:
                result["premiums"] += self.config.medicare_advantage_monthly_premium * 12
            elif self.config.medicare_plan_type in (MedicarePlan.MEDIGAP_F, MedicarePlan.MEDIGAP_G):
                result["premiums"] += self.config.medigap_monthly_premium * 12

            # IRMAA
            part_b_adj, part_d_adj = self.irmaa_calculator.calculate_irmaa(
                magi, filing_status, projection_year
            )
            result["irmaa"] = (part_b_adj + part_d_adj) * 12

            # Out-of-pocket
            result["out_of_pocket"] = (
                self.config.medicare_part_b_deductible
                + self.config.medicare_part_d_deductible
                + self.config.estimated_annual_drug_costs
            )
            if self.config.medicare_plan_type == MedicarePlan.MEDICARE_ADVANTAGE:
                result["out_of_pocket"] += self.config.medicare_advantage_out_of_pocket_max * 0.3
            elif self.config.medicare_plan_type == MedicarePlan.MEDIGAP_G:
                result["out_of_pocket"] += self.config.medicare_part_b_deductible

        else:  # LONG_TERM_CARE phase
            # Include Medicare costs plus LTC
            medicare_result = self.calculate_annual_cost(
                age=self.MEDICARE_ELIGIBILITY_AGE,
                filing_status=filing_status,
                magi=magi,
                base_year=base_year,
            )
            result["premiums"] = medicare_result["premiums"]
            result["out_of_pocket"] = medicare_result["out_of_pocket"]
            result["irmaa"] = medicare_result["irmaa"]

            # LTC component
            if self.config.has_ltc_insurance:
                result["ltc_component"] = self.config.ltc_insurance_monthly_premium * 12
            ltc_self_pay = max(
                0,
                self.config.ltc_annual_cost
                - (
                    self.config.ltc_insurance_daily_benefit * 365
                    if self.config.has_ltc_insurance
                    else 0
                ),
            )
            result["ltc_component"] += ltc_self_pay * self.config.ltc_expected_need_probability

        result["total"] = (
            result["premiums"] + result["out_of_pocket"] + result["irmaa"] + result["ltc_component"]
        )

        return result

    def project_lifetime_costs(
        self,
        start_age: int,
        end_age: int,
        filing_status: FilingStatus = FilingStatus.MARRIED_FILING_JOINTLY,
        initial_magi: float = 100000.0,
        magi_growth_rate: float = 0.02,
        base_year: int = 2024,
        real_dollars: bool = True,
    ) -> dict[str, Any]:
        """
        Project lifetime healthcare costs from start_age to end_age.

        Args:
            start_age: Starting age for projection
            end_age: Ending age for projection (inclusive)
            filing_status: Tax filing status for IRMAA calculations
            initial_magi: Starting MAGI (will grow at magi_growth_rate)
            magi_growth_rate: Annual MAGI growth rate
            base_year: Base year for calculations
            real_dollars: If True, report in constant base_year dollars;
                         if False, report in nominal (inflated) dollars

        Returns:
            Dictionary containing:
            - yearly_costs: List of annual cost breakdowns by age
            - total_cost: Sum of all projected costs
            - average_annual: Average annual cost
            - phase_totals: Total costs by healthcare phase
            - summary: High-level summary statistics
        """
        if start_age >= end_age:
            raise ValueError(f"start_age ({start_age}) must be < end_age ({end_age})")

        yearly_costs: list[dict] = []
        phase_totals = {phase.value: 0.0 for phase in HealthcarePhase}
        total_cost = 0.0

        for age in range(start_age, end_age + 1):
            years_from_base = age - start_age
            projection_year = base_year + years_from_base

            # Project MAGI
            projected_magi = initial_magi * ((1 + magi_growth_rate) ** years_from_base)

            # Calculate costs for this year
            phase = self.get_healthcare_phase(age)

            if phase == HealthcarePhase.PRE_MEDICARE:
                annual_cost = self._calculate_pre_medicare_cost(
                    years_from_base if not real_dollars else 0
                )
            elif phase == HealthcarePhase.MEDICARE:
                annual_cost = self._calculate_medicare_cost(
                    projected_magi,
                    filing_status,
                    years_from_base if not real_dollars else 0,
                    projection_year,
                )
            else:  # LTC phase
                # Medicare costs + LTC costs
                annual_cost = self._calculate_medicare_cost(
                    projected_magi,
                    filing_status,
                    years_from_base if not real_dollars else 0,
                    projection_year,
                )
                annual_cost += self._calculate_ltc_cost(years_from_base if not real_dollars else 0)

            # Apply healthcare inflation for real dollar calculations
            if real_dollars:
                # Costs are already in base year dollars, just apply healthcare inflation
                inflation_factor = (1 + self.config.healthcare_inflation_rate) ** years_from_base
                annual_cost *= inflation_factor

            yearly_costs.append(
                {
                    "age": age,
                    "year": projection_year,
                    "phase": phase.value,
                    "magi": projected_magi,
                    "annual_cost": round(annual_cost, 2),
                }
            )

            phase_totals[phase.value] += annual_cost
            total_cost += annual_cost

        num_years = end_age - start_age + 1

        return {
            "yearly_costs": yearly_costs,
            "total_cost": round(total_cost, 2),
            "average_annual": round(total_cost / num_years, 2),
            "phase_totals": {k: round(v, 2) for k, v in phase_totals.items()},
            "summary": {
                "start_age": start_age,
                "end_age": end_age,
                "years_projected": num_years,
                "base_year": base_year,
                "real_dollars": real_dollars,
                "healthcare_inflation_rate": self.config.healthcare_inflation_rate,
                "filing_status": filing_status.value,
            },
        }
