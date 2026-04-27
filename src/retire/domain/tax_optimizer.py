"""Tax optimization strategy generator for retirement planning.

This module provides tools for optimizing tax strategies including:
- Roth conversion ladder planning
- RMD projections and minimization
- Tax-efficient withdrawal sequencing
- Bracket filling strategies
"""

from dataclasses import dataclass
from typing import Optional
from datetime import date


from retire.models.scenario import Scenario
from retire.domain.rmd import RMDCalculator
from retire.domain.withdrawal import (
    get_irmaa_impact_analysis,
    IRMAA_LOOKBACK_YEARS,
    MEDICARE_AGE,
)
from retire.domain.tax_year_config import get_tax_year_config, get_standard_deduction


def _convert_brackets_to_optimizer_format(
    brackets: tuple[tuple[float, float], ...]
) -> list[tuple[float, float, float]]:
    """Convert tax_year_config bracket format to optimizer format.

    tax_year_config uses (width, rate) tuples.
    optimizer needs (lower, upper, rate) tuples.
    """
    result = []
    lower = 0.0
    for width, rate in brackets:
        upper = lower + width if width != float("inf") else float("inf")
        result.append((lower, upper, rate))
        lower = upper
    return result


def get_tax_brackets_for_year(year: int = 2024, filing_status: str = "married_filing_jointly"):
    """Get tax brackets in optimizer format for a given year."""
    config = get_tax_year_config(year)
    if filing_status == "married_filing_jointly":
        return _convert_brackets_to_optimizer_format(config.brackets_mfj)
    return _convert_brackets_to_optimizer_format(config.brackets_single)


TAX_BRACKETS_MFJ_2024 = get_tax_brackets_for_year(2024, "married_filing_jointly")
TAX_BRACKETS_SINGLE_2024 = get_tax_brackets_for_year(2024, "single")


@dataclass
class RMDProjection:
    """RMD projection for a specific year."""
    age: int
    year: int
    pretax_balance: float
    rmd_amount: float
    tax_on_rmd: float
    effective_rate: float
    cumulative_rmd: float
    cumulative_tax: float


@dataclass
class RothConversionRecommendation:
    """Recommendation for Roth conversion amount."""
    year: int
    age: int
    current_pretax: float
    current_roth: float
    recommended_conversion: float
    tax_on_conversion: float
    tax_bracket_used: str
    rationale: str


@dataclass
class TaxOptimizationPlan:
    """Complete tax optimization plan."""
    rmd_projections: list[RMDProjection]
    conversion_recommendations: list[RothConversionRecommendation]
    total_lifetime_rmd_tax: float
    total_conversion_tax: float
    estimated_tax_savings: float
    optimal_conversion_years: list[int]
    summary: str
    key_insights: list[str]


class TaxOptimizer:
    """
    Tax strategy optimizer for retirement accounts.

    Analyzes a scenario and provides recommendations for:
    - Roth conversion timing and amounts
    - RMD minimization strategies
    - Tax bracket optimization
    """

    def __init__(
        self,
        scenario: Scenario,
        expected_return: float = None,
        inflation_rate: float = None,
    ):
        """Initialize the TaxOptimizer.

        Args:
            scenario: The retirement scenario
            expected_return: Expected annual return (defaults to scenario.expected_return)
            inflation_rate: Expected inflation rate (defaults to scenario.inflation_rate)
        """
        self.scenario = scenario

        # Use scenario values as defaults instead of hardcoded values
        self.expected_return = expected_return if expected_return is not None else scenario.expected_return
        self.inflation_rate = inflation_rate if inflation_rate is not None else scenario.inflation_rate

        # Initialize RMD calculator with spouse exception support
        beneficiary_is_spouse = scenario.spouse is not None
        spouse_birth_year = scenario.spouse.birth_date.year if scenario.spouse else None
        self.rmd_calc = RMDCalculator(
            scenario.primary.birth_date.year,
            beneficiary_is_spouse=beneficiary_is_spouse,
            spouse_birth_year=spouse_birth_year,
        )

        # Get tax brackets based on filing status
        if scenario.filing_status == "married_filing_jointly":
            self.tax_brackets = TAX_BRACKETS_MFJ_2024
        else:
            self.tax_brackets = TAX_BRACKETS_SINGLE_2024

    def project_rmds(
        self,
        years_ahead: int = 40,
        roth_conversions: Optional[dict[int, float]] = None,
    ) -> list[RMDProjection]:
        """
        Project RMDs over the planning horizon.

        Args:
            years_ahead: Number of years to project
            roth_conversions: Optional dict of {age: conversion_amount} to model

        Returns:
            List of RMD projections by year
        """
        current_age = self.scenario.primary.current_age
        current_year = date.today().year
        pretax_balance = self.scenario.pretax_balance

        projections = []
        cumulative_rmd = 0
        cumulative_tax = 0

        # Apply optional conversions
        conversions = roth_conversions or {}

        for i in range(years_ahead):
            age = current_age + i
            year = current_year + i

            # RMD age based on birth year (SECURE 2.0 Act)
            if age < self.rmd_calc.rmd_start_age:
                rmd = 0
            else:
                rmd = self.rmd_calc.calculate(age, pretax_balance)

            # Calculate tax on RMD (assuming this is only income for simplicity)
            tax_on_rmd = self._calculate_tax(rmd)
            effective_rate = (tax_on_rmd / rmd * 100) if rmd > 0 else 0

            cumulative_rmd += rmd
            cumulative_tax += tax_on_rmd

            projections.append(RMDProjection(
                age=age,
                year=year,
                pretax_balance=pretax_balance,
                rmd_amount=rmd,
                tax_on_rmd=tax_on_rmd,
                effective_rate=effective_rate,
                cumulative_rmd=cumulative_rmd,
                cumulative_tax=cumulative_tax,
            ))

            # Apply conversion if specified for this age
            conversion = conversions.get(age, 0)

            # Grow balance for next year (subtract RMD and conversion, then grow)
            pretax_balance = (pretax_balance - rmd - conversion) * (1 + self.expected_return)
            pretax_balance = max(0, pretax_balance)

        return projections

    def recommend_roth_conversions(
        self,
        target_bracket: str = "12%",
        max_years: int = 15,
    ) -> list[RothConversionRecommendation]:
        """
        Generate Roth conversion recommendations.

        Strategy: Convert enough each year to "fill up" a target tax bracket,
        typically the 12% or 22% bracket during early retirement years
        before RMDs begin.

        Args:
            target_bracket: Target tax bracket to fill ("10%", "12%", "22%", etc.)
            max_years: Maximum years to plan conversions

        Returns:
            List of conversion recommendations
        """
        recommendations = []
        current_age = self.scenario.primary.current_age
        retirement_age = self.scenario.primary.retirement_age
        current_year = date.today().year

        pretax_balance = self.scenario.pretax_balance
        roth_balance = self.scenario.roth_balance

        # Parse target bracket
        bracket_map = {
            "10%": (0, self.tax_brackets[0][1]),
            "12%": (self.tax_brackets[0][1], self.tax_brackets[1][1]),
            "22%": (self.tax_brackets[1][1], self.tax_brackets[2][1]),
            "24%": (self.tax_brackets[2][1], self.tax_brackets[3][1]),
        }

        if target_bracket not in bracket_map:
            target_bracket = "12%"

        bracket_floor, bracket_ceiling = bracket_map[target_bracket]

        # Find conversion window: retirement to age 73 (RMD start)
        conversion_start = max(current_age, retirement_age)
        conversion_end = min(conversion_start + max_years, self.rmd_calc.rmd_start_age)

        for i in range(conversion_end - conversion_start):
            age = conversion_start + i
            year = current_year + (age - current_age)

            if pretax_balance <= 0:
                break

            # Estimate other income (SS, pensions, etc.)
            other_income = 0
            if age >= self.scenario.primary.ss_claiming_age:
                # Use actual SS benefit from scenario if available, fall back to national average
                monthly_ss = self.scenario.primary.estimated_ss_benefit if self.scenario.primary.estimated_ss_benefit else 2500
                annual_ss = monthly_ss * 12
                # Simplified: assumes 85% of SS is taxable (highest tier).
                # Actual taxation depends on provisional income:
                #   - 0% if combined income < $25k single / $32k MFJ
                #   - Up to 50% if < $34k single / $44k MFJ
                #   - Up to 85% above those thresholds
                other_income = annual_ss * 0.85

            # Calculate room in target bracket
            headroom = max(0, bracket_ceiling - other_income - bracket_floor)

            # Recommended conversion is the lesser of headroom or remaining balance
            recommended = min(headroom, pretax_balance)

            if recommended > 1000:  # Only recommend meaningful conversions
                tax_on_conversion = self._calculate_tax(recommended + other_income) - self._calculate_tax(other_income)

                rationale = self._generate_conversion_rationale(
                    age=age,
                    other_income=other_income,
                    bracket_ceiling=bracket_ceiling,
                    recommended=recommended,
                    target_bracket=target_bracket,
                )

                recommendations.append(RothConversionRecommendation(
                    year=year,
                    age=age,
                    current_pretax=pretax_balance,
                    current_roth=roth_balance,
                    recommended_conversion=recommended,
                    tax_on_conversion=tax_on_conversion,
                    tax_bracket_used=target_bracket,
                    rationale=rationale,
                ))

                # Update balances
                pretax_balance -= recommended
                roth_balance += recommended

            # Grow balances
            pretax_balance *= (1 + self.expected_return)
            roth_balance *= (1 + self.expected_return)

        return recommendations

    def generate_optimization_plan(self) -> TaxOptimizationPlan:
        """
        Generate a complete tax optimization plan.

        Returns:
            TaxOptimizationPlan with RMD projections, conversion recommendations,
            and estimated tax savings.
        """
        # Project RMDs without conversions (baseline)
        baseline_rmds = self.project_rmds()
        baseline_rmd_tax = sum(p.tax_on_rmd for p in baseline_rmds)

        # Generate conversion recommendations
        conversion_recs = self.recommend_roth_conversions(target_bracket="12%")

        # Calculate total conversion tax
        total_conversion_tax = sum(r.tax_on_conversion for r in conversion_recs)

        # Project RMDs with recommended conversions
        conversions_dict = {r.age: r.recommended_conversion for r in conversion_recs}
        optimized_rmds = self.project_rmds(roth_conversions=conversions_dict)
        optimized_rmd_tax = sum(p.tax_on_rmd for p in optimized_rmds)

        # Calculate savings
        estimated_savings = baseline_rmd_tax - optimized_rmd_tax - total_conversion_tax

        # Generate insights
        insights = self._generate_insights(
            baseline_rmds=baseline_rmds,
            optimized_rmds=optimized_rmds,
            conversion_recs=conversion_recs,
            estimated_savings=estimated_savings,
        )

        # Generate summary
        summary = self._generate_summary(
            baseline_rmd_tax=baseline_rmd_tax,
            total_conversion_tax=total_conversion_tax,
            estimated_savings=estimated_savings,
            conversion_recs=conversion_recs,
        )

        return TaxOptimizationPlan(
            rmd_projections=optimized_rmds,
            conversion_recommendations=conversion_recs,
            total_lifetime_rmd_tax=optimized_rmd_tax,
            total_conversion_tax=total_conversion_tax,
            estimated_tax_savings=max(0, estimated_savings),
            optimal_conversion_years=[r.year for r in conversion_recs],
            summary=summary,
            key_insights=insights,
        )

    def _calculate_tax(self, income: float) -> float:
        """Calculate federal tax on income using progressive brackets with standard deduction."""
        assert income >= 0, f"income must be >= 0, got {income}"
        std_deduction = get_standard_deduction(self.scenario.filing_status)
        taxable = max(0.0, income - std_deduction)

        tax = 0.0
        remaining = taxable

        for lower, upper, rate in self.tax_brackets:
            if remaining <= 0:
                break
            bracket_income = min(remaining, upper - lower)
            tax += bracket_income * rate
            remaining -= bracket_income

        return max(0.0, tax)

    def _generate_conversion_rationale(
        self,
        age: int,
        other_income: float,
        bracket_ceiling: float,
        recommended: float,
        target_bracket: str,
    ) -> str:
        """Generate explanation for a conversion recommendation."""
        if age < 62:
            phase = "early retirement"
        elif age < self.rmd_calc.rmd_start_age:
            phase = "pre-RMD window"
        else:
            phase = "during RMDs"

        if other_income < 20000:
            income_note = "minimal other income"
        elif other_income < 50000:
            income_note = "moderate Social Security"
        else:
            income_note = "significant other income"

        # Check IRMAA impact for ages approaching Medicare (63+)
        is_married = self.scenario.filing_status == "married_filing_jointly"
        total_income = other_income + recommended
        irmaa_warning = ""

        # IRMAA look-back is 2 years. Warning at age 63+ is correct because
        # a Roth conversion at 63 affects IRMAA premiums at age 65 (Medicare start).
        if age >= (MEDICARE_AGE - IRMAA_LOOKBACK_YEARS):
            irmaa_analysis = get_irmaa_impact_analysis(total_income, is_married, age)

            if irmaa_analysis["triggers_irmaa"]:
                irmaa_warning = (
                    f" ⚠️ CAUTION: This conversion may trigger IRMAA surcharges "
                    f"(~${irmaa_analysis['surcharge']:,.0f}/yr) at Medicare age {irmaa_analysis['medicare_impact_age']}. "
                    f"Consider reducing conversion by ${-irmaa_analysis['threshold_gap']:,.0f} to avoid."
                )
            elif irmaa_analysis["threshold_gap"] < 10000:
                irmaa_warning = (
                    f" 📍 Note: Only ${irmaa_analysis['threshold_gap']:,.0f} room before IRMAA threshold."
                )

        return (
            f"Convert ${recommended:,.0f} during {phase} to fill {target_bracket} bracket. "
            f"With {income_note}, this stays below the ${bracket_ceiling:,.0f} threshold. "
            f"Future RMDs will be reduced, potentially saving taxes later.{irmaa_warning}"
        )

    def _generate_insights(
        self,
        baseline_rmds: list[RMDProjection],
        optimized_rmds: list[RMDProjection],
        conversion_recs: list[RothConversionRecommendation],
        estimated_savings: float,
    ) -> list[str]:
        """Generate key insights from the analysis."""
        insights = []

        # Insight 1: Total RMD exposure
        total_baseline_rmd = sum(p.rmd_amount for p in baseline_rmds)
        if total_baseline_rmd > 0:
            insights.append(
                f"📊 Without optimization, projected lifetime RMDs total ${total_baseline_rmd:,.0f}"
            )

        # Insight 2: Conversion opportunity
        if conversion_recs:
            total_conversions = sum(r.recommended_conversion for r in conversion_recs)
            years = len(conversion_recs)
            insights.append(
                f"💡 Opportunity to convert ${total_conversions:,.0f} over {years} years before RMDs begin"
            )

        # Insight 3: Tax savings
        if estimated_savings > 1000:
            insights.append(
                f"💰 Estimated lifetime tax savings: ${estimated_savings:,.0f} through strategic conversions"
            )
        elif estimated_savings < -1000:
            insights.append(
                "⚠️ Conversions may not reduce total taxes - consider market conditions and future tax rates"
            )

        # Insight 4: Peak RMD year
        peak_rmd = max(baseline_rmds, key=lambda p: p.rmd_amount, default=None)
        if peak_rmd and peak_rmd.rmd_amount > 0:
            insights.append(
                f"📈 Peak RMD of ${peak_rmd.rmd_amount:,.0f} projected at age {peak_rmd.age}"
            )

        # Insight 5: Bracket advice
        current_age = self.scenario.primary.current_age
        retirement_age = self.scenario.primary.retirement_age
        if current_age < retirement_age and current_age < 60:
            insights.append(
                "⏰ Consider starting conversions at retirement (before RMDs) when income may be lower"
            )

        return insights

    def _generate_summary(
        self,
        baseline_rmd_tax: float,
        total_conversion_tax: float,
        estimated_savings: float,
        conversion_recs: list[RothConversionRecommendation],
    ) -> str:
        """Generate a summary paragraph of the optimization strategy."""
        if not conversion_recs:
            return (
                "No Roth conversion opportunities identified at this time. "
                "This may be because you're already past the optimal conversion window, "
                "or your current pre-tax balance is low enough that RMDs won't create "
                "a significant tax burden."
            )

        years = len(conversion_recs)
        total_convert = sum(r.recommended_conversion for r in conversion_recs)
        first_year = conversion_recs[0].year if conversion_recs else 0

        if estimated_savings > 10000:
            quality = "substantial"
        elif estimated_savings > 0:
            quality = "modest"
        else:
            quality = "minimal"

        return (
            f"The analysis recommends converting ${total_convert:,.0f} over {years} years, "
            f"starting in {first_year}. This would cost approximately ${total_conversion_tax:,.0f} "
            f"in conversion taxes but could reduce future RMD taxes by ${baseline_rmd_tax:,.0f}. "
            f"The net result is a {quality} estimated savings of ${max(0, estimated_savings):,.0f}. "
            f"Conversions should target the 12% bracket during years with lower income."
        )
