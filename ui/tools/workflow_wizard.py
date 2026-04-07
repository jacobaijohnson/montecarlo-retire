"""
Guided Workflow Wizard - "What are you trying to solve?"

Helps users discover which tools/suites to use based on their retirement planning goals.
Reduces cognitive load by guiding users through a structured decision process.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING

import streamlit as st

if TYPE_CHECKING:
    from retire.models.scenario import Scenario


class GoalCategory(str, Enum):
    """Categories of retirement planning goals."""
    TAX_OPTIMIZATION = "tax_optimization"
    INCOME_PLANNING = "income_planning"
    RISK_PROTECTION = "risk_protection"
    EARLY_RETIREMENT = "early_retirement"
    RETIREMENT_TIMING = "retirement_timing"
    HEALTHCARE = "healthcare"
    FAMILY_LEGACY = "family_legacy"


@dataclass
class ToolRecommendation:
    """A recommended tool with context."""
    tool_id: str
    tool_name: str
    description: str
    reason: str
    priority: int = 1  # 1 = primary recommendation, 2 = secondary, 3 = supplementary


@dataclass
class GoalDefinition:
    """Definition of a retirement planning goal."""
    id: GoalCategory
    title: str
    icon: str
    question: str
    description: str
    tools: list[ToolRecommendation] = field(default_factory=list)


# Define all goals with their recommended tools
RETIREMENT_GOALS = {
    GoalCategory.TAX_OPTIMIZATION: GoalDefinition(
        id=GoalCategory.TAX_OPTIMIZATION,
        title="Minimize Taxes",
        icon="💵",
        question="Are you paying too much in taxes?",
        description="Optimize Roth conversions, RMDs, asset location, and state taxes",
        tools=[
            ToolRecommendation(
                tool_id="tax_suite",
                tool_name="💵 Tax Strategy Suite",
                description="Complete tax optimization dashboard",
                reason="Combines all tax tools in one place with cross-tool insights",
                priority=1,
            ),
            ToolRecommendation(
                tool_id="tax_brackets",
                tool_name="💵 Tax Bracket Optimizer",
                description="Fill lower brackets strategically",
                reason="Most impactful single tax strategy for most people",
                priority=2,
            ),
            ToolRecommendation(
                tool_id="roth_ladder",
                tool_name="🪜 Roth Conversion Ladder",
                description="5-year seasoning for penalty-free access",
                reason="Critical for early retirees accessing funds before 59½",
                priority=2,
            ),
        ],
    ),
    GoalCategory.INCOME_PLANNING: GoalDefinition(
        id=GoalCategory.INCOME_PLANNING,
        title="Maximize Income",
        icon="💰",
        question="Will you have enough income in retirement?",
        description="Optimize Social Security, pensions, and withdrawal strategies",
        tools=[
            ToolRecommendation(
                tool_id="income_suite",
                tool_name="💰 Income Planning Suite",
                description="Unified income planning dashboard",
                reason="See all income sources together with gap analysis",
                priority=1,
            ),
            ToolRecommendation(
                tool_id="ss_optimizer",
                tool_name="📅 Social Security Optimizer",
                description="Find optimal claiming age",
                reason="Claiming at 70 vs 62 can increase benefits by 77%",
                priority=2,
            ),
            ToolRecommendation(
                tool_id="bridge_income",
                tool_name="💼 Bridge Income",
                description="Part-time work in early retirement",
                reason="Reduces portfolio strain before Social Security starts",
                priority=3,
            ),
        ],
    ),
    GoalCategory.RISK_PROTECTION: GoalDefinition(
        id=GoalCategory.RISK_PROTECTION,
        title="Protect Against Market Crashes",
        icon="🛡️",
        question="Worried about a market crash ruining your retirement?",
        description="Build buffers and strategies to survive sequence-of-returns risk",
        tools=[
            ToolRecommendation(
                tool_id="risk_suite",
                tool_name="🛡️ Risk Management Suite",
                description="Complete risk protection dashboard",
                reason="Combines bucket strategy, emergency fund, and spending controls",
                priority=1,
            ),
            ToolRecommendation(
                tool_id="bucket",
                tool_name="🪣 Bucket Strategy",
                description="Segment portfolio by time horizon",
                reason="Cash bucket prevents selling stocks during crashes",
                priority=2,
            ),
            ToolRecommendation(
                tool_id="emergency",
                tool_name="🛡️ Emergency Fund",
                description="Cash buffer planning",
                reason="1-2 years of expenses in cash provides peace of mind",
                priority=2,
            ),
        ],
    ),
    GoalCategory.EARLY_RETIREMENT: GoalDefinition(
        id=GoalCategory.EARLY_RETIREMENT,
        title="Retire Early (Before 59½)",
        icon="🏃",
        question="Want to retire before the traditional age?",
        description="Access retirement funds penalty-free and bridge to Social Security",
        tools=[
            ToolRecommendation(
                tool_id="early_roadmap",
                tool_name="🗺️ Early Retirement Roadmap",
                description="Map your journey from early retirement through SS",
                reason="Comprehensive plan for the pre-59½ period",
                priority=1,
            ),
            ToolRecommendation(
                tool_id="sepp_72t",
                tool_name="🔓 SEPP/72(t) Calculator",
                description="Penalty-free early IRA access",
                reason="Legal way to access IRA before 59½ without penalty",
                priority=1,
            ),
            ToolRecommendation(
                tool_id="roth_ladder",
                tool_name="🪜 Roth Conversion Ladder",
                description="5-year seasoning strategy",
                reason="Convert now, access penalty-free in 5 years",
                priority=2,
            ),
            ToolRecommendation(
                tool_id="bridge_income",
                tool_name="💼 Bridge Income",
                description="Part-time work planning",
                reason="Extends runway and reduces sequence risk",
                priority=3,
            ),
        ],
    ),
    GoalCategory.RETIREMENT_TIMING: GoalDefinition(
        id=GoalCategory.RETIREMENT_TIMING,
        title="When Can I Retire?",
        icon="🎯",
        question="Not sure if you can afford to retire yet?",
        description="Calculate your earliest safe retirement date",
        tools=[
            ToolRecommendation(
                tool_id="retirement_timing",
                tool_name="🎯 Retirement Timing Analyzer",
                description="Find your earliest safe retirement age",
                reason="Shows when your savings can support your lifestyle",
                priority=1,
            ),
            ToolRecommendation(
                tool_id="target_calculator",
                tool_name="🎯 Target Calculator",
                description="Set income goals, find when you'll reach them",
                reason="Work backwards from your income needs",
                priority=2,
            ),
            ToolRecommendation(
                tool_id="catch_up",
                tool_name="🚀 Catch-Up Contributions",
                description="Maximize savings at 50+",
                reason="Extra $7,500/year in 401k if you're 50+",
                priority=3,
            ),
        ],
    ),
    GoalCategory.HEALTHCARE: GoalDefinition(
        id=GoalCategory.HEALTHCARE,
        title="Plan for Healthcare Costs",
        icon="🏥",
        question="Concerned about healthcare costs in retirement?",
        description="Plan for pre-Medicare gap, LTC, and HSA optimization",
        tools=[
            ToolRecommendation(
                tool_id="healthcare",
                tool_name="🏥 Healthcare Calculator",
                description="Pre-65 and Medicare planning",
                reason="Healthcare is often the biggest expense gap before Medicare",
                priority=1,
            ),
            ToolRecommendation(
                tool_id="hsa",
                tool_name="💊 HSA Optimizer",
                description="Triple tax advantage strategy",
                reason="Best account for healthcare - tax-free in, growth, and out",
                priority=1,
            ),
            ToolRecommendation(
                tool_id="ltc",
                tool_name="🏥 Long-Term Care",
                description="70% of people 65+ need LTC",
                reason="Planning now prevents devastating out-of-pocket costs",
                priority=2,
            ),
            ToolRecommendation(
                tool_id="irmaa",
                tool_name="💰 IRMAA Optimizer",
                description="Avoid Medicare surcharges",
                reason="Income management prevents costly Medicare penalties",
                priority=3,
            ),
        ],
    ),
    GoalCategory.FAMILY_LEGACY: GoalDefinition(
        id=GoalCategory.FAMILY_LEGACY,
        title="Plan for Family & Legacy",
        icon="👨‍👩‍👧",
        question="Want to protect your spouse or leave an inheritance?",
        description="Survivor planning, estate strategies, and SECURE Act planning",
        tools=[
            ToolRecommendation(
                tool_id="spouse",
                tool_name="👫 Spouse Scenarios",
                description="What if one spouse dies early?",
                reason="Plan for the survivor's financial security",
                priority=1,
            ),
            ToolRecommendation(
                tool_id="estate",
                tool_name="🏛️ Estate Planning",
                description="SECURE Act & inheritance planning",
                reason="10-year rule changed everything for IRA beneficiaries",
                priority=1,
            ),
        ],
    ),
}


def render_workflow_wizard(scenario: "Scenario") -> str | None:
    """
    Render the guided workflow wizard.

    Returns the recommended tool_id if user selects a goal, None otherwise.
    """
    # Check if wizard should be shown
    if st.session_state.get("wizard_dismissed"):
        return None

    # Wizard header
    st.markdown("### 🧭 What Are You Trying to Solve?")
    st.markdown("""
    *Not sure where to start? Tell us your main concern and we'll guide you to the right tools.*
    """)

    # Create a grid of goal cards
    cols = st.columns(4)

    selected_goal = None
    goal_list = list(RETIREMENT_GOALS.values())

    for idx, goal in enumerate(goal_list):
        col_idx = idx % 4
        with cols[col_idx]:
            # Create a card-like button for each goal
            if st.button(
                f"{goal.icon}\n\n**{goal.title}**",
                key=f"wizard_goal_{goal.id.value}",
                help=goal.description,
                width="stretch",
            ):
                selected_goal = goal.id
                st.session_state.selected_wizard_goal = goal.id
                break

    # If a goal was just selected or is already in session state
    active_goal = selected_goal or st.session_state.get("selected_wizard_goal")

    if active_goal:
        goal_def = RETIREMENT_GOALS[active_goal]

        st.divider()

        # Show the selected goal with recommendations
        st.markdown(f"## {goal_def.icon} {goal_def.title}")
        st.markdown(f"*{goal_def.description}*")

        st.markdown("### 📋 Recommended Tools")

        # Sort tools by priority
        sorted_tools = sorted(goal_def.tools, key=lambda t: t.priority)

        # Primary recommendations
        primary = [t for t in sorted_tools if t.priority == 1]
        secondary = [t for t in sorted_tools if t.priority == 2]
        supplementary = [t for t in sorted_tools if t.priority == 3]

        selected_tool_id = None

        if primary:
            st.markdown("**⭐ Start Here:**")
            for tool in primary:
                col1, col2 = st.columns([3, 1])
                with col1:
                    st.markdown(f"**{tool.tool_name}**")
                    st.caption(f"💡 {tool.reason}")
                with col2:
                    if st.button("Open →", key=f"wizard_open_{tool.tool_id}", type="primary"):
                        selected_tool_id = tool.tool_id
                        st.session_state.selected_planning_tool = tool.tool_id
                        st.session_state.selected_wizard_goal = None  # Clear wizard state

        if secondary:
            st.markdown("**📌 Also Consider:**")
            for tool in secondary:
                col1, col2 = st.columns([3, 1])
                with col1:
                    st.markdown(f"**{tool.tool_name}**")
                    st.caption(f"💡 {tool.reason}")
                with col2:
                    if st.button("Open →", key=f"wizard_open_{tool.tool_id}"):
                        selected_tool_id = tool.tool_id
                        st.session_state.selected_planning_tool = tool.tool_id
                        st.session_state.selected_wizard_goal = None

        if supplementary:
            with st.expander("📎 Additional Tools"):
                for tool in supplementary:
                    col1, col2 = st.columns([3, 1])
                    with col1:
                        st.markdown(f"**{tool.tool_name}**")
                        st.caption(f"💡 {tool.reason}")
                    with col2:
                        if st.button("Open →", key=f"wizard_open_{tool.tool_id}"):
                            selected_tool_id = tool.tool_id
                            st.session_state.selected_planning_tool = tool.tool_id
                            st.session_state.selected_wizard_goal = None

        # Back and dismiss buttons
        st.markdown("")
        col1, col2, col3 = st.columns([1, 1, 2])
        with col1:
            if st.button("← Back", key="wizard_back"):
                st.session_state.selected_wizard_goal = None
                st.rerun()
        with col2:
            if st.button("Hide Wizard", key="wizard_dismiss"):
                st.session_state.wizard_dismissed = True
                st.session_state.selected_wizard_goal = None
                st.rerun()

        if selected_tool_id:
            return selected_tool_id

    else:
        # Show dismiss option when no goal selected
        st.markdown("")
        col1, col2 = st.columns([1, 4])
        with col1:
            if st.button("Skip to Tools →", key="wizard_skip"):
                st.session_state.wizard_dismissed = True
                st.rerun()
        with col2:
            st.caption("Or click a goal above to get personalized recommendations")

    return None


def render_wizard_trigger_button() -> bool:
    """
    Render a small button to re-open the wizard.

    Returns True if wizard should be shown.
    """
    if st.session_state.get("wizard_dismissed"):
        if st.button("🧭 Help Me Choose", key="wizard_reopen", help="Open guided tool selection"):
            st.session_state.wizard_dismissed = False
            st.session_state.selected_wizard_goal = None
            return True
    return False


def get_personalized_recommendations(scenario: "Scenario") -> list[tuple[GoalCategory, str]]:
    """
    Analyze scenario and return personalized goal recommendations with reasons.

    Returns list of (GoalCategory, reason) tuples.
    """
    recommendations = []

    current_age = scenario.primary.current_age
    retirement_age = scenario.primary.retirement_age
    years_to_retirement = retirement_age - current_age

    # Early retirement detection
    if retirement_age < 55:
        recommendations.append((
            GoalCategory.EARLY_RETIREMENT,
            f"You're planning to retire at {retirement_age}, which is before 59½. Early access strategies are critical."
        ))

    # Tax optimization if high pre-tax balance
    pretax_pct = (scenario.pretax_balance / scenario.total_balance * 100) if scenario.total_balance > 0 else 0
    if pretax_pct > 60:
        recommendations.append((
            GoalCategory.TAX_OPTIMIZATION,
            f"{pretax_pct:.0f}% of your portfolio is pre-tax. Tax-deferred accounts will face RMDs and potential IRMAA."
        ))

    # Risk protection if near retirement
    if years_to_retirement < 5:
        recommendations.append((
            GoalCategory.RISK_PROTECTION,
            f"You're {years_to_retirement} years from retirement. Sequence-of-returns risk is highest near retirement."
        ))

    # Income planning if SS claiming age is not optimized
    ss_age = scenario.primary.ss_claiming_age
    if ss_age < 67:
        recommendations.append((
            GoalCategory.INCOME_PLANNING,
            f"You're claiming Social Security at {ss_age}. Delaying could significantly increase lifetime benefits."
        ))

    # Healthcare if retiring before 65
    if retirement_age < 65:
        recommendations.append((
            GoalCategory.HEALTHCARE,
            f"You'll retire at {retirement_age}, {65 - retirement_age} years before Medicare. Healthcare planning is essential."
        ))

    # Retirement timing if far from retirement
    if years_to_retirement > 10:
        recommendations.append((
            GoalCategory.RETIREMENT_TIMING,
            f"With {years_to_retirement} years to retirement, understanding your target date helps optimize savings."
        ))

    # Family/Legacy if spouse exists
    if scenario.spouse:
        recommendations.append((
            GoalCategory.FAMILY_LEGACY,
            "With a spouse, survivor planning ensures the surviving partner is protected."
        ))

    return recommendations[:3]  # Return top 3


def render_personalized_insights(scenario: "Scenario") -> None:
    """Render personalized insights based on scenario analysis."""
    recommendations = get_personalized_recommendations(scenario)

    if not recommendations:
        return

    st.markdown("### 💡 Based on Your Scenario")

    for goal_cat, reason in recommendations:
        goal_def = RETIREMENT_GOALS[goal_cat]

        with st.expander(f"{goal_def.icon} **{goal_def.title}** - Click to explore", expanded=False):
            st.markdown(f"*{reason}*")

            # Show top tool for this goal
            if goal_def.tools:
                top_tool = min(goal_def.tools, key=lambda t: t.priority)
                col1, col2 = st.columns([3, 1])
                with col1:
                    st.markdown(f"**Recommended:** {top_tool.tool_name}")
                    st.caption(top_tool.description)
                with col2:
                    if st.button("Open", key=f"insight_{goal_cat.value}"):
                        st.session_state.selected_planning_tool = top_tool.tool_id
                        st.rerun()
