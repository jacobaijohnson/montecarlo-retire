"""
Report generator for retirement planning.

Generates printable, ELI5-compliant reports with:
- Executive summary
- Key metrics and charts
- Sequence risk analysis (15-year critical period)
- Glide path recommendations
- Stress test results
- Actionable recommendations
- Clear explanations
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional, TYPE_CHECKING

import streamlit as st
import plotly.graph_objects as go

if TYPE_CHECKING:
    from retire.models.scenario import Scenario
    from retire.models.simulation import SimulationResult


@dataclass
class ReportSection:
    """A section of the report."""

    title: str
    icon: str = ""
    summary: str = ""
    metrics: list = field(default_factory=list)
    charts: list = field(default_factory=list)
    recommendations: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    details: dict = field(default_factory=dict)


@dataclass
class Report:
    """A complete retirement report."""

    title: str
    generated_at: datetime
    scenario_name: str
    sections: list[ReportSection] = field(default_factory=list)
    executive_summary: str = ""
    key_metrics: dict = field(default_factory=dict)
    action_items: list = field(default_factory=list)
    # New fields for enhanced report
    sequence_risk_summary: dict = field(default_factory=dict)
    glide_path_recommendation: str = ""
    stress_test_summary: dict = field(default_factory=dict)
    # REQ-015: SEC/FINRA compliance disclaimer
    disclaimer: str = ""


class ReportGenerator:
    """
    Generates comprehensive retirement reports.

    Reports are designed to be:
    - Printable (clean formatting)
    - ELI5 (Explain Like I'm 5 - simple language)
    - KISS (Keep It Simple, Stupid)
    - Actionable (clear recommendations)
    """

    def __init__(
        self,
        scenario: "Scenario",
        result: Optional["SimulationResult"] = None,
        stress_results: Optional[dict] = None,
        sensitivity_results: Optional[dict] = None,
    ):
        self.scenario = scenario
        self.result = result
        self.stress_results = stress_results
        self.sensitivity_results = sensitivity_results

    def generate_report(self) -> Report:
        """Generate a complete report."""
        report = Report(
            title=f"Retirement Plan Report: {self.scenario.name}",
            generated_at=datetime.now(),
            scenario_name=self.scenario.name,
        )

        # NOTE: Report sections are statically defined. New simulation metrics
        # require manual addition to this file.
        report.sections = [
            self._generate_overview_section(),
            self._generate_income_section(),
            self._generate_risk_section(),
            self._generate_sequence_risk_section(),
            self._generate_stress_test_section(),
            self._generate_recommendations_section(),
        ]

        # Generate executive summary
        report.executive_summary = self._generate_executive_summary()

        # Key metrics
        report.key_metrics = self._get_key_metrics()

        # Action items
        report.action_items = self._get_action_items()

        # Sequence risk summary
        report.sequence_risk_summary = self._get_sequence_risk_summary()

        # Glide path recommendation
        report.glide_path_recommendation = self._get_glide_path_recommendation()

        # Stress test summary
        report.stress_test_summary = self._get_stress_test_summary()

        # REQ-015: SEC/FINRA compliance disclaimer
        from retire.constants import DISCLAIMER_TEXT
        report.disclaimer = DISCLAIMER_TEXT

        return report

    def _generate_overview_section(self) -> ReportSection:
        """Generate the overview section."""
        s = self.scenario
        r = self.result

        # Success status
        if r and r.success_rate >= 0.90:
            status = "✅ On track for retirement"
            summary = f"Your plan has a {r.success_rate*100:.0f}% chance of success."
        elif r and r.success_rate >= 0.75:
            status = "⚠️ Some adjustments needed"
            summary = f"Your plan has a {r.success_rate*100:.0f}% chance of success. Consider the recommendations below."
        elif r:
            status = "❌ Significant changes needed"
            summary = f"Your plan has only a {r.success_rate*100:.0f}% chance of success. Review and adjust."
        else:
            status = "❓ Run simulation for analysis"
            summary = "Run a Monte Carlo simulation to see your success rate."

        metrics = [
            ("Current Age", s.primary.current_age),
            ("Retirement Age", s.primary.retirement_age),
            ("Life Expectancy", s.primary.life_expectancy),
            ("Total Savings", f"${s.total_balance:,.0f}"),
            ("Annual Expenses", f"${s.annual_expenses:,.0f}"),
            ("Withdrawal Rate", f"{s.withdrawal_rate*100:.1f}%"),
        ]

        if r:
            metrics.extend([
                ("Success Rate", f"{r.success_rate*100:.1f}%"),
                ("Safe Withdrawal Rate", f"{r.safe_withdrawal_rate_90*100:.2f}%" if r.safe_withdrawal_rate_90 else "N/A"),
            ])

        return ReportSection(
            title=status,
            icon="📊",
            summary=summary,
            metrics=metrics,
        )

    def _generate_income_section(self) -> ReportSection:
        """Generate the income breakdown section."""
        s = self.scenario

        # Calculate income sources
        ss_annual = (s.primary.estimated_ss_benefit or 0) * 12
        spouse_ss = 0
        if s.spouse and s.spouse.estimated_ss_benefit:
            spouse_ss = s.spouse.estimated_ss_benefit * 12

        # Project portfolio to retirement
        years = s.primary.retirement_age - s.primary.current_age
        if s.expected_return > 0 and years > 0:
            g = (1 + s.expected_return) ** years
            contrib = sum(a.annual_contribution for a in s.accounts)
            retirement_portfolio = s.total_balance * g + contrib * ((g - 1) / s.expected_return)
        else:
            retirement_portfolio = s.total_balance

        portfolio_income = retirement_portfolio * s.withdrawal_rate
        total_income = portfolio_income + ss_annual + spouse_ss
        coverage = (total_income / s.annual_expenses * 100) if s.annual_expenses > 0 else 100

        metrics = [
            ("Portfolio at Retirement", f"${retirement_portfolio:,.0f}"),
            ("Portfolio Withdrawals", f"${portfolio_income:,.0f}/yr"),
            ("Social Security", f"${ss_annual:,.0f}/yr"),
        ]
        if spouse_ss:
            metrics.append(("Spouse SS", f"${spouse_ss:,.0f}/yr"))
        metrics.extend([
            ("Total Income", f"${total_income:,.0f}/yr"),
            ("Coverage", f"{coverage:.0f}%"),
        ])

        summary = f"At retirement, you'll have ${total_income:,.0f}/yr income"
        if coverage >= 100:
            summary += f" - {coverage-100:.0f}% buffer above expenses!"
        else:
            summary += f" - {100-coverage:.0f}% gap to cover."

        return ReportSection(
            title="Income Breakdown",
            icon="💰",
            summary=summary,
            metrics=metrics,
        )

    def _generate_risk_section(self) -> ReportSection:
        """Generate the risk analysis section."""
        r = self.result
        s = self.scenario

        if not r:
            return ReportSection(
                title="Risk Analysis",
                icon="⚡",
                summary="Run a simulation to see risk analysis.",
            )

        warnings = []

        # Check withdrawal rate
        swr = r.safe_withdrawal_rate_90 if r.safe_withdrawal_rate_90 else 0.04
        if s.withdrawal_rate > swr:
            excess = (s.withdrawal_rate - swr) * 100
            warnings.append(f"Your withdrawal rate ({s.withdrawal_rate*100:.1f}%) is {excess:.1f}% above the safe rate ({swr*100:.1f}%).")

        # Check 5th percentile
        if r.percentile_5_balance <= 0:
            warnings.append("In bad market scenarios (5th percentile), you could run out of money.")

        # Check success rate
        if r.success_rate < 0.90:
            warnings.append(f"Success rate ({r.success_rate*100:.0f}%) is below the recommended 90%.")

        metrics = [
            ("Worst Case (5th %ile)", f"${r.percentile_5_balance:,.0f}"),
            ("Median Outcome", f"${r.median_final_balance:,.0f}"),
            ("Best Case (95th %ile)", f"${r.percentile_95_balance:,.0f}"),
            ("Failure Rate", f"{(1-r.success_rate)*100:.1f}%"),
        ]

        if warnings:
            summary = f"⚠️ {len(warnings)} risk factor(s) identified"
        else:
            summary = "✅ Risk factors are within acceptable ranges"

        return ReportSection(
            title="Risk Analysis",
            icon="⚡",
            summary=summary,
            metrics=metrics,
            warnings=warnings,
        )

    def _generate_sequence_risk_section(self) -> ReportSection:
        """Generate the sequence-of-returns risk section with 15-year critical period."""
        r = self.result
        s = self.scenario

        if not r or not hasattr(r, 'ruin_probability_by_year') or not r.ruin_probability_by_year:
            return ReportSection(
                title="Sequence Risk (15-Year Critical Period)",
                icon="📉",
                summary="Run a simulation to see sequence risk analysis.",
            )

        # Calculate risks at checkpoints
        retirement_year = s.primary.retirement_age - s.primary.current_age

        risk_5yr = 0
        if retirement_year + 5 < len(r.ruin_probability_by_year):
            risk_5yr = r.ruin_probability_by_year[retirement_year + 5]

        risk_10yr = 0
        if retirement_year + 10 < len(r.ruin_probability_by_year):
            risk_10yr = r.ruin_probability_by_year[retirement_year + 10]

        risk_15yr = 0
        if retirement_year + 15 < len(r.ruin_probability_by_year):
            risk_15yr = r.ruin_probability_by_year[retirement_year + 15]

        # Determine status and recommendations
        warnings = []
        recommendations = []

        if risk_15yr > 0.15:
            warnings.append(f"CRITICAL: {risk_15yr*100:.1f}% risk of ruin in first 15 years")
            recommendations.append("🔴 Reduce withdrawal rate or increase savings immediately")
            recommendations.append("🔴 Use Rising Equity or Bond Tent glide path")
            recommendations.append("🔴 Build 2-3 years of expenses in cash/bonds")
        elif risk_15yr > 0.08:
            warnings.append(f"ELEVATED: {risk_15yr*100:.1f}% risk in critical 15-year period")
            recommendations.append("🟡 Consider delaying retirement by 1-2 years")
            recommendations.append("🟡 Plan for 10-20% spending flexibility")
        else:
            recommendations.append("🟢 Your plan has good sequence risk protection")
            recommendations.append("🟢 Still consider Rising Equity glide path for extra safety")

        metrics = [
            ("5-Year Risk", f"{risk_5yr*100:.1f}%"),
            ("10-Year Risk", f"{risk_10yr*100:.1f}%"),
            ("15-Year Risk (Critical)", f"{risk_15yr*100:.1f}%"),
        ]

        # Summary based on risk level
        if risk_15yr > 0.10:
            summary = f"⚠️ HIGH sequence risk: {risk_15yr*100:.1f}% chance of problems in critical first 15 years"
        elif risk_15yr > 0.05:
            summary = f"📊 MODERATE sequence risk: {risk_15yr*100:.1f}% in first 15 years - consider adjustments"
        else:
            summary = f"✅ LOW sequence risk: {risk_15yr*100:.1f}% in first 15 years"

        return ReportSection(
            title="Sequence Risk (15-Year Critical Period)",
            icon="📉",
            summary=summary,
            metrics=metrics,
            warnings=warnings,
            recommendations=recommendations,
            details={
                "risk_5yr": risk_5yr,
                "risk_10yr": risk_10yr,
                "risk_15yr": risk_15yr,
            }
        )

    def _generate_stress_test_section(self) -> ReportSection:
        """Generate stress test results section."""
        if not self.stress_results:
            return ReportSection(
                title="Historical Stress Test",
                icon="🔥",
                summary="Run stress tests in the Stress Test tab to see how your plan performs against historical crises.",
            )

        # Analyze stress test results
        total_scenarios = len(self.stress_results)
        passed = sum(1 for r in self.stress_results.values() if not r.ran_out_of_money)
        failed = total_scenarios - passed

        # Find worst and best scenarios
        worst = min(self.stress_results.values(), key=lambda x: x.ending_portfolio)
        best = max(self.stress_results.values(), key=lambda x: x.ending_portfolio)

        metrics = [
            ("Scenarios Tested", total_scenarios),
            ("Survived", f"{passed}/{total_scenarios}"),
            ("Failed", failed),
            ("Worst Ending", f"${worst.ending_portfolio:,.0f}"),
        ]

        warnings = []
        recommendations = []

        if failed > 0:
            failed_names = [r.scenario_name for r in self.stress_results.values() if r.ran_out_of_money]
            warnings.append(f"Plan failed in: {', '.join(failed_names)}")
            recommendations.append("🔴 Build more buffer before retiring")
            recommendations.append("🔴 Use guardrails strategy for automatic spending adjustments")

        if passed == total_scenarios:
            summary = f"✅ EXCELLENT: Survived all {total_scenarios} historical crisis scenarios"
        elif passed >= total_scenarios * 0.7:
            summary = f"⚠️ MARGINAL: Survived {passed}/{total_scenarios} scenarios - some risk"
        else:
            summary = f"❌ HIGH RISK: Only survived {passed}/{total_scenarios} scenarios"

        return ReportSection(
            title="Historical Stress Test",
            icon="🔥",
            summary=summary,
            metrics=metrics,
            warnings=warnings,
            recommendations=recommendations,
            details={
                "passed": passed,
                "failed": failed,
                "worst_scenario": worst.scenario_name,
                "best_scenario": best.scenario_name,
            }
        )

    def _generate_recommendations_section(self) -> ReportSection:
        """Generate actionable recommendations."""
        s = self.scenario
        r = self.result

        recommendations = []

        # Based on simulation results
        if r:
            if r.success_rate < 0.90:
                gap = 0.90 - r.success_rate
                if s.withdrawal_rate > 0.04:
                    recommendations.append(f"📉 **Reduce withdrawal rate** from {s.withdrawal_rate*100:.1f}% to 4% or less")
                recommendations.append("💰 **Save more** before retirement to build a larger portfolio")
                recommendations.append("📅 **Consider working longer** - even 1-2 years helps significantly")

            if r.safe_withdrawal_rate_90 and s.withdrawal_rate > r.safe_withdrawal_rate_90:
                safe_income = s.total_balance * r.safe_withdrawal_rate_90
                recommendations.append(f"🎯 **Safe income from portfolio**: ${safe_income:,.0f}/yr at {r.safe_withdrawal_rate_90*100:.2f}%")

        # Based on scenario
        if s.primary.retirement_age < 65:
            years_gap = 65 - s.primary.retirement_age
            recommendations.append(f"🏥 **Plan for {years_gap} years of healthcare** before Medicare (age 65)")

        if s.primary.ss_claiming_age < 70:
            recommendations.append("📅 **Consider delaying Social Security** to 70 for maximum benefit (+8%/yr from 67)")

        # HSA
        if s.hsa_balance < 50000:
            recommendations.append("💊 **Max out HSA contributions** - triple tax advantage for healthcare")

        # Roth
        if s.roth_balance < s.total_balance * 0.2:
            recommendations.append("🔄 **Consider Roth conversions** - tax-free withdrawals help with IRMAA")

        return ReportSection(
            title="Action Items",
            icon="✅",
            summary=f"{len(recommendations)} recommendations to improve your plan",
            recommendations=recommendations,
        )

    def _generate_executive_summary(self) -> str:
        """Generate a simple executive summary."""
        s = self.scenario
        r = self.result

        lines = [
            f"**{s.name}** - Retirement Plan Summary",
            "",
            f"You are **{s.primary.current_age} years old** planning to retire at **{s.primary.retirement_age}**.",
            f"You have **${s.total_balance:,.0f}** saved and need **${s.annual_expenses:,.0f}/year** to live on.",
            "",
        ]

        if r:
            if r.success_rate >= 0.90:
                lines.append(f"✅ **Good news!** Your plan has a **{r.success_rate*100:.0f}% chance of success**.")
            elif r.success_rate >= 0.75:
                lines.append(f"⚠️ Your plan has a **{r.success_rate*100:.0f}% chance of success**. Some adjustments recommended.")
            else:
                lines.append(f"❌ Your plan has only a **{r.success_rate*100:.0f}% chance of success**. Changes needed.")

        return "\n".join(lines)

    def _get_key_metrics(self) -> dict:
        """Get key metrics for quick reference."""
        s = self.scenario
        r = self.result

        return {
            "age": s.primary.current_age,
            "retirement_age": s.primary.retirement_age,
            "portfolio": s.total_balance,
            "expenses": s.annual_expenses,
            "withdrawal_rate": s.withdrawal_rate,
            "success_rate": r.success_rate if r else None,
            "safe_wr": r.safe_withdrawal_rate_90 if r else None,
        }

    def _get_action_items(self) -> list:
        """Get prioritized action items."""
        items = []
        s = self.scenario
        r = self.result

        # Immediate actions
        if not r:
            items.append({
                "priority": "HIGH",
                "action": "Run Monte Carlo simulation",
                "reason": "See your success rate and identify risks",
            })
        elif r.success_rate < 0.90:
            items.append({
                "priority": "HIGH",
                "action": "Increase savings or reduce planned expenses",
                "reason": f"Success rate is only {r.success_rate*100:.0f}%",
            })

        # Tax optimization
        if s.pretax_balance > 500000:
            items.append({
                "priority": "MEDIUM",
                "action": "Consider Roth conversion strategy",
                "reason": "Large pre-tax balance will create RMD/IRMAA issues",
            })

        # Healthcare
        if s.primary.retirement_age < 65:
            items.append({
                "priority": "MEDIUM",
                "action": "Research ACA healthcare options",
                "reason": f"{65 - s.primary.retirement_age} years before Medicare eligibility",
            })

        return items

    def _get_sequence_risk_summary(self) -> dict:
        """Get sequence risk summary for the report."""
        r = self.result
        s = self.scenario

        if not r or not hasattr(r, 'ruin_probability_by_year') or not r.ruin_probability_by_year:
            return {"status": "unknown", "message": "Run simulation to see sequence risk"}

        retirement_year = s.primary.retirement_age - s.primary.current_age

        risk_5yr = 0
        if retirement_year + 5 < len(r.ruin_probability_by_year):
            risk_5yr = r.ruin_probability_by_year[retirement_year + 5]

        risk_15yr = 0
        if retirement_year + 15 < len(r.ruin_probability_by_year):
            risk_15yr = r.ruin_probability_by_year[retirement_year + 15]

        if risk_15yr > 0.10:
            status = "high"
            message = f"HIGH sequence risk: {risk_15yr*100:.1f}% chance of problems in critical first 15 years"
        elif risk_15yr > 0.05:
            status = "moderate"
            message = f"MODERATE sequence risk: {risk_15yr*100:.1f}% in first 15 years"
        else:
            status = "low"
            message = f"LOW sequence risk: {risk_15yr*100:.1f}% in first 15 years"

        return {
            "status": status,
            "message": message,
            "risk_5yr": risk_5yr,
            "risk_15yr": risk_15yr,
        }

    def _get_glide_path_recommendation(self) -> str:
        """Get glide path recommendation based on sequence risk."""
        seq_risk = self._get_sequence_risk_summary()

        if seq_risk.get("status") == "unknown":
            return "Run simulation to determine best glide path strategy"

        risk_15yr = seq_risk.get("risk_15yr", 0)

        if risk_15yr > 0.10:
            return """**Recommended: Bond Tent or Rising Equity Glide Path**

Your sequence risk is HIGH. The first 15 years of retirement are critical.
- **Bond Tent**: Maximum protection at retirement, then gradually increase stocks
- **Rising Equity**: Start at 30% stocks, increase to 60% over 15 years

Both strategies protect your portfolio when it's largest (at retirement)."""

        elif risk_15yr > 0.05:
            return """**Recommended: Rising Equity Glide Path**

Your sequence risk is MODERATE.
- Start at 30% stocks at retirement
- Gradually increase to 60% over 15 years
- Protects against early retirement crashes

This approach can improve success rates by 5-10%."""

        else:
            return """**Your sequence risk is LOW - you have options:**

- **Rising Equity**: Still recommended for extra protection
- **Static 60/40**: Simpler approach that works well for your situation
- **Declining Equity**: Traditional approach if you prefer later-life safety

With low sequence risk, any reasonable strategy should work."""

    def _get_stress_test_summary(self) -> dict:
        """Get stress test summary for the report."""
        if not self.stress_results:
            return {
                "status": "not_run",
                "message": "Run stress tests to see historical crisis performance",
            }

        total = len(self.stress_results)
        passed = sum(1 for r in self.stress_results.values() if not r.ran_out_of_money)
        failed = total - passed

        if passed == total:
            status = "excellent"
            message = f"Survived ALL {total} historical crisis scenarios"
        elif passed >= total * 0.7:
            status = "marginal"
            message = f"Survived {passed}/{total} scenarios - some vulnerability"
        else:
            status = "poor"
            message = f"Only survived {passed}/{total} scenarios - HIGH RISK"

        return {
            "status": status,
            "message": message,
            "passed": passed,
            "failed": failed,
            "total": total,
        }


def render_report_tab(scenario: "Scenario", result: Optional["SimulationResult"] = None):
    """Render the report tab in Streamlit."""
    st.header("📄 Retirement Report")
    st.caption("Generate a printable, easy-to-understand summary of your retirement plan")

    if not scenario:
        st.info("👈 Create a scenario first!")
        return

    if result is None:
        st.warning("⚠️ No simulation results yet. Run a simulation first to generate a complete report.")
        return

    # Explain what this tab does
    st.info("""
    📋 **What's in this Report?**
    - Executive summary of your retirement plan
    - Key metrics and success rate
    - Sequence risk analysis (15-year critical period)
    - Glide path recommendations
    - Historical stress test results (if you've run them)
    - Prioritized action items

    **Tip:** This report is designed to share with your spouse, financial advisor, or to print for your records.
    """)

    # Get stress test results from session state
    stress_results = st.session_state.get('whatif', None)
    sensitivity_results = st.session_state.get('sensitivity', None)

    # Report options
    col1, col2 = st.columns([2, 1])

    with col1:
        report_style = st.selectbox(
            "Report Style",
            ["Executive Summary", "Detailed Analysis", "One-Page Summary"],
            help="Choose the level of detail"
        )

    with col2:
        include_charts = st.checkbox("Include Charts", value=True)

    # Show status of available data
    status_col1, status_col2, status_col3 = st.columns(3)
    with status_col1:
        if result:
            st.success(f"✅ Simulation: {result.success_rate*100:.0f}%")
        else:
            st.warning("⚠️ No simulation run")
    with status_col2:
        if stress_results:
            passed = sum(1 for r in stress_results.values() if not r.ran_out_of_money)
            st.success(f"✅ Stress test: {passed}/{len(stress_results)}")
        else:
            st.warning("⚠️ No stress test run")
    with status_col3:
        if sensitivity_results:
            st.success("✅ Sensitivity analysis")
        else:
            st.caption("📊 No sensitivity")

    if st.button("📄 Generate Report", type="primary", width="stretch"):
        generator = ReportGenerator(scenario, result, stress_results, sensitivity_results)
        report = generator.generate_report()

        st.session_state['generated_report'] = report
        st.success("✅ Report generated!")

    # Display report
    if st.session_state.get('generated_report'):
        report = st.session_state['generated_report']

        st.divider()

        # Print CSS
        st.markdown("""
        <style>
        @media print {
            .stButton, .stSelectbox, .stCheckbox, .stSidebar, .stAlert { display: none !important; }
            .reportSection { break-inside: avoid; }
            header { display: none !important; }
            .stApp > header { display: none !important; }
        }
        </style>
        """, unsafe_allow_html=True)

        # Title
        st.markdown(f"# {report.title}")
        st.caption(f"Generated: {report.generated_at.strftime('%B %d, %Y at %I:%M %p')}")

        # Executive Summary
        st.markdown("---")
        st.markdown("## 📋 Executive Summary")
        st.markdown(report.executive_summary)

        # Success gauge chart
        if include_charts and result:
            col1, col2 = st.columns([1, 2])
            with col1:
                # Create success gauge
                fig = go.Figure(go.Indicator(
                    mode="gauge+number",
                    value=result.success_rate * 100,
                    title={'text': "Success Rate"},
                    gauge={
                        'axis': {'range': [0, 100]},
                        'bar': {'color': "#22c55e" if result.success_rate >= 0.9 else "#f59e0b" if result.success_rate >= 0.75 else "#ef4444"},
                        'steps': [
                            {'range': [0, 75], 'color': "rgba(239, 68, 68, 0.2)"},
                            {'range': [75, 90], 'color': "rgba(245, 158, 11, 0.2)"},
                            {'range': [90, 100], 'color': "rgba(34, 197, 94, 0.2)"},
                        ],
                        'threshold': {
                            'line': {'color': "black", 'width': 2},
                            'thickness': 0.75,
                            'value': 90
                        }
                    }
                ))
                fig.update_layout(height=250, margin=dict(l=20, r=20, t=30, b=20))
                st.plotly_chart(fig, width="stretch")

            with col2:
                st.markdown("### What This Means")
                if result.success_rate >= 0.95:
                    st.success("""
                    **Excellent!** Your plan is highly likely to succeed.
                    - Very low risk of running out of money
                    - You have significant margin for error
                    """)
                elif result.success_rate >= 0.90:
                    st.success("""
                    **Good!** Your plan meets the recommended threshold.
                    - 90%+ is considered the standard for retirement planning
                    - Some buffer for unexpected expenses
                    """)
                elif result.success_rate >= 0.75:
                    st.warning("""
                    **Marginal.** Your plan has some risk.
                    - 1 in 4+ chance of running short
                    - Consider the recommendations below
                    """)
                else:
                    st.error("""
                    **Risky.** Significant changes needed.
                    - High probability of running out of money
                    - Action items below are critical
                    """)

        # Key Metrics
        st.markdown("---")
        st.markdown("## 📊 Key Metrics")

        cols = st.columns(4)
        metrics = report.key_metrics

        cols[0].metric("Current Age", metrics['age'])
        cols[1].metric("Retire At", metrics['retirement_age'])
        cols[2].metric("Portfolio", f"${metrics['portfolio']:,.0f}")
        cols[3].metric("Expenses", f"${metrics['expenses']:,.0f}/yr")

        if metrics.get('success_rate'):
            col1, col2, col3 = st.columns(3)
            col1.metric("Success Rate", f"{metrics['success_rate']*100:.1f}%")
            if metrics.get('safe_wr'):
                col2.metric("Safe WR", f"{metrics['safe_wr']*100:.2f}%")
            col3.metric("Your WR", f"{metrics['withdrawal_rate']*100:.1f}%")

        # Glide Path Recommendation (new section)
        if report.glide_path_recommendation:
            st.markdown("---")
            st.markdown("## 📈 Glide Path Recommendation")
            st.markdown(report.glide_path_recommendation)

        # Portfolio Projection Chart
        if include_charts and result and hasattr(result, 'balance_p50') and result.balance_p50:
            st.markdown("---")
            st.markdown("## 📈 Portfolio Projection")

            years = result.years if hasattr(result, 'years') and result.years else list(range(len(result.balance_p50)))
            ages = [scenario.primary.current_age + y for y in years]

            fig = go.Figure()

            # 5th-95th percentile range
            fig.add_trace(go.Scatter(
                x=ages, y=result.balance_p95,
                mode='lines', line=dict(width=0),
                showlegend=False, hoverinfo='skip'
            ))
            fig.add_trace(go.Scatter(
                x=ages, y=result.balance_p5,
                mode='lines', line=dict(width=0),
                fill='tonexty', fillcolor='rgba(59, 130, 246, 0.1)',
                name='5th-95th %ile'
            ))

            # 25th-75th percentile range
            fig.add_trace(go.Scatter(
                x=ages, y=result.balance_p75,
                mode='lines', line=dict(width=0),
                showlegend=False, hoverinfo='skip'
            ))
            fig.add_trace(go.Scatter(
                x=ages, y=result.balance_p25,
                mode='lines', line=dict(width=0),
                fill='tonexty', fillcolor='rgba(59, 130, 246, 0.2)',
                name='25th-75th %ile'
            ))

            # Median line
            fig.add_trace(go.Scatter(
                x=ages, y=result.balance_p50,
                mode='lines', line=dict(color='rgb(59, 130, 246)', width=3),
                name='Median'
            ))

            # Retirement line with positioned annotation
            fig.add_vline(x=scenario.primary.retirement_age, line_dash="dash", line_color="green")
            max_balance = max(result.balance_p95) if result.balance_p95 else 1000000
            fig.add_annotation(
                x=scenario.primary.retirement_age, y=max_balance * 1.05,
                text="🎉 Retire", showarrow=False, yanchor="bottom",
                font=dict(size=11, color="green")
            )

            fig.update_layout(
                title="Portfolio Balance Over Time",
                xaxis_title="Age",
                yaxis_title="Portfolio Value ($)",
                yaxis_tickformat="$,.0f",
                hovermode="x unified",
                height=350,
            )
            st.plotly_chart(fig, width="stretch")

        # Report Sections
        for section in report.sections:
            st.markdown("---")
            st.markdown(f"## {section.icon} {section.title}")

            if section.summary:
                st.markdown(section.summary)

            if section.metrics:
                # Display metrics in columns
                num_cols = min(4, len(section.metrics))
                cols = st.columns(num_cols)
                for i, (label, value) in enumerate(section.metrics):
                    cols[i % num_cols].metric(label, value)

            if section.warnings:
                st.markdown("### ⚠️ Warnings")
                for warning in section.warnings:
                    st.warning(warning)

            if section.recommendations:
                st.markdown("### 💡 Recommendations")
                for rec in section.recommendations:
                    st.markdown(f"- {rec}")

        # Action Items
        if report.action_items:
            st.markdown("---")
            st.markdown("## ✅ Prioritized Action Items")

            for item in report.action_items:
                priority_color = {
                    "HIGH": "🔴",
                    "MEDIUM": "🟡",
                    "LOW": "🟢",
                }.get(item['priority'], "⚪")

                st.markdown(f"""
                {priority_color} **{item['priority']}**: {item['action']}
                > {item['reason']}
                """)

        # Footer
        st.markdown("---")
        st.markdown("### 📖 Next Steps")
        st.markdown("""
        1. **Review the action items** above and prioritize them
        2. **Run stress tests** if you haven't already (⚡ Stress Test tab)
        3. **Talk to a financial advisor** for personalized guidance
        4. **Re-run simulation** after making changes to see improvement
        """)

        # Print instructions
        st.info("💡 **To print this report:** Use your browser's print function (Ctrl/Cmd + P) or save as PDF")
