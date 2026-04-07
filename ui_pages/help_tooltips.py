"""Centralized help text and tooltips for the Monte Carlo Retire UI.

This module provides consistent, educational help content throughout the
application. Import from here to ensure tooltip text is consistent.

Usage:
    from ui_pages.help_tooltips import TOOLTIPS, HELP_SECTIONS, show_help_expander

    # Use tooltip in widget
    st.number_input("Balance $", help=TOOLTIPS["account_balance"])

    # Show help section
    show_help_expander("withdrawal_rate")
"""

from __future__ import annotations

from typing import Optional
import streamlit as st


# FIELD-LEVEL TOOLTIPS

TOOLTIPS = {
    # Personal Information
    "current_age": (
        "Your current age. Used to calculate years until retirement and "
        "determine Social Security eligibility timing."
    ),
    "retirement_age": (
        "The age you plan to stop working. This is when withdrawals from "
        "your accounts begin and contributions stop."
    ),
    "life_expectancy": (
        "How long to plan for. Planning to 95+ is recommended — running out "
        "of money at 90 is worse than having extra at 95."
    ),
    "ss_claiming_age": (
        "When to start Social Security (62-70). Each year you delay past 62 "
        "increases benefits ~7-8%. Full retirement age (FRA) is typically 67."
    ),
    "ss_benefit": (
        "Your estimated monthly Social Security benefit at full retirement age. "
        "Check ssa.gov/myaccount for your personalized estimate."
    ),
    "state_of_residence": (
        "Your state for tax calculations. Some states (TX, FL, WA, NV) have no "
        "income tax. CA, NY, NJ have high taxes. This affects retirement income."
    ),

    # Account Fields
    "account_balance": (
        "Current value of this account. For 401(k)s, check your latest statement "
        "or provider website (Fidelity NetBenefits, Vanguard, etc.)."
    ),
    "annual_contribution": (
        "How much you save to this account per year. Include any employer match "
        "separately if tracking that. 2024 401(k) limit: $23,000 (+$7,500 catch-up if 50+)."
    ),
    "contribution_start_age": (
        "Age when contributions to this account begin. Usually your current age "
        "for existing accounts, or a future age for planned accounts."
    ),
    "contribution_end_age": (
        "Age when contributions stop. Typically your retirement age, but could be "
        "earlier if you plan to stop working or change contribution strategy."
    ),
    "expense_ratio": (
        "Annual fee charged by mutual funds as a percentage of assets. Index funds: "
        "0.03-0.20%. Active funds: 0.50-1.50%. A 1% fee can cost $100k+ over 30 years!"
    ),
    "employer_match": (
        "Employer matching contribution. Example: 50% match up to 6% of salary means "
        "if you contribute 6%, employer adds 3%. This is FREE money — always get full match!"
    ),
    "account_type": (
        "Tax treatment matters! Traditional (pre-tax): Tax-deferred, pay taxes on withdrawal. "
        "Roth (after-tax): Tax-free growth and withdrawals. Taxable: Pay taxes on dividends/gains annually."
    ),
    "provider": (
        "Your account provider (Fidelity, Vanguard, Schwab, etc.). Used to provide "
        "provider-specific guidance and action links."
    ),

    # Simulation Settings
    "expected_return": (
        "Average annual investment return before inflation. Historical stock market: ~10%. "
        "Conservative estimate: 6-7%. Aggressive: 8-10%. Higher return = higher risk."
    ),
    "return_std_dev": (
        "Volatility — how much returns vary year-to-year. Higher = more uncertainty. "
        "S&P 500 historical: ~15-17%. Bonds: ~5-7%. Balanced portfolio: ~10-12%."
    ),
    "withdrawal_rate": (
        "Percentage of portfolio withdrawn annually in retirement. The '4% rule' is a "
        "common starting point. Lower rates (3-3.5%) are safer. Higher rates risk running out."
    ),
    "inflation_rate": (
        "Expected annual inflation rate. Historical US average: ~3%. Recent (2022-23): 6-8%. "
        "Long-term planning typically uses 2.5-3%."
    ),
    "annual_expenses": (
        "Your expected annual spending in retirement. Include housing, healthcare, travel, "
        "food, etc. Rule of thumb: 70-80% of pre-retirement income, but varies greatly."
    ),

    # Roth Conversion
    "roth_conversion": (
        "Converting pre-tax (401k/IRA) to Roth during early retirement when income is low. "
        "You pay taxes now at lower rates to avoid higher taxes later during RMDs."
    ),
    "roth_conversion_limit": (
        "Maximum annual conversion amount. Strategy fills lower tax brackets first. "
        "$50k-100k/year is common. Too much triggers higher tax brackets."
    ),
    "roth_start_age": (
        "Age to start Roth conversions. Usually at retirement when your income drops. "
        "The 'Roth conversion window' is between retirement and RMD start (age 73-75)."
    ),
    "roth_end_age": (
        "Age to stop Roth conversions. Typically before Required Minimum Distributions (RMDs) "
        "start at age 73-75. Converting too late means conversions add to RMDs."
    ),

    # Monte Carlo
    "num_simulations": (
        "How many random scenarios to run. More = more accurate but slower. "
        "1,000 is quick for testing. 10,000+ for final analysis. 100,000 for research."
    ),
    "success_rate": (
        "Percentage of simulations where you didn't run out of money. "
        "90%+ is generally considered safe. <80% suggests adjustments needed."
    ),
    "sequence_of_returns": (
        "The order of good/bad years matters! Bad returns early in retirement are worse "
        "than bad returns later. Monte Carlo captures this 'sequence risk'."
    ),

    # Risk & Planning
    "risk_tolerance": (
        "How comfortable are you with portfolio value swings? Conservative: steady but lower returns. "
        "Aggressive: higher potential returns but bigger drops. Affects asset allocation."
    ),
    "glide_path": (
        "How your stock/bond allocation changes over time. Traditional: more bonds as you age. "
        "Rising equity: more stocks in late retirement. Static: fixed allocation."
    ),

    # Real Estate
    "home_value": (
        "Current market value of your home. Used for net worth calculations and "
        "potential home equity strategies (downsizing, reverse mortgage, HELOC)."
    ),
    "rental_income": (
        "Monthly rental income from investment properties. Net of expenses. "
        "A reliable income stream that can reduce portfolio withdrawal needs."
    ),

    # Display
    "show_real_dollars": (
        "Toggle between 'nominal' (future) dollars and 'real' (today's purchasing power) dollars. "
        "$1M in 30 years ≈ $400k in today's dollars at 3% inflation."
    ),
}


# HELP SECTION CONTENT (Expandable explanations)

HELP_SECTIONS = {
    "getting_started": {
        "title": "🚀 Getting Started",
        "content": """
### Welcome to Monte Carlo Retire!

**Here's how to use this tool:**

1. **⚙️ Settings Tab**: Enter your personal details, accounts, and goals
2. **🎲 Monte Carlo Tab**: Run thousands of simulations to test your plan
3. **📊 Overview Tab**: See your results and key metrics
4. **🎯 Planning+ Tab**: Optimize Social Security, Roth conversions, and more
5. **🤖 AI Advisor Tab**: Get personalized AI-powered insights

**Quick Tips:**
- 💾 Your data saves automatically and stays on your computer
- 🔄 Re-run simulations after making changes to see updated results
- 📈 Aim for 90%+ success rate for peace of mind
- 🎯 Use the planning tools to optimize your strategy
        """,
    },

    "account_types": {
        "title": "💼 Understanding Account Types",
        "content": """
### Tax-Advantaged Account Types

**Pre-Tax / Traditional (401k, IRA):**
- Contributions reduce current taxes
- Money grows tax-deferred
- Pay ordinary income tax on withdrawals
- Required Minimum Distributions (RMDs) start at 73-75
- Best if: You expect lower tax bracket in retirement

**Roth (Roth 401k, Roth IRA):**
- Contributions are after-tax (no upfront tax benefit)
- Money grows completely tax-free
- Qualified withdrawals are tax-free
- No RMDs (for Roth IRA)
- Best if: You expect higher tax bracket in retirement

**Taxable Brokerage:**
- No tax advantages
- Pay taxes on dividends and realized gains annually
- Long-term gains taxed at lower capital gains rate
- No withdrawal restrictions or penalties
- Best for: Money you might need before 59½

**HSA (Health Savings Account):**
- Triple tax advantage: deduction, tax-free growth, tax-free medical withdrawals
- After 65, can withdraw for any purpose (just pay income tax)
- Best retirement account if eligible (high-deductible health plan required)
        """,
    },

    "withdrawal_strategies": {
        "title": "💰 Withdrawal Strategies Explained",
        "content": """
### How to Take Money Out in Retirement

**Fixed Percentage (4% Rule):**
- Withdraw 4% of initial portfolio, adjust for inflation
- Simple and predictable
- Risk: Doesn't adapt to market conditions
- Good for: Stable, predictable spending

**Guardrails Strategy:**
- Adjust withdrawals based on portfolio performance
- Cut spending 10% if portfolio drops 20%
- Increase spending 10% if portfolio grows 20%+
- Balances safety with flexibility
- Good for: Those who can adjust spending

**Variable Percentage Withdrawal (VPW):**
- Withdrawal % changes based on age and portfolio
- Higher % as you age (fewer years to fund)
- Maximizes lifetime spending
- Good for: Optimizing legacy vs. spending

**Bucket Strategy:**
- Bucket 1: 1-2 years cash (safe)
- Bucket 2: 3-7 years bonds (moderate)
- Bucket 3: Rest in stocks (growth)
- Psychological comfort during downturns
- Good for: Peace of mind in volatility
        """,
    },

    "monte_carlo": {
        "title": "🎲 What is Monte Carlo Simulation?",
        "content": """
### Understanding Monte Carlo Analysis

**What It Does:**
Monte Carlo runs thousands of possible future scenarios using random variations
in investment returns, matching real-world market unpredictability.

**Why It Matters:**
- A single "average" projection can be misleading
- Markets don't return exactly 7% every year — they vary wildly
- The *sequence* of returns matters (bad years early vs. late)
- It answers: "How likely am I to succeed?"

**Interpreting Results:**

| Success Rate | Interpretation |
|--------------|----------------|
| 95%+ | Very safe, could potentially spend more |
| 90-95% | Comfortable — good target for most people |
| 80-90% | Adequate but some risk — consider adjustments |
| <80% | Higher risk — review spending or savings |

**Key Insight:**
A 90% success rate means in 90 out of 100 possible futures, you didn't run
out of money. In 10 futures, you did. The question is: are you comfortable
with those odds?

**Improving Your Success Rate:**
- Save more before retirement
- Reduce planned spending
- Work 1-2 years longer
- Delay Social Security
- Use a guardrails withdrawal strategy
        """,
    },

    "roth_conversions": {
        "title": "💱 Roth Conversion Strategy",
        "content": """
### The Roth Conversion Ladder

**What Is It?**
Converting money from pre-tax accounts (Traditional 401k/IRA) to Roth accounts.
You pay taxes now, but the money then grows and can be withdrawn tax-free.

**Why Do It?**
1. **Fill Lower Tax Brackets**: In early retirement, your income may be low.
   Convert at 12% or 22% instead of paying 24%+ later.
2. **Reduce RMDs**: Less in pre-tax accounts = smaller Required Minimum
   Distributions forcing taxable income at 73+.
3. **Tax Diversification**: Having both Roth and pre-tax gives flexibility
   to manage taxes in retirement.
4. **Legacy Planning**: Roth IRAs have no RMDs and pass tax-free to heirs.

**The Conversion Window:**
```
Age 60 ────────────────────────── Age 73+
     │    CONVERSION WINDOW    │   RMDs
     │  (low income years)     │  start
         Convert here!
```

**How Much to Convert?**
- Fill up the 12% bracket first (~$94k married, ~$47k single in 2024)
- Consider filling 22% bracket if it makes sense
- Don't convert so much you jump into 32%+ brackets
- Factor in ACA subsidies if applicable

**Example:**
- Age 62, retired, $40k Social Security
- Could convert ~$54k to fill 12% bracket (married)
- Pays ~$6,500 tax now, saves potentially $15k+ later
        """,
    },

    "social_security": {
        "title": "📋 Social Security Optimization",
        "content": """
### When to Claim Social Security

**Claiming Ages & Impact:**

| Claim Age | % of Full Benefit | Break-Even vs. 62 |
|-----------|-------------------|-------------------|
| 62 | 70% | — |
| 63 | 75% | Age 77 |
| 64 | 80% | Age 77 |
| 65 | 86.7% | Age 78 |
| 66 | 93.3% | Age 78 |
| 67 (FRA) | 100% | Age 79 |
| 68 | 108% | Age 80 |
| 69 | 116% | Age 81 |
| 70 | 124% | Age 82 |

**General Guidance:**
- **Claim early (62-64)** if: Poor health, need income now, spouse has higher benefit
- **Claim at FRA (67)** if: Average health, balanced approach
- **Delay to 70** if: Excellent health, have other income, maximize survivor benefit

**Spousal Strategies:**
- Lower earner claims early, higher earner delays to 70
- Maximizes survivor benefit (survivor gets the higher of the two)
- Can provide decades of higher income

**Key Point:**
For a married couple, delaying the higher earner's benefit is often the
single most valuable retirement decision — it's essentially longevity insurance.
        """,
    },

    "inflation": {
        "title": "📈 Understanding Inflation",
        "content": """
### How Inflation Affects Your Retirement

**The Silent Wealth Destroyer:**
At 3% inflation, $100 today = $55 in 20 years (purchasing power).

| Years | 2% Inflation | 3% Inflation | 4% Inflation |
|-------|--------------|--------------|--------------|
| 10 | $82 | $74 | $68 |
| 20 | $67 | $55 | $46 |
| 30 | $55 | $41 | $31 |

**Why It Matters for Retirement:**
- A 30-year retirement faces significant inflation erosion
- $80k/year spending today = ~$195k needed in 30 years at 3% inflation
- Fixed income (pensions, some annuities) lose purchasing power
- Social Security has COLA adjustments, but often lags true inflation

**Protection Strategies:**
1. **Stocks**: Historically outpace inflation over long periods
2. **TIPS**: Treasury Inflation-Protected Securities
3. **I Bonds**: Government savings bonds indexed to inflation
4. **Real Estate**: Property values and rents tend to rise with inflation
5. **Delayed SS**: Larger inflation-adjusted benefit

**Planning Assumption:**
Use 2.5-3% for long-term planning. The Fed targets 2%, but historically
we've averaged ~3%. Healthcare inflation often runs 5-6%.
        """,
    },

    "sequence_risk": {
        "title": "⚠️ Sequence of Returns Risk",
        "content": """
### The Order of Returns Matters!

**The Problem:**
Two retirees can have the same *average* return but very different outcomes
based on *when* good and bad years occur.

**Example:**
Both portfolios average 7% over 15 years:

**Scenario A (Bad years early):**
- Years 1-5: -10%, -5%, 0%, +5%, +10%
- Years 6-15: +15%, +12%, +10%, +8%, +7%...
- Result: Portfolio depleted by year 20 ❌

**Scenario B (Good years early):**
- Years 1-5: +15%, +12%, +10%, +8%, +7%...
- Years 6-15: -10%, -5%, 0%, +5%, +10%
- Result: Portfolio lasts 35+ years ✅

**Why This Happens:**
When you withdraw money during down years, you lock in losses AND have
less money to benefit from the recovery. It's a double hit.

**Mitigation Strategies:**
1. **Cash Buffer**: 1-2 years expenses in cash/bonds
2. **Guardrails**: Reduce spending in down markets
3. **Flexible Spending**: Cut discretionary during downturns
4. **Part-Time Work**: Even small income reduces withdrawal needs
5. **Delay Retirement**: If markets crash near retirement date

**Monte Carlo Captures This:**
This is exactly why we run thousands of simulations — to see how different
sequences of returns affect your specific situation.
        """,
    },

    "tax_planning": {
        "title": "🏛️ Tax-Efficient Withdrawal Order",
        "content": """
### Which Accounts to Withdraw From First

**Conventional Wisdom (General Order):**
1. **Taxable Brokerage** — Use first (low capital gains rates)
2. **Traditional 401k/IRA** — Use for RMDs and filling low brackets
3. **Roth** — Use last (tax-free, no RMDs)

**But It's More Nuanced:**

**Early Retirement (before RMDs):**
- Withdraw from taxable for cost basis step-up
- Do Roth conversions to fill low tax brackets
- Keep some Traditional for healthcare subsidies (ACA)

**During RMD Years (73+):**
- Must take RMDs from Traditional accounts
- Supplement with Roth if needed (tax-free)
- Use taxable for large one-time expenses

**High Tax Year:**
- Pull from Roth (no additional taxable income)
- Harvest losses in taxable accounts

**Low Tax Year:**
- Do Roth conversions
- Recognize capital gains at 0% rate if eligible

**Key Insight:**
The goal isn't to minimize taxes in any single year — it's to minimize
lifetime taxes. Sometimes paying more tax now saves more later.
        """,
    },
}


# QUICK TIPS BY CONTEXT

QUICK_TIPS = {
    "overview": [
        "💡 A 90%+ success rate is generally considered safe for retirement planning",
        "📊 'Median' outcome shows the middle path — half of simulations did better, half worse",
        "⚠️ Pay attention to the 10th percentile — that's your 'bad luck' scenario",
        "🎯 If success rate is low, try: reducing spending, saving more, or working longer",
    ],
    "settings": [
        "💰 Always maximize employer 401(k) match — it's free money!",
        "📅 Contribution periods should match when you actually contribute",
        "🏥 Don't forget HSA if eligible — it's the best tax-advantaged account",
        "⚖️ Include ALL accounts for accurate projections, even small ones",
    ],
    "simulation": [
        "🎲 10,000 simulations gives good accuracy; 100,000 for precision",
        "⏱️ First run may take 30-60 seconds; results are cached after",
        "🔄 Re-run after changing settings to see updated results",
        "📈 Results vary each run due to randomness — that's expected!",
    ],
    "planning": [
        "📋 Delaying Social Security to 70 can be worth $100k+ in lifetime benefits",
        "💱 Roth conversions work best when your income is temporarily low",
        "🏠 Consider home equity as backup, not primary retirement funding",
        "⚡ Small changes compound: 1% more savings = significant difference over 20 years",
    ],
    "stress_test": [
        "📉 2008-level crashes test your plan against severe scenarios",
        "⏳ Stagflation (high inflation + low growth) is historically the worst for retirees",
        "🛡️ If you pass stress tests, you have a robust plan",
        "🔧 Failing stress tests means consider a more conservative approach",
    ],
}


# HELPER FUNCTIONS

def show_help_expander(section_key: str, expanded: bool = False) -> None:
    """Show a help section in an expander.

    Args:
        section_key: Key from HELP_SECTIONS dictionary
        expanded: Whether to show expanded by default
    """
    if section_key not in HELP_SECTIONS:
        return

    section = HELP_SECTIONS[section_key]
    with st.expander(f"ℹ️ {section['title']}", expanded=expanded):
        st.markdown(section["content"])


def show_contextual_help(context: str) -> None:
    """Show context-appropriate quick tips.

    Args:
        context: Key from QUICK_TIPS dictionary
    """
    if context not in QUICK_TIPS:
        return

    tips = QUICK_TIPS[context]
    with st.expander("💡 Quick Tips", expanded=False):
        for tip in tips:
            st.markdown(f"- {tip}")


def show_field_help(field_key: str) -> None:
    """Show detailed help for a specific field.

    Args:
        field_key: Key from TOOLTIPS dictionary
    """
    if field_key not in TOOLTIPS:
        return

    st.info(f"ℹ️ {TOOLTIPS[field_key]}")


def get_tooltip(field_key: str) -> Optional[str]:
    """Get tooltip text for a field.

    Args:
        field_key: Key from TOOLTIPS dictionary

    Returns:
        Tooltip text or None if not found
    """
    return TOOLTIPS.get(field_key)


def show_help_sidebar() -> None:
    """Show a help section in the sidebar for current page context."""
    st.sidebar.divider()
    st.sidebar.header("❓ Help")

    help_topic = st.sidebar.selectbox(
        "Select topic",
        list(HELP_SECTIONS.keys()),
        format_func=lambda x: HELP_SECTIONS[x]["title"].replace("ℹ️ ", ""),
        label_visibility="collapsed",
    )

    if help_topic:
        section = HELP_SECTIONS[help_topic]
        with st.sidebar.expander(section["title"], expanded=True):
            st.markdown(section["content"])


def show_first_time_banner() -> None:
    """Show a welcome banner for first-time users with key guidance."""
    if st.session_state.get("_help_banner_dismissed"):
        return

    with st.container():
        st.info("""
        👋 **Welcome to Monte Carlo Retire!**

        **Quick Start:**
        1. Enter your details in ⚙️ **Settings**
        2. Run a simulation in 🎲 **Monte Carlo**
        3. Review results in 📊 **Overview**

        Look for 💡 **Quick Tips** and ℹ️ **Help** sections throughout the app!
        """)

        if st.button("Got it! Don't show again", key="_dismiss_help_banner"):
            st.session_state["_help_banner_dismissed"] = True
            st.rerun()


def show_guided_callout(
    message: str,
    type: str = "info",
    learn_more_key: Optional[str] = None,
) -> None:
    """Show a contextual callout with optional learn more link.

    Args:
        message: The help message to display
        type: One of "info", "warning", "success", "error"
        learn_more_key: Optional HELP_SECTIONS key for detailed info
    """
    callout_funcs = {
        "info": st.info,
        "warning": st.warning,
        "success": st.success,
        "error": st.error,
    }

    callout_func = callout_funcs.get(type, st.info)

    if learn_more_key and learn_more_key in HELP_SECTIONS:
        callout_func(f"{message}\n\n_See the '{HELP_SECTIONS[learn_more_key]['title']}' section below for details._")
    else:
        callout_func(message)


# GLOSSARY

GLOSSARY = {
    "401(k)": "Employer-sponsored retirement account with tax advantages. Traditional: pre-tax contributions. Roth: after-tax contributions.",
    "IRA": "Individual Retirement Account. Can open on your own at a brokerage. $7,000/year limit (2024), $8,000 if 50+.",
    "Roth": "After-tax account type. Contributions are taxed, but growth and withdrawals are tax-free.",
    "Traditional": "Pre-tax account type. Contributions reduce current taxes, but withdrawals are taxed as income.",
    "RMD": "Required Minimum Distribution. Mandatory withdrawals from pre-tax accounts starting at age 73-75.",
    "COLA": "Cost of Living Adjustment. Annual increase to Social Security benefits to match inflation.",
    "FRA": "Full Retirement Age. The age (typically 67) when you receive 100% of your Social Security benefit.",
    "Monte Carlo": "Simulation technique using random variations to model uncertainty in investment returns.",
    "Sequence Risk": "Risk that poor investment returns early in retirement can deplete your portfolio faster.",
    "Expense Ratio": "Annual fee charged by mutual funds as a percentage of your investment.",
    "Withdrawal Rate": "Percentage of portfolio withdrawn annually. 4% is a common starting point.",
    "Guardrails": "Withdrawal strategy that adjusts spending based on portfolio performance.",
    "Backdoor Roth": "Strategy to contribute to Roth IRA when over income limits by converting Traditional IRA.",
    "Tax-Loss Harvesting": "Selling investments at a loss to offset gains and reduce taxes.",
    "Asset Allocation": "How your investments are divided between stocks, bonds, and other assets.",
    "Rebalancing": "Periodically adjusting your portfolio back to target allocation percentages.",
    "FIRE": "Financial Independence, Retire Early. Movement focused on aggressive saving for early retirement.",
    "Safe Withdrawal Rate": "The percentage you can withdraw without running out of money. Often debated: 3-4%.",
    "Human Capital": "The present value of your future earning potential from work.",
}


def show_glossary() -> None:
    """Display the full glossary in an expander."""
    with st.expander("📖 Glossary of Terms", expanded=False):
        for term, definition in sorted(GLOSSARY.items()):
            st.markdown(f"**{term}**: {definition}")
