"""
Planning tools module - all retirement planning tool implementations.

This module contains all the planning tools that can be dynamically
loaded and rendered in the UI.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

from .base import BaseTool, ToolConfig, ToolCategory, ToolResult

if TYPE_CHECKING:
    from .registry import ToolRegistry
    from retire.models.scenario import Scenario


# TIMING TOOLS

class RetirementReadinessTool(BaseTool):
    """Analyzes when you can safely retire."""

    config = ToolConfig(
        id="retirement_readiness",
        name="Retirement Readiness",
        icon="🎯",
        category=ToolCategory.TIMING,
        description="Find out when you can safely retire based on your targets",
        priority=1,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_retirement_readiness_analyzer
        render_retirement_readiness_analyzer(scenario)


class TargetRetirementTool(BaseTool):
    """Calculate what you need to reach retirement targets."""

    config = ToolConfig(
        id="target_retirement",
        name="Target Calculator",
        icon="🎯",
        category=ToolCategory.TIMING,
        description="Specify income goals and find when you'll reach them",
        priority=2,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_target_retirement_calculator
        render_target_retirement_calculator(scenario)


class EarlyRetirementRoadmapTool(BaseTool):
    """Map your path from early retirement through Social Security."""

    config = ToolConfig(
        id="early_retirement_roadmap",
        name="Early Retirement Roadmap",
        icon="🗺️",
        category=ToolCategory.TIMING,
        description="Navigate early retirement: Rule of 55, SEPP, penalty-free access",
        priority=3,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_early_retirement_roadmap
        render_early_retirement_roadmap(scenario)


# TAX TOOLS

class RMDPlanningTool(BaseTool):
    """Plan for Required Minimum Distributions."""

    config = ToolConfig(
        id="rmd_planning",
        name="RMD Planning",
        icon="📊",
        category=ToolCategory.TAX,
        description="Plan for Required Minimum Distributions starting at 73/75",
        priority=10,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_rmd_planning
        render_rmd_planning(scenario)


class TaxBracketOptimizerTool(BaseTool):
    """Optimize tax brackets with Roth conversions."""

    config = ToolConfig(
        id="tax_bracket_optimizer",
        name="Tax Bracket Optimizer",
        icon="💵",
        category=ToolCategory.TAX,
        description="Find opportunities to fill lower tax brackets",
        priority=11,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_tax_bracket_optimizer
        render_tax_bracket_optimizer(scenario)


class IRMAAOptimizerTool(BaseTool):
    """Optimize withdrawals to minimize Medicare surcharges."""

    config = ToolConfig(
        id="irmaa_optimizer",
        name="IRMAA Optimizer",
        icon="💰",
        category=ToolCategory.TAX,
        description="Minimize Medicare surcharges with smart withdrawals",
        priority=12,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_irmaa_withdrawal_optimizer
        render_irmaa_withdrawal_optimizer(scenario)


class AssetLocationTool(BaseTool):
    """Optimize asset location across account types."""

    config = ToolConfig(
        id="asset_location",
        name="Asset Location",
        icon="🎯",
        category=ToolCategory.TAX,
        description="Put the right assets in the right accounts",
        priority=13,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_asset_location_optimizer
        render_asset_location_optimizer(scenario)


class StateTaxComparisonTool(BaseTool):
    """Compare tax impact of relocating to different states."""

    config = ToolConfig(
        id="state_tax_comparison",
        name="State Tax Comparison",
        icon="🗺️",
        category=ToolCategory.TAX,
        description="Consider moving to a tax-friendly state",
        priority=14,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_state_tax_comparison
        render_state_tax_comparison(scenario)


class RothConversionLadderTool(BaseTool):
    """Plan Roth conversion ladder with 5-year seasoning visualization."""

    config = ToolConfig(
        id="roth_conversion_ladder",
        name="Roth Conversion Ladder",
        icon="🪜",
        category=ToolCategory.TAX,
        description="Build a ladder for penalty-free early retirement fund access",
        priority=15,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_roth_conversion_ladder
        render_roth_conversion_ladder(scenario)


# INCOME TOOLS

class SocialSecurityOptimizerTool(BaseTool):
    """Optimize Social Security claiming strategy."""

    config = ToolConfig(
        id="ss_optimizer",
        name="SS Optimizer",
        icon="📅",
        category=ToolCategory.INCOME,
        description="Find the optimal Social Security claiming age",
        priority=20,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_ss_optimizer
        render_ss_optimizer(scenario)


class BridgeIncomeTool(BaseTool):
    """Plan part-time or bridge income during early retirement."""

    config = ToolConfig(
        id="bridge_income",
        name="Bridge Income",
        icon="💼",
        category=ToolCategory.INCOME,
        description="Plan part-time work during early retirement",
        priority=21,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_bridge_income
        render_bridge_income(scenario)


class PensionIncomeTool(BaseTool):
    """Configure pension income details."""

    config = ToolConfig(
        id="pension_income",
        name="Pension Income",
        icon="🏛️",
        category=ToolCategory.INCOME,
        description="Configure traditional defined-benefit pension",
        priority=22,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_pension_income
        render_pension_income(scenario)


class SEPP72tTool(BaseTool):
    """Calculate SEPP/72(t) for penalty-free early IRA access."""

    config = ToolConfig(
        id="sepp_72t",
        name="SEPP/72(t)",
        icon="🔓",
        category=ToolCategory.INCOME,
        description="Penalty-free early IRA access before 59.5",
        priority=23,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_sepp_72t_calculator
        render_sepp_72t_calculator(scenario)


# HEALTHCARE TOOLS

class HealthcareCostsTool(BaseTool):
    """Plan for healthcare costs before and after Medicare."""

    config = ToolConfig(
        id="healthcare_costs",
        name="Healthcare Costs",
        icon="🏥",
        category=ToolCategory.HEALTHCARE,
        description="Plan for healthcare - often the largest retirement expense",
        priority=30,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_healthcare_calculator
        render_healthcare_calculator(scenario)


class HSAOptimizerTool(BaseTool):
    """Optimize HSA as a stealth retirement account."""

    config = ToolConfig(
        id="hsa_optimizer",
        name="HSA Optimizer",
        icon="💊",
        category=ToolCategory.HEALTHCARE,
        description="Triple tax advantage: deductible, tax-free growth & withdrawals",
        priority=31,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_hsa_optimizer
        render_hsa_optimizer(scenario)


class LongTermCareTool(BaseTool):
    """Plan for long-term care costs and insurance."""

    config = ToolConfig(
        id="ltc_planning",
        name="Long-Term Care",
        icon="🏥",
        category=ToolCategory.HEALTHCARE,
        description="70% of people 65+ will need LTC - plan for it",
        priority=32,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_ltc_planning
        render_ltc_planning(scenario)


# RISK TOOLS

class BucketStrategyTool(BaseTool):
    """Implement bucket strategy for sequence-of-returns protection."""

    config = ToolConfig(
        id="bucket_strategy",
        name="Bucket Strategy",
        icon="🪣",
        category=ToolCategory.RISK,
        description="3-bucket strategy for sequence-of-returns protection",
        priority=40,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_bucket_strategy
        render_bucket_strategy(scenario)


class InflationStressTestTool(BaseTool):
    """Test how your plan survives high inflation."""

    config = ToolConfig(
        id="inflation_stress",
        name="Inflation Stress Test",
        icon="📈",
        category=ToolCategory.RISK,
        description="How will your plan survive high inflation?",
        priority=41,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_inflation_stress_test
        render_inflation_stress_test(scenario)


class SpendingPhasesTool(BaseTool):
    """Configure spending phases (Go-Go, Slow-Go, No-Go)."""

    config = ToolConfig(
        id="spending_phases",
        name="Spending Phases",
        icon="📉",
        category=ToolCategory.RISK,
        description="Model the retirement spending smile",
        priority=42,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_spending_phases
        render_spending_phases(scenario)


class EmergencyFundTool(BaseTool):
    """Plan emergency fund for sequence-of-returns protection."""

    config = ToolConfig(
        id="emergency_fund",
        name="Emergency Fund",
        icon="🛡️",
        category=ToolCategory.RISK,
        description="Cash buffer for market downturns",
        priority=43,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_emergency_fund_planner
        render_emergency_fund_planner(scenario)


class SpouseMortalityTool(BaseTool):
    """Analyze scenarios when one spouse dies early."""

    config = ToolConfig(
        id="spouse_mortality",
        name="Spouse Scenarios",
        icon="👫",
        category=ToolCategory.RISK,
        description="Plan for the financial impact if one spouse dies early",
        priority=44,
        requires_spouse=True,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_spouse_mortality_analysis
        render_spouse_mortality_analysis(scenario)


# ESTATE TOOLS

class EstatePlanningTool(BaseTool):
    """Analyze estate and SECURE Act 10-year rule impact."""

    config = ToolConfig(
        id="estate_planning",
        name="Estate Planning",
        icon="🏛️",
        category=ToolCategory.ESTATE,
        description="SECURE Act 10-year rule and legacy optimization",
        priority=50,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_estate_planning
        render_estate_planning(scenario)


# SAVINGS TOOLS

class CatchUpContributionsTool(BaseTool):
    """Maximize catch-up contributions (50+ and 60-63 super catch-up)."""

    config = ToolConfig(
        id="catch_up_contributions",
        name="Catch-Up Contributions",
        icon="🚀",
        category=ToolCategory.SAVINGS,
        description="Maximize contributions at 50+ (and super catch-up 60-63!)",
        priority=60,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_catch_up_calculator
        render_catch_up_calculator(scenario)


class OneTimeExpensesTool(BaseTool):
    """Plan for major one-time expenses (cars, weddings, etc.)."""

    config = ToolConfig(
        id="one_time_expenses",
        name="One-Time Expenses",
        icon="💸",
        category=ToolCategory.SAVINGS,
        description="Major expenses that don't repeat annually",
        priority=61,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_one_time_expenses
        render_one_time_expenses(scenario)


# DEBT TOOLS

class DebtPayoffTool(BaseTool):
    """Analyze debt payoff strategies (avalanche vs snowball)."""

    config = ToolConfig(
        id="debt_payoff",
        name="Debt Payoff",
        icon="💳",
        category=ToolCategory.DEBT,
        description="Avalanche vs Snowball - optimize your payoff",
        priority=70,
    )

    def render(self, scenario: "Scenario") -> None:
        from ui.components.advanced_planning import render_debt_payoff_analyzer
        render_debt_payoff_analyzer(scenario)


# ANALYSIS TOOLS (INSTITUTIONAL MODELS)

class GlidePathTool(BaseTool):
    """Configure and visualize institutional glide path strategies."""

    config = ToolConfig(
        id="glide_path",
        name="Glide Path",
        icon="📉",
        category=ToolCategory.ANALYSIS,
        description="BlackRock, Vanguard, and Fidelity glide path strategies",
        priority=80,
    )

    def render(self, scenario: "Scenario") -> None:
        import streamlit as st
        from retire.engine.glide_paths import (
            GlidePathCalculator,
            BLACKROCK_TO_PARAMS,
            VANGUARD_THROUGH_PARAMS,
            FIDELITY_EXTENDED_THROUGH_PARAMS,
            RISING_EQUITY_PARAMS,
            get_philosophy_description,
            GlidePathPhilosophy,
        )

        st.subheader("📉 Institutional Glide Paths")

        st.markdown("""
        **Glide paths** determine how your asset allocation changes as you age.
        Major asset managers have different philosophies:
        """)

        # Philosophy selector
        philosophy = st.selectbox(
            "Select Glide Path Philosophy",
            options=[
                ("BlackRock 'To' Retirement", BLACKROCK_TO_PARAMS),
                ("Vanguard 'Through' Retirement", VANGUARD_THROUGH_PARAMS),
                ("Fidelity 'Extended Through'", FIDELITY_EXTENDED_THROUGH_PARAMS),
                ("Rising Equity (Kitces/Pfau)", RISING_EQUITY_PARAMS),
            ],
            format_func=lambda x: x[0],
        )

        params = philosophy[1]
        calc = GlidePathCalculator(params)

        # Show philosophy description
        desc = get_philosophy_description(params.philosophy)
        st.info(f"**{desc['summary']}**\n\n{desc['key_insight']}")

        # Show allocation at key ages
        col1, col2, col3 = st.columns(3)
        with col1:
            alloc_now = calc.get_allocation(scenario.primary.current_age)
            st.metric("Current Equity", f"{alloc_now.total_equity:.0%}")
        with col2:
            alloc_retire = calc.get_allocation(scenario.primary.retirement_age)
            st.metric("At Retirement", f"{alloc_retire.total_equity:.0%}")
        with col3:
            alloc_late = calc.get_allocation(85)
            st.metric("At Age 85", f"{alloc_late.total_equity:.0%}")

        # Show trajectory chart
        trajectory = calc.get_glide_path_trajectory(
            start_age=scenario.primary.current_age,
            end_age=scenario.primary.life_expectancy,
        )

        import pandas as pd
        df = pd.DataFrame([
            {"Age": a.age, "Equity %": a.total_equity * 100, "Fixed Income %": a.total_fixed_income * 100}
            for a in trajectory
        ])

        st.line_chart(df.set_index("Age")[["Equity %", "Fixed Income %"]])

        # Best for / Trade-offs
        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**Best For:**")
            for item in desc.get("best_for", []):
                st.markdown(f"- {item}")
        with col2:
            st.markdown("**Trade-offs:**")
            for item in desc.get("trade_offs", []):
                st.markdown(f"- {item}")


class RiskMetricsTool(BaseTool):
    """Analyze institutional-grade risk metrics (CVaR, VaR, stress tests)."""

    config = ToolConfig(
        id="risk_metrics",
        name="Risk Metrics",
        icon="📊",
        category=ToolCategory.ANALYSIS,
        description="CVaR, VaR, stress tests - institutional risk analysis",
        priority=81,
        requires_simulation=True,
    )

    def render(self, scenario: "Scenario") -> None:
        import streamlit as st

        st.subheader("📊 Institutional Risk Metrics")

        result = st.session_state.get('result')
        if not result:
            st.warning("Please run a simulation first to see risk metrics.")
            return

        st.markdown("""
        These are the same risk metrics used by BlackRock's Aladdin platform
        and institutional asset managers.
        """)

        # Risk grade
        col1, col2, col3 = st.columns(3)
        with col1:
            grade = result.risk_grade or "N/A"
            grade_colors = {"A": "green", "B": "blue", "C": "orange", "D": "red", "F": "darkred"}
            st.markdown(f"### Risk Grade: <span style='color:{grade_colors.get(grade, 'gray')}'>{grade}</span>",
                        unsafe_allow_html=True)
        with col2:
            st.metric("Risk Score", f"{result.risk_score:.0f}/100")
        with col3:
            st.metric("Success Rate", f"{result.success_rate:.1%}")

        st.divider()

        # VaR and CVaR
        st.markdown("### Value at Risk (VaR) & Expected Shortfall (CVaR)")

        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**VaR (95%):** What's the portfolio value at the 5th percentile?")
            st.metric("VaR 95%", f"${result.var_95_amount:,.0f}")
            st.markdown("**VaR (99%):** What's the portfolio value at the 1st percentile?")
            st.metric("VaR 99%", f"${result.var_99_amount:,.0f}")
        with col2:
            st.markdown("**CVaR (95%):** Average portfolio value in worst 5% of outcomes")
            st.metric("CVaR 95%", f"${result.cvar_95_amount:,.0f}")
            st.markdown("**CVaR (99%):** Average portfolio value in worst 1% of outcomes")
            st.metric("CVaR 99%", f"${result.cvar_99_amount:,.0f}")

        st.divider()

        # Downside metrics
        st.markdown("### Downside Risk Metrics")
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Max Drawdown", f"{result.max_drawdown:.1%}")
        with col2:
            st.metric("Sortino Ratio", f"{result.sortino_ratio:.2f}")
        with col3:
            st.metric("Downside Deviation", f"{result.downside_deviation:.2%}")

        # CAPE adjustment
        if result.cape_adjusted_withdrawal_rate:
            st.divider()
            st.markdown("### CAPE-Adjusted Withdrawal Rate")
            st.info(f"Based on current market valuations: **{result.cape_adjusted_withdrawal_rate:.2%}**\n\n{result.cape_adjustment_reason}")

        # Stress tests
        if result.stress_test_survival:
            st.divider()
            st.markdown("### Historical Stress Test Survival")
            for scenario_name, survives in result.stress_test_survival.items():
                status = "✅ Survives" if survives else "❌ Fails"
                st.markdown(f"- **{scenario_name.replace('_', ' ').title()}:** {status}")


class BenchmarksTool(BaseTool):
    """Compare against Fidelity salary multipliers and readiness benchmarks."""

    config = ToolConfig(
        id="benchmarks",
        name="Retirement Benchmarks",
        icon="🎯",
        category=ToolCategory.ANALYSIS,
        description="Fidelity salary multipliers and retirement readiness score",
        priority=82,
    )

    def render(self, scenario: "Scenario") -> None:
        import streamlit as st
        from retire.engine.benchmarks import (
            calculate_salary_multiplier,
            calculate_readiness_score,
            get_benchmark_comparison,
            FIDELITY_SALARY_MULTIPLIERS,
        )

        st.subheader("🎯 Retirement Benchmarks")

        st.markdown("""
        How do you compare to industry benchmarks from Fidelity, Vanguard, and Schwab?
        """)

        # Get user's salary for calculations
        annual_salary = st.number_input(
            "Your annual salary",
            min_value=0,
            max_value=10_000_000,
            value=150000,
            step=10000,
            help="Enter your current gross annual salary"
        )

        # Calculate salary multiplier
        result = calculate_salary_multiplier(
            current_age=scenario.primary.current_age,
            current_savings=scenario.total_balance,
            annual_salary=annual_salary,
            retirement_age=scenario.primary.retirement_age,
        )

        # Show status
        status_emoji = {"ahead": "🟢", "on_track": "✅", "slightly_behind": "🟡", "significantly_behind": "🔴"}
        st.markdown(f"### {status_emoji.get(result.status, '❓')} Status: {result.status.replace('_', ' ').title()}")

        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Your Multiplier", f"{result.current_multiplier:.1f}x")
        with col2:
            st.metric("Target Multiplier", f"{result.target_multiplier:.1f}x")
        with col3:
            gap_color = "normal" if result.multiplier_gap >= 0 else "inverse"
            st.metric("Gap", f"{result.multiplier_gap:+.1f}x", delta_color=gap_color)

        # Show Fidelity targets
        st.markdown("### Fidelity Salary Multiplier Targets")
        import pandas as pd
        df = pd.DataFrame([
            {"Age": age, "Target": f"{mult}x"}
            for age, mult in FIDELITY_SALARY_MULTIPLIERS.items()
        ])
        st.dataframe(df, hide_index=True)

        # Catch-up info
        if result.catch_up_savings_rate:
            st.warning(f"To catch up, consider increasing savings rate by {result.catch_up_savings_rate:.1%}")

        st.divider()

        # Multi-benchmark comparison
        st.markdown("### Cross-Benchmark Comparison")
        comparison = get_benchmark_comparison(
            current_age=scenario.primary.current_age,
            current_savings=scenario.total_balance,
            annual_income=annual_salary,
        )

        for name, data in comparison.items():
            status = data['status']
            emoji = status_emoji.get(status, '❓')
            st.markdown(f"**{data['description']}:** {emoji} {data['percent_of_target']:.0f}% of target")


class AnnuityAnalysisTool(BaseTool):
    """Analyze annuity options and LifePath Paycheck strategy."""

    config = ToolConfig(
        id="annuity_analysis",
        name="Annuity Analysis",
        icon="💰",
        category=ToolCategory.ANALYSIS,
        description="BlackRock LifePath Paycheck and income floor strategies",
        priority=83,
    )

    def render(self, scenario: "Scenario") -> None:
        import streamlit as st
        from retire.engine.annuity_integration import (
            LifetimeIncomeCalculator,
            analyze_income_floor,
            analyze_lifepath_paycheck_impact,
            should_consider_annuity,
        )

        st.subheader("💰 Annuity & Guaranteed Income Analysis")

        st.markdown("""
        **Should you consider guaranteed lifetime income?**

        BlackRock's LifePath Paycheck approach can increase retirement spending
        by ~29% while reducing downside risk by ~33%.
        """)

        # Get user inputs
        col1, col2 = st.columns(2)
        with col1:
            essential_expenses = st.number_input(
                "Essential expenses (housing, food, healthcare)",
                min_value=0,
                value=int(scenario.annual_expenses * 0.6),
                step=5000,
            )
        with col2:
            discretionary_expenses = st.number_input(
                "Discretionary expenses (travel, entertainment)",
                min_value=0,
                value=int(scenario.annual_expenses * 0.4),
                step=5000,
            )

        # Social Security estimate
        ss_income = st.number_input(
            "Expected Social Security (annual)",
            min_value=0,
            value=30000,
            step=1000,
        )

        # Analyze income floor
        floor_analysis = analyze_income_floor(
            essential_expenses=essential_expenses,
            discretionary_expenses=discretionary_expenses,
            social_security=ss_income,
            pension=0,
            existing_annuity_income=0,
            portfolio_value=scenario.total_balance,
            current_age=scenario.primary.current_age,
        )

        st.divider()
        st.markdown("### Income Floor Analysis")

        col1, col2, col3 = st.columns(3)
        with col1:
            covered = "✅" if floor_analysis.essential_covered else "❌"
            st.metric("Essentials Covered?", covered)
        with col2:
            st.metric("Floor Coverage", f"{floor_analysis.floor_coverage_ratio:.0%}")
        with col3:
            st.metric("Floor Gap", f"${floor_analysis.floor_gap:,.0f}/yr")

        if floor_analysis.floor_gap > 0:
            st.warning(f"""
            **Gap in income floor:** Your guaranteed income (${floor_analysis.total_floor_income:,.0f})
            doesn't fully cover essential expenses (${floor_analysis.essential_expenses:,.0f}).

            **To close this gap:** Consider an annuity with premium of **${floor_analysis.annuity_premium_to_close_gap:,.0f}**
            """)

        st.divider()

        # LifePath Paycheck impact analysis
        st.markdown("### LifePath Paycheck Impact")

        result = st.session_state.get('result')
        success_rate = result.success_rate if result else 0.90
        worst_case = result.percentile_5_balance if result else scenario.total_balance * 0.3

        impact = analyze_lifepath_paycheck_impact(
            portfolio_value=scenario.total_balance,
            annual_spending=scenario.annual_expenses,
            current_age=scenario.primary.current_age,
            retirement_age=scenario.primary.retirement_age,
            success_rate_without_floor=success_rate,
            worst_case_without_floor=worst_case,
        )

        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**Without Guaranteed Income:**")
            st.metric("Withdrawal", f"${impact.base_withdrawal_amount:,.0f}/yr")
        with col2:
            st.markdown("**With LifePath Paycheck:**")
            delta = f"+{impact.spending_increase_pct:.0%}"
            st.metric("Withdrawal", f"${impact.enhanced_withdrawal_amount:,.0f}/yr", delta=delta)

        if impact.should_add_floor:
            st.success(impact.recommendation)
        else:
            st.info(impact.recommendation)


class HumanCapitalTool(BaseTool):
    """Analyze human capital and total wealth picture."""

    config = ToolConfig(
        id="human_capital",
        name="Human Capital",
        icon="👤",
        category=ToolCategory.ANALYSIS,
        description="BlackRock Human Capital Theory - your total wealth picture",
        priority=84,
    )

    def render(self, scenario: "Scenario") -> None:
        import streamlit as st
        from retire.engine.institutional_models import HumanCapitalModel

        st.subheader("👤 Human Capital Analysis")

        st.markdown("""
        **Human Capital Theory (BlackRock):** Your future earnings are a "bond-like" asset.
        When young, human capital is your largest asset. As you age, it depletes and
        financial capital must replace it.
        """)

        # Get salary estimate
        annual_salary = st.number_input(
            "Current annual salary",
            min_value=0,
            value=150000,
            step=10000,
        )

        salary_growth = st.slider(
            "Expected annual salary growth",
            min_value=0.0,
            max_value=0.10,
            value=0.03,
            step=0.005,
            format="%.1f%%",
        ) * 100  # Convert to percentage for display

        # Calculate human capital
        model = HumanCapitalModel()
        hc_value = model.calculate_human_capital_npv(
            current_age=scenario.primary.current_age,
            retirement_age=scenario.primary.retirement_age,
            current_salary=annual_salary,
            salary_growth_rate=salary_growth / 100,
            discount_rate=0.03,
        )

        # Total wealth picture
        financial_capital = scenario.total_balance
        total_wealth = financial_capital + hc_value

        st.divider()
        st.markdown("### Your Total Wealth")

        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Human Capital", f"${hc_value:,.0f}")
            st.caption("NPV of future earnings")
        with col2:
            st.metric("Financial Capital", f"${financial_capital:,.0f}")
            st.caption("Current investments")
        with col3:
            st.metric("Total Wealth", f"${total_wealth:,.0f}")
            st.caption("Human + Financial")

        # Allocation implications
        hc_percentage = hc_value / total_wealth if total_wealth > 0 else 0

        st.divider()
        st.markdown("### Investment Implications")

        st.info(f"""
        **Your human capital represents {hc_percentage:.0%} of your total wealth.**

        Because human capital is bond-like (stable, predictable), BlackRock recommends
        offsetting this with higher equity allocation in your financial portfolio when young.

        As you approach retirement and human capital depletes, gradually shift to bonds.
        """)

        # Show wealth composition over time
        import pandas as pd

        ages = list(range(scenario.primary.current_age, scenario.primary.retirement_age + 1, 5))
        data = []
        for age in ages:
            years_worked = age - scenario.primary.current_age
            remaining_years = max(0, scenario.primary.retirement_age - age)
            hc_at_age = model.calculate_human_capital_npv(
                current_age=age,
                retirement_age=scenario.primary.retirement_age,
                current_salary=annual_salary * (1.03 ** years_worked),
                salary_growth_rate=0.03,
                discount_rate=0.03,
            )
            # Assume 7% growth on financial capital
            fc_at_age = financial_capital * (1.07 ** years_worked)
            data.append({"Age": age, "Human Capital ($)": hc_at_age, "Financial Capital ($)": fc_at_age})

        df = pd.DataFrame(data)
        st.bar_chart(df.set_index("Age"))


class IncomeFloorTool(BaseTool):
    """Configure income floor strategy for retirement."""

    config = ToolConfig(
        id="income_floor",
        name="Income Floor",
        icon="🏠",
        category=ToolCategory.ANALYSIS,
        description="Ensure essential expenses are covered with guaranteed income",
        priority=85,
    )

    def render(self, scenario: "Scenario") -> None:
        import streamlit as st
        from retire.engine.annuity_integration import (
            analyze_income_floor,
            LifetimeIncomeCalculator,
        )

        st.subheader("🏠 Income Floor Strategy")

        st.markdown("""
        The **Income Floor Strategy** ensures your essential expenses are always
        covered by guaranteed income sources (Social Security, pensions, annuities),
        regardless of market conditions.
        """)

        # Configure income sources
        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**Your Guaranteed Income Sources:**")
            ss_primary = st.number_input(
                "Social Security (primary)",
                min_value=0, value=30000, step=1000
            )
            ss_spouse = st.number_input(
                "Social Security (spouse)",
                min_value=0, value=15000 if scenario.spouse else 0, step=1000
            )
            pension = st.number_input(
                "Pension income",
                min_value=0, value=0, step=1000
            )
            other_guaranteed = st.number_input(
                "Other guaranteed income",
                min_value=0, value=0, step=1000
            )

        with col2:
            st.markdown("**Your Expenses:**")
            essential = st.number_input(
                "Essential expenses (non-negotiable)",
                min_value=0, value=int(scenario.annual_expenses * 0.6), step=5000,
                help="Housing, food, healthcare, insurance"
            )
            discretionary = st.number_input(
                "Discretionary expenses",
                min_value=0, value=int(scenario.annual_expenses * 0.4), step=5000,
                help="Travel, entertainment, gifts"
            )

        total_guaranteed = ss_primary + ss_spouse + pension + other_guaranteed

        # Floor analysis
        floor_analysis = analyze_income_floor(
            essential_expenses=essential,
            discretionary_expenses=discretionary,
            social_security=ss_primary + ss_spouse,
            pension=pension,
            existing_annuity_income=other_guaranteed,
            portfolio_value=scenario.total_balance,
            current_age=scenario.primary.current_age,
        )

        st.divider()
        st.markdown("### Income Floor Status")

        # Visual representation
        col1, col2 = st.columns(2)
        with col1:
            if floor_analysis.essential_covered:
                st.success(f"✅ **Floor Established**\n\nYour guaranteed income (${total_guaranteed:,.0f}) covers essential expenses (${essential:,.0f}).")
            else:
                st.error(f"❌ **Floor Gap: ${floor_analysis.floor_gap:,.0f}/year**\n\nConsider adding guaranteed income to cover essentials.")

        with col2:
            import pandas as pd
            df = pd.DataFrame({
                "Category": ["Guaranteed Income", "Essential Expenses"],
                "Amount": [total_guaranteed, essential]
            })
            st.bar_chart(df.set_index("Category"))

        st.divider()

        # Recommendations
        st.markdown("### Recommendations")

        if floor_analysis.essential_covered:
            st.info(f"""
            **With your income floor established:**
            - You can invest your portfolio more aggressively (recommended equity: {floor_analysis.recommended_equity_allocation:.0%})
            - Market crashes won't affect your essential lifestyle
            - Portfolio covers discretionary spending (${discretionary:,.0f}/year needed)
            """)
        else:
            calc = LifetimeIncomeCalculator()
            premium_info = calc.calculate_premium_for_income(
                target_income=floor_analysis.floor_gap,
                start_age=scenario.primary.retirement_age,
            )

            st.warning(f"""
            **To establish your income floor:**
            - Purchase an annuity with premium of **${premium_info['premium']:,.0f}**
            - This provides **${floor_analysis.floor_gap:,.0f}/year** guaranteed
            - Break-even: **{premium_info['break_even_years']:.1f} years**
            """)


# TOOL REGISTRATION

# All tool classes
ALL_TOOLS = [
    # Timing
    RetirementReadinessTool,
    TargetRetirementTool,
    EarlyRetirementRoadmapTool,
    # Tax
    RMDPlanningTool,
    TaxBracketOptimizerTool,
    IRMAAOptimizerTool,
    AssetLocationTool,
    StateTaxComparisonTool,
    RothConversionLadderTool,
ALL_TOOLS = [
    # Timing
    RetirementAgeTool,
    SocialSecurityTimingTool,
    # Tax
    RMDTool,
    RothConversionTool,
    TaxBracketTool,
    # Income
    IncomeGapTool,
    # Healthcare
    MedicarePlanningTool,
    # Risk
    LifeInsuranceTool,
    LongevityTool,
    # Estate
    EstatePlanningTool,
    # Savings
    CatchUpContributionsTool,
    OneTimeExpensesTool,
    # Debt
    DebtPayoffTool,
    # Analysis (Institutional Models)
    GlidePathTool,
    RiskMetricsTool,
    BenchmarksTool,
    AnnuityAnalysisTool,
    HumanCapitalTool,
    IncomeFloorTool,
]


def register_all(registry: "ToolRegistry") -> None:
    """Register all planning tools with the registry."""
    for tool_class in ALL_TOOLS:
        try:
            tool = tool_class()
            registry.register(tool)
        except Exception as e:
            print(f"Warning: Failed to register {tool_class.__name__}: {e}")
