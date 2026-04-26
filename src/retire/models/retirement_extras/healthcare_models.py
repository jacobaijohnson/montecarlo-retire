"""Healthcare costs, spending phases, and long-term care models."""

from dataclasses import dataclass
from enum import Enum


class HealthcareCoverageType(str, Enum):
    """Type of healthcare coverage."""

    EMPLOYER = "employer"
    ACA_MARKETPLACE = "aca_marketplace"
    COBRA = "cobra"
    MEDICARE = "medicare"
    MEDICAID = "medicaid"
    VA = "va"
    PRIVATE = "private"


@dataclass
class HealthcareCosts:
    """Healthcare cost configuration."""

    pre_65_monthly_premium: float = 800.0
    pre_65_annual_deductible: float = 3000.0
    pre_65_annual_out_of_pocket_max: float = 8000.0
    pre_65_coverage_type: HealthcareCoverageType = HealthcareCoverageType.ACA_MARKETPLACE
    medicare_part_b_monthly: float = 175.0
    medicare_part_d_monthly: float = 35.0
    medigap_monthly: float = 150.0
    medicare_annual_out_of_pocket: float = 2000.0
    healthcare_inflation_rate: float = 0.055
    expects_aca_subsidy: bool = True
    include_irmaa: bool = True

    def calculate_annual_cost(
        self, age: int, household_size: int = 1, estimated_magi: float = 0, is_married: bool = False
    ) -> dict:
        """Calculate annual healthcare costs for a given age."""
        if age >= 65:
            part_b = self.medicare_part_b_monthly * 12
            part_d = self.medicare_part_d_monthly * 12
            medigap = self.medigap_monthly * 12
            oop = self.medicare_annual_out_of_pocket
            irmaa_surcharge = 0
            if self.include_irmaa and estimated_magi > 0:
                if is_married:
                    if estimated_magi > 750_000:
                        irmaa_surcharge = (408.20 - 174.70) * 12
                    elif estimated_magi > 640_000:
                        irmaa_surcharge = (329.70 - 174.70) * 12
                    elif estimated_magi > 386_000:
                        irmaa_surcharge = (252.00 - 174.70) * 12
                    elif estimated_magi > 246_000:
                        irmaa_surcharge = (209.80 - 174.70) * 12
                    elif estimated_magi > 206_000:
                        irmaa_surcharge = 12.90 * 12
                else:
                    if estimated_magi > 500_000:
                        irmaa_surcharge = (408.20 - 174.70) * 12
                    elif estimated_magi > 320_000:
                        irmaa_surcharge = (329.70 - 174.70) * 12
                    elif estimated_magi > 193_000:
                        irmaa_surcharge = (252.00 - 174.70) * 12
                    elif estimated_magi > 123_000:
                        irmaa_surcharge = (209.80 - 174.70) * 12
                    elif estimated_magi > 103_000:
                        irmaa_surcharge = 12.90 * 12
            total = part_b + part_d + medigap + oop + irmaa_surcharge
            return {
                "coverage_type": "medicare",
                "part_b": part_b,
                "part_d": part_d,
                "medigap": medigap,
                "out_of_pocket": oop,
                "irmaa_surcharge": irmaa_surcharge,
                "total": total * household_size,
            }
        else:
            premium = self.pre_65_monthly_premium * 12
            deductible = self.pre_65_annual_deductible
            subsidy = 0
            if self.expects_aca_subsidy and estimated_magi > 0:
                fpl = 14_580 + (household_size - 1) * 5_140
                income_pct_fpl = estimated_magi / fpl
                if income_pct_fpl <= 1.5:
                    subsidy = premium * 0.90
                elif income_pct_fpl <= 2.0:
                    subsidy = premium * 0.75
                elif income_pct_fpl <= 3.0:
                    subsidy = premium * 0.50
                elif income_pct_fpl <= 4.0:
                    subsidy = premium * 0.25
            net_premium = premium - subsidy
            total = net_premium + deductible
            return {
                "coverage_type": self.pre_65_coverage_type.value,
                "gross_premium": premium,
                "aca_subsidy": subsidy,
                "net_premium": net_premium,
                "deductible": deductible,
                "total": total * household_size,
                "subsidy_warning": income_pct_fpl > 4.0 if "income_pct_fpl" in dir() else False,
            }


@dataclass
class SpendingPhases:
    """Retirement spending phases (Go-Go, Slow-Go, No-Go)."""

    go_go_end_age: int = 75
    slow_go_end_age: int = 85
    go_go_multiplier: float = 1.0
    slow_go_multiplier: float = 0.80
    no_go_multiplier: float = 0.70
    no_go_healthcare_add: float = 15_000

    def get_spending_multiplier(self, age: int, retirement_age: int) -> tuple[float, str]:
        if age < retirement_age:
            return 1.0, "accumulation"
        elif age <= self.go_go_end_age:
            return self.go_go_multiplier, "go_go"
        elif age <= self.slow_go_end_age:
            return self.slow_go_multiplier, "slow_go"
        else:
            return self.no_go_multiplier, "no_go"

    def get_healthcare_add(self, age: int) -> float:
        if age > self.slow_go_end_age:
            return self.no_go_healthcare_add
        return 0


class LTCType(str, Enum):
    """Type of long-term care."""

    HOME_CARE = "home_care"
    ASSISTED_LIVING = "assisted_living"
    NURSING_HOME = "nursing_home"
    MEMORY_CARE = "memory_care"


@dataclass
class LongTermCareCosts:
    """Long-term care cost configuration."""

    probability_of_needing_ltc: float = 0.70
    expected_duration_years: float = 2.5
    home_care_monthly: float = 5_500
    assisted_living_monthly: float = 4_800
    nursing_home_monthly: float = 9_500
    memory_care_monthly: float = 6_500
    ltc_inflation_rate: float = 0.04
    has_ltc_insurance: bool = False
    ltc_insurance_daily_benefit: float = 200
    ltc_insurance_benefit_period_years: float = 3
    assume_ltc_at_age: int | None = None
    ltc_type: LTCType = LTCType.NURSING_HOME

    def calculate_expected_ltc_cost(self, current_age: int, assume_need_at_age: int = 85) -> dict:
        years_until_need = assume_need_at_age - current_age
        monthly_costs = {
            LTCType.HOME_CARE: self.home_care_monthly,
            LTCType.ASSISTED_LIVING: self.assisted_living_monthly,
            LTCType.NURSING_HOME: self.nursing_home_monthly,
            LTCType.MEMORY_CARE: self.memory_care_monthly,
        }
        monthly_cost = monthly_costs.get(self.ltc_type, self.nursing_home_monthly)
        future_monthly = monthly_cost * (1 + self.ltc_inflation_rate) ** years_until_need
        future_total = future_monthly * 12 * self.expected_duration_years
        expected_cost = future_total * self.probability_of_needing_ltc
        insurance_coverage = 0
        if self.has_ltc_insurance:
            daily_benefit = self.ltc_insurance_daily_benefit
            days_covered = self.ltc_insurance_benefit_period_years * 365
            insurance_coverage = min(daily_benefit * days_covered, future_total)
        net_expected = expected_cost - (insurance_coverage * self.probability_of_needing_ltc)
        return {
            "future_monthly_cost": future_monthly,
            "future_total_cost": future_total,
            "expected_cost": expected_cost,
            "insurance_coverage": insurance_coverage,
            "net_expected_cost": net_expected,
            "years_until_need": years_until_need,
        }
