"""Recommendation engine for retirement scenario analysis.

This module provides intelligent recommendations based on simulation results,
identifying potential issues and suggesting optimizations to improve
retirement outcomes.
"""

from enum import Enum
from typing import Callable, Optional
from uuid import uuid4

from pydantic import BaseModel, Field

from retire.models.scenario import Scenario
from retire.models.simulation import SimulationResult


class RecommendationPriority(str, Enum):
    """Priority levels for recommendations.

    Higher priority recommendations should be addressed first as they
    have greater impact on retirement success.
    """

    CRITICAL = "critical"  # Immediate action required
    HIGH = "high"  # Important optimization
    MEDIUM = "medium"  # Beneficial improvement
    LOW = "low"  # Nice to have
    INFO = "info"  # Informational only


class RecommendationCategory(str, Enum):
    """Categories of recommendations for grouping and filtering.

    Each category represents a different aspect of retirement planning
    that can be optimized.
    """

    SUCCESS_RATE = "success_rate"  # Overall plan success
    WITHDRAWAL_RATE = "withdrawal_rate"  # Spending sustainability
    SOCIAL_SECURITY = "social_security"  # SS claiming optimization
    TAX_OPTIMIZATION = "tax_optimization"  # Tax efficiency
    ASSET_ALLOCATION = "asset_allocation"  # Investment mix
    HEALTHCARE = "healthcare"  # Healthcare planning
    DEBT = "debt"  # Debt management
    INCOME = "income"  # Income optimization
    SAVINGS = "savings"  # Savings rate


class Recommendation(BaseModel):
    """A single actionable recommendation for improving retirement outcomes.

    Each recommendation identifies a specific issue or opportunity and
    provides guidance on how to address it.
    """

    id: str = Field(default_factory=lambda: str(uuid4()))
    priority: RecommendationPriority
    category: RecommendationCategory
    title: str = Field(description="Brief headline for the recommendation")
    description: str = Field(description="Detailed explanation of the issue and recommendation")
    action: str = Field(description="Suggested action code or identifier for UI handling")
    impact_estimate: str = Field(description="Estimated impact, e.g., '+5% success rate'")
    effort: str = Field(
        description="Implementation effort level",
        pattern="^(easy|medium|hard)$",
    )
    dismissed: bool = Field(default=False, description="Whether user has dismissed this recommendation")


class ComparisonResult(BaseModel):
    """Result of comparing multiple scenarios.

    Provides a structured comparison of different retirement scenarios
    to help users understand trade-offs.
    """

    base_scenario_id: Optional[str] = None
    base_scenario_name: str
    base_success_rate: float
    comparisons: list[dict] = Field(default_factory=list)
    best_scenario_name: str = ""
    best_success_rate: float = 0.0
    summary: str = ""


class RecommendationEngine:
    """
    Engine for analyzing retirement scenarios and generating actionable recommendations.

    The engine examines simulation results and scenario configurations to identify
    potential issues and optimization opportunities. Recommendations are prioritized
    based on their potential impact on retirement success.

    Example usage:
        >>> engine = RecommendationEngine()
        >>> recommendations = engine.analyze(scenario, simulation_result)
        >>> for rec in recommendations:
        ...     print(f"{rec.priority.value}: {rec.title}")
    """

    # Thresholds for success rate warnings
    SUCCESS_RATE_CRITICAL = 0.60
    SUCCESS_RATE_HIGH = 0.75
    SUCCESS_RATE_MEDIUM = 0.85

    # Thresholds for withdrawal rate warnings
    WITHDRAWAL_RATE_WARNING = 0.045  # 4.5%

    # Full retirement age for Social Security
    FULL_RETIREMENT_AGE = 67

    # Thresholds for expense ratio (weighted average)
    HIGH_EXPENSE_RATIO = 0.005  # 0.5%

    # Emergency fund threshold (months of expenses)
    MIN_EMERGENCY_FUND_MONTHS = 6

    # Roth conversion recommendation threshold
    HIGH_PRETAX_RATIO = 0.70  # 70% of portfolio in pre-tax

    # Concentration threshold
    CONCENTRATION_THRESHOLD = 0.40  # 40% in single asset class

    def __init__(self) -> None:
        """Initialize the recommendation engine."""
        pass

    def analyze(
        self,
        scenario: Scenario,
        simulation_result: SimulationResult,
    ) -> list[Recommendation]:
        """
        Analyze a scenario and its simulation results to generate recommendations.

        Examines multiple aspects of the retirement plan including success rate,
        withdrawal strategy, Social Security claiming, tax efficiency, and more.

        Args:
            scenario: The retirement scenario configuration
            simulation_result: Results from running the simulation

        Returns:
            List of recommendations sorted by priority (critical first)
        """
        recommendations: list[Recommendation] = []

        # Check success rate
        recommendations.extend(
            self._check_success_rate(simulation_result)
        )

        # Check withdrawal rate
        recommendations.extend(
            self._check_withdrawal_rate(scenario, simulation_result)
        )

        # Check Social Security claiming age
        recommendations.extend(
            self._check_social_security(scenario)
        )

        # Check Roth conversion opportunity
        recommendations.extend(
            self._check_roth_conversions(scenario)
        )

        # Check expense ratios
        recommendations.extend(
            self._check_expense_ratio(scenario)
        )

        # Check emergency fund
        recommendations.extend(
            self._check_emergency_fund(scenario)
        )

        # Check healthcare planning
        recommendations.extend(
            self._check_healthcare(scenario)
        )

        # Check asset concentration
        recommendations.extend(
            self._check_asset_allocation(scenario)
        )

        # Sort by priority (critical first)
        priority_order = {
            RecommendationPriority.CRITICAL: 0,
            RecommendationPriority.HIGH: 1,
            RecommendationPriority.MEDIUM: 2,
            RecommendationPriority.LOW: 3,
            RecommendationPriority.INFO: 4,
        }
        recommendations.sort(key=lambda r: priority_order[r.priority])

        return recommendations

    def _check_success_rate(
        self,
        result: SimulationResult,
    ) -> list[Recommendation]:
        """Check if success rate is below acceptable thresholds."""
        recommendations = []
        success_rate = result.success_rate

        if success_rate < self.SUCCESS_RATE_CRITICAL:
            recommendations.append(
                Recommendation(
                    priority=RecommendationPriority.CRITICAL,
                    category=RecommendationCategory.SUCCESS_RATE,
                    title="Critical: High Risk of Running Out of Money",
                    description=(
                        f"Your plan has only a {success_rate:.0%} chance of success, "
                        f"meaning there's a {1 - success_rate:.0%} probability of running "
                        "out of money during retirement. This requires immediate attention. "
                        "Consider reducing spending, delaying retirement, or increasing savings."
                    ),
                    action="review_spending",
                    impact_estimate="+15-25% success rate with adjustments",
                    effort="hard",
                )
            )
        elif success_rate < self.SUCCESS_RATE_HIGH:
            recommendations.append(
                Recommendation(
                    priority=RecommendationPriority.HIGH,
                    category=RecommendationCategory.SUCCESS_RATE,
                    title="Success Rate Below Target",
                    description=(
                        f"Your plan has a {success_rate:.0%} success rate. While not critical, "
                        "this means roughly 1 in 4 simulations show potential issues. "
                        "Consider modest adjustments to improve your odds."
                    ),
                    action="optimize_plan",
                    impact_estimate="+10-15% success rate possible",
                    effort="medium",
                )
            )
        elif success_rate < self.SUCCESS_RATE_MEDIUM:
            recommendations.append(
                Recommendation(
                    priority=RecommendationPriority.MEDIUM,
                    category=RecommendationCategory.SUCCESS_RATE,
                    title="Consider Improving Success Rate",
                    description=(
                        f"Your plan has a {success_rate:.0%} success rate. This is acceptable "
                        "but leaves some room for improvement. Small optimizations could "
                        "provide additional security."
                    ),
                    action="fine_tune_plan",
                    impact_estimate="+5-10% success rate possible",
                    effort="easy",
                )
            )

        return recommendations

    def _check_withdrawal_rate(
        self,
        scenario: Scenario,
        result: SimulationResult,
    ) -> list[Recommendation]:
        """Check if withdrawal rate is too high."""
        recommendations = []

        if scenario.withdrawal_rate > self.WITHDRAWAL_RATE_WARNING:
            recommendations.append(
                Recommendation(
                    priority=RecommendationPriority.HIGH,
                    category=RecommendationCategory.WITHDRAWAL_RATE,
                    title="Withdrawal Rate May Be Too High",
                    description=(
                        f"Your planned withdrawal rate of {scenario.withdrawal_rate:.1%} "
                        f"exceeds the traditional safe withdrawal rate of 4%. "
                        "Historical data suggests higher rates significantly increase "
                        "the risk of depleting your portfolio during a 30-year retirement. "
                        "Consider reducing annual spending or building a larger nest egg."
                    ),
                    action="reduce_withdrawal_rate",
                    impact_estimate="+5-10% success rate per 0.5% reduction",
                    effort="medium",
                )
            )

        return recommendations

    def _check_social_security(
        self,
        scenario: Scenario,
    ) -> list[Recommendation]:
        """Check if Social Security is being claimed early."""
        recommendations = []

        primary_claiming_age = scenario.primary.ss_claiming_age

        if primary_claiming_age < self.FULL_RETIREMENT_AGE:
            reduction_per_year = 0.067  # Approximately 6.67% per year before FRA
            years_early = self.FULL_RETIREMENT_AGE - primary_claiming_age
            total_reduction = years_early * reduction_per_year

            recommendations.append(
                Recommendation(
                    priority=RecommendationPriority.MEDIUM,
                    category=RecommendationCategory.SOCIAL_SECURITY,
                    title="Consider Delaying Social Security",
                    description=(
                        f"You're planning to claim Social Security at age {primary_claiming_age}, "
                        f"which is {years_early} years before your full retirement age of "
                        f"{self.FULL_RETIREMENT_AGE}. This results in approximately "
                        f"{total_reduction:.0%} lower monthly benefits permanently. "
                        "Delaying until 70 maximizes benefits with 8% annual increases after FRA."
                    ),
                    action="delay_ss",
                    impact_estimate=f"+{total_reduction:.0%} monthly SS benefits",
                    effort="medium",
                )
            )

        # Check spouse if applicable
        if scenario.spouse and scenario.spouse.ss_claiming_age < self.FULL_RETIREMENT_AGE:
            years_early = self.FULL_RETIREMENT_AGE - scenario.spouse.ss_claiming_age
            recommendations.append(
                Recommendation(
                    priority=RecommendationPriority.LOW,
                    category=RecommendationCategory.SOCIAL_SECURITY,
                    title="Consider Delaying Spouse's Social Security",
                    description=(
                        f"Your spouse is planning to claim Social Security at age "
                        f"{scenario.spouse.ss_claiming_age}, which is {years_early} years "
                        "before full retirement age. Coordinating SS claiming strategies "
                        "between spouses can maximize lifetime household benefits."
                    ),
                    action="delay_spouse_ss",
                    impact_estimate="+$15,000-50,000 lifetime benefits",
                    effort="medium",
                )
            )

        return recommendations

    def _check_roth_conversions(
        self,
        scenario: Scenario,
    ) -> list[Recommendation]:
        """Check if Roth conversions might be beneficial."""
        recommendations = []

        total_balance = scenario.total_balance
        if total_balance == 0:
            return recommendations

        pretax_ratio = scenario.pretax_balance / total_balance

        if pretax_ratio > self.HIGH_PRETAX_RATIO and not scenario.roth_conversion_strategy:
            recommendations.append(
                Recommendation(
                    priority=RecommendationPriority.MEDIUM,
                    category=RecommendationCategory.TAX_OPTIMIZATION,
                    title="Consider Roth Conversion Strategy",
                    description=(
                        f"Your portfolio is {pretax_ratio:.0%} pre-tax accounts. "
                        "This creates potential tax challenges from Required Minimum "
                        "Distributions (RMDs) starting at age 73. Strategic Roth conversions "
                        "during lower-income years can reduce future tax burden and provide "
                        "tax-free growth. This is especially valuable if you expect to be "
                        "in a higher tax bracket later or want to leave tax-free inheritance."
                    ),
                    action="enable_roth_conversions",
                    impact_estimate="$50,000-200,000 lifetime tax savings",
                    effort="medium",
                )
            )

        return recommendations

    def _check_expense_ratio(
        self,
        scenario: Scenario,
    ) -> list[Recommendation]:
        """Check if investment expense ratios are too high."""
        recommendations = []

        # Calculate weighted average expense ratio
        total_balance = scenario.total_balance
        if total_balance == 0:
            return recommendations

        weighted_expense = 0.0
        has_expense_data = False

        for account in scenario.accounts:
            if hasattr(account, 'expense_ratio') and account.expense_ratio is not None:
                has_expense_data = True
                weighted_expense += account.balance * account.expense_ratio

        if has_expense_data:
            avg_expense_ratio = weighted_expense / total_balance

            if avg_expense_ratio > self.HIGH_EXPENSE_RATIO:
                annual_cost = total_balance * avg_expense_ratio
                recommendations.append(
                    Recommendation(
                        priority=RecommendationPriority.LOW,
                        category=RecommendationCategory.SAVINGS,
                        title="High Investment Expense Ratios",
                        description=(
                            f"Your average expense ratio of {avg_expense_ratio:.2%} "
                            f"costs approximately ${annual_cost:,.0f} per year. "
                            "Low-cost index funds typically charge 0.03-0.10%. "
                            "Reducing fees by 0.5% could add significant wealth over time."
                        ),
                        action="review_fund_expenses",
                        impact_estimate="+$50,000-100,000 over 20 years",
                        effort="easy",
                    )
                )

        return recommendations

    def _check_emergency_fund(
        self,
        scenario: Scenario,
    ) -> list[Recommendation]:
        """Check if emergency fund is adequate."""
        recommendations = []

        monthly_expenses = scenario.annual_expenses / 12
        min_emergency_fund = monthly_expenses * self.MIN_EMERGENCY_FUND_MONTHS

        # Check taxable accounts as proxy for emergency fund
        taxable_balance = scenario.taxable_balance

        if taxable_balance < min_emergency_fund:
            months_covered = taxable_balance / monthly_expenses if monthly_expenses > 0 else 0
            recommendations.append(
                Recommendation(
                    priority=RecommendationPriority.MEDIUM,
                    category=RecommendationCategory.SAVINGS,
                    title="Build Emergency Fund",
                    description=(
                        f"Your liquid taxable accounts (${taxable_balance:,.0f}) cover only "
                        f"{months_covered:.1f} months of expenses. Financial experts recommend "
                        f"maintaining {self.MIN_EMERGENCY_FUND_MONTHS} months "
                        f"(${min_emergency_fund:,.0f}) in accessible accounts to handle "
                        "unexpected expenses without tapping retirement accounts early."
                    ),
                    action="increase_emergency_fund",
                    impact_estimate="Reduced sequence-of-returns risk",
                    effort="medium",
                )
            )

        return recommendations

    def _check_healthcare(
        self,
        scenario: Scenario,
    ) -> list[Recommendation]:
        """Check if healthcare costs are planned for."""
        recommendations = []

        # Check if retiring before Medicare eligibility
        retirement_age = scenario.primary.retirement_age
        medicare_age = 65

        if retirement_age < medicare_age:
            gap_years = medicare_age - retirement_age
            estimated_annual_cost = 15000  # Conservative estimate for ACA coverage

            recommendations.append(
                Recommendation(
                    priority=RecommendationPriority.HIGH,
                    category=RecommendationCategory.HEALTHCARE,
                    title="Plan for Pre-Medicare Healthcare Gap",
                    description=(
                        f"You're planning to retire at {retirement_age}, which is "
                        f"{gap_years} years before Medicare eligibility at {medicare_age}. "
                        f"Healthcare costs during this gap could total ${estimated_annual_cost * gap_years:,.0f} "
                        "or more. Consider ACA marketplace plans, COBRA, or spouse coverage. "
                        "HSA funds can help cover these costs tax-free."
                    ),
                    action="plan_healthcare_gap",
                    impact_estimate="Avoid $15,000-25,000/year surprise",
                    effort="medium",
                )
            )

        # Check HSA balance for healthcare costs
        hsa_balance = scenario.hsa_balance
        if hsa_balance == 0 and retirement_age < 65:
            recommendations.append(
                Recommendation(
                    priority=RecommendationPriority.LOW,
                    category=RecommendationCategory.HEALTHCARE,
                    title="Consider HSA Contributions",
                    description=(
                        "You have no HSA balance. Health Savings Accounts offer triple "
                        "tax benefits: tax-deductible contributions, tax-free growth, "
                        "and tax-free withdrawals for medical expenses. After age 65, "
                        "HSA funds can be used for any purpose without penalty."
                    ),
                    action="contribute_to_hsa",
                    impact_estimate="$3,000-5,000 annual tax savings",
                    effort="easy",
                )
            )

        return recommendations

    def _check_asset_allocation(
        self,
        scenario: Scenario,
    ) -> list[Recommendation]:
        """Check for concentrated asset allocation."""
        recommendations = []

        total_balance = scenario.total_balance
        if total_balance == 0:
            return recommendations

        # Check concentration by account type
        pretax_ratio = scenario.pretax_balance / total_balance
        roth_ratio = scenario.roth_balance / total_balance
        taxable_ratio = scenario.taxable_balance / total_balance

        # Flag if any single account type is highly concentrated
        # and it's not optimal for the situation
        if pretax_ratio > self.CONCENTRATION_THRESHOLD and roth_ratio < 0.1:
            recommendations.append(
                Recommendation(
                    priority=RecommendationPriority.LOW,
                    category=RecommendationCategory.ASSET_ALLOCATION,
                    title="Diversify Tax Treatment of Accounts",
                    description=(
                        f"Your portfolio is {pretax_ratio:.0%} in pre-tax accounts with "
                        f"only {roth_ratio:.0%} in Roth accounts. Tax diversification "
                        "provides flexibility in retirement to manage taxable income. "
                        "Consider Roth contributions or conversions to balance."
                    ),
                    action="diversify_account_types",
                    impact_estimate="Improved tax flexibility in retirement",
                    effort="medium",
                )
            )

        # Check if all money is in taxable accounts (missing tax advantages)
        if taxable_ratio > 0.80:
            recommendations.append(
                Recommendation(
                    priority=RecommendationPriority.MEDIUM,
                    category=RecommendationCategory.ASSET_ALLOCATION,
                    title="Maximize Tax-Advantaged Accounts",
                    description=(
                        f"Most of your savings ({taxable_ratio:.0%}) is in taxable accounts. "
                        "You may be missing tax advantages from 401(k), IRA, or Roth accounts. "
                        "Tax-advantaged accounts can significantly reduce lifetime taxes."
                    ),
                    action="maximize_tax_advantaged",
                    impact_estimate="$100,000+ in tax savings over career",
                    effort="easy",
                )
            )

        return recommendations


class WhatIfAnalyzer:
    """
    Analyzer for comparing retirement scenarios and running what-if analyses.

    Provides tools to quickly evaluate the impact of changes to a retirement
    plan without creating full separate scenarios.

    Example usage:
        >>> analyzer = WhatIfAnalyzer(simulator_factory)
        >>> result = analyzer.quick_what_if(scenario, 'retire_later', 2)
        >>> print(f"New success rate: {result.success_rate:.0%}")
    """

    def __init__(self, simulator_factory: Optional[Callable] = None) -> None:
        """
        Initialize the what-if analyzer.

        Args:
            simulator_factory: Optional factory function to create simulators.
                              If not provided, will use default Simulator class.
        """
        self._simulator_factory = simulator_factory

    def compare_scenarios(
        self,
        base_scenario: Scenario,
        variations: list[tuple[str, Scenario]],
        simulation_config: Optional[dict] = None,
    ) -> ComparisonResult:
        """
        Compare a base scenario against multiple variations.

        Runs simulations for each scenario and provides a structured comparison
        of the results.

        Args:
            base_scenario: The baseline scenario to compare against
            variations: List of (name, scenario) tuples for comparison
            simulation_config: Optional configuration for simulations

        Returns:
            ComparisonResult with detailed comparison data
        """
        from retire.engine.simulator import Simulator, SimulationConfig

        config = SimulationConfig(**(simulation_config or {}))

        # Run base scenario
        base_simulator = Simulator(base_scenario, config)
        base_result = base_simulator.run()

        comparisons = []
        best_name = base_scenario.name
        best_rate = base_result.success_rate

        for name, variation in variations:
            var_simulator = Simulator(variation, config)
            var_result = var_simulator.run()

            delta = var_result.success_rate - base_result.success_rate

            comparison = {
                "name": name,
                "scenario_id": variation.id,
                "success_rate": var_result.success_rate,
                "delta_vs_base": delta,
                "median_final_balance": var_result.median_final_balance,
                "delta_balance": var_result.median_final_balance - base_result.median_final_balance,
            }
            comparisons.append(comparison)

            if var_result.success_rate > best_rate:
                best_name = name
                best_rate = var_result.success_rate

        # Generate summary
        if len(comparisons) > 0:
            improvements = [c for c in comparisons if c["delta_vs_base"] > 0]
            if improvements:
                best_improvement = max(improvements, key=lambda c: c["delta_vs_base"])
                summary = (
                    f"Best improvement: '{best_improvement['name']}' adds "
                    f"{best_improvement['delta_vs_base']:.1%} to success rate."
                )
            else:
                summary = "No variations improved upon the base scenario."
        else:
            summary = "No variations provided for comparison."

        return ComparisonResult(
            base_scenario_id=base_scenario.id,
            base_scenario_name=base_scenario.name,
            base_success_rate=base_result.success_rate,
            comparisons=comparisons,
            best_scenario_name=best_name,
            best_success_rate=best_rate,
            summary=summary,
        )

    def quick_what_if(
        self,
        scenario: Scenario,
        change_type: str,
        change_value: float,
        simulation_config: Optional[dict] = None,
    ) -> SimulationResult:
        """
        Quickly evaluate the impact of a single change to a scenario.

        Creates a modified copy of the scenario with the specified change
        and runs a simulation to show the impact.

        Args:
            scenario: The base scenario to modify
            change_type: Type of change to make. Options:
                - 'retire_later': Delay retirement by change_value years
                - 'reduce_spending': Reduce annual expenses by change_value percent
                - 'delay_ss': Delay Social Security claiming by change_value years
                - 'lower_returns': Reduce expected returns by change_value percent
            change_value: The amount of change to apply

        Returns:
            SimulationResult from running the modified scenario

        Raises:
            ValueError: If change_type is not recognized
        """
        from retire.engine.simulator import Simulator, SimulationConfig

        # Create a modified copy of the scenario
        modified = scenario.model_copy(deep=True)

        if change_type == "retire_later":
            new_retirement_age = modified.primary.retirement_age + int(change_value)
            # Need to create a new Person with updated retirement age
            modified.primary = modified.primary.model_copy(
                update={"retirement_age": new_retirement_age}
            )

        elif change_type == "reduce_spending":
            reduction_factor = 1 - (change_value / 100)
            modified.annual_expenses = modified.annual_expenses * reduction_factor

        elif change_type == "delay_ss":
            new_ss_age = modified.primary.ss_claiming_age + int(change_value)
            # Cap at 70 (maximum SS benefit age)
            new_ss_age = min(new_ss_age, 70)
            modified.primary = modified.primary.model_copy(
                update={"ss_claiming_age": new_ss_age}
            )

        elif change_type == "lower_returns":
            reduction = change_value / 100
            modified.expected_return = modified.expected_return - reduction

        else:
            raise ValueError(
                f"Unknown change_type: '{change_type}'. "
                "Valid options: 'retire_later', 'reduce_spending', 'delay_ss', 'lower_returns'"
            )

        # Run simulation
        config = SimulationConfig(**(simulation_config or {}))
        simulator = Simulator(modified, config)
        return simulator.run()

    def sensitivity_analysis(
        self,
        scenario: Scenario,
        change_type: str,
        values: list[float],
        simulation_config: Optional[dict] = None,
    ) -> list[dict]:
        """
        Run sensitivity analysis across a range of values.

        Tests how the success rate changes across different values for
        a given parameter.

        Args:
            scenario: The base scenario to analyze
            change_type: Type of change (same options as quick_what_if)
            values: List of values to test
            simulation_config: Optional simulation configuration

        Returns:
            List of dicts with 'value' and 'result' keys
        """
        results = []

        for value in values:
            try:
                result = self.quick_what_if(
                    scenario,
                    change_type,
                    value,
                    simulation_config,
                )
                results.append({
                    "value": value,
                    "success_rate": result.success_rate,
                    "median_final_balance": result.median_final_balance,
                })
            except Exception as e:
                results.append({
                    "value": value,
                    "error": str(e),
                })

        return results
