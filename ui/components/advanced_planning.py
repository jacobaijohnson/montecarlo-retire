"""Advanced planning UI components.

This module provides UI components for advanced retirement planning features:
- Healthcare costs calculator
- Spending phases visualization
- SS optimization analysis
- One-time expenses manager
- Bridge income configuration
- Pension income configuration
- LTC planning
- State tax comparison
"""

import streamlit as st
import plotly.graph_objects as go
import pandas as pd
from typing import Optional, TYPE_CHECKING

# Import models
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

# Import simulation utilities for simulation-aware projections
from utils.simulation_utils import (
    ProjectionResult,
    IncomeProjection,
    project_portfolio_at_age,
    project_portfolio_at_retirement,
    project_retirement_income,
    get_success_rate,
    get_safe_withdrawal_rate,
    format_projection_source,
    create_uncertainty_message,
    calculate_geometric_return,
    calculate_portfolio_projection,
    find_years_to_target,
)

if TYPE_CHECKING:
    from retire.models.simulation import SimulationResult

from retire.models.retirement_extras import (
    HealthcareCosts,
    SpendingPhases,
    OneTimeExpense,
    ExpenseCategory,
    BridgeIncome,
    PensionIncome,
    PensionType,
    LongTermCareCosts,
    LTCType,
    analyze_ss_claiming,
    StateTaxComparison,
    NO_INCOME_TAX_STATES,
    NO_SS_TAX_STATES,
    analyze_asset_location,
    analyze_spouse_mortality,
    optimize_withdrawals_for_irmaa,
    IRMAA_THRESHOLDS_SINGLE,
    IRMAA_THRESHOLDS_MFJ,
    ACA_SUBSIDY_CLIFF_SINGLE,
    ACA_SUBSIDY_CLIFF_COUPLE,
    analyze_retirement_timing,
    calculate_target_retirement,
    calculate_early_retirement_roadmap,
    RULE_OF_55_AGE,
    PENALTY_FREE_AGE,
    MEDICARE_AGE,
    IRMAA_LOOKBACK_YEARS,
    # New features
    analyze_rmd_projections,
    get_rmd_start_age,
    analyze_tax_brackets,
    analyze_bucket_strategy,
    calculate_sepp_72t,
    analyze_hsa_optimization,
    analyze_emergency_fund,
    analyze_estate_planning,
    stress_test_inflation,
    analyze_debt_payoff,
    analyze_catch_up_contributions,
    CONTRIBUTION_LIMITS_2024,
    # Roth Conversion Ladder
    calculate_roth_conversion_ladder,
    ROTH_CONVERSION_SEASONING_YEARS,
)

# 401k Optimization
from retire.models.retirement_401k import (
    get_401k_limits,
    TaxWithholdings,
    PayFrequency,
    EmployerMatchConfig,
    ContributionStrategy,
    ContributionOptimizer,
    PaycheckCalculator,
    PaycheckInput,
)

# Provider-specific guidance
from retire.models.provider import (
    Provider,
    ActionType,
    get_provider_instruction,
    get_provider_config,
    format_instructions_markdown,
    PROVIDER_CONFIGS,
)
from retire.models.account import AccountType


# UTILITY FUNCTIONS FOR CONSISTENT DATA HANDLING

def get_ss_benefit_with_warning(scenario, person: str = "primary", show_warning: bool = True) -> tuple[float, bool]:
    """Get SS benefit from scenario with warning if not set.

    Args:
        scenario: The retirement scenario
        person: "primary" or "spouse"
        show_warning: Whether to show streamlit warning

    Returns:
        Tuple of (monthly_benefit, is_estimated)
    """
    DEFAULT_SS_BENEFIT = 2500  # Fallback for missing SS benefit

    if person == "primary":
        benefit = scenario.primary.estimated_ss_benefit
    else:
        benefit = scenario.spouse.estimated_ss_benefit if scenario.spouse else None

    if benefit is None or benefit == 0:
        if show_warning:
            st.warning(f"""
            ⚠️ **SS benefit not set for {person}** - using ${DEFAULT_SS_BENEFIT:,}/month estimate.

            For accurate results, set your estimated SS benefit in **Scenario Settings**.
            Check your benefit at [ssa.gov/myaccount](https://www.ssa.gov/myaccount/).
            """)
        return DEFAULT_SS_BENEFIT, True

    return benefit, False


def get_irmaa_threshold(scenario) -> tuple[float, str]:
    """Get IRMAA threshold based on filing status.

    Returns:
        Tuple of (threshold_amount, filing_status_label)
    """
    is_married = scenario.spouse is not None
    if is_married:
        return IRMAA_THRESHOLDS_MFJ[0][0], "Married Filing Jointly"
    else:
        return IRMAA_THRESHOLDS_SINGLE[0][0], "Single"


def get_aca_cliff(scenario) -> tuple[float, str]:
    """Get ACA subsidy cliff based on filing status.

    Returns:
        Tuple of (cliff_amount, filing_status_label)
    """
    is_married = scenario.spouse is not None
    if is_married:
        return ACA_SUBSIDY_CLIFF_COUPLE, "Couple"
    else:
        return ACA_SUBSIDY_CLIFF_SINGLE, "Single"


def show_irmaa_impact_warning(
    scenario,
    income_amount: float,
    context: str = "this income",
    age: int = None
) -> None:
    """Show IRMAA impact warning if income exceeds threshold.

    Args:
        scenario: The retirement scenario
        income_amount: The income/MAGI amount to check
        context: Description of what's generating the income
        age: Age for context (optional)
    """
    irmaa_threshold, filing_status = get_irmaa_threshold(scenario)
    gap = irmaa_threshold - income_amount

    # Only relevant at ages 63+ (2-year lookback from Medicare at 65)
    current_age = scenario.primary.current_age
    check_age = age if age is not None else current_age

    if check_age >= 63 or scenario.primary.retirement_age >= 63:
        if gap < 0:
            # Over threshold
            surcharge = 0
            thresholds = IRMAA_THRESHOLDS_MFJ if scenario.spouse else IRMAA_THRESHOLDS_SINGLE
            for threshold, monthly_surcharge in thresholds:
                if income_amount > threshold:
                    surcharge = monthly_surcharge * 12
                    break

            st.error(f"""
            🏥 **IRMAA Alert:** {context} puts you **${-gap:,.0f} OVER** the ${irmaa_threshold:,} threshold ({filing_status})!

            - Estimated Medicare surcharge: **${surcharge:,.0f}/year** (per person)
            - IRMAA looks back 2 years: income at 63-64 affects Medicare at 65+

            **Consider:** Reduce income or spread over more years to stay under threshold.
            """)
        elif gap < 10000:
            # Close to threshold
            st.warning(f"""
            ⚠️ **IRMAA Warning:** {context} leaves only **${gap:,.0f}** under the ${irmaa_threshold:,} threshold.

            Be careful not to exceed this with additional income at ages 63-64.
            """)
        else:
            st.success(f"✅ **IRMAA OK:** ${gap:,.0f} under the ${irmaa_threshold:,} threshold")


def get_state_from_scenario(scenario) -> str:
    """Get state of residence from scenario with fallback."""
    state = getattr(scenario.primary, 'state_of_residence', None)
    if state:
        return state
    # Try to infer from other scenario data or return reasonable default
    return "CA"  # Default, but ideally scenario should have this


# RENDER FUNCTIONS


def render_healthcare_calculator(scenario) -> dict:
    """Render healthcare costs calculator.

    Returns dict with healthcare configuration.
    """
    st.subheader("🏥 Healthcare Costs")
    st.caption("Healthcare is often the largest retirement expense - plan for it!")

    current_age = scenario.primary.current_age
    retirement_age = scenario.primary.retirement_age
    life_expectancy = scenario.primary.life_expectancy
    household_size = 2 if scenario.spouse else 1

    with st.expander("📋 Pre-65 Healthcare (ACA/Private)", expanded=current_age < 60):
        c1, c2 = st.columns(2)
        pre_65_premium = c1.number_input(
            "Monthly Premium (per person) $",
            min_value=0,
            max_value=3000,
            value=800,
            step=50,
            help="ACA silver plan averages $600-1200/month",
            key="healthcare_pre65_premium"
        )
        pre_65_deductible = c2.number_input(
            "Annual Deductible $",
            min_value=0,
            max_value=10000,
            value=3000,
            step=500,
            key="healthcare_pre65_deductible"
        )
        expects_subsidy = st.checkbox(
            "Expect ACA Subsidy",
            value=True,
            help="Subsidies available if income < 400% Federal Poverty Level",
            key="healthcare_expects_subsidy"
        )

    with st.expander("👴 Medicare (65+)", expanded=current_age >= 60):
        c1, c2 = st.columns(2)
        part_b = c1.number_input("Part B Monthly $", 100, 600, 175, 10, key="healthcare_part_b")
        part_d = c2.number_input("Part D Monthly $", 0, 200, 35, 5, key="healthcare_part_d")
        medigap = c1.number_input("Medigap Monthly $", 0, 500, 150, 25, key="healthcare_medigap")
        medicare_oop = c2.number_input("Est. Annual Out-of-Pocket $", 0, 10000, 2000, 500, key="healthcare_medicare_oop")
        include_irmaa = st.checkbox(
            "Include IRMAA Surcharges",
            value=True,
            help="High earners (>$103K single) pay Medicare premium surcharges",
            key="healthcare_include_irmaa"
        )

    healthcare_inflation = st.slider(
        "Healthcare Inflation Rate %",
        min_value=3.0,
        max_value=8.0,
        value=5.5,
        step=0.5,
        help="Healthcare costs historically increase 5-7%/year",
        key="healthcare_inflation"
    ) / 100

    # Calculate costs by age
    healthcare = HealthcareCosts(
        pre_65_monthly_premium=pre_65_premium,
        pre_65_annual_deductible=pre_65_deductible,
        expects_aca_subsidy=expects_subsidy,
        medicare_part_b_monthly=part_b,
        medicare_part_d_monthly=part_d,
        medigap_monthly=medigap,
        medicare_annual_out_of_pocket=medicare_oop,
        include_irmaa=include_irmaa,
        healthcare_inflation_rate=healthcare_inflation,
    )

    # Show projection
    st.divider()
    st.markdown("### 📊 Healthcare Cost Projection")

    # Get SS benefit using utility (shows warning if not set)
    ss_benefit, ss_is_estimated = get_ss_benefit_with_warning(scenario, "primary", show_warning=True)

    # Estimate MAGI for subsidy/IRMAA calculation
    estimated_magi = scenario.annual_expenses + ss_benefit * 12

    # IRMAA warning for 65+ healthcare
    if current_age >= 60 or retirement_age >= 60:
        irmaa_threshold, filing_status = get_irmaa_threshold(scenario)
        irmaa_gap = irmaa_threshold - estimated_magi

        st.markdown("#### 🏥 IRMAA Impact on Medicare Costs")
        if irmaa_gap < 0:
            st.error(f"""
            ⚠️ **IRMAA Surcharges Likely!**

            Your estimated MAGI (${estimated_magi:,.0f}) exceeds the ${irmaa_threshold:,} threshold.
            This triggers Medicare premium surcharges of **${part_b * 0.4 * 12:,.0f}+/year** at 65+.

            **Consider:** Reduce withdrawals, delay Roth conversions, or use Roth funds to stay under threshold.
            """)
        elif irmaa_gap < 20000:
            st.warning(f"""
            ⚠️ **Close to IRMAA Threshold**

            You're ${irmaa_gap:,.0f} under the ${irmaa_threshold:,} threshold.
            Be careful with additional income (Roth conversions, capital gains) at 63-64.
            """)
        else:
            st.success(f"✅ IRMAA OK: ${irmaa_gap:,.0f} under the ${irmaa_threshold:,} threshold")

    ages = list(range(retirement_age, min(life_expectancy + 1, 100)))
    costs = []

    for age in ages:
        years_from_now = age - current_age
        inflation_factor = (1 + healthcare_inflation) ** years_from_now

        cost_info = healthcare.calculate_annual_cost(
            age=age,
            household_size=household_size,
            estimated_magi=estimated_magi * inflation_factor,
        )
        costs.append({
            "age": age,
            "annual_cost": cost_info["total"],
            "type": "Medicare" if age >= 65 else "ACA/Private",
        })

    df = pd.DataFrame(costs)

    # Chart
    fig = go.Figure()

    # Pre-65 costs
    pre_65 = df[df["age"] < 65]
    if not pre_65.empty:
        fig.add_trace(go.Bar(
            x=pre_65["age"],
            y=pre_65["annual_cost"],
            name="Pre-Medicare",
            marker_color="rgb(239, 68, 68)",
        ))

    # Medicare costs
    medicare = df[df["age"] >= 65]
    if not medicare.empty:
        fig.add_trace(go.Bar(
            x=medicare["age"],
            y=medicare["annual_cost"],
            name="Medicare",
            marker_color="rgb(34, 197, 94)",
        ))

    fig.update_layout(
        title=f"Projected Healthcare Costs ({household_size} person household)",
        xaxis_title="Age",
        yaxis_title="Annual Cost ($)",
        barmode="stack",
        hovermode="x unified",
    )
    st.plotly_chart(fig, width="stretch")

    # Summary
    total_lifetime = sum(c["annual_cost"] for c in costs)
    avg_annual = total_lifetime / len(costs) if costs else 0

    c1, c2, c3 = st.columns(3)
    c1.metric("Avg Annual Cost", f"${avg_annual:,.0f}")
    c2.metric("Lifetime Total", f"${total_lifetime:,.0f}")
    c3.metric("At Retirement", f"${costs[0]['annual_cost']:,.0f}/yr" if costs else "$0")

    # Warnings
    if not expects_subsidy and retirement_age < 65:
        years_unsubsidized = 65 - retirement_age
        unsubsidized_cost = pre_65_premium * 12 * years_unsubsidized * household_size
        st.warning(f"⚠️ **{years_unsubsidized} years without ACA subsidy** = ~${unsubsidized_cost:,.0f} in premiums alone!")

    return {
        "healthcare_config": healthcare,
        "projected_costs": costs,
    }


def render_spending_phases(scenario) -> dict:
    """Render spending phases configuration."""
    st.subheader("📉 Spending Phases")
    st.caption("Research shows retirement spending follows a 'smile' - high early, lower mid, higher late")

    retirement_age = scenario.primary.retirement_age
    life_expectancy = scenario.primary.life_expectancy
    base_spending = scenario.annual_expenses

    # Phase configuration
    c1, c2, c3 = st.columns(3)

    with c1:
        st.markdown("**🏃 Go-Go Phase**")
        st.caption("Active: travel, hobbies")
        go_go_end = st.number_input("Ends at age", retirement_age, 85, 75, key="go_go_end")
        go_go_pct = st.slider("Spending %", 80, 120, 100, key="go_go_pct")

    with c2:
        st.markdown("**🚶 Slow-Go Phase**")
        st.caption("Less active, lower spend")
        slow_go_end = st.number_input("Ends at age", go_go_end, 95, 85, key="slow_go_end")
        slow_go_pct = st.slider("Spending %", 60, 100, 80, key="slow_go_pct")

    with c3:
        st.markdown("**🧘 No-Go Phase**")
        st.caption("Healthcare up, activity down")
        no_go_pct = st.slider("Base Spending %", 50, 100, 70, key="no_go_pct")
        no_go_health = st.number_input("+ Healthcare $", 0, 50000, 15000, 1000, key="no_go_health")

    phases = SpendingPhases(
        go_go_end_age=go_go_end,
        slow_go_end_age=slow_go_end,
        go_go_multiplier=go_go_pct / 100,
        slow_go_multiplier=slow_go_pct / 100,
        no_go_multiplier=no_go_pct / 100,
        no_go_healthcare_add=no_go_health,
    )

    # Visualization
    st.divider()

    ages = list(range(retirement_age, life_expectancy + 1))
    spending = []

    for age in ages:
        multiplier, phase = phases.get_spending_multiplier(age, retirement_age)
        healthcare_add = phases.get_healthcare_add(age)
        annual = base_spending * multiplier + healthcare_add
        spending.append({
            "age": age,
            "spending": annual,
            "phase": phase,
        })

    df = pd.DataFrame(spending)

    # Color by phase
    colors = {
        "go_go": "rgb(34, 197, 94)",
        "slow_go": "rgb(251, 191, 36)",
        "no_go": "rgb(239, 68, 68)",
    }

    fig = go.Figure()

    for phase_name, color in colors.items():
        phase_df = df[df["phase"] == phase_name]
        if not phase_df.empty:
            fig.add_trace(go.Scatter(
                x=phase_df["age"],
                y=phase_df["spending"],
                mode="lines+markers",
                name=phase_name.replace("_", "-").title(),
                line=dict(color=color, width=3),
                fill="tozeroy",
                fillcolor=color.replace("rgb", "rgba").replace(")", ", 0.2)"),
            ))

    # Add flat spending line for comparison
    fig.add_trace(go.Scatter(
        x=ages,
        y=[base_spending] * len(ages),
        mode="lines",
        name="Flat Spending",
        line=dict(color="gray", dash="dash"),
    ))

    fig.update_layout(
        title="Spending by Phase vs Flat Spending",
        xaxis_title="Age",
        yaxis_title="Annual Spending ($)",
        hovermode="x unified",
    )
    st.plotly_chart(fig, width="stretch")

    # Summary
    flat_total = base_spending * len(ages)
    phased_total = sum(s["spending"] for s in spending)
    savings = flat_total - phased_total

    c1, c2, c3 = st.columns(3)
    c1.metric("Flat Total", f"${flat_total:,.0f}")
    c2.metric("Phased Total", f"${phased_total:,.0f}")
    c3.metric("Difference", f"${savings:,.0f}", delta=f"{(savings/flat_total)*100:.1f}% less" if savings > 0 else None)

    return {
        "phases_config": phases,
        "projected_spending": spending,
    }


def render_ss_optimizer(scenario) -> dict:
    """Render Social Security optimization analysis."""
    st.subheader("📅 Social Security Optimizer")
    st.caption("Find the optimal claiming age for YOUR situation")

    current_age = scenario.primary.current_age
    life_expectancy = scenario.primary.life_expectancy

    # Use utility for SS benefit with warning
    ss_benefit, ss_is_estimated = get_ss_benefit_with_warning(scenario, "primary", show_warning=True)

    c1, c2 = st.columns(2)

    with c1:
        pia = st.number_input(
            "Monthly Benefit at 67 (PIA) $",
            min_value=500,
            max_value=5000,
            value=int(ss_benefit),
            step=100,
            help="Your estimated monthly benefit at Full Retirement Age",
            key="ss_opt_pia"
        )
        discount_rate = st.slider(
            "Discount Rate %",
            min_value=1.0,
            max_value=6.0,
            value=3.0,
            step=0.5,
            help="Rate for calculating Net Present Value",
            key="ss_opt_discount_rate"
        ) / 100

    with c2:
        life_exp = st.number_input(
            "Life Expectancy",
            min_value=70,
            max_value=100,
            value=life_expectancy,
            help="How long you expect to live affects optimal claiming",
            key="ss_opt_life_exp"
        )

    # IRMAA awareness for SS timing
    st.markdown("#### 🏥 IRMAA & SS Timing")
    irmaa_threshold, filing_status = get_irmaa_threshold(scenario)

    ss_annual_at_62 = pia * 0.70 * 12  # 30% reduction
    ss_annual_at_67 = pia * 12
    ss_annual_at_70 = pia * 1.24 * 12  # 24% increase

    st.info(f"""
    **SS claiming affects IRMAA:**
    - Earlier claiming (62) = ${ss_annual_at_62:,.0f}/year SS income
    - Later claiming (70) = ${ss_annual_at_70:,.0f}/year SS income

    Higher SS + other income at 65+ could trigger IRMAA (${irmaa_threshold:,} threshold).
    Consider timing with Roth conversions and other income sources.
    """)

    # Run analysis
    analysis = analyze_ss_claiming(
        pia=pia,
        current_age=current_age,
        life_expectancy=life_exp,
        discount_rate=discount_rate,
    )

    st.divider()

    # Results
    c1, c2, c3 = st.columns(3)

    with c1:
        st.markdown("**Claim at 62**")
        st.metric("Monthly", f"${analysis.benefit_at_62:,.0f}")
        st.metric("NPV", f"${analysis.npv_at_62:,.0f}")
        st.caption(f"30% reduction from FRA")

    with c2:
        st.markdown("**Claim at 67 (FRA)**")
        st.metric("Monthly", f"${analysis.benefit_at_67:,.0f}")
        st.metric("NPV", f"${analysis.npv_at_67:,.0f}")
        st.caption("Full benefit")

    with c3:
        st.markdown("**Claim at 70**")
        st.metric("Monthly", f"${analysis.benefit_at_70:,.0f}")
        st.metric("NPV", f"${analysis.npv_at_70:,.0f}")
        st.caption("24% increase from FRA")

    # Break-even chart
    st.divider()
    st.markdown("### 📊 Cumulative Benefits by Claiming Age")

    ages = list(range(62, life_exp + 1))
    cumulative = {62: [], 67: [], 70: []}

    for age in ages:
        for claim_age in [62, 67, 70]:
            if age >= claim_age:
                years = age - claim_age
                benefit = [analysis.benefit_at_62, analysis.benefit_at_67, analysis.benefit_at_70][
                    [62, 67, 70].index(claim_age)
                ]
                cumulative[claim_age].append(benefit * 12 * years)
            else:
                cumulative[claim_age].append(0)

    fig = go.Figure()
    colors = ["rgb(239, 68, 68)", "rgb(251, 191, 36)", "rgb(34, 197, 94)"]

    for i, (claim_age, values) in enumerate(cumulative.items()):
        fig.add_trace(go.Scatter(
            x=ages,
            y=values,
            mode="lines",
            name=f"Claim at {claim_age}",
            line=dict(color=colors[i], width=3),
        ))

    # Add break-even lines with staggered positions
    if analysis.breakeven_62_vs_67:
        fig.add_vline(x=analysis.breakeven_62_vs_67, line_dash="dash", line_color="gray")
        fig.add_annotation(x=analysis.breakeven_62_vs_67, y=1.0, yref="paper",
                          text=f"62 vs 67: Age {analysis.breakeven_62_vs_67}", showarrow=False,
                          yanchor="bottom", font=dict(size=10))
    if analysis.breakeven_67_vs_70:
        fig.add_vline(x=analysis.breakeven_67_vs_70, line_dash="dash", line_color="gray")
        fig.add_annotation(x=analysis.breakeven_67_vs_70, y=0.92, yref="paper",
                          text=f"67 vs 70: Age {analysis.breakeven_67_vs_70}", showarrow=False,
                          yanchor="bottom", font=dict(size=10))

    fig.update_layout(
        title="Cumulative Benefits by Age",
        xaxis_title="Age",
        yaxis_title="Cumulative Benefits ($)",
        hovermode="x unified",
    )
    st.plotly_chart(fig, width="stretch")

    # Recommendation
    st.divider()

    # Determine which is optimal
    npvs = {"62": analysis.npv_at_62, "67": analysis.npv_at_67, "70": analysis.npv_at_70}
    optimal = max(npvs, key=npvs.get)

    if optimal == "70" and life_exp >= analysis.breakeven_67_vs_70:
        st.success(f"""
        🎯 **Recommendation: Claim at 70**

        {analysis.optimal_reason}

        - **Monthly benefit**: ${analysis.benefit_at_70:,.0f} (+${analysis.benefit_at_70 - analysis.benefit_at_67:,.0f}/mo vs 67)
        - **Break-even vs 67**: Age {analysis.breakeven_67_vs_70}
        - **NPV advantage**: ${analysis.npv_at_70 - analysis.npv_at_67:,.0f}
        """)
    elif optimal == "62" or life_exp < analysis.breakeven_62_vs_67:
        st.warning(f"""
        🎯 **Recommendation: Claim at 62**

        {analysis.optimal_reason}

        - **Monthly benefit**: ${analysis.benefit_at_62:,.0f}
        - **Start receiving 5 years earlier**
        - **Break-even vs 67**: Age {analysis.breakeven_62_vs_67}
        """)
    else:
        st.info(f"""
        🎯 **Recommendation: Claim at 67 (FRA)**

        {analysis.optimal_reason}

        - **Monthly benefit**: ${analysis.benefit_at_67:,.0f}
        - **Good balance of timing and benefit amount**
        """)

    return {
        "analysis": analysis,
        "optimal_age": analysis.optimal_claiming_age,
    }


def render_one_time_expenses(scenario) -> list:
    """Render one-time expenses manager."""
    st.subheader("💸 One-Time Expenses")
    st.caption("Major expenses that don't repeat annually")

    # Initialize in session state
    if "one_time_expenses" not in st.session_state:
        st.session_state.one_time_expenses = []

    # Presets
    st.markdown("**Quick Add Common Expenses:**")
    presets = {
        "🚗 Car ($35K every 10yr)": OneTimeExpense(
            name="Vehicle Replacement", amount=35000, age_or_year=70,
            category=ExpenseCategory.VEHICLE, recurring_years=10
        ),
        "🏠 New Roof ($20K)": OneTimeExpense(
            name="Roof Replacement", amount=20000, age_or_year=70,
            category=ExpenseCategory.HOME
        ),
        "💒 Child's Wedding ($30K)": OneTimeExpense(
            name="Wedding", amount=30000, age_or_year=68,
            category=ExpenseCategory.FAMILY
        ),
        "✈️ Dream Vacation ($15K)": OneTimeExpense(
            name="Major Trip", amount=15000, age_or_year=66,
            category=ExpenseCategory.TRAVEL
        ),
        "🏠 Home Downsize (net -$100K)": OneTimeExpense(
            name="Home Downsize", amount=-100000, age_or_year=75,
            category=ExpenseCategory.HOME
        ),
    }

    cols = st.columns(3)
    for i, (label, expense) in enumerate(presets.items()):
        with cols[i % 3]:
            if st.button(label, key=f"preset_{i}"):
                expense.age_or_year = scenario.primary.retirement_age + 5
                st.session_state.one_time_expenses.append(expense.model_dump())
                st.rerun()

    st.divider()

    # Custom expense form
    with st.expander("➕ Add Custom Expense"):
        c1, c2 = st.columns(2)
        name = c1.text_input("Description", "Custom Expense", key="onetime_expense_name")
        amount = c2.number_input("Amount $", -500000, 500000, 10000, 1000,
                                  help="Negative = income (e.g., home sale)",
                                  key="onetime_expense_amount")
        age = c1.number_input("At Age", 50, 100, scenario.primary.retirement_age + 5,
                               key="onetime_expense_age")
        category = c2.selectbox("Category", [e.value for e in ExpenseCategory],
                                 key="onetime_expense_category")
        recurring = st.number_input("Repeat Every N Years (0=once)", 0, 20, 0,
                                     key="onetime_expense_recurring")

        if st.button("Add Expense", key="onetime_add_expense"):
            new_expense = OneTimeExpense(
                name=name,
                amount=amount,
                age_or_year=age,
                category=ExpenseCategory(category),
                recurring_years=recurring,
            )
            st.session_state.one_time_expenses.append(new_expense.model_dump())
            st.success(f"Added: {name}")
            st.rerun()

    # Display existing expenses
    expenses = st.session_state.one_time_expenses

    if expenses:
        st.markdown("### Current Expenses")

        for i, exp in enumerate(expenses):
            c1, c2, c3, c4 = st.columns([3, 2, 2, 1])
            c1.write(f"**{exp['name']}**")
            c2.write(f"${exp['amount']:,}")
            c3.write(f"Age {exp['age_or_year']}" + (f" (every {exp['recurring_years']}yr)" if exp.get('recurring_years', 0) > 0 else ""))
            if c4.button("🗑️", key=f"del_exp_{i}"):
                st.session_state.one_time_expenses.pop(i)
                st.rerun()

        # Timeline chart
        st.divider()
        st.markdown("### 📅 Expense Timeline")

        current_age = scenario.primary.current_age
        life_exp = scenario.primary.life_expectancy

        # Calculate expenses by age
        expense_by_age = {}
        for exp in expenses:
            expense_obj = OneTimeExpense(**exp)
            for age in range(current_age, life_exp + 1):
                amount = expense_obj.get_expense_at_age(current_age, age, scenario.inflation_rate)
                if amount != 0:
                    expense_by_age[age] = expense_by_age.get(age, 0) + amount

        if expense_by_age:
            ages = sorted(expense_by_age.keys())
            amounts = [expense_by_age[a] for a in ages]

            fig = go.Figure()
            fig.add_trace(go.Bar(
                x=ages,
                y=amounts,
                marker_color=["rgb(34, 197, 94)" if a < 0 else "rgb(239, 68, 68)" for a in amounts],
            ))
            fig.update_layout(
                title="One-Time Expenses by Age",
                xaxis_title="Age",
                yaxis_title="Amount ($)",
            )
            st.plotly_chart(fig, width="stretch")

            total = sum(amounts)
            st.metric("Total One-Time Expenses", f"${total:,.0f}")

    return expenses


def render_bridge_income(scenario) -> Optional[BridgeIncome]:
    """Render bridge/part-time income configuration."""
    st.subheader("💼 Part-Time / Bridge Income")
    st.caption("Income from work during early retirement")

    has_bridge = st.checkbox("I plan to have part-time income", value=False, key="bridge_has_income")

    if not has_bridge:
        return None

    c1, c2 = st.columns(2)

    with c1:
        name = st.text_input("Income Source", "Part-time Consulting", key="bridge_name")
        annual_amount = st.number_input("Annual Amount (gross) $", 0, 200000, 30000, 5000, key="bridge_annual_amount")

    with c2:
        start_age = st.number_input("Start Age", 50, 80, scenario.primary.retirement_age, key="bridge_start_age")
        end_age = st.number_input("End Age", start_age + 1, 85, min(start_age + 5, 70), key="bridge_end_age")

    tax_rate = st.slider("Estimated Tax Rate %", 10, 40, 15, key="bridge_tax_rate") / 100

    bridge = BridgeIncome(
        name=name,
        annual_amount=annual_amount,
        start_age=start_age,
        end_age=end_age,
        tax_rate=tax_rate,
    )

    # Summary
    years = end_age - start_age
    total_gross = annual_amount * years
    total_net = total_gross * (1 - tax_rate)

    c1, c2, c3 = st.columns(3)
    c1.metric("Duration", f"{years} years")
    c2.metric("Total Gross", f"${total_gross:,.0f}")
    c3.metric("Total After-Tax", f"${total_net:,.0f}")

    st.info(f"💡 This income can reduce portfolio withdrawals ages {start_age}-{end_age}, extending your savings.")

    return bridge


def render_pension_income(scenario) -> Optional[PensionIncome]:
    """Render pension income configuration."""
    st.subheader("🏛️ Pension Income")
    st.caption("Traditional defined-benefit pension")

    has_pension = st.checkbox("I have a pension", value=False, key="pension_has_pension")

    if not has_pension:
        return None

    c1, c2 = st.columns(2)

    with c1:
        name = st.text_input("Pension Name", "Company Pension", key="pension_name")
        monthly_benefit = st.number_input("Monthly Benefit $", 0, 20000, 2000, 100, key="pension_monthly_benefit")
        start_age = st.number_input("Payments Start Age", 55, 75, 65, key="pension_start_age")

    with c2:
        pension_type = st.selectbox("Pension Type", [t.value for t in PensionType], key="pension_type")
        has_cola = st.checkbox("Has COLA (inflation adjustment)", value=False, key="pension_has_cola")
        if has_cola:
            cola_rate = st.slider("COLA Rate %", 0.0, 5.0, 2.0, 0.5, key="pension_cola_rate") / 100
        else:
            cola_rate = 0

    survivor_pct = st.slider("Survivor Benefit %", 0, 100, 50,
                              help="Percentage passed to surviving spouse", key="pension_survivor_pct") / 100

    pension = PensionIncome(
        name=name,
        monthly_benefit=monthly_benefit,
        start_age=start_age,
        pension_type=PensionType(pension_type),
        has_cola=has_cola,
        cola_rate=cola_rate,
        survivor_benefit_pct=survivor_pct,
    )

    # Projection
    st.divider()

    current_age = scenario.primary.current_age
    life_exp = scenario.primary.life_expectancy

    if start_age <= life_exp:
        years_receiving = life_exp - start_age

        # Calculate total
        total = 0
        for year in range(years_receiving):
            annual = pension.get_annual_benefit(start_age + year, year)
            total += annual

        annual_at_start = monthly_benefit * 12
        annual_at_end = pension.get_annual_benefit(life_exp, years_receiving)

        c1, c2, c3 = st.columns(3)
        c1.metric("Years Receiving", years_receiving)
        c2.metric("At Start", f"${annual_at_start:,.0f}/yr")
        c3.metric("Lifetime Total", f"${total:,.0f}")

        if has_cola:
            st.caption(f"With {cola_rate*100:.1f}% COLA: ${annual_at_end:,.0f}/yr at age {life_exp}")

    return pension


def render_ltc_planning(scenario) -> dict:
    """Render long-term care planning section."""
    st.subheader("🏥 Long-Term Care Planning")
    st.caption("70% of people 65+ will need LTC - plan for it")

    current_age = scenario.primary.current_age

    c1, c2 = st.columns(2)

    with c1:
        ltc_type = st.selectbox("If needed, likely type:", [t.value for t in LTCType],
                                 format_func=lambda x: x.replace("_", " ").title(),
                                 key="ltc_type")
        assume_age = st.number_input("Assume need at age", 75, 95, 85, key="ltc_assume_age")
        duration = st.slider("Expected duration (years)", 1.0, 5.0, 2.5, 0.5, key="ltc_duration")

    with c2:
        has_insurance = st.checkbox("Have LTC Insurance", value=False, key="ltc_has_insurance")
        if has_insurance:
            daily_benefit = st.number_input("Daily Benefit $", 100, 500, 200, 25, key="ltc_daily_benefit")
            benefit_years = st.slider("Benefit Period (years)", 1.0, 5.0, 3.0, 0.5, key="ltc_benefit_years")
        else:
            daily_benefit = 0
            benefit_years = 0

    ltc = LongTermCareCosts(
        ltc_type=LTCType(ltc_type),
        assume_ltc_at_age=assume_age,
        expected_duration_years=duration,
        has_ltc_insurance=has_insurance,
        ltc_insurance_daily_benefit=daily_benefit,
        ltc_insurance_benefit_period_years=benefit_years,
    )

    # Calculate costs
    costs = ltc.calculate_expected_ltc_cost(current_age, assume_age)

    st.divider()

    c1, c2, c3 = st.columns(3)
    c1.metric("Monthly Cost (at need)", f"${costs['future_monthly_cost']:,.0f}")
    c2.metric("Total Cost", f"${costs['future_total_cost']:,.0f}")
    c3.metric("Expected Cost (prob-weighted)", f"${costs['expected_cost']:,.0f}")

    if has_insurance:
        st.success(f"Insurance covers: ${costs['insurance_coverage']:,.0f}")
        st.metric("Net Expected Cost", f"${costs['net_expected_cost']:,.0f}")
    else:
        st.warning(f"⚠️ Without LTC insurance, expect to self-fund ${costs['expected_cost']:,.0f}")

    return {"ltc_config": ltc, "costs": costs}


def render_state_tax_comparison(scenario) -> Optional[StateTaxComparison]:
    """Render state tax comparison tool."""
    st.subheader("🗺️ State Tax Comparison")
    st.caption("Consider moving to a tax-friendly state")

    consider_move = st.checkbox("Consider relocating in retirement", value=False, key="state_tax_consider_move")

    if not consider_move:
        return None

    c1, c2 = st.columns(2)

    current_state = scenario.primary.state_of_residence or "CA"

    with c1:
        st.markdown(f"**Current: {current_state}**")
        current_in_no_income = current_state in NO_INCOME_TAX_STATES
        current_in_no_ss = current_state in NO_SS_TAX_STATES

        if current_in_no_income:
            st.success("✅ No state income tax")
        elif current_in_no_ss:
            st.info("ℹ️ No SS tax, but other income taxed")
        else:
            st.warning("⚠️ Taxes SS and other retirement income")

    with c2:
        no_tax_list = sorted(list(NO_INCOME_TAX_STATES))
        target_state = st.selectbox("Target State", no_tax_list + ["Other"],
                                     help="States with no income tax listed first",
                                     key="state_tax_target_state")

        if target_state == "Other":
            target_state = st.text_input("Enter state code", "AZ", key="state_tax_other_state").upper()

        target_in_no_income = target_state in NO_INCOME_TAX_STATES
        target_in_no_ss = target_state in NO_SS_TAX_STATES

        if target_in_no_income:
            st.success("✅ No state income tax")
        elif target_in_no_ss:
            st.info("ℹ️ No SS tax, but other income taxed")

    # Calculate comparison
    ss_income = (scenario.primary.estimated_ss_benefit or 2500) * 12
    retirement_income = scenario.annual_expenses

    comparison = StateTaxComparison(
        current_state=current_state,
        target_state=target_state,
        annual_retirement_income=retirement_income,
        ss_income=ss_income,
        pension_income=0,
    )
    savings = comparison.calculate_savings()

    st.divider()

    c1, c2, c3 = st.columns(3)
    c1.metric(f"{current_state} Annual Tax", f"${comparison.current_state_tax:,.0f}")
    c2.metric(f"{target_state} Annual Tax", f"${comparison.target_state_tax:,.0f}")

    if savings > 0:
        c3.metric("Annual Savings", f"${savings:,.0f}", delta=f"Save ${savings:,.0f}/yr")

        years_in_retirement = scenario.primary.life_expectancy - scenario.primary.retirement_age
        lifetime_savings = savings * years_in_retirement
        st.success(f"💰 **Lifetime savings: ${lifetime_savings:,.0f}** ({years_in_retirement} years)")
    else:
        c3.metric("Annual Savings", f"${savings:,.0f}")
        st.info("Moving wouldn't save on taxes (or might cost more)")

    return comparison


def render_asset_location_optimizer(scenario) -> dict:
    """Render asset location optimization analysis."""
    st.subheader("🎯 Asset Location Optimizer")
    st.caption("Put the right assets in the right accounts for tax efficiency")

    if not scenario.accounts:
        st.warning("No accounts found. Add accounts in Scenario Settings first.")
        return {}

    st.markdown("""
    **Asset Location** is where you hold different asset types across accounts:
    - **Tax-Deferred (401k, IRA)**: Hold bonds, REITs (tax-inefficient assets)
    - **Tax-Free (Roth, HSA)**: Hold high-growth stocks (tax-free gains!)
    - **Taxable (Brokerage)**: Hold index funds, tax-managed funds (low turnover)
    """)

    # Run analysis
    analysis = analyze_asset_location(scenario.accounts)

    st.divider()

    # Account breakdown
    st.markdown("### 📊 Your Account Mix")

    c1, c2, c3 = st.columns(3)
    c1.metric("Tax-Deferred", f"{analysis['tax_deferred_pct']:.1f}%",
              help="401k, Traditional IRA")
    c2.metric("Tax-Free", f"{analysis['tax_free_pct']:.1f}%",
              help="Roth IRA, Roth 401k, HSA")
    c3.metric("Taxable", f"{analysis['taxable_pct']:.1f}%",
              help="Brokerage accounts")

    # Recommendations
    st.markdown("### 💡 Recommendations")

    for rec in analysis['recommendations']:
        with st.expander(f"📁 {rec.account_name} ({rec.account_type})"):
            c1, c2 = st.columns(2)

            with c1:
                st.markdown("**Current (assumed):**")
                for asset, pct in rec.current_allocation.items():
                    st.write(f"- {asset}: {pct}%")

            with c2:
                st.markdown("**Recommended:**")
                for asset, pct in rec.recommended_allocation.items():
                    st.write(f"- {asset}: {pct}%")

            st.caption(f"💰 Est. annual tax savings: ${rec.tax_savings_estimate:,.0f}")
            st.info(f"**Why:** {rec.rationale}")

    # Summary - calculate total savings from recommendations
    st.divider()
    total_savings = sum(rec.get('tax_savings_estimate', 0) for rec in analysis.get('recommendations', []))
    years_in_retirement = scenario.primary.life_expectancy - scenario.primary.retirement_age
    lifetime_savings = total_savings * years_in_retirement

    c1, c2 = st.columns(2)
    c1.metric("Annual Tax Savings", f"${total_savings:,.0f}")
    c2.metric("Lifetime Savings", f"${lifetime_savings:,.0f}",
              delta=f"Over {years_in_retirement} years")

    st.success(f"""
    🎯 **Action Items:**
    1. Maximize bonds/REITs in tax-deferred accounts
    2. Hold high-growth stocks in Roth accounts
    3. Use tax-efficient index funds in taxable accounts
    4. Consider municipal bonds in taxable if in high tax bracket
    """)

    return analysis


def render_spouse_mortality_analysis(scenario) -> dict:
    """Render spouse mortality scenario analysis."""
    st.subheader("👫 Spouse Mortality Scenarios")
    st.caption("Plan for the financial impact if one spouse dies early")

    if not scenario.spouse:
        st.info("This analysis is for couples. Add a spouse in Scenario Settings to use this feature.")
        return {}

    st.markdown("""
    **Why this matters:**
    - Social Security changes (survivor benefits)
    - Tax brackets change (MFJ → Single)
    - Expenses typically decrease 20-30%
    - Healthcare may increase if losing employer coverage
    """)

    primary_age = scenario.primary.current_age
    spouse_age = scenario.spouse.current_age
    primary_life_exp = scenario.primary.life_expectancy
    spouse_life_exp = scenario.spouse.life_expectancy
    primary_ss = scenario.primary.estimated_ss_benefit or 2500
    spouse_ss = scenario.spouse.estimated_ss_benefit or 2000

    # Run analysis for different mortality ages
    # Analyze at 5-year intervals from current spouse age to their life expectancy
    scenarios = []
    for event_age in range(spouse_age + 5, spouse_life_exp + 1, 5):
        result = analyze_spouse_mortality(
            scenario=scenario,
            event_age=event_age,
        )
        if "error" not in result:
            result["scenario_name"] = f"Spouse passes at age {event_age}"
            scenarios.append(type('SpouseMortalityScenario', (), result)())

    if not scenarios:
        st.warning("Unable to generate scenarios with current age/life expectancy settings.")
        return {}

    st.divider()

    # Show each scenario
    for scen in scenarios:
        with st.expander(f"📋 {scen.scenario_name}", expanded=True):
            c1, c2, c3 = st.columns(3)

            with c1:
                st.markdown("**Income Changes**")
                ss_change = getattr(scen, 'ss_income_change', 0)
                st.metric("SS Change", f"${ss_change:+,.0f}/yr",
                         delta_color="inverse" if ss_change < 0 else "normal")
                st.caption(f"Survivor benefit: ${getattr(scen, 'survivor_ss_benefit', 0):,.0f}/mo")

            with c2:
                st.markdown("**Expense Changes**")
                expense_reduction = getattr(scen, 'expense_reduction', 0)
                new_expenses = getattr(scen, 'new_annual_expenses', scenario.annual_expenses)
                pct_reduction = (expense_reduction / scenario.annual_expenses * 100) if scenario.annual_expenses > 0 else 0
                st.metric("Expense Reduction", f"-{pct_reduction:.0f}%",
                         help="Single person typically needs 70-80% of couple expenses")
                st.caption(f"New expenses: ${new_expenses:,.0f}/yr")

            with c3:
                st.markdown("**Tax Impact**")
                filing_change = getattr(scen, 'filing_status_change', 'No change')
                tax_cost = getattr(scen, 'tax_bracket_compression_cost', 0)
                st.metric("Filing Status", filing_change.replace("_", " ").title() if "_" in filing_change else filing_change)
                st.metric("Tax Increase", f"+${tax_cost:,.0f}/yr",
                         help="Single filers have lower bracket thresholds")

            # Years alone
            event_age = getattr(scen, 'event_age', spouse_age)
            years_alone = primary_life_exp - (primary_age + (event_age - spouse_age))
            if years_alone > 0:
                st.markdown(f"**Surviving spouse would live alone for ~{years_alone} years**")

            # Net impact assessment
            net_annual_change = ss_change + expense_reduction - tax_cost
            if net_annual_change >= 0:
                st.success(f"✅ Net impact: +${net_annual_change:,.0f}/yr — expense reduction offsets losses")
            else:
                st.warning(f"⚠️ Net impact: ${net_annual_change:,.0f}/yr — may need additional savings")

    # Summary recommendations
    st.divider()
    st.markdown("### 💡 Planning Recommendations")

    st.info("""
    **To protect the surviving spouse:**
    1. Consider life insurance while still working
    2. Ensure pension has survivor benefits (if applicable)
    3. Higher SS earner should delay claiming to 70 (maximizes survivor benefit)
    4. Build taxable/Roth accounts (more tax flexibility as single filer)
    5. Consider long-term care insurance
    """)

    return {"scenarios": scenarios}


def render_irmaa_withdrawal_optimizer(scenario) -> dict:
    """Render IRMAA-aware withdrawal optimizer."""
    st.subheader("💰 IRMAA-Aware Withdrawal Optimizer")
    st.caption("Balance 401k, Roth, & taxable withdrawals to minimize Medicare surcharges")

    st.markdown("""
    **The Challenge:**
    - **Pre-65**: Stay under ACA cliff (~$58K single / $79K couple) to keep healthcare subsidies
    - **65+**: Stay under IRMAA thresholds (~$103K single / $206K couple) to avoid Medicare surcharges
    - **Pre-RMD**: Do Roth conversions to reduce future forced withdrawals

    **This optimizer shows you:**
    - Which accounts to draw from each year
    - Optimal Roth conversion amounts
    - How to sequence withdrawals for tax efficiency
    """)

    st.divider()

    # Get account balances
    pretax_balance = scenario.pretax_balance
    roth_balance = scenario.roth_balance
    taxable_balance = scenario.taxable_balance
    hsa_balance = scenario.hsa_balance

    # Display current balances
    st.markdown("### 💼 Your Account Balances")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Pre-Tax (401k/IRA)", f"${pretax_balance:,.0f}")
    c2.metric("Roth", f"${roth_balance:,.0f}")
    c3.metric("Taxable", f"${taxable_balance:,.0f}")
    c4.metric("HSA", f"${hsa_balance:,.0f}")

    # IRMAA thresholds display
    is_married = scenario.spouse is not None
    st.markdown("### 📊 Key Thresholds")

    thresholds = IRMAA_THRESHOLDS_MFJ if is_married else IRMAA_THRESHOLDS_SINGLE
    aca_cliff = ACA_SUBSIDY_CLIFF_COUPLE if is_married else ACA_SUBSIDY_CLIFF_SINGLE

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**ACA Subsidy Cliff (Pre-65)**")
        st.info(f"Stay under **${aca_cliff:,}** MAGI to keep subsidies")

    with c2:
        st.markdown("**IRMAA Thresholds (65+)**")
        for threshold, surcharge in thresholds[:3]:
            if surcharge == 0:
                st.success(f"✅ Under ${threshold:,}: No surcharge")
            else:
                st.warning(f"⚠️ Over ${threshold:,}: +${surcharge}/mo surcharge")

    st.divider()

    # Run optimization
    if st.button("🚀 Generate Optimized Withdrawal Plan", type="primary"):
        with st.spinner("Optimizing withdrawal strategy..."):
            result = optimize_withdrawals_for_irmaa(
                current_age=scenario.primary.current_age,
                retirement_age=scenario.primary.retirement_age,
                life_expectancy=scenario.primary.life_expectancy,
                pretax_balance=pretax_balance,
                roth_balance=roth_balance,
                taxable_balance=taxable_balance,
                hsa_balance=hsa_balance,
                annual_expenses=scenario.annual_expenses,
                ss_benefit_monthly=scenario.primary.estimated_ss_benefit or 2500,
                ss_claiming_age=scenario.primary.ss_claiming_age,
                filing_status="married_filing_jointly" if is_married else "single",
                spouse_ss_benefit=(scenario.spouse.estimated_ss_benefit or 0) if scenario.spouse else 0,
                expected_return=scenario.expected_return,
            )

            st.session_state.irmaa_result = result
            st.success("✅ Optimization complete!")

    # Display results
    if st.session_state.get('irmaa_result'):
        result = st.session_state.irmaa_result

        st.markdown("### 📈 Strategy Summary")

        # Key metrics
        c1, c2, c3 = st.columns(3)
        c1.metric("IRMAA Savings", f"${result.total_irmaa_saved:,.0f}",
                  help="Medicare surcharges avoided by smart withdrawals")
        c2.metric("ACA Subsidies", f"${result.total_aca_subsidies:,.0f}",
                  help="Healthcare subsidies maintained pre-65")
        c3.metric("Roth Conversions", f"${result.roth_conversion_total:,.0f}",
                  help="Strategic conversions to reduce future RMD/IRMAA")

        # Strategy summary
        if result.strategy_summary:
            st.info(f"**Strategy:**\n{result.strategy_summary}")

        # Warnings
        if result.warnings:
            for warning in result.warnings:
                st.warning(f"⚠️ {warning}")

        # Key transition ages
        st.markdown("### 📅 Key Ages")
        ages = result.key_ages
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Retirement", ages.get('retirement', '--'))
        c2.metric("Medicare", ages.get('medicare', 65))
        c3.metric("SS Claiming", ages.get('ss_claiming', '--'))
        c4.metric("RMDs Start", ages.get('rmd_start', 73))

        st.divider()

        # Detailed yearly plan
        st.markdown("### 📋 Year-by-Year Withdrawal Plan")

        # Create summary table
        plans = result.yearly_plans

        # Split into pre-65 and 65+
        pre_65_plans = [p for p in plans if p.age < 65]
        post_65_plans = [p for p in plans if p.age >= 65]

        if pre_65_plans:
            st.markdown("#### Pre-Medicare (Before 65)")

            pre_65_data = []
            for p in pre_65_plans[:10]:  # Show first 10 years
                pre_65_data.append({
                    "Age": p.age,
                    "From Pre-Tax": f"${p.from_pretax:,.0f}",
                    "From Roth": f"${p.from_roth:,.0f}",
                    "From Taxable": f"${p.from_taxable:,.0f}",
                    "From HSA": f"${p.from_hsa:,.0f}",
                    "Roth Conv.": f"${p.roth_conversion:,.0f}" if p.roth_conversion > 0 else "-",
                    "MAGI": f"${p.total_magi:,.0f}",
                    "ACA Eligible": "✅" if p.aca_subsidy_eligible else "❌",
                })

            df = pd.DataFrame(pre_65_data)
            st.dataframe(df, width="stretch", hide_index=True)

            # Show notes for interesting years
            for p in pre_65_plans:
                if p.notes:
                    for note in p.notes:
                        st.caption(f"Age {p.age}: {note}")

        if post_65_plans:
            st.markdown("#### Medicare Era (65+)")

            post_65_data = []
            for p in post_65_plans[:15]:  # Show first 15 years
                post_65_data.append({
                    "Age": p.age,
                    "From Pre-Tax": f"${p.from_pretax:,.0f}",
                    "From Roth": f"${p.from_roth:,.0f}",
                    "From Taxable": f"${p.from_taxable:,.0f}",
                    "From HSA": f"${p.from_hsa:,.0f}",
                    "MAGI": f"${p.total_magi:,.0f}",
                    "IRMAA": f"${p.irmaa_surcharge_annual:,.0f}/yr" if p.irmaa_surcharge_annual > 0 else "✅ None",
                })

            df = pd.DataFrame(post_65_data)
            st.dataframe(df, width="stretch", hide_index=True)

        # Visualization
        st.divider()
        st.markdown("### 📊 Withdrawal Source by Age")

        ages = [p.age for p in plans]
        pretax = [p.from_pretax for p in plans]
        roth = [p.from_roth for p in plans]
        taxable = [p.from_taxable for p in plans]
        hsa = [p.from_hsa for p in plans]

        fig = go.Figure()

        fig.add_trace(go.Bar(name='Pre-Tax (401k/IRA)', x=ages, y=pretax,
                             marker_color='rgb(239, 68, 68)'))
        fig.add_trace(go.Bar(name='Roth', x=ages, y=roth,
                             marker_color='rgb(34, 197, 94)'))
        fig.add_trace(go.Bar(name='Taxable', x=ages, y=taxable,
                             marker_color='rgb(59, 130, 246)'))
        fig.add_trace(go.Bar(name='HSA', x=ages, y=hsa,
                             marker_color='rgb(168, 85, 247)'))

        fig.update_layout(
            barmode='stack',
            title="Withdrawal Sources by Age",
            xaxis_title="Age",
            yaxis_title="Withdrawal ($)",
            hovermode="x unified",
        )

        # Add vertical lines for key ages with staggered positions
        fig.add_vline(x=65, line_dash="dash", line_color="gray")
        fig.add_annotation(x=65, y=1.0, yref="paper", text="Medicare (65)",
                          showarrow=False, yanchor="bottom", font=dict(size=10))
        if ages and ages[0] < 73:
            rmd_age = result.key_ages.get('rmd_start', 73)
            fig.add_vline(x=rmd_age, line_dash="dash", line_color="orange")
            fig.add_annotation(x=rmd_age, y=0.92, yref="paper", text=f"RMDs ({rmd_age})",
                              showarrow=False, yanchor="bottom", font=dict(size=10, color="orange"))

        st.plotly_chart(fig, width="stretch")

        # MAGI over time
        st.markdown("### 📈 MAGI vs Thresholds")

        magi = [p.total_magi for p in plans]

        fig2 = go.Figure()

        fig2.add_trace(go.Scatter(
            x=ages, y=magi,
            mode='lines+markers',
            name='Your MAGI',
            line=dict(color='rgb(59, 130, 246)', width=3),
        ))

        # Add threshold lines with staggered annotations
        if is_married:
            fig2.add_hline(y=206000, line_dash="dash", line_color="green")
            fig2.add_annotation(x=1.0, xref="paper", y=206000, text="IRMAA ($206K MFJ)",
                               showarrow=False, xanchor="left", font=dict(size=9, color="green"))
        else:
            fig2.add_hline(y=103000, line_dash="dash", line_color="green")
            fig2.add_annotation(x=1.0, xref="paper", y=103000, text="IRMAA ($103K single)",
                               showarrow=False, xanchor="left", font=dict(size=9, color="green"))

        fig2.add_hline(y=aca_cliff, line_dash="dot", line_color="orange")
        fig2.add_annotation(x=1.0, xref="paper", y=aca_cliff, text=f"ACA cliff (${aca_cliff:,})",
                           showarrow=False, xanchor="left", font=dict(size=9, color="orange"))

        fig2.update_layout(
            title="MAGI Over Time vs Key Thresholds",
            xaxis_title="Age",
            yaxis_title="MAGI ($)",
            hovermode="x unified",
        )

        st.plotly_chart(fig2, width="stretch")

        # Action items
        st.divider()
        st.markdown("### ✅ Action Items")

        retirement_age = scenario.primary.retirement_age

        actions = []

        if result.roth_conversion_total > 0:
            actions.append(f"**Ages {retirement_age}-64**: Do Roth conversions (${result.roth_conversion_total:,.0f} total) to reduce future RMD/IRMAA exposure")

        if pretax_balance > 500000:
            actions.append("**Now**: Consider front-loading Roth conversions even before retirement if in low tax bracket")

        if roth_balance < scenario.annual_expenses * 3:
            actions.append("**Now**: Build Roth balance to have IRMAA-avoidance flexibility at 65+")

        if hsa_balance == 0:
            actions.append("**Now**: Max out HSA contributions for tax-free medical funds")

        actions.append("**At 65+**: Draw from Roth/HSA first, pre-tax last (opposite of accumulation phase)")
        actions.append(f"**At {result.key_ages.get('rmd_start', 73)}**: RMDs force pre-tax withdrawals - plan ahead")

        for action in actions:
            st.markdown(f"- {action}")

    return {"status": "rendered"}


def render_401k_optimizer(scenario, simulation_result=None) -> dict:
    """Render 401k contribution optimizer and paycheck calculator.

    This tool helps optimize 401k contributions throughout the year by:
    - Modeling paychecks with tax withholdings
    - Optimizing Traditional vs Roth 401k allocations
    - Maximizing employer match
    - Planning mega backdoor Roth contributions
    - Handling bonus timing and allocation strategies

    Args:
        scenario: The retirement scenario
        simulation_result: Optional Monte Carlo simulation result for retirement insights
    """
    st.subheader("💼 401k Contribution Optimizer")
    st.caption("Maximize your 401k across all buckets: Traditional, Roth, Match, Mega Backdoor")

    from datetime import date
    from retire.models.retirement_401k import STATE_TAX_RATES, get_oasdi_wage_base

    current_year = date.today().year

    # Get limits for display
    limits = get_401k_limits(current_year, scenario.primary.current_age)

    # === SIMULATION INSIGHTS (if available) ===
    if simulation_result:
        success_rate = simulation_result.success_rate
        withdrawal_rate = scenario.withdrawal_rate

        # Estimate retirement income bracket
        retirement_income = scenario.total_balance * withdrawal_rate
        ss_income = (scenario.primary.estimated_ss_benefit or 0) * 12

        # Provide tax strategy insights
        st.info(f"""
        📊 **Retirement Planning Insight** (from {simulation_result.num_simulations:,} simulations)

        Based on your **{success_rate*100:.1f}% success rate** and projected retirement income:
        - **Estimated Annual Retirement Income:** ~${retirement_income + ss_income:,.0f}/yr
        - **Withdrawal Rate:** {withdrawal_rate*100:.1f}%

        {"✅ **Recommendation: Prioritize Roth 401k** - Your current income is likely in a higher bracket than retirement. Tax-free Roth growth will benefit you more." if retirement_income < 100000 else "💡 **Consider Traditional 401k** - Your projected retirement income is substantial. Pre-tax contributions may provide more immediate tax savings if you expect lower retirement brackets."}
        """)

    st.markdown(f"""
    **{current_year} 401k Limits (Age {scenario.primary.current_age}):**

    | Category | Your Limit |
    |----------|-----------|
    | Employee Deferral (Trad + Roth) | **${limits['employee_max']:,}** |
    | Total 415 Limit (with match + mega backdoor) | **${limits['total_max']:,}** |

    **This tool helps you:**
    - Figure out what percentage to contribute each paycheck
    - Optimize Traditional vs Roth allocation based on retirement projections
    - Time bonus contributions effectively
    - Max out mega backdoor Roth (if available)
    - See paycheck-by-paycheck impact on take-home pay
    """)

    st.divider()

    # === INCOME & TAX CONFIGURATION ===
    st.markdown("### 💰 Income & Tax Configuration")

    c1, c2 = st.columns(2)

    with c1:
        annual_salary = st.number_input(
            "Annual Base Salary $",
            min_value=30000,
            max_value=1000000,
            value=150000,
            step=5000,
            help="Your base salary before bonuses",
            key="optimizer_401k_salary"
        )

        pay_frequency = st.selectbox(
            "Pay Frequency",
            options=["Biweekly (26)", "Semimonthly (24)", "Monthly (12)", "Weekly (52)"],
            index=0,
            help="How often you receive paychecks",
            key="optimizer_401k_pay_freq"
        )

        # Map to enum
        freq_map = {
            "Biweekly (26)": PayFrequency.BIWEEKLY,
            "Semimonthly (24)": PayFrequency.SEMIMONTHLY,
            "Monthly (12)": PayFrequency.MONTHLY,
            "Weekly (52)": PayFrequency.WEEKLY,
        }
        selected_freq = freq_map[pay_frequency]

    with c2:
        age = st.number_input(
            "Your Age",
            min_value=20,
            max_value=75,
            value=scenario.primary.current_age,
            help="Affects catch-up contribution eligibility (50+ or 60-63)",
            key="optimizer_401k_age"
        )

        # Get all supported states from the backend
        all_states = TaxWithholdings.get_available_states()

        # Default to scenario state or WA
        default_state = scenario.primary.state_of_residence if scenario.primary.state_of_residence in all_states else "WA"
        default_idx = all_states.index(default_state) if default_state in all_states else 0

        state = st.selectbox(
            "State",
            options=all_states,
            index=default_idx,
            help="For state tax calculation - all 50 states + DC supported",
            key="optimizer_401k_state"
        )

    # === Initialize tax config in session state to persist values ===
    tax_session_key = "planning_401k_tax_config"

    if tax_session_key not in st.session_state:
        # Initialize with defaults from the selected state
        initial_tax = TaxWithholdings.for_state(state, federal_rate=0.22, year=current_year)
        st.session_state[tax_session_key] = {
            "oasdi_rate": initial_tax.oasdi_rate,
            "medicare_rate": initial_tax.medicare_rate,
            "federal_rate": initial_tax.federal_rate,
            "state_rate": initial_tax.state_rate,
            "other_rate": sum(initial_tax.other_withholdings.values()),
            "state": state,
        }

    # Update state rate if state changed
    if st.session_state[tax_session_key].get("state") != state:
        new_tax = TaxWithholdings.for_state(state, year=current_year)
        st.session_state[tax_session_key]["state_rate"] = new_tax.state_rate
        st.session_state[tax_session_key]["other_rate"] = sum(new_tax.other_withholdings.values())
        st.session_state[tax_session_key]["state"] = state

    # Tax withholdings
    st.markdown("### 📋 Tax Withholdings")

    with st.expander("Customize Tax Rates", expanded=False):
        st.caption("Default rates shown - adjust based on your W-4 / tax situation")

        tc1, tc2, tc3 = st.columns(3)

        with tc1:
            st.markdown("**FICA Taxes**")
            oasdi_rate = st.number_input(
                "OASDI (Social Security) %", 0.0, 10.0,
                st.session_state[tax_session_key]["oasdi_rate"] * 100, 0.1,
                key="tax_401k_oasdi"
            ) / 100
            medicare_rate = st.number_input(
                "Medicare %", 0.0, 5.0,
                st.session_state[tax_session_key]["medicare_rate"] * 100, 0.05,
                key="tax_401k_medicare"
            ) / 100

        with tc2:
            st.markdown("**Income Taxes**")
            federal_rate = st.number_input(
                "Federal Withholding %", 10.0, 40.0,
                st.session_state[tax_session_key]["federal_rate"] * 100, 1.0,
                key="tax_401k_federal"
            ) / 100
            state_rate = st.number_input(
                "State Withholding %", 0.0, 15.0,
                st.session_state[tax_session_key]["state_rate"] * 100, 0.1,
                key="tax_401k_state"
            ) / 100

        with tc3:
            st.markdown("**Other Withholdings**")
            other_rate = st.number_input(
                "Other (PFL, Local, etc.) %", 0.0, 5.0,
                st.session_state[tax_session_key]["other_rate"] * 100, 0.1,
                key="tax_401k_other"
            ) / 100

        # Update session state with any changes
        st.session_state[tax_session_key].update({
            "oasdi_rate": oasdi_rate,
            "medicare_rate": medicare_rate,
            "federal_rate": federal_rate,
            "state_rate": state_rate,
            "other_rate": other_rate,
        })

    # Create tax config from session state (always reliable)
    tax_cfg = st.session_state[tax_session_key]
    tax_config = TaxWithholdings(
        oasdi_rate=tax_cfg["oasdi_rate"],
        medicare_rate=tax_cfg["medicare_rate"],
        federal_rate=tax_cfg["federal_rate"],
        state_rate=tax_cfg["state_rate"],
        state_name=state,
        oasdi_wage_base=get_oasdi_wage_base(current_year),
        other_withholdings={"Other": tax_cfg["other_rate"]} if tax_cfg["other_rate"] > 0 else {},
    )

    st.divider()

    # === EMPLOYER MATCH CONFIGURATION ===
    st.markdown("### 🏢 Employer Match")

    # Match type selector
    match_type = st.radio(
        "Match Type",
        options=[
            "📊 Percentage of Salary (Traditional)",
            "💵 Dollar Cap Based on 401k Limit (Your Employer)",
        ],
        horizontal=True,
        help="Choose how your employer calculates the match",
        key="optimizer_401k_match_type"
    )

    c1, c2 = st.columns(2)

    if "Dollar Cap" in match_type:
        # User's employer model: 100% match up to 50% of the 401k limit
        with c1:
            match_percent = st.slider(
                "Match Rate %",
                min_value=0,
                max_value=100,
                value=100,
                step=5,
                help="E.g., 100% means employer contributes $1 for every $1 you contribute up to the cap",
                key="optimizer_401k_match_pct_dollar"
            ) / 100

            match_limit_pct = st.slider(
                "Match Cap (% of 401k Limit)",
                min_value=0,
                max_value=100,
                value=50,
                step=5,
                help="E.g., 50% of $23,500 limit = $11,750 max match",
                key="optimizer_401k_match_limit_pct"
            ) / 100

        with c2:
            has_true_up = st.checkbox(
                "Has True-Up Provision",
                value=False,
                help="If you max out early, company catches up match at year-end",
                key="optimizer_401k_true_up_dollar"
            )

            has_mega_backdoor = st.checkbox(
                "Mega Backdoor Roth Available",
                value=True,
                help="After-tax contributions with in-plan conversion to Roth",
                key="optimizer_401k_mega_backdoor_dollar"
            )

        # Calculate max match based on 401k limit
        max_match_cap = limits['employee_deferral'] * match_limit_pct
        max_match = max_match_cap * match_percent

        # Calculate what percentage of salary this represents
        match_as_salary_pct = (max_match / annual_salary) * 100 if annual_salary > 0 else 0

        st.success(f"""
        **Your Employer Match Formula:**
        - Match Rate: **{match_percent*100:.0f}%** of your contributions
        - Up to: **${max_match_cap:,.0f}** (= {match_limit_pct*100:.0f}% of ${limits['employee_deferral']:,} limit)

        **Maximum Annual Match:** **${max_match:,.0f}** ({match_as_salary_pct:.1f}% of your salary)

        **To get full match:** Contribute at least **${max_match_cap:,.0f}** to your 401k
        """)

        # Show contribution needed as percentage of salary
        contribution_needed_pct = (max_match_cap / annual_salary * 100) if annual_salary > 0 else 0
        st.info(f"""
        📋 **What to set in Fidelity:**
        - Contribute at least **{contribution_needed_pct:.1f}%** of your salary to get full match
        - That's **${max_match_cap / 12:,.0f}/month** or **${max_match_cap / (26 if selected_freq == PayFrequency.BIWEEKLY else 24):,.0f}/paycheck**
        """)

        # Use salary percentage equivalent for match config
        # match_up_to represents how much of YOUR contribution gets matched
        # We need to convert dollar cap to salary percentage
        match_up_to = min(1.0, max_match_cap / annual_salary) if annual_salary > 0 else 0.06

        match_config = EmployerMatchConfig(
            match_percent=match_percent,
            match_up_to_percent=match_up_to,
            has_true_up=has_true_up,
            max_annual_match=max_match,  # Dollar cap
        )

    else:
        # Traditional percentage of salary model
        with c1:
            match_percent = st.slider(
                "Match Rate %",
                min_value=0,
                max_value=100,
                value=50,
                step=5,
                help="E.g., 50% means employer contributes $0.50 for every $1 you contribute",
                key="optimizer_401k_match_pct"
            ) / 100

            match_up_to = st.slider(
                "Match Up To % of Salary",
                min_value=0,
                max_value=15,
                value=6,
                step=1,
                help="E.g., 6% means employer matches your contributions up to 6% of salary",
                key="optimizer_401k_match_up_to"
            ) / 100

        with c2:
            has_true_up = st.checkbox(
                "Has True-Up Provision",
                value=False,
                help="If you max out early, company catches up match at year-end",
                key="optimizer_401k_true_up"
            )

            has_mega_backdoor = st.checkbox(
                "Mega Backdoor Roth Available",
                value=True,
                help="After-tax contributions with in-plan conversion to Roth",
                key="optimizer_401k_mega_backdoor"
            )

        # Show estimated match
        max_match = annual_salary * match_up_to * match_percent
        contribution_for_full_match = annual_salary * match_up_to

        st.info(f"""
        **Your Employer Match Formula:**
        - Match Rate: **{match_percent*100:.0f}%** of your contributions
        - Up to: **{match_up_to*100:.0f}%** of your salary (${contribution_for_full_match:,.0f})

        **Maximum Annual Match:** **${max_match:,.0f}** ({match_percent * match_up_to * 100:.1f}% of salary)

        📋 **What to set in Fidelity:**
        - Contribute at least **{match_up_to*100:.0f}%** of your salary to get full match
        - That's **${contribution_for_full_match:,.0f}/year** or **${contribution_for_full_match / 12:,.0f}/month**
        """)

        match_config = EmployerMatchConfig(
            match_percent=match_percent,
            match_up_to_percent=match_up_to,
            has_true_up=has_true_up,
        )

    st.divider()

    # === BONUS CONFIGURATION ===
    st.markdown("### 🎁 Bonus Planning")

    has_bonus = st.checkbox("I receive bonuses", value=True, key="optimizer_401k_has_bonus")

    bonuses = []
    if has_bonus:
        c1, c2, c3 = st.columns(3)

        with c1:
            bonus1_amount = st.number_input("Bonus 1 Amount $", 0, 500000, 30000, 1000, key="optimizer_401k_bonus1_amt")
            bonus1_month = st.selectbox("Bonus 1 Month", list(range(1, 13)), index=2, format_func=lambda x: date(2024, x, 1).strftime('%B'), key="optimizer_401k_bonus1_mo")

        with c2:
            bonus2_amount = st.number_input("Bonus 2 Amount $", 0, 500000, 0, 1000, key="optimizer_401k_bonus2_amt")
            bonus2_month = st.selectbox("Bonus 2 Month", list(range(1, 13)), index=7, format_func=lambda x: date(2024, x, 1).strftime('%B'), key="optimizer_401k_bonus2_mo")

        with c3:
            bonus3_amount = st.number_input("Bonus 3 Amount $", 0, 500000, 0, 1000, key="optimizer_401k_bonus3_amt")
            bonus3_month = st.selectbox("Bonus 3 Month", list(range(1, 13)), index=11, format_func=lambda x: date(2024, x, 1).strftime('%B'), key="optimizer_401k_bonus3_mo")

        # Convert months to pay periods
        periods_per_year = {"BIWEEKLY": 26, "SEMIMONTHLY": 24, "MONTHLY": 12, "WEEKLY": 52}[selected_freq.value.upper()]

        if bonus1_amount > 0:
            period1 = int(bonus1_month * periods_per_year / 12)
            bonuses.append((period1, bonus1_amount))
        if bonus2_amount > 0:
            period2 = int(bonus2_month * periods_per_year / 12)
            bonuses.append((period2, bonus2_amount))
        if bonus3_amount > 0:
            period3 = int(bonus3_month * periods_per_year / 12)
            bonuses.append((period3, bonus3_amount))

        total_bonus = bonus1_amount + bonus2_amount + bonus3_amount
        st.caption(f"Total Annual Bonuses: ${total_bonus:,}")

    st.divider()

    # === CONTRIBUTION STRATEGY ===
    st.markdown("### 📊 Contribution Strategy")

    strategy_choice = st.radio(
        "Choose a strategy:",
        options=[
            "🎯 Max Roth 401k",
            "💰 Max Traditional 401k",
            "⚖️ 50/50 Split (Trad + Roth)",
            "🚀 Max Everything (incl. Mega Backdoor)",
            "📋 Match Only",
            "⚙️ Custom",
        ],
        index=0,
        horizontal=True,
        key="optimizer_401k_strategy"
    )

    # Configure based on strategy
    if strategy_choice == "⚙️ Custom":
        st.markdown("#### Custom Contribution Settings")

        c1, c2 = st.columns(2)

        with c1:
            st.markdown("**Regular Paychecks:**")
            reg_trad = st.slider("Traditional %", 0, 50, 0, 1, key="reg_trad") / 100
            reg_roth = st.slider("Roth %", 0, 50, 15, 1, key="reg_roth") / 100
            reg_after = st.slider("After-Tax (Mega Backdoor) %", 0, 30, 0, 1, key="reg_after") / 100 if has_mega_backdoor else 0

        with c2:
            st.markdown("**Bonus Paychecks:**")
            bon_trad = st.slider("Traditional %", 0, 50, 0, 1, key="bon_trad") / 100
            bon_roth = st.slider("Roth %", 0, 50, 50, 1, key="bon_roth") / 100
            bon_after = st.slider("After-Tax (Mega Backdoor) %", 0, 50, 0, 1, key="bon_after") / 100 if has_mega_backdoor else 0

        strategy = ContributionStrategy(
            name="Custom",
            description="Custom contribution percentages",
            regular_traditional_percent=reg_trad,
            regular_roth_percent=reg_roth,
            regular_after_tax_percent=reg_after,
            bonus_traditional_percent=bon_trad,
            bonus_roth_percent=bon_roth,
            bonus_after_tax_percent=bon_after,
        )
    else:
        # Predefined strategies
        strategies = {
            "🎯 Max Roth 401k": ContributionStrategy(
                name="Max Roth",
                description="Maximize Roth 401k contributions",
                regular_traditional_percent=0,
                regular_roth_percent=0.50,
                regular_after_tax_percent=0,
                bonus_traditional_percent=0,
                bonus_roth_percent=0.50,
                bonus_after_tax_percent=0,
            ),
            "💰 Max Traditional 401k": ContributionStrategy(
                name="Max Traditional",
                description="Maximize pre-tax contributions",
                regular_traditional_percent=0.50,
                regular_roth_percent=0,
                regular_after_tax_percent=0,
                bonus_traditional_percent=0.50,
                bonus_roth_percent=0,
                bonus_after_tax_percent=0,
            ),
            "⚖️ 50/50 Split (Trad + Roth)": ContributionStrategy(
                name="50/50 Split",
                description="Split between Traditional and Roth",
                regular_traditional_percent=0.25,
                regular_roth_percent=0.25,
                regular_after_tax_percent=0,
                bonus_traditional_percent=0.25,
                bonus_roth_percent=0.25,
                bonus_after_tax_percent=0,
            ),
            "🚀 Max Everything (incl. Mega Backdoor)": ContributionStrategy(
                name="Max Everything",
                description="Max 401k + Mega Backdoor Roth",
                regular_traditional_percent=0,
                regular_roth_percent=0.30,
                regular_after_tax_percent=0.25 if has_mega_backdoor else 0,
                bonus_traditional_percent=0,
                bonus_roth_percent=0.50,
                bonus_after_tax_percent=0.30 if has_mega_backdoor else 0,
            ),
            "📋 Match Only": ContributionStrategy(
                name="Match Only",
                description=f"Contribute just enough for full match ({match_up_to*100:.0f}%)",
                regular_traditional_percent=match_up_to,
                regular_roth_percent=0,
                regular_after_tax_percent=0,
                bonus_traditional_percent=0,
                bonus_roth_percent=0,
                bonus_after_tax_percent=0,
            ),
        }
        strategy = strategies[strategy_choice]

    st.divider()

    # === INPUT VALIDATION ===
    validation_errors = []

    # Validate salary
    if annual_salary < 30000:
        validation_errors.append("⚠️ Salary seems low - minimum $30,000 required for meaningful 401k analysis")
    elif annual_salary > 1000000:
        validation_errors.append("⚠️ Salary over $1M - contribution percentages may need adjustment")

    # Validate contribution percentages don't exceed reasonable limits
    total_regular = (strategy.regular_traditional_percent +
                    strategy.regular_roth_percent +
                    strategy.regular_after_tax_percent)
    total_bonus = (strategy.bonus_traditional_percent +
                   strategy.bonus_roth_percent +
                   strategy.bonus_after_tax_percent)

    if total_regular > 0.90:
        validation_errors.append(f"⚠️ Regular paycheck contributions ({total_regular*100:.0f}%) exceed 90% of gross - may not be sustainable")

    if total_bonus > 0.95:
        validation_errors.append(f"⚠️ Bonus contributions ({total_bonus*100:.0f}%) exceed 95% - consider keeping some take-home")

    # Validate age for catch-up
    if age >= 50 and age < 60:
        st.info("✅ You're eligible for **catch-up contributions** ($7,500 extra in employee deferrals)")
    elif age >= 60 and age <= 63:
        st.success("🎉 You're eligible for **SECURE 2.0 super catch-up** ($11,250 extra - ages 60-63 only!)")

    # Display validation warnings
    if validation_errors:
        for error in validation_errors:
            st.warning(error)

    # === RUN SIMULATION ===
    if st.button("📊 Calculate Annual 401k Plan", type="primary"):
        with st.spinner("Simulating year of paychecks..."):
            optimizer = ContributionOptimizer(
                annual_salary=annual_salary,
                pay_frequency=selected_freq,
                tax_config=tax_config,
                match_config=match_config,
                bonuses=bonuses,
                year=current_year,
                age=age,
            )

            result = optimizer.simulate_year(strategy)
            st.session_state.planning_401k_result = result
            st.success("✅ Simulation complete!")

    # === DISPLAY RESULTS ===
    if st.session_state.get('planning_401k_result'):
        result = st.session_state.planning_401k_result

        st.divider()
        st.markdown("### 📊 Annual Summary")

        # Key metrics
        c1, c2, c3, c4 = st.columns(4)

        c1.metric(
            "Traditional 401k",
            f"${result.total_traditional_401k:,.0f}",
            delta="Pre-tax"
        )
        c2.metric(
            "Roth 401k",
            f"${result.total_roth_401k:,.0f}",
            delta="After-tax, tax-free growth"
        )
        c3.metric(
            "Employer Match",
            f"${result.total_employer_match:,.0f}",
            delta="Free money! 💰"
        )
        c4.metric(
            "Mega Backdoor",
            f"${result.total_after_tax_401k:,.0f}",
            delta="After-tax → Roth"
        )

        # Total 401k
        st.markdown("### 🎯 Total 401k Contributions")

        c1, c2, c3 = st.columns(3)
        c1.metric("Total to 401k", f"${result.total_401k_contributions:,.0f}")
        c2.metric("Employee Limit Used", f"${result.employee_limit_used:,.0f} / ${limits['employee_max']:,}")
        c3.metric("415 Limit Used", f"${result.total_limit_used:,.0f} / ${limits['total_max']:,}")

        # Progress bars
        employee_pct = min(result.employee_limit_used / limits['employee_max'], 1.0)
        total_pct = min(result.total_limit_used / limits['total_max'], 1.0)

        st.progress(employee_pct, text=f"Employee Limit: {employee_pct*100:.1f}%")
        st.progress(total_pct, text=f"415 Limit: {total_pct*100:.1f}%")

        # Maxed status
        if result.maxed_employee_deferral:
            st.success("✅ Maxed out employee deferral limit!")
        else:
            remaining = limits['employee_max'] - result.employee_limit_used
            st.warning(f"⚠️ ${remaining:,.0f} remaining in employee deferral limit")

        if result.maxed_total_limit:
            st.success("✅ Maxed out total 415 limit! 🎉")
        elif has_mega_backdoor:
            remaining = limits['total_max'] - result.total_limit_used
            st.info(f"💡 ${remaining:,.0f} room for more mega backdoor contributions")

        # Warnings
        for warning in result.warnings:
            st.warning(warning)

        st.divider()

        # Tax summary
        st.markdown("### 💵 Tax & Take-Home Summary")

        total_gross = annual_salary + sum(b[1] for b in bonuses)

        c1, c2, c3 = st.columns(3)
        c1.metric("Total Gross Income", f"${total_gross:,.0f}")
        c2.metric("Total Taxes Withheld", f"${result.total_federal_tax + result.total_state_tax + result.total_fica:,.0f}")
        c3.metric("Total Net Take-Home", f"${result.total_net_pay:,.0f}")

        # Tax breakdown
        with st.expander("Tax Breakdown"):
            st.markdown(f"""
            | Category | Annual Amount |
            |----------|--------------|
            | Federal Income Tax | ${result.total_federal_tax:,.0f} |
            | State Income Tax | ${result.total_state_tax:,.0f} |
            | FICA (SS + Medicare) | ${result.total_fica:,.0f} |
            | **Total Taxes** | **${result.total_federal_tax + result.total_state_tax + result.total_fica:,.0f}** |
            """)

        st.divider()

        # === MONTHLY CONTRIBUTION TIMELINE ===
        st.markdown("### 📅 Monthly Contribution Timeline to EoY")
        st.caption("See how your 401k fills up over the year and when you hit saturation")

        # Create monthly aggregation
        paychecks = result.paychecks
        monthly_data = {}

        for i, p in enumerate(paychecks):
            # Estimate month based on paycheck index
            periods_per_month = len(paychecks) / 12
            month = min(12, int(i / periods_per_month) + 1)

            if month not in monthly_data:
                monthly_data[month] = {
                    "traditional": 0,
                    "roth": 0,
                    "after_tax": 0,
                    "match": 0,
                    "ytd_employee": 0,
                    "ytd_total": 0,
                }

            monthly_data[month]["traditional"] += p.traditional_401k
            monthly_data[month]["roth"] += p.roth_401k
            monthly_data[month]["after_tax"] += p.after_tax_401k
            monthly_data[month]["match"] += p.employer_match
            monthly_data[month]["ytd_employee"] = p.ytd_employee_deferral
            monthly_data[month]["ytd_total"] = p.ytd_total_401k

        # Create stacked bar chart for monthly contributions
        months = list(range(1, 13))
        month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

        fig_monthly = go.Figure()

        # Stack: Traditional, Roth, After-Tax, Match
        trad_vals = [monthly_data.get(m, {}).get("traditional", 0) for m in months]
        roth_vals = [monthly_data.get(m, {}).get("roth", 0) for m in months]
        after_vals = [monthly_data.get(m, {}).get("after_tax", 0) for m in months]
        match_vals = [monthly_data.get(m, {}).get("match", 0) for m in months]

        fig_monthly.add_trace(go.Bar(
            x=month_names, y=trad_vals,
            name='Traditional 401k',
            marker_color='rgb(59, 130, 246)',
        ))
        fig_monthly.add_trace(go.Bar(
            x=month_names, y=roth_vals,
            name='Roth 401k',
            marker_color='rgb(34, 197, 94)',
        ))
        if has_mega_backdoor:
            fig_monthly.add_trace(go.Bar(
                x=month_names, y=after_vals,
                name='After-Tax (Mega Backdoor)',
                marker_color='rgb(168, 85, 247)',
            ))
        fig_monthly.add_trace(go.Bar(
            x=month_names, y=match_vals,
            name='Employer Match',
            marker_color='rgb(251, 191, 36)',
        ))

        fig_monthly.update_layout(
            title='Monthly 401k Contributions (Stacked by Type)',
            xaxis_title='Month',
            yaxis_title='Contribution ($)',
            barmode='stack',
            hovermode='x unified',
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5)
        )
        st.plotly_chart(fig_monthly, width="stretch")

        # YTD Saturation Line Chart
        st.markdown("### 📈 401k Saturation Progress to End of Year")

        ytd_employee_by_month = [monthly_data.get(m, {}).get("ytd_employee", 0) for m in months]
        ytd_total_by_month = [monthly_data.get(m, {}).get("ytd_total", 0) for m in months]

        fig_saturation = go.Figure()

        # YTD Employee deferral
        fig_saturation.add_trace(go.Scatter(
            x=month_names, y=ytd_employee_by_month,
            mode='lines+markers',
            name='YTD Employee Deferral',
            line=dict(color='rgb(59, 130, 246)', width=3),
            fill='tozeroy',
            fillcolor='rgba(59, 130, 246, 0.1)',
        ))

        # YTD Total 401k
        fig_saturation.add_trace(go.Scatter(
            x=month_names, y=ytd_total_by_month,
            mode='lines+markers',
            name='YTD Total (incl. Match & Mega)',
            line=dict(color='rgb(34, 197, 94)', width=3),
        ))

        # Add limit lines with right-aligned annotations
        fig_saturation.add_hline(
            y=limits['employee_max'],
            line_dash="dash",
            line_color="orange",
        )
        fig_saturation.add_annotation(
            x=1.0, xref="paper", y=limits['employee_max'],
            text=f"Employee Limit (${limits['employee_max']:,})",
            showarrow=False, xanchor="left", font=dict(size=9, color="orange")
        )
        fig_saturation.add_hline(
            y=limits['total_max'],
            line_dash="dash",
            line_color="red",
        )
        fig_saturation.add_annotation(
            x=1.0, xref="paper", y=limits['total_max'],
            text=f"415 Limit (${limits['total_max']:,})",
            showarrow=False, xanchor="left", font=dict(size=9, color="red")
        )

        # Add match cap line if using dollar-based match
        if match_config.max_annual_match:
            fig_saturation.add_hline(
                y=match_config.max_annual_match,
                line_dash="dot",
                line_color="gold",
            )
            fig_saturation.add_annotation(
                x=1.0, xref="paper", y=match_config.max_annual_match,
                text=f"Match Cap (${match_config.max_annual_match:,})",
                showarrow=False, xanchor="left", font=dict(size=9, color="goldenrod")
            )

        fig_saturation.update_layout(
            title='YTD 401k Progress vs. Limits',
            xaxis_title='Month',
            yaxis_title='YTD Total ($)',
            hovermode='x unified',
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5)
        )
        st.plotly_chart(fig_saturation, width="stretch")

        # Find saturation months
        employee_saturated_month = None
        total_saturated_month = None

        for m in months:
            ytd_emp = monthly_data.get(m, {}).get("ytd_employee", 0)
            ytd_tot = monthly_data.get(m, {}).get("ytd_total", 0)
            if ytd_emp >= limits['employee_max'] * 0.99 and not employee_saturated_month:
                employee_saturated_month = month_names[m-1]
            if ytd_tot >= limits['total_max'] * 0.99 and not total_saturated_month:
                total_saturated_month = month_names[m-1]

        col_sat1, col_sat2 = st.columns(2)
        with col_sat1:
            if employee_saturated_month:
                st.success(f"✅ **Employee deferral maxed in {employee_saturated_month}**")
            else:
                st.warning(f"⚠️ Employee deferral NOT maxed by year end")
        with col_sat2:
            if total_saturated_month:
                st.success(f"✅ **Total 415 limit maxed in {total_saturated_month}**")
            elif has_mega_backdoor:
                st.info(f"💡 Room for more mega backdoor Roth")

        st.divider()

        # Paycheck breakdown chart (original)
        st.markdown("### 📈 401k Contributions by Paycheck")

        # Create chart data
        regular_paychecks = [p for p in paychecks if not p.is_bonus]
        bonus_paychecks = [p for p in paychecks if p.is_bonus]

        # YTD 401k progression
        ytd_totals = [p.ytd_total_401k for p in paychecks]
        paycheck_nums = list(range(1, len(paychecks) + 1))

        fig = go.Figure()

        fig.add_trace(go.Scatter(
            x=paycheck_nums,
            y=ytd_totals,
            mode='lines+markers',
            name='YTD 401k Total',
            line=dict(color='rgb(34, 197, 94)', width=3),
            fill='tozeroy',
            fillcolor='rgba(34, 197, 94, 0.2)',
        ))

        # Add employee limit line with right-aligned annotation
        fig.add_hline(
            y=limits['employee_max'],
            line_dash="dash",
            line_color="orange",
        )
        fig.add_annotation(
            x=1.0, xref="paper", y=limits['employee_max'],
            text=f"Employee Limit (${limits['employee_max']:,})",
            showarrow=False, xanchor="left", font=dict(size=9, color="orange")
        )

        # Add total limit line
        fig.add_hline(
            y=limits['total_max'],
            line_dash="dash",
            line_color="red",
        )
        fig.add_annotation(
            x=1.0, xref="paper", y=limits['total_max'],
            text=f"415 Limit (${limits['total_max']:,})",
            showarrow=False, xanchor="left", font=dict(size=9, color="red")
        )

        # Mark bonus paychecks with staggered annotations
        for i, bp in enumerate(bonus_paychecks):
            idx = paychecks.index(bp) + 1
            fig.add_vline(
                x=idx,
                line_dash="dot",
                line_color="blue",
            )
            # Stagger annotations vertically to avoid overlap
            y_pos = 0.95 - (i * 0.08) if i < 3 else 0.95
            fig.add_annotation(
                x=idx, y=y_pos, yref="paper",
                text="Bonus", showarrow=False, yanchor="bottom",
                font=dict(size=9, color="blue")
            )

        fig.update_layout(
            title='YTD 401k Contributions by Paycheck',
            xaxis_title='Paycheck Number',
            yaxis_title='YTD 401k Total ($)',
            hovermode='x unified',
        )

        st.plotly_chart(fig, width="stretch")

        # Per-paycheck breakdown
        st.markdown("### 📋 Paycheck Details")

        # Show typical regular paycheck
        if regular_paychecks:
            typical = regular_paychecks[len(regular_paychecks)//2]  # Middle paycheck

            st.markdown("#### Regular Paycheck (Typical)")
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Gross", f"${typical.gross_pay:,.0f}")
            c2.metric("401k Contributions", f"${typical.traditional_401k + typical.roth_401k + typical.after_tax_401k:,.0f}")
            c3.metric("Taxes", f"${typical.total_taxes:,.0f}")
            c4.metric("Net Pay", f"${typical.net_pay:,.0f}")

            with st.expander("Regular Paycheck Breakdown"):
                st.markdown(f"""
                **401k:**
                - Traditional: ${typical.traditional_401k:,.0f}
                - Roth: ${typical.roth_401k:,.0f}
                - After-Tax: ${typical.after_tax_401k:,.0f}
                - Employer Match: ${typical.employer_match:,.0f}

                **Taxes:**
                - OASDI: ${typical.oasdi_tax:,.0f}
                - Medicare: ${typical.medicare_tax:,.0f}
                - Federal: ${typical.federal_tax:,.0f}
                - State: ${typical.state_tax:,.0f}
                """)

        # Show bonus paycheck if exists
        if bonus_paychecks:
            bp = bonus_paychecks[0]

            st.markdown("#### Bonus Paycheck")
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Gross", f"${bp.gross_pay:,.0f}")
            c2.metric("401k Contributions", f"${bp.traditional_401k + bp.roth_401k + bp.after_tax_401k:,.0f}")
            c3.metric("Taxes", f"${bp.total_taxes:,.0f}")
            c4.metric("Net Pay", f"${bp.net_pay:,.0f}")

        # Full table
        with st.expander("📋 All Paychecks Table"):
            paycheck_data = []
            for i, p in enumerate(paychecks[:30]):  # Show first 30
                paycheck_data.append({
                    "#": i + 1,
                    "Type": "Bonus" if p.is_bonus else "Regular",
                    "Gross": f"${p.gross_pay:,.0f}",
                    "Trad": f"${p.traditional_401k:,.0f}",
                    "Roth": f"${p.roth_401k:,.0f}",
                    "After-Tax": f"${p.after_tax_401k:,.0f}",
                    "Match": f"${p.employer_match:,.0f}",
                    "Taxes": f"${p.total_taxes:,.0f}",
                    "Net": f"${p.net_pay:,.0f}",
                    "YTD 401k": f"${p.ytd_total_401k:,.0f}",
                })

            df = pd.DataFrame(paycheck_data)
            st.dataframe(df, width="stretch", hide_index=True)

        st.divider()

        # Action items - Provider-aware
        # Find 401k accounts to get provider
        provider_401k = None
        provider_display = "Your Provider"
        if hasattr(scenario, 'accounts'):
            for acc in scenario.accounts:
                if acc.account_type in (AccountType.TRADITIONAL_401K, AccountType.ROTH_401K):
                    if acc.provider:
                        try:
                            provider_401k = Provider(acc.provider)
                            config = get_provider_config(provider_401k)
                            if config:
                                provider_display = config.display_name
                        except (ValueError, KeyError):
                            pass
                    break  # Use first 401k account found

        st.markdown(f"### ✅ What to Set in {provider_display}")

        # Calculate percentages needed
        periods = {"BIWEEKLY": 26, "SEMIMONTHLY": 24, "MONTHLY": 12, "WEEKLY": 52}[selected_freq.value.upper()]
        per_paycheck = annual_salary / periods

        # Calculate optimal percentages to max out
        max_employee_pct = min(limits['employee_max'] / annual_salary * 100, 75)
        trad_dollar_per_pay = per_paycheck * strategy.regular_traditional_percent
        roth_dollar_per_pay = per_paycheck * strategy.regular_roth_percent
        after_dollar_per_pay = per_paycheck * strategy.regular_after_tax_percent if has_mega_backdoor else 0

        # Create clear settings table
        st.markdown(f"#### 📋 **Copy These Settings to {provider_display}:**")

        contribution_data = []
        if strategy.regular_traditional_percent > 0:
            contribution_data.append({
                "Contribution Type": "Traditional (Pre-Tax) 401k",
                "Percentage": f"**{strategy.regular_traditional_percent*100:.1f}%**",
                "Per Paycheck": f"${trad_dollar_per_pay:,.0f}",
                "Annual": f"${strategy.regular_traditional_percent * annual_salary:,.0f}",
            })
        if strategy.regular_roth_percent > 0:
            contribution_data.append({
                "Contribution Type": "Roth 401k",
                "Percentage": f"**{strategy.regular_roth_percent*100:.1f}%**",
                "Per Paycheck": f"${roth_dollar_per_pay:,.0f}",
                "Annual": f"${strategy.regular_roth_percent * annual_salary:,.0f}",
            })
        if strategy.regular_after_tax_percent > 0 and has_mega_backdoor:
            contribution_data.append({
                "Contribution Type": "After-Tax (Mega Backdoor)",
                "Percentage": f"**{strategy.regular_after_tax_percent*100:.1f}%**",
                "Per Paycheck": f"${after_dollar_per_pay:,.0f}",
                "Annual": f"${strategy.regular_after_tax_percent * annual_salary:,.0f}",
            })

        if contribution_data:
            contrib_df = pd.DataFrame(contribution_data)
            st.dataframe(contrib_df, width="stretch", hide_index=True)

            # Total row
            total_pct = strategy.regular_traditional_percent + strategy.regular_roth_percent + (strategy.regular_after_tax_percent if has_mega_backdoor else 0)
            total_per_pay = trad_dollar_per_pay + roth_dollar_per_pay + after_dollar_per_pay
            st.info(f"**Total Contribution Rate: {total_pct*100:.1f}%** = ${total_per_pay:,.0f}/paycheck = ${total_pct * annual_salary:,.0f}/year")

        # Provider-specific step-by-step instructions
        if provider_401k:
            instruction = get_provider_instruction(provider_401k, ActionType.CHANGE_CONTRIBUTION_RATE)
            if instruction:
                config = get_provider_config(provider_401k)
                with st.expander(f"📖 Step-by-Step: How to Change Contributions in {provider_display}", expanded=False):
                    st.markdown(format_instructions_markdown(instruction))
                    if config and config.login_url:
                        st.link_button(f"🔗 Open {provider_display}", config.login_url, type="primary")
        else:
            with st.expander("💡 Need help finding where to change contributions?", expanded=False):
                st.markdown("""
                **To set a provider for step-by-step instructions:**

                1. Go to **Scenario Settings** (sidebar)
                2. Find your 401k account and click edit
                3. Select your provider from the dropdown
                4. Save and return here for tailored instructions!

                **Common locations by provider:**
                - **Fidelity NetBenefits:** Contributions → Change Contribution Amount
                - **Vanguard:** Manage my money → Contribution amount
                - **Empower:** My Account → Contributions
                - **Schwab:** Retirement → Manage Contributions
                """)

        # Bonus settings if applicable
        if bonuses and (strategy.bonus_traditional_percent > 0 or strategy.bonus_roth_percent > 0 or strategy.bonus_after_tax_percent > 0):
            st.markdown("#### 🎁 **Bonus Paycheck Settings:**")
            bonus_data = []
            if strategy.bonus_traditional_percent > 0:
                bonus_data.append({"Type": "Traditional", "Percentage": f"**{strategy.bonus_traditional_percent*100:.0f}%**"})
            if strategy.bonus_roth_percent > 0:
                bonus_data.append({"Type": "Roth", "Percentage": f"**{strategy.bonus_roth_percent*100:.0f}%**"})
            if strategy.bonus_after_tax_percent > 0 and has_mega_backdoor:
                bonus_data.append({"Type": "After-Tax", "Percentage": f"**{strategy.bonus_after_tax_percent*100:.0f}%**"})
            if bonus_data:
                st.dataframe(pd.DataFrame(bonus_data), width="stretch", hide_index=True)

        # Match requirements reminder
        st.markdown("#### 💰 **To Get Full Employer Match:**")
        if "Dollar Cap" in match_type:
            contribution_needed_pct = (match_config.max_annual_match / match_percent / annual_salary * 100) if annual_salary > 0 and match_percent > 0 else 0
            st.success(f"""
            Your employer matches **{match_percent*100:.0f}%** up to **${match_config.max_annual_match / match_percent:,.0f}**

            ✅ **Minimum to contribute:** {contribution_needed_pct:.1f}% of salary = **${match_config.max_annual_match / match_percent:,.0f}/year**
            ✅ **Max match you'll receive:** **${match_config.max_annual_match:,.0f}**
            """)
        else:
            st.success(f"""
            Your employer matches **{match_percent*100:.0f}%** of your contributions up to **{match_up_to*100:.0f}%** of salary

            ✅ **Minimum to contribute:** {match_up_to*100:.0f}% = **${annual_salary * match_up_to:,.0f}/year**
            ✅ **Max match you'll receive:** **${max_match:,.0f}**
            """)

        # Warnings
        warnings_list = []
        if not has_true_up and match_percent > 0:
            warnings_list.append("⚠️ **No true-up:** Spread contributions evenly throughout the year to not miss match if you max out early")
        if result.warnings:
            warnings_list.extend([f"⚠️ {w}" for w in result.warnings])

        for warning in warnings_list:
            st.warning(warning)

        # Summary box
        st.success(f"""
        🎯 **Your 401k Plan for {current_year}**

        - **Total 401k Saved:** ${result.total_401k_contributions:,.0f}
        - **Free Match:** ${result.total_employer_match:,.0f}
        - **Tax Savings (Traditional):** ~${result.total_traditional_401k * 0.22:,.0f} (at 22% bracket)
        - **Take-Home After 401k:** ${result.total_net_pay:,.0f}

        {"✅ Maxed out!" if result.maxed_employee_deferral else f"⚠️ ${limits['employee_max'] - result.employee_limit_used:,.0f} left to max"}
        """)

    return {"status": "rendered"}


def render_roth_conversion_ladder(scenario, simulation_result=None) -> dict:
    """Render Roth Conversion Ladder tool with 5-year seasoning visualization.

    The Roth Conversion Ladder is a strategy for early retirees (FIRE community)
    to access retirement funds before age 59.5 without the 10% early withdrawal penalty.

    Args:
        scenario: The retirement scenario
        simulation_result: Optional Monte Carlo simulation result (not currently used)
    """
    st.subheader("🪜 Roth Conversion Ladder")
    st.caption("Build a ladder for penalty-free early retirement fund access")

    # Educational introduction
    with st.expander("📚 What is a Roth Conversion Ladder?", expanded=False):
        st.markdown("""
        ### The Roth Conversion Ladder Strategy

        **The Problem:**
        If you retire early (before 59.5), accessing your 401k/IRA means paying a **10% penalty**
        on top of income taxes. This can destroy early retirement plans.

        **The Solution - The Roth Conversion Ladder:**

        | Year | Action | Result |
        |------|--------|--------|
        | Year 1 | Convert $60k from Traditional to Roth | Pay tax, start 5-year clock |
        | Year 2 | Convert another $60k | Second rung starts seasoning |
        | Year 3 | Convert another $60k | Third rung... |
        | Year 4 | Convert another $60k | Fourth rung... |
        | Year 5 | Convert another $60k | Fifth rung... |
        | **Year 6** | **Withdraw Year 1's $60k PENALTY-FREE!** | First rung is seasoned ✅ |
        | Year 7 | Withdraw Year 2's $60k | Second rung available ✅ |
        | ... | ... | Continue forever! |

        **Key Rules:**
        - ✅ Converted PRINCIPAL can be withdrawn tax-free after 5 years
        - ✅ Each conversion is a separate "rung" with its own 5-year clock
        - ⚠️ Converted EARNINGS need age 59.5 AND Roth to be 5 years old
        - ⚠️ Original Roth CONTRIBUTIONS are always penalty-free (different from conversions!)

        **Who should use this?**
        - Early retirees (FIRE community)
        - Anyone retiring before 59.5 with significant pre-tax savings
        - Those wanting to minimize RMDs and optimize taxes
        """)

    st.divider()

    # Show simulation status
    if simulation_result:
        success_rate, _ = get_success_rate(simulation_result)
        st.success(f"✅ **Using Monte Carlo results** ({simulation_result.num_simulations:,} scenarios, {success_rate*100:.1f}% success)")
    else:
        st.warning("⚠️ **Projections use deterministic estimates** - Run Monte Carlo simulation for probabilistic results")

    # Get projected Traditional balance at retirement using simulation if available
    current_age = scenario.primary.current_age
    years_to_retirement = scenario.primary.retirement_age - current_age

    # Use simulation-aware projection for Traditional balance
    # Note: project_portfolio_at_retirement projects TOTAL portfolio
    # We need to estimate Traditional portion specifically
    if simulation_result and years_to_retirement > 0:
        # Use simulation for total, then estimate Traditional portion
        total_proj = project_portfolio_at_retirement(scenario, simulation_result)
        # Estimate Traditional as proportion of current
        trad_proportion = scenario.pretax_balance / scenario.total_balance if scenario.total_balance > 0 else 0.5
        projected_trad_at_retire = total_proj.value * trad_proportion
        projection_method = "simulation"

        # Show confidence interval
        if total_proj.has_uncertainty_bounds:
            proj_p5 = total_proj.value_p5 * trad_proportion
            proj_p95 = total_proj.value_p95 * trad_proportion
            st.caption(f"📊 Traditional at retirement: ${projected_trad_at_retire:,.0f} (5th %ile: ${proj_p5:,.0f}, 95th %ile: ${proj_p95:,.0f})")
    elif years_to_retirement > 0:
        # Fallback: Simple projection using helper function
        annual_pretax_contribution = sum(
            a.annual_contribution for a in scenario.accounts if a.is_pretax
        )
        projected_trad_at_retire = calculate_portfolio_projection(
            initial_balance=scenario.pretax_balance,
            annual_contribution=annual_pretax_contribution,
            years=years_to_retirement,
            expected_return=scenario.expected_return,
        )
        projection_method = "deterministic"
    else:
        projected_trad_at_retire = scenario.pretax_balance
        projection_method = "current"

    # IRMAA cutoff age
    irmaa_cutoff_age = MEDICARE_AGE - IRMAA_LOOKBACK_YEARS  # 63

    # Configuration
    st.markdown("### ⚙️ Configure Your Ladder")

    # Auto-populated defaults from scenario
    projection_label = "median estimate" if projection_method == "simulation" else "projected estimate"
    st.info(f"""
    📋 **Auto-populated from your scenario:**
    - Retirement Age: **{scenario.primary.retirement_age}**
    - Current Traditional Balance: **${scenario.pretax_balance:,.0f}**
    - Projected Traditional at Retirement: **${projected_trad_at_retire:,.0f}** ({projection_label})
    - Annual Expenses: **${scenario.annual_expenses:,.0f}**
    """)

    c1, c2 = st.columns(2)

    with c1:
        retirement_age = st.number_input(
            "Planned Retirement Age",
            min_value=40,
            max_value=70,
            value=scenario.primary.retirement_age,
            help="Auto-populated from your scenario. When do you plan to retire?",
            key="roth_ladder_retire_age"
        )

        traditional_balance = st.number_input(
            "Traditional/Pre-Tax Balance $",
            min_value=0,
            max_value=10_000_000,
            value=int(scenario.pretax_balance),
            step=10000,
            help="Current 401k + Traditional IRA balance",
            key="roth_ladder_trad_balance"
        )

        roth_balance = st.number_input(
            "Current Roth Balance $",
            min_value=0,
            max_value=5_000_000,
            value=int(scenario.roth_balance),
            step=5000,
            help="Current Roth IRA/401k balance (contributions are always accessible)",
            key="roth_ladder_roth_balance"
        )

    with c2:
        # Show projected balance at retirement
        st.markdown("**📈 Projected at Retirement:**")
        st.markdown(f"Median Traditional Balance: **${projected_trad_at_retire:,.0f}**")
        st.caption(f"Based on {scenario.expected_return*100:.0f}% return, {years_to_retirement} years")

        use_projected = st.checkbox(
            "Use projected balance for calculations",
            value=True,
            help="Use the projected Traditional balance at retirement age (recommended)",
            key="roth_ladder_use_projected"
        )

        other_income = st.number_input(
            "Other Retirement Income $/year",
            min_value=0,
            max_value=200_000,
            value=0,
            step=5000,
            help="Pension, rental income, part-time work (NOT Social Security)",
            key="roth_ladder_other_income"
        )

    # IRMAA-aware and conversion window options
    st.markdown("### 🏥 IRMAA & Conversion Window")

    # Show IRMAA thresholds upfront
    is_married = scenario.spouse is not None
    irmaa_threshold = IRMAA_THRESHOLDS_MFJ[0][0] if is_married else IRMAA_THRESHOLDS_SINGLE[0][0]

    st.info(f"""
    **IRMAA Thresholds ({'Married Filing Jointly' if is_married else 'Single'}):**
    - First threshold: **${irmaa_threshold:,}** MAGI
    - Income above this at ages 63-64 triggers Medicare surcharges at 65+
    - IRMAA looks back **{IRMAA_LOOKBACK_YEARS} years** (income at 63 affects Medicare at 65)
    """)

    c1, c2 = st.columns(2)

    with c1:
        irmaa_aware = st.checkbox(
            f"Enforce IRMAA Cutoff (stop conversions at age {irmaa_cutoff_age})",
            value=False,  # Default to OFF - let user decide, but show analysis either way
            help=f"""
            When ON: Conversions automatically stop at age {irmaa_cutoff_age}.
            When OFF: Conversions continue, but IRMAA impact is still analyzed and warnings shown.
            """,
            key="roth_ladder_irmaa_aware"
        )

        if irmaa_aware:
            st.success(f"✅ Conversions will stop at age {irmaa_cutoff_age}")
        else:
            st.caption(f"ℹ️ IRMAA analysis will still be shown in results")

    with c2:
        # Calculate default window based on retirement age and IRMAA cutoff
        default_end_age = min(59, irmaa_cutoff_age) if irmaa_aware else 59
        default_window = max(1, default_end_age - retirement_age + 1)

        conversion_window = st.number_input(
            "Conversion Window (years)",
            min_value=1,
            max_value=30,
            value=max(1, min(default_window, 15)),
            help="How many years to spread conversions. Longer window = smaller conversions = may avoid IRMAA",
            key="roth_ladder_conv_window"
        )

    # Auto-calculate annual conversion amount
    st.markdown("### 💰 Annual Conversion Amount")

    auto_calculate = st.checkbox(
        "Auto-calculate annual conversion amount",
        value=True,
        help="Automatically calculate optimal annual conversion to empty Traditional over the conversion window",
        key="roth_ladder_auto_calc"
    )

    if auto_calculate:
        # Calculate auto amount
        trad_for_calc = projected_trad_at_retire if use_projected else traditional_balance
        avg_growth = (1 + scenario.expected_return) ** (conversion_window / 2)
        estimated_total = trad_for_calc * avg_growth
        auto_conversion = estimated_total / conversion_window if conversion_window > 0 else trad_for_calc

        # Preview IRMAA impact
        preview_magi = auto_conversion + other_income
        preview_gap = irmaa_threshold - preview_magi

        if preview_gap >= 0:
            irmaa_status = f"✅ ${preview_gap:,.0f} under IRMAA threshold"
            irmaa_color = "green"
        else:
            irmaa_status = f"⚠️ ${-preview_gap:,.0f} OVER IRMAA threshold"
            irmaa_color = "orange"

        st.info(f"""
        📊 **Auto-calculated conversion amount:** **${auto_conversion:,.0f}/year**

        Based on:
        - Traditional balance: ${trad_for_calc:,.0f} {'(projected at retirement)' if use_projected else '(current)'}
        - Window: {conversion_window} years
        - Growth during window: ~{avg_growth:.2f}x

        **IRMAA Preview:** {irmaa_status}
        - Your MAGI during conversions: ${preview_magi:,.0f}
        - IRMAA threshold: ${irmaa_threshold:,.0f}
        """)

        # If over IRMAA, suggest extended window
        if preview_gap < 0:
            safe_conversion = max(0, irmaa_threshold - other_income - 5000)  # $5k buffer
            if safe_conversion > 0:
                suggested_window = int(estimated_total / safe_conversion) + 1
                st.warning(f"""
                💡 **IRMAA-Safe Alternative:** Convert ${safe_conversion:,.0f}/year over {suggested_window} years instead.
                This keeps you under the ${irmaa_threshold:,} threshold.
                """)

        target_conversion = int(auto_conversion)
    else:
        target_conversion = st.number_input(
            "Annual Conversion Amount $",
            min_value=10000,
            max_value=500000,
            value=int(scenario.annual_expenses),
            step=5000,
            help="How much to convert each year (typically = annual expenses)",
            key="roth_ladder_manual_conv"
        )

        # Preview IRMAA impact for manual entry too
        preview_magi = target_conversion + other_income
        preview_gap = irmaa_threshold - preview_magi
        if preview_gap >= 0:
            st.caption(f"✅ ${preview_gap:,.0f} under IRMAA threshold (${irmaa_threshold:,})")
        else:
            st.warning(f"⚠️ ${-preview_gap:,.0f} OVER IRMAA threshold (${irmaa_threshold:,})")

    # Current age display
    years_to_retirement = retirement_age - current_age
    age_59_5 = 59

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Current Age", current_age)
    c2.metric("Years to Retirement", years_to_retirement if years_to_retirement > 0 else "Retired!")
    c3.metric("Years to 59.5", max(0, age_59_5 - current_age))
    c4.metric("IRMAA Cutoff Age", irmaa_cutoff_age)

    st.divider()

    # Run analysis
    if st.button("🪜 Build My Ladder", type="primary"):
        with st.spinner("Building your Roth Conversion Ladder..."):
            result = calculate_roth_conversion_ladder(
                current_age=current_age,
                retirement_age=retirement_age,
                traditional_balance=traditional_balance,
                roth_balance=roth_balance,
                annual_expenses=scenario.annual_expenses,
                target_annual_conversion=target_conversion if not auto_calculate else None,
                filing_status="married_filing_jointly" if scenario.spouse else "single",
                other_income=other_income,
                expected_return=scenario.expected_return,
                # Enhanced parameters
                traditional_balance_at_retirement=projected_trad_at_retire if use_projected else None,
                irmaa_aware=irmaa_aware,
                conversion_window_years=conversion_window,
                auto_calculate_amount=auto_calculate,
            )
            st.session_state.roth_ladder_result = result
            st.success("✅ Ladder built!")

    # Display results
    if st.session_state.get('roth_ladder_result'):
        result = st.session_state.roth_ladder_result

        st.divider()

        # === HOW IT WORKS ===
        st.markdown("### 📖 How Your Ladder Works")
        for step in result.how_it_works:
            st.markdown(step)

        st.divider()

        # === KEY METRICS ===
        st.markdown("### 📊 Your Ladder Summary")

        c1, c2, c3, c4 = st.columns(4)
        c1.metric(
            "Total Conversions",
            f"${result.total_conversions:,.0f}",
            help="Total amount you'll convert from Traditional to Roth"
        )
        c2.metric(
            "Total Tax Paid",
            f"${result.total_tax_paid:,.0f}",
            help="Estimated tax on conversions"
        )
        c3.metric(
            "Avg Tax Rate",
            f"{result.avg_tax_rate*100:.1f}%",
            help="Average tax rate on conversions"
        )
        c4.metric(
            "Years of Conversions",
            result.years_of_conversions,
            help="Number of rungs in your ladder"
        )

        # Gap years warning
        if result.gap_years > 0:
            st.warning(f"""
            ⚠️ **Gap Period: {result.gap_years} years**

            You'll retire at age {retirement_age}, but your first ladder rung won't be available until
            age {retirement_age + ROTH_CONVERSION_SEASONING_YEARS} (5 years after first conversion).

            **You need ${result.gap_years * scenario.annual_expenses:,.0f}** to cover this gap from:
            - Taxable brokerage accounts
            - Original Roth CONTRIBUTIONS (not conversions)
            - SEPP/72(t) distributions
            - Part-time work
            """)
        else:
            st.success("✅ No gap period - you're starting conversions early enough!")

        st.divider()

        # === 5-YEAR PIPELINE VISUALIZATION ===
        st.markdown("### 🔄 5-Year Seasoning Pipeline")
        st.caption("Each conversion takes 5 years to 'season' before penalty-free withdrawal")

        if result.pipeline_data:
            # Create Gantt-style chart
            fig = go.Figure()

            # Color scale based on status
            for i, rung in enumerate(result.pipeline_data):
                # Calculate color based on progress
                duration = rung['end_year'] - rung['start_year']
                color = f"rgb({50 + i*20}, {150 + i*10}, {80 + i*15})"

                fig.add_trace(go.Bar(
                    x=[duration],
                    y=[rung['label']],
                    orientation='h',
                    base=[rung['start_year']],
                    marker=dict(color=color),
                    name=rung['label'],
                    text=f"${rung['amount']:,.0f}",
                    textposition='inside',
                    hovertemplate=(
                        f"<b>{rung['label']}</b><br>"
                        f"Convert: {rung['start_year']} (age {rung['start_age']})<br>"
                        f"Available: {rung['end_year']} (age {rung['end_age']})<br>"
                        f"Amount: ${rung['amount']:,.0f}<extra></extra>"
                    ),
                ))

            # Add current year line with annotation at top
            from datetime import date
            current_year = date.today().year

            fig.add_vline(
                x=current_year,
                line_dash="solid",
                line_color="red",
                line_width=2,
            )
            fig.add_annotation(
                x=current_year, y=1.0, yref="paper",
                text="Today", showarrow=False, yanchor="bottom",
                font=dict(size=10, color="red")
            )

            # Add 59.5 line if relevant
            year_59_5 = current_year + (age_59_5 - current_age)
            if year_59_5 <= max(r['end_year'] for r in result.pipeline_data) + 2:
                fig.add_vline(
                    x=year_59_5,
                    line_dash="dash",
                    line_color="green",
                )
                fig.add_annotation(
                    x=year_59_5, y=0.92, yref="paper",
                    text="Age 59½", showarrow=False, yanchor="bottom",
                    font=dict(size=10, color="green")
                )

            fig.update_layout(
                title="Conversion Ladder Timeline (5-Year Seasoning)",
                xaxis_title="Year",
                yaxis_title="Conversion Rung",
                showlegend=False,
                height=max(300, len(result.pipeline_data) * 50),
                xaxis=dict(
                    tickmode='linear',
                    tick0=current_year,
                    dtick=1,
                ),
            )

            st.plotly_chart(fig, width="stretch")

            # Legend
            st.caption("""
            📊 **Reading the chart:**
            - Each bar represents one conversion (one "rung" of the ladder)
            - Bar length = 5 years (seasoning period)
            - Bar start = year of conversion
            - Bar end = year conversion becomes penalty-free
            """)

        st.divider()

        # === YEAR-BY-YEAR TABLE ===
        st.markdown("### 📋 Year-by-Year Ladder Plan")

        # Create summary table
        table_data = []
        for year_summary in result.yearly_summary:
            # Only show years with activity or in the ladder period
            if (year_summary.age >= retirement_age - 2 and
                year_summary.age <= max(result.target_age_59_5, retirement_age + ROTH_CONVERSION_SEASONING_YEARS + 3)):

                row = {
                    "Age": year_summary.age,
                    "Year": year_summary.year,
                    "Convert": f"${year_summary.conversion_amount:,.0f}" if year_summary.conversion_amount > 0 else "-",
                    "Tax": f"${year_summary.tax_on_conversion:,.0f}" if year_summary.tax_on_conversion > 0 else "-",
                    "Newly Available": f"${year_summary.newly_available_amount:,.0f}" if year_summary.newly_available_amount > 0 else "-",
                    "Total Available": f"${year_summary.total_available_for_withdrawal:,.0f}",
                    "In Pipeline": year_summary.rungs_in_pipeline,
                    "Ready": year_summary.rungs_available,
                    "Traditional": f"${year_summary.traditional_balance:,.0f}",
                    "Roth": f"${year_summary.roth_balance:,.0f}",
                }
                table_data.append(row)

        if table_data:
            df = pd.DataFrame(table_data)
            st.dataframe(df, width="stretch", hide_index=True)

        st.divider()

        # === INDIVIDUAL RUNGS ===
        st.markdown("### 🪜 Your Ladder Rungs")

        if result.rungs:
            for i, rung in enumerate(result.rungs[:10]):  # Show first 10 rungs
                status = "✅ Available" if rung.available_for_withdrawal else f"⏳ {rung.years_until_available} years to go"
                with st.expander(f"Rung {i+1}: ${rung.conversion_amount:,.0f} @ Age {rung.conversion_age} ({status})"):
                    c1, c2, c3 = st.columns(3)
                    c1.metric("Conversion Year", rung.conversion_year)
                    c2.metric("Available Year", rung.seasoning_complete_year)
                    c3.metric("Tax Paid", f"${rung.tax_paid:,.0f}")

                    st.caption(f"Tax rate on this conversion: {rung.tax_rate*100:.1f}%")

                    if rung.available_for_withdrawal:
                        st.success("✅ This rung is SEASONED - withdraw penalty-free!")
                    else:
                        st.info(f"⏳ Becomes available at age {rung.seasoning_complete_age} ({rung.years_until_available} years)")

        st.divider()

        # === WHY USE LADDER ===
        st.markdown("### 💡 Why Use a Roth Conversion Ladder?")
        for reason in result.why_use_ladder:
            st.markdown(reason)

        st.divider()

        # === WHEN TO START ===
        st.markdown("### 📅 When to Start Your Ladder")
        for timing in result.when_to_start:
            st.markdown(timing)

        st.divider()

        # === RECOMMENDATIONS ===
        st.markdown("### ✅ Recommendations")
        for rec in result.recommendations:
            st.info(rec)

        # === WARNINGS ===
        if result.warnings:
            st.markdown("### ⚠️ Warnings")
            for warning in result.warnings:
                st.warning(warning)

        st.divider()

        # === BALANCE PROJECTION ===
        st.markdown("### 📈 Account Balance Projections")

        years = [s.year for s in result.yearly_summary
                 if retirement_age - 2 <= s.age <= age_59_5 + 10]
        trad_balances = [s.traditional_balance for s in result.yearly_summary
                        if retirement_age - 2 <= s.age <= age_59_5 + 10]
        roth_balances = [s.roth_balance for s in result.yearly_summary
                        if retirement_age - 2 <= s.age <= age_59_5 + 10]
        available = [s.total_available_for_withdrawal for s in result.yearly_summary
                    if retirement_age - 2 <= s.age <= age_59_5 + 10]

        fig2 = go.Figure()

        fig2.add_trace(go.Scatter(
            x=years,
            y=trad_balances,
            name='Traditional (Pre-Tax)',
            mode='lines',
            line=dict(color='rgb(239, 68, 68)', width=2),
            fill='tozeroy',
            fillcolor='rgba(239, 68, 68, 0.1)',
        ))

        fig2.add_trace(go.Scatter(
            x=years,
            y=roth_balances,
            name='Roth (Tax-Free)',
            mode='lines',
            line=dict(color='rgb(34, 197, 94)', width=2),
            fill='tozeroy',
            fillcolor='rgba(34, 197, 94, 0.1)',
        ))

        fig2.add_trace(go.Scatter(
            x=years,
            y=available,
            name='Penalty-Free Available',
            mode='lines+markers',
            line=dict(color='rgb(59, 130, 246)', width=3, dash='dot'),
        ))

        fig2.update_layout(
            title="Account Balances Over Time",
            xaxis_title="Year",
            yaxis_title="Balance ($)",
            hovermode='x unified',
        )

        st.plotly_chart(fig2, width="stretch")

        # === ACTION PLAN ===
        st.divider()
        st.markdown("### 🎯 Your Action Plan")

        action_items = []

        if years_to_retirement > 0:
            action_items.append(f"🕐 **{years_to_retirement} years until retirement** - Continue maximizing pre-tax contributions")

        if result.gap_years > 0:
            gap_funding = result.gap_years * scenario.annual_expenses
            action_items.append(f"💰 **Build {result.gap_years}-year bridge** - Need ${gap_funding:,.0f} in accessible funds")
            action_items.append("📊 **Accessible options**: Taxable brokerage, Roth contributions, SEPP/72(t)")

        action_items.append(f"🪜 **Start conversions at retirement** (age {retirement_age})")
        action_items.append(f"📅 **First penalty-free withdrawal** at age {retirement_age + ROTH_CONVERSION_SEASONING_YEARS}")

        if result.avg_tax_rate > 0.22:
            action_items.append("⚠️ **Consider smaller conversions** to stay in lower tax brackets")
        else:
            action_items.append("✅ **Conversion tax rate looks good** - staying in lower brackets")

        if traditional_balance > 1_000_000:
            action_items.append("📈 **Large Traditional balance** - Ladder will significantly reduce future RMDs!")

        for item in action_items:
            st.markdown(f"- {item}")

        # Summary box
        st.success(f"""
        🪜 **Roth Conversion Ladder Summary**

        - Convert **${result.target_annual_conversion:,.0f}/year** starting at age **{retirement_age}**
        - Pay **${result.total_tax_paid:,.0f}** total in conversion taxes ({result.avg_tax_rate*100:.1f}% avg rate)
        - First penalty-free access at age **{retirement_age + ROTH_CONVERSION_SEASONING_YEARS}**
        - Total ladder value: **${result.total_conversions:,.0f}**

        {"⚠️ You have a " + str(result.gap_years) + "-year gap to bridge!" if result.gap_years > 0 else "✅ No gap period!"}
        """)

    return {"status": "rendered"}


# NEW FEATURE UI COMPONENTS (10 New Tools)

def render_rmd_planning(scenario) -> dict:
    """Render RMD planning and visualization."""
    st.subheader("📊 RMD Planning & Visualization")
    st.caption("Plan for Required Minimum Distributions starting at 73/75")

    current_age = scenario.primary.current_age
    birth_year = 2024 - current_age  # Approximate

    # Get RMD start age
    rmd_start = get_rmd_start_age(birth_year)

    st.info(f"""
    **Your RMD Start Age: {rmd_start}**

    Based on SECURE 2.0:
    - Born 1951-1959: RMDs start at 73
    - Born 1960+: RMDs start at 75

    **Why RMDs matter:**
    - Forced withdrawals from pre-tax accounts (401k, Traditional IRA)
    - Count as taxable income
    - Can trigger IRMAA Medicare surcharges
    - Can push Social Security into higher taxation
    """)

    st.divider()

    c1, c2 = st.columns(2)
    with c1:
        pretax_balance = st.number_input(
            "Pre-Tax Balance (401k + IRA) $",
            min_value=0,
            max_value=10_000_000,
            value=int(scenario.pretax_balance),
            step=10000,
            key="rmd_pretax_balance"
        )
    with c2:
        other_income = st.number_input(
            "Other Annual Income (SS, pension, etc.) $",
            min_value=0,
            max_value=500_000,
            value=30000,
            step=5000,
            key="rmd_other_income"
        )

    if st.button("📊 Analyze RMD Projections", type="primary"):
        with st.spinner("Analyzing RMDs..."):
            result = analyze_rmd_projections(
                current_age=current_age,
                birth_year=birth_year,
                pretax_balance=pretax_balance,
                expected_return=scenario.expected_return,
                filing_status="married_filing_jointly" if scenario.spouse else "single",
                other_income=other_income,
                life_expectancy=scenario.primary.life_expectancy,
            )
            st.session_state.rmd_result = result

    if st.session_state.get('rmd_result'):
        result = st.session_state.rmd_result

        st.markdown("### 📈 Key Metrics")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("RMD Start Age", result.rmd_start_age)
        c2.metric("Years Until RMDs", result.years_until_rmd)
        c3.metric("Peak RMD", f"${result.peak_rmd_amount:,.0f}", delta=f"Age {result.peak_rmd_age}")
        c4.metric("Total RMDs", f"${result.total_rmds:,.0f}")

        # Warnings and recommendations
        for warning in result.warnings:
            st.warning(warning)
        for rec in result.recommendations:
            st.info(rec)

        # RMD Chart
        st.markdown("### 📊 RMD Projection Over Time")
        ages = [p.age for p in result.projections]
        rmds = [p.rmd_amount for p in result.projections]
        balances = [p.pretax_balance for p in result.projections]

        fig = go.Figure()
        fig.add_trace(go.Bar(x=ages, y=rmds, name="Annual RMD", marker_color="rgb(239, 68, 68)"))
        fig.add_trace(go.Scatter(x=ages, y=balances, name="Pre-Tax Balance",
                                  mode="lines", yaxis="y2", line=dict(color="rgb(59, 130, 246)")))
        fig.update_layout(
            title="RMD vs Pre-Tax Balance Over Time",
            xaxis_title="Age",
            yaxis=dict(title="Annual RMD ($)"),
            yaxis2=dict(title="Balance ($)", overlaying="y", side="right"),
        )
        st.plotly_chart(fig, width="stretch")

        # Table
        st.markdown("### 📋 Year-by-Year Projections")
        df = pd.DataFrame([{
            "Age": p.age, "Balance": f"${p.pretax_balance:,.0f}",
            "RMD": f"${p.rmd_amount:,.0f}", "RMD %": f"{p.rmd_percentage:.1f}%",
            "Tax Est.": f"${p.tax_estimate:,.0f}", "IRMAA": "⚠️" if p.irmaa_impact else "✅",
            "Bracket": p.tax_bracket
        } for p in result.projections[:15]])
        st.dataframe(df, width="stretch", hide_index=True)

    return {"status": "rendered"}


def render_tax_bracket_optimizer(scenario) -> dict:
    """Render tax bracket optimization analysis."""
    st.subheader("💵 Tax Bracket Optimizer")
    st.caption("Find opportunities to fill lower tax brackets with Roth conversions")

    st.markdown("""
    **Tax bracket optimization** means strategically withdrawing or converting money
    to "fill up" lower tax brackets before they expire at higher income levels.

    Key opportunities:
    - **Early retirement** before SS: Low income years = great for Roth conversions
    - **12% bracket** is a sweet spot for many retirees
    - **Avoid the 22%+ jump** if possible
    """)

    st.divider()

    # Run analysis
    if st.button("📊 Analyze Tax Brackets", type="primary"):
        result = analyze_tax_brackets(
            current_age=scenario.primary.current_age,
            retirement_age=scenario.primary.retirement_age,
            life_expectancy=scenario.primary.life_expectancy,
            pretax_balance=scenario.pretax_balance,
            annual_withdrawal=scenario.annual_expenses * 0.7,  # Assume 70% from portfolio
            ss_benefit_monthly=scenario.primary.estimated_ss_benefit or 2500,
            ss_claiming_age=scenario.primary.ss_claiming_age,
            other_income=0,
            filing_status="married_filing_jointly" if scenario.spouse else "single",
            expected_return=scenario.expected_return,
        )
        st.session_state.tax_bracket_result = result

    if st.session_state.get('tax_bracket_result'):
        result = st.session_state.tax_bracket_result

        st.markdown("### 📊 Summary")
        c1, c2 = st.columns(2)
        c1.metric("Lifetime Tax Estimate", f"${result.total_lifetime_tax:,.0f}")
        c2.metric("Avg Effective Rate", f"{result.avg_effective_rate*100:.1f}%")

        # Recommendations
        st.markdown("### 💡 Recommendations")
        for rec in result.recommendations:
            st.info(rec)

        # Chart
        st.markdown("### 📈 Marginal Bracket by Age")
        ages = [p.age for p in result.yearly_projections]
        brackets = [p.marginal_bracket for p in result.yearly_projections]
        room = [p.room_in_bracket for p in result.yearly_projections]

        fig = go.Figure()
        bracket_colors = {"10%": "green", "12%": "lightgreen", "22%": "yellow", "24%": "orange", "32%": "red"}
        colors = [bracket_colors.get(b, "gray") for b in brackets]
        fig.add_trace(go.Bar(x=ages, y=room, name="Room in Bracket", marker_color=colors))
        fig.update_layout(title="Room in Current Bracket by Age", xaxis_title="Age", yaxis_title="Room ($)")
        st.plotly_chart(fig, width="stretch")

        # Bracket filling opportunities
        if result.bracket_filling_opportunities:
            st.markdown("### 🎯 Best Roth Conversion Opportunities")
            for age, bracket, room in result.bracket_filling_opportunities[:5]:
                st.success(f"Age {age}: ${room:,.0f} room in {bracket} bracket")

    return {"status": "rendered"}


def render_bucket_strategy(scenario, simulation_result=None) -> dict:
    """Render bucket strategy analysis.

    Args:
        scenario: The retirement scenario
        simulation_result: Optional Monte Carlo simulation result (not currently used but kept for API consistency)
    """
    st.subheader("🪣 Bucket Strategy")
    st.caption("Segment your portfolio for sequence-of-returns protection")

    st.markdown("""
    **The 3-Bucket Strategy:**

    | Bucket | Purpose | Years | Assets |
    |--------|---------|-------|--------|
    | 🪣 **1: Cash** | Immediate needs | 1-2 | HYSA, money market |
    | 🪣 **2: Income** | Medium-term | 3-7 | Bonds, dividends |
    | 🪣 **3: Growth** | Long-term | 7+ | Stocks, growth |

    **Why buckets work:**
    - Sleep well knowing you have 1-2 years of expenses in cash
    - Never sell stocks in a down market
    - Refill buckets 1 & 2 from bucket 3 during up years
    """)

    st.divider()

    # Auto-estimate from scenario (rough allocation based on typical portfolios)
    total_portfolio = scenario.total_balance
    # Estimate typical allocation: 5% cash, 25% bonds, 70% stocks
    estimated_cash = int(total_portfolio * 0.05)
    estimated_bonds = int(total_portfolio * 0.25)
    estimated_stocks = int(total_portfolio * 0.70)

    st.info(f"""
    📋 **Auto-estimated from your ${total_portfolio:,.0f} portfolio:**
    - Cash (~5%): ${estimated_cash:,.0f}
    - Bonds (~25%): ${estimated_bonds:,.0f}
    - Stocks (~70%): ${estimated_stocks:,.0f}

    Adjust below to match your actual allocation.
    """)

    c1, c2, c3 = st.columns(3)
    with c1:
        cash = st.number_input("Current Cash $", 0, 1_000_000, estimated_cash, 5000, key="bucket_cash")
    with c2:
        bonds = st.number_input("Current Bonds $", 0, 5_000_000, estimated_bonds, 10000, key="bucket_bonds")
    with c3:
        stocks = st.number_input("Current Stocks $", 0, 10_000_000, estimated_stocks, 10000, key="bucket_stocks")

    # Show target bucket sizes based on expenses
    st.markdown("### 🎯 Target Bucket Sizes")
    bucket_1_target = scenario.annual_expenses * 2  # 2 years
    bucket_2_target = scenario.annual_expenses * 5  # 5 years
    bucket_3_target = total_portfolio - bucket_1_target - bucket_2_target

    c1, c2, c3 = st.columns(3)
    c1.metric("Bucket 1 (Cash)", f"${bucket_1_target:,.0f}", help="2 years of expenses")
    c2.metric("Bucket 2 (Bonds)", f"${bucket_2_target:,.0f}", help="5 years of expenses")
    c3.metric("Bucket 3 (Stocks)", f"${bucket_3_target:,.0f}", help="Remainder for growth")

    # IRMAA/threshold awareness
    if scenario.primary.current_age >= 63 or scenario.primary.retirement_age >= 63:
        is_married = scenario.spouse is not None
        irmaa_threshold = IRMAA_THRESHOLDS_MFJ[0][0] if is_married else IRMAA_THRESHOLDS_SINGLE[0][0]

        st.warning(f"""
        🏥 **IRMAA Alert:** Withdrawal strategy affects Medicare costs!

        When refilling buckets, keep MAGI under **${irmaa_threshold:,}** at ages 63-64
        to avoid IRMAA surcharges at 65+.

        Consider: Draw from Roth first at 63-64 to keep MAGI low.
        """)

    st.divider()

    if st.button("🪣 Analyze Buckets", type="primary"):
        result = analyze_bucket_strategy(
            total_portfolio=cash + bonds + stocks,
            annual_expenses=scenario.annual_expenses,
            current_age=scenario.primary.current_age,
            retirement_age=scenario.primary.retirement_age,
            cash_balance=cash,
            bond_balance=bonds,
            stock_balance=stocks,
        )
        st.session_state.bucket_result = result

    if st.session_state.get('bucket_result'):
        result = st.session_state.bucket_result

        # Bucket status
        st.markdown("### 🪣 Your Buckets")
        for bucket in result.buckets:
            funded = "✅ Funded" if bucket.is_funded else "⚠️ Needs funding"
            pct = (bucket.current_balance / bucket.target_balance * 100) if bucket.target_balance > 0 else 100
            st.markdown(f"**{bucket.name}** ({funded})")
            st.progress(min(pct/100, 1.0), text=f"${bucket.current_balance:,.0f} / ${bucket.target_balance:,.0f}")
            st.caption(bucket.purpose)

        if result.shortfall > 0:
            st.error(f"⚠️ Shortfall: ${result.shortfall:,.0f} needed in Buckets 1 & 2")

        # Recommendations
        st.markdown("### 💡 Recommendations")
        for rec in result.recommendations:
            st.info(rec)

    return {"status": "rendered"}


def render_sepp_72t_calculator(scenario) -> dict:
    """Render SEPP/72(t) calculator for early access."""
    st.subheader("🔓 SEPP/72(t) Calculator")
    st.caption("Penalty-free early IRA access (before 59.5)")

    st.warning("""
    **⚠️ SEPP Rules:**
    - Must continue for **5 years OR until 59.5** (whichever is LONGER)
    - Breaking SEPP = **10% penalty on ALL prior distributions**
    - Choose method carefully - you're locked in
    """)

    st.divider()

    c1, c2 = st.columns(2)
    with c1:
        # Allow any age up to 59 (SEPP only matters before 59.5)
        min_age = min(30, scenario.primary.current_age)
        default_age = min(scenario.primary.current_age, 59)
        current_age = st.number_input("Current Age", min_age, 59, default_age, key="sepp_current_age")
        ira_balance = st.number_input("IRA Balance $", 50000, 5_000_000, int(scenario.pretax_balance), 10000, key="sepp_ira_balance")
    with c2:
        interest_rate = st.slider("AFR Interest Rate %", 2.0, 7.0, 5.0, 0.25, key="sepp_interest_rate") / 100

    if current_age >= 59.5:
        st.success("You're already 59.5+! You don't need SEPP - withdraw penalty-free!")
        return {"status": "not_needed"}

    if st.button("📊 Calculate SEPP Options", type="primary"):
        result = calculate_sepp_72t(
            current_age=float(current_age),
            ira_balance=ira_balance,
            interest_rate=interest_rate,
        )
        st.session_state.sepp_result = result

    if st.session_state.get('sepp_result'):
        result = st.session_state.sepp_result

        st.markdown(f"### 📊 SEPP Period: {result.years_to_59_5:.1f} years")

        # Methods comparison
        st.markdown("### 📋 Distribution Methods")
        for calc in result.calculations:
            with st.expander(f"**{calc.method}**: ${calc.annual_distribution:,.0f}/year"):
                c1, c2, c3 = st.columns(3)
                c1.metric("Annual", f"${calc.annual_distribution:,.0f}")
                c2.metric("Monthly", f"${calc.monthly_distribution:,.0f}")
                c3.metric("Total Distributed", f"${calc.total_distributions:,.0f}")
                for w in calc.warnings:
                    st.caption(w)

        # Recommendation
        st.success(f"💡 Recommended: **{result.recommended_method}** - ${result.recommended_amount:,.0f}/year")

        # Risks
        st.markdown("### ⚠️ Risks")
        for risk in result.risks:
            st.warning(risk)

    return {"status": "rendered"}


def render_hsa_optimizer(scenario) -> dict:
    """Render HSA optimization analysis."""
    st.subheader("💊 HSA Optimization")
    st.caption("Triple tax advantage: deductible, tax-free growth, tax-free medical withdrawals")

    st.markdown("""
    **The HSA Stealth Wealth Strategy:**

    1. **Max contributions** every year
    2. **Don't use it** for current medical expenses
    3. **Pay out of pocket**, save receipts
    4. **Let it grow** tax-free for decades
    5. **Reimburse yourself** anytime in retirement (no time limit!)
    """)

    st.divider()

    c1, c2 = st.columns(2)
    with c1:
        hsa_balance = st.number_input("Current HSA Balance $", 0, 500_000, int(scenario.hsa_balance), 1000, key="hsa_balance")
        annual_contribution = st.number_input("Annual Contribution $", 0, 10000, 4150, 100, key="hsa_contribution")
    with c2:
        coverage = st.selectbox("Coverage Type", ["individual", "family"], key="hsa_coverage")
        track_receipts = st.checkbox("Will save receipts (recommended)", value=True, key="hsa_track_receipts")

    if st.button("📊 Analyze HSA Strategy", type="primary"):
        result = analyze_hsa_optimization(
            current_age=scenario.primary.current_age,
            retirement_age=scenario.primary.retirement_age,
            current_hsa_balance=hsa_balance,
            annual_contribution=annual_contribution,
            coverage_type=coverage,
            expected_return=scenario.expected_return,
            tax_bracket=0.22,
            track_receipts=track_receipts,
        )
        st.session_state.hsa_result = result

    if st.session_state.get('hsa_result'):
        result = st.session_state.hsa_result

        st.markdown("### 📊 Projections")
        c1, c2, c3 = st.columns(3)
        c1.metric("Balance at 65", f"${result.projected_balance_at_65:,.0f}")
        c2.metric("Total Tax Savings", f"${result.total_tax_savings:,.0f}")
        c3.metric("Reimbursement Pool", f"${result.reimbursement_opportunity:,.0f}")

        st.success(f"**Strategy:** {result.optimal_strategy}")

        for rec in result.recommendations:
            st.info(rec)
        for warning in result.warnings:
            st.warning(warning)

        # Provider-specific action items
        st.divider()

        # Find HSA account to get provider
        provider_hsa = None
        provider_display = "Your HSA Provider"
        if hasattr(scenario, 'accounts'):
            for acc in scenario.accounts:
                if acc.account_type == AccountType.HSA:
                    if acc.provider:
                        try:
                            provider_hsa = Provider(acc.provider)
                            config = get_provider_config(provider_hsa)
                            if config:
                                provider_display = config.display_name
                        except (ValueError, KeyError):
                            pass
                    break

        st.markdown(f"### ✅ Action Items for {provider_display}")

        # 2024 HSA limits
        hsa_limit = 4150 if coverage == "individual" else 8300
        catch_up = 1000 if scenario.primary.current_age >= 55 else 0
        total_limit = hsa_limit + catch_up

        # Show contribution settings
        st.markdown(f"#### 📋 **Set Your HSA Contribution:**")
        contrib_data = [{
            "Setting": "Annual Contribution",
            "Amount": f"**${total_limit:,}**" if annual_contribution >= total_limit else f"${annual_contribution:,}",
            "Max Allowed": f"${total_limit:,}",
            "Status": "✅ Maxed" if annual_contribution >= total_limit else f"⚠️ ${total_limit - annual_contribution:,} below max"
        }]
        st.dataframe(pd.DataFrame(contrib_data), width="stretch", hide_index=True)

        if annual_contribution < total_limit:
            st.warning(f"💡 **Tip:** Increase contribution to **${total_limit:,}** to maximize tax savings!")

        # Provider-specific instructions
        if provider_hsa:
            # Try to get auto-invest instruction first, fall back to contribution rate
            instruction = get_provider_instruction(provider_hsa, ActionType.SET_INVESTMENT_THRESHOLD)
            if not instruction:
                instruction = get_provider_instruction(provider_hsa, ActionType.SETUP_AUTO_INVEST)

            config = get_provider_config(provider_hsa)
            with st.expander(f"📖 Step-by-Step: Set Up {provider_display} for Investing", expanded=False):
                if instruction:
                    st.markdown(format_instructions_markdown(instruction))
                else:
                    st.markdown(f"""
                    **General HSA Investment Steps:**

                    1. Log in to {provider_display}
                    2. Navigate to "Investments" or "Invest" section
                    3. Set your investment threshold (keep $1,000-2,000 in cash)
                    4. Choose your investment funds (low-cost index funds recommended)
                    5. Enable auto-invest for future contributions
                    """)
                if config and config.login_url:
                    st.link_button(f"🔗 Open {provider_display}", config.login_url, type="primary")
        else:
            with st.expander("💡 Set a provider for step-by-step instructions", expanded=False):
                st.markdown("""
                **To get provider-specific guidance:**

                1. Go to **Scenario Settings** (sidebar)
                2. Find your HSA account and click edit
                3. Select your provider from the dropdown
                4. Return here for tailored instructions!

                **Popular HSA Providers:**
                - **Fidelity HSA:** Investments → Manage Investments
                - **HealthEquity:** Invest Tab → Investment Elections
                - **Lively:** Invest → TD Ameritrade Integration
                """)

    return {"status": "rendered"}


def render_emergency_fund_planner(scenario) -> dict:
    """Render emergency fund planning."""
    st.subheader("🛡️ Emergency Fund Planning")
    st.caption("Cash buffer for sequence-of-returns risk protection")

    c1, c2 = st.columns(2)
    with c1:
        monthly_expenses = st.number_input("Monthly Expenses $", 1000, 50000,
                                            int(scenario.annual_expenses / 12), 500, key="ef_monthly_expenses")
        current_cash = st.number_input("Current Emergency Fund $", 0, 500_000, 50000, 5000, key="ef_current_cash")
    with c2:
        is_retired = st.checkbox("Already retired", value=False, key="ef_is_retired")
        has_pension = st.checkbox("Have pension income", value=False, key="ef_has_pension")
        risk_tolerance = st.selectbox("Risk Tolerance", ["conservative", "moderate", "aggressive"], key="ef_risk_tolerance")

    if st.button("📊 Analyze Emergency Fund", type="primary"):
        result = analyze_emergency_fund(
            monthly_expenses=monthly_expenses,
            current_cash=current_cash,
            current_age=scenario.primary.current_age,
            retirement_age=scenario.primary.retirement_age,
            is_retired=is_retired,
            has_pension=has_pension,
            risk_tolerance=risk_tolerance,
        )
        st.session_state.ef_result = result

    if st.session_state.get('ef_result'):
        result = st.session_state.ef_result

        st.markdown("### 📊 Analysis")
        c1, c2, c3 = st.columns(3)
        c1.metric("Months Covered", f"{result.months_covered:.1f}")
        c2.metric("Target Months", f"{result.target_months:.0f}")
        c3.metric("Target Amount", f"${result.target_amount:,.0f}")

        if result.shortfall > 0:
            st.error(f"⚠️ Shortfall: ${result.shortfall:,.0f}")
        else:
            st.success("✅ Emergency fund is adequately funded!")

        for rec in result.recommendations:
            st.info(rec)

    return {"status": "rendered"}


def render_estate_planning(scenario, simulation_result=None) -> dict:
    """Render estate planning analysis.

    Args:
        scenario: The retirement scenario
        simulation_result: Optional Monte Carlo simulation result (not currently used but kept for API consistency)
    """
    st.subheader("🏛️ Estate Planning")
    st.caption("SECURE Act 10-year rule and legacy optimization")

    c1, c2 = st.columns(2)
    with c1:
        pretax = st.number_input("Pre-Tax Balance $", 0, 10_000_000, int(scenario.pretax_balance), 10000, key="estate_pretax")
        roth = st.number_input("Roth Balance $", 0, 10_000_000, int(scenario.roth_balance), 10000, key="estate_roth")
        taxable = st.number_input("Taxable Balance $", 0, 10_000_000, int(scenario.taxable_balance), 10000, key="estate_taxable")
    with c2:
        real_estate = st.number_input("Real Estate Value $", 0, 5_000_000, 0, 10000, key="estate_real_estate")
        life_insurance = st.number_input("Life Insurance $", 0, 5_000_000, 0, 10000, key="estate_life_insurance")

    beneficiary_ages = st.text_input("Beneficiary Ages (comma-separated)", "45, 42", key="estate_beneficiary_ages")
    ages = [int(a.strip()) for a in beneficiary_ages.split(",") if a.strip().isdigit()]

    if st.button("📊 Analyze Estate", type="primary"):
        result = analyze_estate_planning(
            total_portfolio=pretax + roth + taxable,
            pretax_balance=pretax,
            roth_balance=roth,
            taxable_balance=taxable,
            real_estate_value=real_estate,
            life_insurance=life_insurance,
            filing_status="married_filing_jointly" if scenario.spouse else "single",
            beneficiaries_ages=ages,
        )
        st.session_state.estate_result = result

    if st.session_state.get('estate_result'):
        result = st.session_state.estate_result

        st.markdown("### 📊 Estate Summary")
        c1, c2, c3 = st.columns(3)
        c1.metric("Total Estate", f"${result.total_estate_value:,.0f}")
        c2.metric("Estate Tax", f"${result.estate_tax_estimate:,.0f}")
        c3.metric("Exemption", f"${result.estate_tax_exempt:,.0f}")

        st.markdown("### 📋 Account Types for Inheritance")
        for acct, info in result.account_breakdown.items():
            with st.expander(f"{acct}: ${info['value']:,.0f}"):
                st.markdown(info['rule'])

        st.markdown("### 💡 10-Year Rule Impact (SECURE Act)")
        impact = result.inherited_ira_impact
        st.warning(f"""
        **Heirs must withdraw all inherited IRA within 10 years**

        - Annual distribution forced: ${impact['10_year_distribution']:,.0f}
        - Annual tax to heirs: ${impact['annual_tax_to_heirs']:,.0f}
        - Total tax to heirs: ${impact['total_tax_to_heirs']:,.0f}
        - Severity: {impact['severity']}
        """)

        st.markdown("### ✅ Documents Checklist")
        for doc in result.documents_checklist:
            st.markdown(doc)

        for rec in result.recommendations:
            st.info(rec)
        for w in result.warnings:
            st.warning(w)

    return {"status": "rendered"}


def render_inflation_stress_test(scenario) -> dict:
    """Render inflation stress testing."""
    st.subheader("📈 Inflation Stress Test")
    st.caption("How will your plan survive high inflation?")

    c1, c2 = st.columns(2)
    with c1:
        portfolio = st.number_input("Portfolio $", 100000, 20_000_000, int(scenario.total_balance), 50000, key="inflation_portfolio")
        withdrawal = st.number_input("Annual Withdrawal $", 10000, 500000, int(scenario.annual_expenses), 5000, key="inflation_withdrawal")
    with c2:
        expected_return = st.slider("Expected Return %", 4.0, 10.0, 7.0, 0.5, key="inflation_return") / 100

    if st.button("🔥 Run Stress Test", type="primary"):
        result = stress_test_inflation(
            current_age=scenario.primary.current_age,
            current_portfolio=portfolio,
            annual_withdrawal=withdrawal,
            expected_return=expected_return,
            life_expectancy=scenario.primary.life_expectancy,
        )
        st.session_state.inflation_result = result

    if st.session_state.get('inflation_result'):
        result = st.session_state.inflation_result

        st.markdown("### 📊 Scenario Results")
        for s in result.scenarios:
            status = "✅" if s.years_portfolio_lasts >= (scenario.primary.life_expectancy - scenario.primary.current_age) else "❌"
            st.markdown(f"**{s.name}** {status}: Lasts {s.years_portfolio_lasts} years | Purchasing power loss: {s.purchasing_power_loss_pct:.0f}%")

        c1, c2 = st.columns(2)
        c1.metric("Breakeven Inflation", f"{result.breakeven_inflation*100:.1f}%")
        c2.metric("Purchasing Power at 90", f"{result.purchasing_power_at_90*100:.0f}%")

        for rec in result.recommendations:
            st.info(rec)
        for w in result.warnings:
            st.warning(w)

    return {"status": "rendered"}


def render_debt_payoff_analyzer(scenario) -> dict:
    """Render debt payoff analysis."""
    st.subheader("💳 Debt Payoff Analyzer")
    st.caption("Avalanche vs Snowball - optimize your payoff")

    # Initialize debts in session
    if "debts" not in st.session_state:
        st.session_state.debts = []

    # Add debt form
    with st.expander("➕ Add Debt"):
        c1, c2 = st.columns(2)
        name = c1.text_input("Debt Name", "Credit Card", key="debt_name")
        balance = c2.number_input("Balance $", 0, 1_000_000, 10000, 500, key="debt_balance")
        rate = c1.slider("Interest Rate %", 0.0, 30.0, 15.0, 0.5, key="debt_rate") / 100
        minimum = c2.number_input("Minimum Payment $", 0, 10000, 200, 25, key="debt_minimum")
        dtype = st.selectbox("Type", ["credit_card", "mortgage", "student", "auto", "other"], key="debt_type")

        if st.button("Add Debt"):
            st.session_state.debts.append({
                "name": name, "balance": balance, "rate": rate,
                "minimum_payment": minimum, "type": dtype
            })
            st.rerun()

    # Show current debts
    if st.session_state.debts:
        st.markdown("### Current Debts")
        for i, d in enumerate(st.session_state.debts):
            c1, c2, c3, c4 = st.columns([3, 2, 2, 1])
            c1.write(f"**{d['name']}**")
            c2.write(f"${d['balance']:,.0f}")
            c3.write(f"{d['rate']*100:.1f}%")
            if c4.button("🗑️", key=f"del_debt_{i}"):
                st.session_state.debts.pop(i)
                st.rerun()

        if st.button("📊 Analyze Payoff Strategy", type="primary"):
            result = analyze_debt_payoff(
                debts=st.session_state.debts,
                current_age=scenario.primary.current_age,
                retirement_age=scenario.primary.retirement_age,
            )
            st.session_state.debt_result = result

        if st.session_state.get('debt_result'):
            result = st.session_state.debt_result

            st.markdown("### 📊 Analysis")
            c1, c2, c3 = st.columns(3)
            c1.metric("Total Debt", f"${result.total_debt:,.0f}")
            c2.metric("Monthly Payments", f"${result.total_monthly_payments:,.0f}")
            c3.metric("Debt-Free By Retirement", "✅ Yes" if result.debt_free_by_retirement else "❌ No")

            st.success(f"**Recommended Strategy:** {result.recommended_strategy}")

            st.markdown("**Avalanche Order (highest rate first):**")
            st.write(" → ".join(result.avalanche_order))

            st.markdown("**Snowball Order (smallest balance first):**")
            st.write(" → ".join(result.snowball_order))

            for rec in result.recommendations:
                st.info(rec)
            for w in result.warnings:
                st.warning(w)

    return {"status": "rendered"}


def render_catch_up_calculator(scenario) -> dict:
    """Render catch-up contributions calculator."""
    st.subheader("🚀 Catch-Up Contributions Calculator")
    st.caption("Maximize contributions at 50+ (and super catch-up at 60-63!)")

    current_age = scenario.primary.current_age

    # CONTRIBUTION_LIMITS_2024 format: {account_type: (under_50_limit, over_50_limit)}
    limits = CONTRIBUTION_LIMITS_2024

    # Extract limits for display
    k401_base, k401_catchup = limits.get('traditional_401k', (23_000, 30_500))
    ira_base, ira_catchup = limits.get('traditional_ira', (7_000, 8_000))
    hsa_base, hsa_catchup = limits.get('hsa_family', (8_300, 9_300))

    # Super catch-up for 60-63 is base + $11,250 (2024)
    k401_super_catchup = k401_base + 11_250

    st.info(f"""
    **2024 Limits:**
    - 401(k): ${k401_base:,} regular + ${k401_catchup - k401_base:,} catch-up (50+) or ${k401_super_catchup - k401_base:,} super catch-up (60-63)
    - IRA: ${ira_base:,} regular + ${ira_catchup - ira_base:,} catch-up (50+)
    - HSA: ${hsa_base:,} family + ${hsa_catchup - hsa_base:,} catch-up (55+)
    """)

    st.divider()

    c1, c2 = st.columns(2)
    with c1:
        curr_401k = st.number_input("Current 401k Contribution $", 0, 50000, 15000, 1000, key="catchup_401k")
        curr_ira = st.number_input("Current IRA Contribution $", 0, 10000, 5000, 500, key="catchup_ira")
    with c2:
        curr_hsa = st.number_input("Current HSA Contribution $", 0, 10000, 3000, 500, key="catchup_hsa")
        has_hsa = st.checkbox("Have HSA-eligible plan", value=True, key="catchup_has_hsa")

    if st.button("📊 Analyze Catch-Up Opportunities", type="primary"):
        result = analyze_catch_up_contributions(
            current_age=current_age,
            retirement_age=scenario.primary.retirement_age,
            current_contributions={"401k": curr_401k, "ira": curr_ira, "hsa": curr_hsa},
            has_401k=True,
            has_ira=True,
            has_hsa=has_hsa,
            tax_bracket=0.22,
            expected_return=scenario.expected_return,
        )
        st.session_state.catchup_result = result

    if st.session_state.get('catchup_result'):
        result = st.session_state.catchup_result

        st.markdown("### 📊 Your Catch-Up Status")
        c1, c2, c3 = st.columns(3)
        c1.metric("Catch-Up Eligible (50+)", "✅ Yes" if result.catch_up_eligible else "❌ No")
        c2.metric("Super Catch-Up (60-63)", "🚀 Yes" if result.super_catch_up_eligible else "❌ No")
        c3.metric("Additional Possible", f"${result.total_additional_possible:,.0f}")

        st.markdown("### 💰 Opportunities by Account")
        for opp in result.opportunities:
            with st.expander(f"**{opp.account_type}**: ${opp.additional_possible:,.0f} more possible"):
                c1, c2 = st.columns(2)
                c1.metric("Current", f"${opp.current_contribution:,.0f}")
                c2.metric("Limit", f"${opp.total_limit:,.0f}")
                if opp.catch_up_available > 0:
                    st.success(f"Catch-up available: ${opp.catch_up_available:,.0f}")
                st.caption(opp.notes)

        st.metric("Tax Savings This Year", f"${result.total_tax_savings:,.0f}")
        st.metric("Additional at Retirement", f"${result.additional_at_retirement:,.0f}")

        for rec in result.recommendations:
            st.info(rec)
        for w in result.warnings:
            st.warning(w)

    return {"status": "rendered"}


def render_early_retirement_roadmap(scenario, simulation_result=None) -> dict:
    """Render early retirement roadmap with phased withdrawal strategy.

    Args:
        scenario: The retirement scenario
        simulation_result: Optional Monte Carlo simulation result for probabilistic projections
    """
    st.subheader("🗺️ Early Retirement Roadmap")
    st.caption("Map your journey from early retirement through Social Security")

    # Show simulation status
    if simulation_result:
        success_rate, _ = get_success_rate(simulation_result)
        st.success(f"✅ **Using Monte Carlo results** ({simulation_result.num_simulations:,} scenarios, {success_rate*100:.1f}% success)")
    else:
        st.warning("⚠️ **Projections use deterministic estimates** - Run Monte Carlo simulation for probabilistic results")

    st.markdown("""
    **The Early Retirement Challenge:**

    Retiring at 55 is very different from retiring at 65. You need to navigate:

    | Phase | Ages | Challenge |
    |-------|------|-----------|
    | 🚀 **Bridge** | 55-59.5 | Limited account access (10% penalty!) |
    | 🔓 **Penalty-Free** | 59.5-63 | Full access, Roth conversions |
    | ⚠️ **IRMAA Critical** | 63-65 | Income now affects Medicare costs |
    | 🏥 **Medicare** | 65-SS | Healthcare settled, waiting for SS |
    | 🎉 **Social Security** | 67+ | Full income sources online |

    **This roadmap shows:**
    - Which accounts to use in each phase
    - Optimal Roth conversion strategy
    - How to stay under IRMAA thresholds
    - Bridge funding requirements
    """)

    st.divider()

    # Configuration
    st.markdown("### ⚙️ Configure Your Roadmap")

    c1, c2 = st.columns(2)

    with c1:
        retirement_age = st.number_input(
            "Planned Retirement Age",
            min_value=50,
            max_value=70,
            value=min(55, scenario.primary.retirement_age),
            help="When do you plan to retire?",
            key="roadmap_retirement_age"
        )

        has_rule_of_55 = st.checkbox(
            "Have Rule of 55 Access",
            value=False,
            help="If you leave your employer at 55+, you can withdraw from that 401k penalty-free",
            key="roadmap_rule_of_55"
        )

    with c2:
        ss_claiming_age = st.number_input(
            "SS Claiming Age",
            min_value=62,
            max_value=70,
            value=scenario.primary.ss_claiming_age,
            help="When do you plan to claim Social Security?",
            key="roadmap_ss_claiming_age"
        )

        is_married = scenario.spouse is not None
        filing_status = "married_filing_jointly" if is_married else "single"
        st.info(f"Filing Status: **{filing_status.replace('_', ' ').title()}**")

    # Account balances (from scenario)
    st.markdown("### 💼 Your Accounts")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Pre-Tax (401k/IRA)", f"${scenario.pretax_balance:,.0f}")
    c2.metric("Roth", f"${scenario.roth_balance:,.0f}")
    c3.metric("Taxable", f"${scenario.taxable_balance:,.0f}")
    c4.metric("HSA", f"${scenario.hsa_balance:,.0f}")

    st.divider()

    # Run analysis
    if st.button("🗺️ Generate Roadmap", type="primary"):
        with st.spinner("Generating your personalized roadmap..."):
            result = calculate_early_retirement_roadmap(
                retirement_age=float(retirement_age),
                current_age=scenario.primary.current_age,
                life_expectancy=scenario.primary.life_expectancy,
                pretax_balance=scenario.pretax_balance,
                roth_balance=scenario.roth_balance,
                taxable_balance=scenario.taxable_balance,
                hsa_balance=scenario.hsa_balance,
                annual_expenses=scenario.annual_expenses,
                ss_benefit_monthly=scenario.primary.estimated_ss_benefit or 2500,
                ss_claiming_age=ss_claiming_age,
                spouse_ss_benefit=(scenario.spouse.estimated_ss_benefit or 0) if scenario.spouse else 0,
                filing_status=filing_status,
                has_rule_of_55_access=has_rule_of_55,
                expected_return=scenario.expected_return,
                inflation_rate=scenario.inflation_rate,
                annual_contribution_until_retire=sum(a.annual_contribution for a in scenario.accounts),
            )

            st.session_state.early_retirement_roadmap = result
            st.success("✅ Roadmap generated!")

    # Display results
    if st.session_state.get('early_retirement_roadmap'):
        result = st.session_state.early_retirement_roadmap

        st.divider()

        # Key milestones timeline
        st.markdown("### 📅 Your Milestones")

        milestones = result.milestones
        timeline_data = []

        if milestones.get("retirement"):
            timeline_data.append(("🚀", milestones["retirement"], "Retirement"))
        if milestones.get("rule_of_55"):
            timeline_data.append(("📋", 55, "Rule of 55"))
        timeline_data.append(("🔓", 59.5, "Penalty-Free Access"))
        timeline_data.append(("⚠️", 63, "IRMAA Critical"))
        timeline_data.append(("🏥", 65, "Medicare"))
        if milestones.get("ss_claiming"):
            timeline_data.append(("🎉", milestones["ss_claiming"], "Social Security"))

        # Sort by age
        timeline_data.sort(key=lambda x: x[1])

        # Display as columns
        cols = st.columns(min(6, len(timeline_data)))
        for i, (emoji, age, name) in enumerate(timeline_data[:6]):
            with cols[i]:
                st.markdown(f"**{emoji} {name}**")
                st.markdown(f"Age **{age}**")

        st.divider()

        # Key metrics
        st.markdown("### 📊 Key Numbers")

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Years to 59.5", f"{result.years_to_penalty_free:.1f}")
        c2.metric("Bridge Funding", f"${result.bridge_funding_needed:,.0f}")
        c3.metric("Roth Conversions", f"${result.total_roth_conversions:,.0f}")
        c4.metric("Healthcare Cost", f"${result.total_healthcare_cost:,.0f}")

        # Warnings
        if result.warnings:
            st.markdown("### ⚠️ Warnings")
            for warning in result.warnings:
                st.warning(warning)

        # Insights
        if result.insights:
            st.markdown("### 💡 Key Insights")
            for insight in result.insights:
                st.info(insight)

        st.divider()

        # Phases detail
        st.markdown("### 🗺️ Your Retirement Phases")

        for phase in result.phases:
            phase_years = phase.end_age - phase.start_age

            with st.expander(f"{phase.name} (Age {phase.start_age:.0f} - {phase.end_age:.0f})", expanded=True):
                # Phase summary
                c1, c2 = st.columns([2, 1])

                with c1:
                    st.markdown("**Key Considerations:**")
                    for consideration in phase.key_considerations:
                        st.markdown(f"- {consideration}")

                with c2:
                    st.metric("Target MAGI", f"${phase.target_magi:,.0f}")
                    st.caption(phase.target_reason)

                st.divider()

                # Withdrawal plan
                st.markdown("**📋 Withdrawal Plan:**")

                withdrawal_data = []
                if phase.annual_from_taxable > 0:
                    withdrawal_data.append(("Taxable", phase.annual_from_taxable))
                if phase.annual_from_roth > 0:
                    withdrawal_data.append(("Roth", phase.annual_from_roth))
                if phase.annual_from_pretax > 0:
                    withdrawal_data.append(("Pre-Tax (401k/IRA)", phase.annual_from_pretax))
                if phase.annual_from_hsa > 0:
                    withdrawal_data.append(("HSA", phase.annual_from_hsa))

                if withdrawal_data:
                    c1, c2, c3, c4 = st.columns(4)
                    cols = [c1, c2, c3, c4]
                    for i, (source, amount) in enumerate(withdrawal_data[:4]):
                        with cols[i]:
                            st.metric(source, f"${amount:,.0f}/yr")

                # Roth conversion
                if phase.annual_roth_conversion > 0:
                    st.success(f"🔄 **Roth Conversion:** ${phase.annual_roth_conversion:,.0f}/year")

                # Healthcare
                st.markdown(f"🏥 **Healthcare:** {phase.healthcare_type} (~${phase.healthcare_annual_cost:,.0f}/yr)")

                # Recommended actions
                st.markdown("**✅ Actions:**")
                for action in phase.recommended_actions[:5]:
                    st.markdown(f"- {action}")

        st.divider()

        # IRMAA critical years
        if result.irmaa_critical_years:
            st.markdown("### 🚨 IRMAA Critical Years")
            st.caption("Income in these years affects your Medicare premiums")

            irmaa_df = pd.DataFrame([
                {
                    "Your Age": y["age"],
                    "Affects Medicare At": y["affects_medicare_age"],
                    "Stay Under": f"${y['threshold']:,}",
                }
                for y in result.irmaa_critical_years
            ])
            st.dataframe(irmaa_df, width="stretch", hide_index=True)

            st.warning("""
            ⚠️ **IRMAA uses a 2-year lookback!**

            Income at age 63 determines your Medicare premium at age 65.
            Plan Roth conversions and withdrawals carefully in these years.
            """)

        st.divider()

        # Visualization - Phase timeline
        st.markdown("### 📊 Withdrawal Strategy Timeline")

        # Create stacked bar chart by phase
        phase_names = [p.name for p in result.phases]
        phase_ages = [(p.start_age + p.end_age) / 2 for p in result.phases]

        from_pretax = [p.annual_from_pretax for p in result.phases]
        from_roth = [p.annual_from_roth for p in result.phases]
        from_taxable = [p.annual_from_taxable for p in result.phases]
        from_hsa = [p.annual_from_hsa for p in result.phases]
        conversions = [p.annual_roth_conversion for p in result.phases]

        fig = go.Figure()

        fig.add_trace(go.Bar(name='Pre-Tax', x=phase_names, y=from_pretax,
                             marker_color='rgb(239, 68, 68)'))
        fig.add_trace(go.Bar(name='Roth', x=phase_names, y=from_roth,
                             marker_color='rgb(34, 197, 94)'))
        fig.add_trace(go.Bar(name='Taxable', x=phase_names, y=from_taxable,
                             marker_color='rgb(59, 130, 246)'))
        fig.add_trace(go.Bar(name='HSA', x=phase_names, y=from_hsa,
                             marker_color='rgb(168, 85, 247)'))

        fig.update_layout(
            barmode='stack',
            title='Annual Withdrawal Sources by Phase',
            xaxis_title='Phase',
            yaxis_title='Annual Withdrawal ($)',
            hovermode='x unified',
        )

        st.plotly_chart(fig, width="stretch")

        # Roth conversions chart
        if result.total_roth_conversions > 0:
            st.markdown("### 🔄 Roth Conversion Strategy")

            conversion_phases = [p for p in result.phases if p.annual_roth_conversion > 0]

            if conversion_phases:
                conv_names = [p.name for p in conversion_phases]
                conv_amounts = [p.annual_roth_conversion for p in conversion_phases]
                conv_years = [p.end_age - p.start_age for p in conversion_phases]
                conv_totals = [a * y for a, y in zip(conv_amounts, conv_years)]

                fig2 = go.Figure()

                fig2.add_trace(go.Bar(
                    x=conv_names,
                    y=conv_amounts,
                    name='Annual Conversion',
                    marker_color='rgb(34, 197, 94)',
                ))

                fig2.update_layout(
                    title='Roth Conversion Amounts by Phase',
                    xaxis_title='Phase',
                    yaxis_title='Annual Conversion ($)',
                )

                st.plotly_chart(fig2, width="stretch")

                st.info(f"""
                💡 **Total Roth Conversions:** ${result.total_roth_conversions:,.0f}

                These conversions will:
                - Reduce future RMDs (Required Minimum Distributions)
                - Give you IRMAA-free withdrawals at 65+
                - Provide tax-free growth
                """)

        # Summary action items
        st.divider()
        st.markdown("### ✅ Your Action Plan")

        actions = []

        if result.years_to_penalty_free > 0:
            actions.append(f"🚀 **Now to age 59.5**: Build taxable/Roth contribution runway for the {result.years_to_penalty_free:.1f} year bridge")

        if result.bridge_funding_needed > 0:
            accessible = scenario.taxable_balance + (scenario.roth_balance * 0.5)
            if accessible < result.bridge_funding_needed:
                gap = result.bridge_funding_needed - accessible
                actions.append(f"💰 **Bridge Gap**: Need ${gap:,.0f} more in accessible funds before retirement")
            else:
                actions.append(f"✅ **Bridge Covered**: Taxable + Roth contributions can fund the bridge period")

        if result.total_roth_conversions > 0:
            actions.append(f"🔄 **Roth Conversions**: Plan ${result.total_roth_conversions:,.0f} in conversions ages 59.5-65")

        if result.irmaa_critical_years:
            first_critical = result.irmaa_critical_years[0]["age"]
            actions.append(f"⚠️ **IRMAA Planning**: Start monitoring income carefully at age {first_critical}")

        if retirement_age < 65:
            years_aca = 65 - retirement_age
            actions.append(f"🏥 **Healthcare**: Plan for {years_aca:.0f} years on ACA - keep income under subsidy cliff")

        if has_rule_of_55:
            actions.append("📋 **Rule of 55**: Confirm with HR that your 401k plan allows Rule of 55 withdrawals")

        for action in actions:
            st.markdown(f"- {action}")

        # Final summary
        st.divider()
        st.success(f"""
        🎯 **Summary**

        Retire at **{retirement_age}** → SS at **{ss_claiming_age}**

        - **Bridge Period**: {result.years_to_penalty_free:.1f} years (need ${result.bridge_funding_needed:,.0f})
        - **Roth Conversions**: ${result.total_roth_conversions:,.0f} total
        - **Healthcare Cost**: ${result.total_healthcare_cost:,.0f} (retirement to life expectancy)

        Use the phases above to guide your withdrawal strategy each year!
        """)

    return {"status": "rendered"}


def render_target_retirement_calculator(scenario, simulation_result=None) -> dict:
    """Render target-based retirement calculator (reverse calculator).

    Args:
        scenario: The retirement scenario
        simulation_result: Optional Monte Carlo simulation result for probabilistic projections
    """
    st.subheader("🎯 Target Retirement Calculator")
    st.caption("Specify your income goals and find out when you'll reach them")

    # Show simulation status
    if simulation_result:
        success_rate, _ = get_success_rate(simulation_result)
        st.success(f"✅ **Using Monte Carlo results** ({simulation_result.num_simulations:,} scenarios, {success_rate*100:.1f}% success)")
    else:
        st.warning("⚠️ **Projections use deterministic estimates** - Run Monte Carlo simulation for probabilistic results")

    st.markdown("""
    **The Reverse Calculator**

    Instead of asking "when should I retire?", ask:
    - "I want **$120K/year** income"
    - "I want a **2.7% withdrawal rate** (very safe)"
    - "I want **90% success rate**"

    **And we'll tell you:**
    - What portfolio you need
    - When you'll reach it
    - How to get there faster
    """)

    st.divider()

    # Target configuration
    st.markdown("### 🎯 Set Your Targets")

    c1, c2, c3 = st.columns(3)

    with c1:
        target_income = st.number_input(
            "Target Annual Income $",
            min_value=20000,
            max_value=500000,
            value=120000,
            step=5000,
            help="How much annual retirement income do you want?",
            key="target_ret_income"
        )

    with c2:
        target_wr = st.slider(
            "Target Withdrawal Rate %",
            min_value=2.0,
            max_value=6.0,
            value=2.7,
            step=0.1,
            help="Lower = safer but requires more savings",
            key="target_ret_wr"
        ) / 100

    with c3:
        target_success = st.slider(
            "Target Success Rate %",
            min_value=80,
            max_value=99,
            value=90,
            step=5,
            help="Minimum acceptable Monte Carlo success rate",
            key="target_ret_success"
        ) / 100

    # Show quick math
    ss_annual_at_claiming = (scenario.primary.estimated_ss_benefit or 2500) * 12
    ss_claiming_age = scenario.primary.ss_claiming_age

    # Calculate approximate target age to show whether SS will be available
    # This is a rough estimate - the actual calculation in calculate_target_retirement() is more precise
    rough_required_no_ss = target_income / target_wr if target_wr > 0 else 0
    annual_contribution = sum(a.annual_contribution for a in scenario.accounts)
    rough_years = find_years_to_target(
        initial_balance=scenario.total_balance,
        annual_contribution=annual_contribution,
        target_balance=rough_required_no_ss,
        expected_return=scenario.expected_return,
    )
    estimated_target_age = scenario.primary.current_age + rough_years

    # Determine if SS will be available at estimated target age
    ss_available_at_target = estimated_target_age >= ss_claiming_age
    if ss_available_at_target:
        ss_annual = ss_annual_at_claiming
        portfolio_income_needed = max(0, target_income - ss_annual)
    else:
        ss_annual = 0  # No SS before claiming age!
        portfolio_income_needed = target_income

    required_portfolio = portfolio_income_needed / target_wr if target_wr > 0 else 0

    st.markdown("### 📊 Quick Math")
    c1, c2, c3 = st.columns(3)
    c1.metric("Target Income", f"${target_income:,.0f}/yr")

    if ss_available_at_target:
        c2.metric("SS Income", f"${ss_annual:,.0f}/yr", help=f"Available at age {ss_claiming_age}")
    else:
        c2.metric("SS Income", "$0/yr",
                 delta=f"Not until age {ss_claiming_age}",
                 delta_color="off",
                 help=f"Estimated target age ({estimated_target_age}) is before SS claiming age ({ss_claiming_age})")

    c3.metric("From Portfolio", f"${portfolio_income_needed:,.0f}/yr")

    if ss_available_at_target:
        st.info(f"""
        **Required Portfolio: ${required_portfolio:,.0f}**

        ${portfolio_income_needed:,.0f} (needed from portfolio) ÷ {target_wr*100:.1f}% (withdrawal rate) = ${required_portfolio:,.0f}

        *SS income of ${ss_annual_at_claiming:,.0f}/yr included (claiming at age {ss_claiming_age})*
        """)
    else:
        st.warning(f"""
        **Required Portfolio: ${required_portfolio:,.0f}** (no SS yet!)

        ${portfolio_income_needed:,.0f} (full income from portfolio) ÷ {target_wr*100:.1f}% (withdrawal rate) = ${required_portfolio:,.0f}

        ⚠️ *SS not available until age {ss_claiming_age}. If retiring before then, you need full income from portfolio.*
        """)

    st.divider()

    # Run full analysis
    if st.button("🚀 Calculate When I'll Reach Target", type="primary"):
        with st.spinner("Calculating..."):
            result = calculate_target_retirement(
                target_annual_income=target_income,
                target_withdrawal_rate=target_wr,
                target_success_rate=target_success,
                current_age=scenario.primary.current_age,
                current_portfolio=scenario.total_balance,
                annual_contribution=sum(a.annual_contribution for a in scenario.accounts),
                ss_benefit_monthly=scenario.primary.estimated_ss_benefit or 2500,
                ss_claiming_age=scenario.primary.ss_claiming_age,
                expected_return=scenario.expected_return,
                inflation_rate=scenario.inflation_rate,
                life_expectancy=scenario.primary.life_expectancy,
            )

            st.session_state.target_retirement_result = result
            st.success("✅ Calculation complete!")

    # Display results
    if st.session_state.get('target_retirement_result'):
        result = st.session_state.target_retirement_result

        st.divider()

        # Main result
        st.markdown("### 🎉 Your Target Retirement")

        c1, c2 = st.columns(2)

        with c1:
            if result.years_until_target < 99:
                st.success(f"""
                ## Age {result.target_age}

                You'll reach your target in **{result.years_until_target} years**!
                """)
            else:
                st.error("""
                ## Target Not Reachable

                At current savings rate, target won't be reached.
                See alternatives below.
                """)

        with c2:
            st.metric("Required Portfolio", f"${result.required_portfolio:,.0f}")
            st.metric("With 10% Buffer", f"${result.required_portfolio_with_buffer:,.0f}")

        # Progress bar
        st.markdown("### 📈 Your Progress")

        progress = min(result.current_progress_pct / 100, 1.0)
        st.progress(progress, text=f"{result.current_progress_pct:.1f}% to target")

        c1, c2, c3 = st.columns(3)
        c1.metric("Current Portfolio", f"${result.current_portfolio:,.0f}")
        c2.metric("Gap to Target", f"${result.gap_to_target:,.0f}")
        c3.metric("Progress", f"{result.current_progress_pct:.1f}%")

        st.divider()

        # Alternative scenarios
        st.markdown("### 📊 Withdrawal Rate Scenarios")
        st.caption("See how different withdrawal rates affect your target")

        scenarios_data = []
        for s in result.scenarios:
            scenarios_data.append({
                "WR %": f"{s.withdrawal_rate*100:.1f}%",
                "Risk Level": s.risk_level,
                "Required Portfolio": f"${s.required_portfolio:,.0f}",
                "Years Until Target": s.years_until_target if s.years_until_target < 99 else "99+",
                "Target Age": s.target_age if s.years_until_target < 99 else "N/A",
                "Success Rate": f"{s.estimated_success_rate*100:.0f}%",
            })

        df = pd.DataFrame(scenarios_data)
        st.dataframe(df, width="stretch", hide_index=True)

        # Visualization
        st.markdown("### 📈 Portfolio Required vs Years to Reach")

        withdrawal_rates = [s.withdrawal_rate * 100 for s in result.scenarios]
        portfolios = [s.required_portfolio for s in result.scenarios]
        years = [s.years_until_target if s.years_until_target < 99 else 50 for s in result.scenarios]

        fig = go.Figure()

        # Portfolio required bars
        fig.add_trace(go.Bar(
            x=withdrawal_rates,
            y=portfolios,
            name='Portfolio Required',
            marker_color='rgb(59, 130, 246)',
        ))

        fig.update_layout(
            title='Portfolio Required by Withdrawal Rate',
            xaxis_title='Withdrawal Rate (%)',
            yaxis_title='Portfolio Required ($)',
            hovermode='x unified',
        )

        # Add horizontal line for current portfolio
        fig.add_hline(
            y=result.current_portfolio,
            line_dash="dash",
            line_color="green",
        )
        fig.add_annotation(
            x=1.0, xref="paper", y=result.current_portfolio,
            text=f"Your Current (${result.current_portfolio:,.0f})",
            showarrow=False, xanchor="left", font=dict(size=9, color="green")
        )

        st.plotly_chart(fig, width="stretch")

        # Years to target chart
        fig2 = go.Figure()

        colors = []
        for s in result.scenarios:
            if s.years_until_target < 10:
                colors.append('rgb(34, 197, 94)')  # Green
            elif s.years_until_target < 20:
                colors.append('rgb(251, 191, 36)')  # Yellow
            else:
                colors.append('rgb(239, 68, 68)')  # Red

        fig2.add_trace(go.Bar(
            x=withdrawal_rates,
            y=years,
            name='Years to Target',
            marker_color=colors,
        ))

        fig2.update_layout(
            title='Years Until Target by Withdrawal Rate',
            xaxis_title='Withdrawal Rate (%)',
            yaxis_title='Years to Target',
            hovermode='x unified',
        )

        st.plotly_chart(fig2, width="stretch")

        # Acceleration options
        st.divider()
        st.markdown("### 🚀 How to Reach Your Target Faster")

        if result.years_until_target > 5:
            earlier_years = max(5, result.years_until_target - 5)

            st.info(f"""
            **To retire {result.years_until_target - earlier_years} years earlier (in {earlier_years} years):**

            💰 **Increase savings by ${result.additional_annual_savings:,.0f}/year** (${result.monthly_savings_needed:,.0f}/month more)

            Or choose one of these alternatives:
            """)

            alternatives = []

            # Higher WR option
            for s in result.scenarios:
                if s.years_until_target <= earlier_years and s.withdrawal_rate > target_wr:
                    alternatives.append(f"📊 Accept **{s.withdrawal_rate*100:.1f}% withdrawal rate** ({s.risk_level}) - retire at age **{s.target_age}** ({s.estimated_success_rate*100:.0f}% success)")
                    break

            # Reduce expenses option
            reduced_income = target_income * 0.85
            reduced_portfolio = (reduced_income - ss_annual) / target_wr if target_wr > 0 else 0
            alternatives.append(f"📉 Reduce target income to **${reduced_income:,.0f}/year** - need only ${reduced_portfolio:,.0f}")

            # Part-time work option
            part_time = 30000
            adjusted_portfolio = (target_income - ss_annual - part_time) / target_wr if target_wr > 0 else 0
            alternatives.append(f"💼 Plan for **${part_time:,}/year part-time work** - need only ${adjusted_portfolio:,.0f} initially")

            for alt in alternatives:
                st.markdown(f"- {alt}")
        else:
            st.success(f"""
            🎉 **You're close!**

            At your current pace, you'll reach your target in just {result.years_until_target} years at age {result.target_age}.

            Consider:
            - Adding a small buffer for extra security
            - Testing stress scenarios in the Risk Analysis tab
            """)

        # Action items
        st.divider()
        st.markdown("### ✅ Action Items")

        actions = []

        if result.years_until_target < 99:
            actions.append(f"🎯 **Target retirement: Age {result.target_age}** ({result.years_until_target} years)")
            actions.append(f"💰 **Target portfolio: ${result.required_portfolio:,.0f}** at {target_wr*100:.1f}% WR")

            if result.target_age < 65:
                gap = 65 - result.target_age
                actions.append(f"🏥 **{gap} years without Medicare** - budget for ACA/private insurance")

            if result.target_age < scenario.primary.ss_claiming_age:
                ss_gap = scenario.primary.ss_claiming_age - result.target_age
                bridge = portfolio_income_needed * ss_gap
                actions.append(f"📅 **{ss_gap} years without SS** - need ${bridge:,.0f} to bridge the gap")

        else:
            actions.append("⚠️ **Increase savings rate** to reach target")
            actions.append("📉 **Consider adjusting targets** (higher WR or lower income)")
            actions.append("🕐 **Extend working years** if possible")

        # Always add
        actions.append("📊 **Run stress tests** to validate plan robustness")
        actions.append("💼 **Consider bridge income** to reduce early withdrawal needs")

        for action in actions:
            st.markdown(f"- {action}")

    return {"status": "rendered"}


def render_retirement_readiness_analyzer(scenario, simulation_result=None) -> dict:
    """Render retirement readiness and timing analyzer.

    Args:
        scenario: The retirement scenario
        simulation_result: Optional Monte Carlo simulation result for probabilistic projections
    """
    st.subheader("🎯 Retirement Readiness Analyzer")
    st.caption("Find out when you can safely retire based on YOUR targets")

    # Show simulation status
    if simulation_result:
        success_rate, _ = get_success_rate(simulation_result)
        st.success(f"✅ **Using Monte Carlo results** ({simulation_result.num_simulations:,} scenarios, {success_rate*100:.1f}% success)")
    else:
        st.warning("⚠️ **Projections use deterministic estimates** - Run Monte Carlo simulation for probabilistic results")

    st.markdown("""
    **This tool answers:**
    - 🗓️ When is the earliest I can safely retire?
    - 💰 What will my portfolio be at different retirement ages?
    - 📊 What's my estimated success rate at each age?
    - ⚠️ What are the risks of early retirement?
    """)

    st.divider()

    # Current situation summary - use simulation results if available
    st.markdown("### 📊 Your Current Situation")

    # Get projections using simulation-aware utility
    current_proj = project_portfolio_at_retirement(scenario, simulation_result)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Current Age", scenario.primary.current_age)
    c2.metric("Portfolio", f"${scenario.total_balance:,.0f}")
    c3.metric("Annual Savings", f"${sum(a.annual_contribution for a in scenario.accounts):,.0f}")
    c4.metric("Planned Expenses", f"${scenario.annual_expenses:,.0f}")

    # Show simulation-based projections if available
    if current_proj.is_simulation_based:
        st.markdown("#### 📈 Monte Carlo Portfolio Projections at Retirement")
        c1, c2, c3 = st.columns(3)
        c1.metric("5th %ile (Worst)", f"${current_proj.value_p5:,.0f}" if current_proj.value_p5 else "N/A")
        c2.metric("50th %ile (Median)", f"${current_proj.value:,.0f}")
        c3.metric("95th %ile (Best)", f"${current_proj.value_p95:,.0f}" if current_proj.value_p95 else "N/A")
        st.caption(format_projection_source(current_proj.method, current_proj.num_simulations))

    st.divider()

    # Target configuration
    st.markdown("### 🎯 Set Your Targets")

    c1, c2, c3 = st.columns(3)

    with c1:
        target_success = st.slider(
            "Target Success Rate %",
            min_value=80,
            max_value=99,
            value=90,
            step=5,
            help="Minimum acceptable success rate from Monte Carlo",
            key="readiness_target_success"
        ) / 100

    with c2:
        target_wr = st.slider(
            "Max Withdrawal Rate %",
            min_value=3.0,
            max_value=6.0,
            value=4.0,
            step=0.25,
            help="Maximum withdrawal rate you're comfortable with",
            key="readiness_target_wr"
        ) / 100

    with c3:
        test_from_age = st.number_input(
            "Test From Age",
            min_value=max(50, scenario.primary.current_age + 1),
            max_value=75,
            value=max(55, scenario.primary.current_age + 1),
            help="Earliest age to test",
            key="readiness_test_from_age"
        )

    # Run analysis
    if st.button("🔍 Analyze Retirement Timing", type="primary"):
        with st.spinner("Analyzing retirement timing..."):
            result = analyze_retirement_timing(
                current_age=scenario.primary.current_age,
                current_portfolio=scenario.total_balance,
                annual_contribution=sum(a.annual_contribution for a in scenario.accounts),
                annual_expenses=scenario.annual_expenses,
                ss_benefit_monthly=scenario.primary.estimated_ss_benefit or 2500,
                ss_claiming_age=scenario.primary.ss_claiming_age,
                expected_return=scenario.expected_return,
                inflation_rate=scenario.inflation_rate,
                target_success_rate=target_success,
                target_withdrawal_rate=target_wr,
                life_expectancy=scenario.primary.life_expectancy,
                test_ages=list(range(test_from_age, 76)),
            )

            st.session_state.retirement_timing_result = result
            st.success("✅ Analysis complete!")

    # Display results
    if st.session_state.get('retirement_timing_result'):
        result = st.session_state.retirement_timing_result

        st.divider()

        # Key recommendations
        st.markdown("### 🎯 Recommendations")

        c1, c2, c3 = st.columns(3)

        with c1:
            if result.earliest_safe_age > 0:
                years_away = result.earliest_safe_age - scenario.primary.current_age
                st.metric(
                    "Earliest Safe Age",
                    result.earliest_safe_age,
                    delta=f"In {years_away} years",
                    help="Earliest age meeting all your targets"
                )
            else:
                st.metric("Earliest Safe Age", "Not Found", help="No tested age meets your targets")

        with c2:
            if result.conservative_age > 0:
                st.metric(
                    "Conservative Option",
                    result.conservative_age,
                    help="Age with 95%+ success rate"
                )
            else:
                st.metric("Conservative Option", "N/A")

        with c3:
            st.metric(
                "Current Readiness",
                f"{result.current_readiness_pct:.0f}%",
                help="How close you are to meeting targets"
            )

        # Key insights
        st.markdown("### 💡 Key Insights")
        for insight in result.insights:
            st.markdown(insight)

        st.divider()

        # Results table
        st.markdown("### 📊 Analysis by Retirement Age")

        # Create results dataframe
        results_data = []
        for r in result.results_by_age:
            results_data.append({
                "Age": r.retirement_age,
                "Years Away": r.years_to_retire,
                "Portfolio": f"${r.projected_portfolio:,.0f}",
                "Income": f"${r.annual_income:,.0f}",
                "Coverage": f"{r.income_coverage_pct:.0f}%",
                "Success %": f"{r.estimated_success_rate*100:.0f}%",
                "WR %": f"{r.withdrawal_rate_at_target*100:.1f}%",
                "Sequence Risk": r.sequence_risk_rating,
                "HC Gap": f"{r.healthcare_gap_years}yr" if r.healthcare_gap_years > 0 else "-",
                "Status": "✅ Safe" if r.meets_target else "⚠️",
            })

        df = pd.DataFrame(results_data)

        # Highlight the safe ages
        st.dataframe(df, width="stretch", hide_index=True)

        # Visualization
        st.divider()
        st.markdown("### 📈 Portfolio & Success Rate by Age")

        ages = [r.retirement_age for r in result.results_by_age]
        portfolios = [r.projected_portfolio for r in result.results_by_age]
        success_rates = [r.estimated_success_rate * 100 for r in result.results_by_age]
        meets_target = [r.meets_target for r in result.results_by_age]

        # Create dual-axis chart
        fig = go.Figure()

        # Portfolio bars (colored by meets_target)
        colors = ['rgb(34, 197, 94)' if m else 'rgb(239, 68, 68)' for m in meets_target]
        fig.add_trace(go.Bar(
            x=ages,
            y=portfolios,
            name='Portfolio',
            marker_color=colors,
            yaxis='y',
        ))

        # Success rate line
        fig.add_trace(go.Scatter(
            x=ages,
            y=success_rates,
            name='Success Rate %',
            mode='lines+markers',
            line=dict(color='rgb(59, 130, 246)', width=3),
            yaxis='y2',
        ))

        # Target line
        fig.add_trace(go.Scatter(
            x=ages,
            y=[target_success * 100] * len(ages),
            name=f'Target ({target_success*100:.0f}%)',
            mode='lines',
            line=dict(color='gray', dash='dash'),
            yaxis='y2',
        ))

        fig.update_layout(
            title='Portfolio & Success Rate by Retirement Age',
            xaxis_title='Retirement Age',
            yaxis=dict(
                title='Portfolio ($)',
                side='left',
            ),
            yaxis2=dict(
                title='Success Rate (%)',
                side='right',
                overlaying='y',
                range=[0, 100],
            ),
            hovermode='x unified',
            legend=dict(yanchor="top", y=0.99, xanchor="left", x=0.01),
        )

        # Add vertical line at earliest safe age
        if result.earliest_safe_age > 0:
            fig.add_vline(
                x=result.earliest_safe_age,
                line_dash="dash",
                line_color="green",
            )
            fig.add_annotation(
                x=result.earliest_safe_age, y=1.0, yref="paper",
                text=f"Earliest Safe ({result.earliest_safe_age})",
                showarrow=False, yanchor="bottom", font=dict(size=10, color="green")
            )

        st.plotly_chart(fig, width="stretch")

        # Withdrawal rate chart
        st.markdown("### 📉 Withdrawal Rate by Age")

        withdrawal_rates = [r.withdrawal_rate_at_target * 100 for r in result.results_by_age]

        fig2 = go.Figure()

        fig2.add_trace(go.Scatter(
            x=ages,
            y=withdrawal_rates,
            mode='lines+markers',
            name='Your WR',
            line=dict(color='rgb(239, 68, 68)' if any(w > target_wr * 100 for w in withdrawal_rates) else 'rgb(34, 197, 94)', width=3),
            fill='tozeroy',
            fillcolor='rgba(239, 68, 68, 0.2)' if any(w > target_wr * 100 for w in withdrawal_rates) else 'rgba(34, 197, 94, 0.2)',
        ))

        # Target WR line with right-aligned annotation
        fig2.add_hline(
            y=target_wr * 100,
            line_dash="dash",
            line_color="green",
        )
        fig2.add_annotation(
            x=1.0, xref="paper", y=target_wr * 100,
            text=f"Target Max ({target_wr*100:.0f}%)",
            showarrow=False, xanchor="left", font=dict(size=9, color="green")
        )

        # 4% rule reference
        fig2.add_hline(
            y=4.0,
            line_dash="dot",
            line_color="gray",
        )
        fig2.add_annotation(
            x=1.0, xref="paper", y=4.0,
            text="4% Rule",
            showarrow=False, xanchor="left", font=dict(size=9, color="gray")
        )

        fig2.update_layout(
            title='Required Withdrawal Rate by Retirement Age',
            xaxis_title='Retirement Age',
            yaxis_title='Withdrawal Rate (%)',
            hovermode='x unified',
        )

        st.plotly_chart(fig2, width="stretch")

        # What-if scenarios
        st.divider()
        st.markdown("### 🔮 What If You Want to Retire Earlier?")

        if result.earliest_safe_age > 0:
            earlier_age = result.earliest_safe_age - 5
            if earlier_age >= scenario.primary.current_age + 1:
                earlier_result = next((r for r in result.results_by_age if r.retirement_age == earlier_age), None)

                if earlier_result:
                    # Calculate what would be needed
                    needed_portfolio = scenario.annual_expenses / target_wr
                    gap = needed_portfolio - earlier_result.projected_portfolio
                    years_to_earlier = earlier_age - scenario.primary.current_age

                    st.info(f"""
                    **To retire at age {earlier_age} instead of {result.earliest_safe_age}:**

                    📊 Your projected portfolio at {earlier_age}: **${earlier_result.projected_portfolio:,.0f}**

                    🎯 Portfolio needed for {target_wr*100:.0f}% WR: **${needed_portfolio:,.0f}**

                    📈 Gap to close: **${gap:,.0f}**

                    💰 **Options:**
                    - Increase annual savings by ~${gap/years_to_earlier:,.0f}/year
                    - Reduce retirement expenses by ~${gap * target_wr:,.0f}/year
                    - Accept higher withdrawal rate ({earlier_result.withdrawal_rate_at_target*100:.1f}% vs {target_wr*100:.0f}%)
                    """)

        # Action items
        st.divider()
        st.markdown("### ✅ Action Items")

        actions = []

        if result.earliest_safe_age > 0:
            actions.append(f"🎯 **Target retirement at age {result.earliest_safe_age}** - this is your earliest safe option")

            if result.earliest_safe_age < 65:
                gap = 65 - result.earliest_safe_age
                actions.append(f"🏥 **Plan for {gap} years of healthcare before Medicare** - budget $10-15K/year")

            if result.earliest_safe_age < scenario.primary.ss_claiming_age:
                ss_gap = scenario.primary.ss_claiming_age - result.earliest_safe_age
                actions.append(f"📅 **{ss_gap} years without SS** - ensure portfolio can cover full expenses initially")
        else:
            actions.append("⚠️ **Increase savings rate** - current trajectory doesn't meet your targets")
            actions.append("📉 **Consider reducing planned retirement expenses**")
            actions.append("📊 **Explore part-time work in early retirement (bridge income)**")

        if result.additional_savings_needed > 0:
            actions.append(f"💰 **Save additional ${result.additional_savings_needed:,.0f}** to retire at earliest tested age")

        for action in actions:
            st.markdown(f"- {action}")

    return {"status": "rendered"}
