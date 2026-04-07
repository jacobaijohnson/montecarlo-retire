"""Onboarding wizard — 7-step guided setup for new users.

Uses the existing OnboardingWizard and UserProfile models from
retire.models.onboarding. Creates a scenario from gathered profile data.
"""

from __future__ import annotations

from datetime import date
import streamlit as st

from ui_pages.help_tooltips import (
    show_help_expander,
    TOOLTIPS,
    HELP_SECTIONS,
)


def render_onboarding_wizard() -> None:
    """Render the 7-step onboarding wizard.

    Call this when no scenario exists. Returns to main flow
    once a scenario is generated.
    """

    if "onboarding" not in st.session_state:
        st.session_state.onboarding = {
            "step": 0,
            "data": {},
            "risk_answers": [],
        }

    ob = st.session_state.onboarding
    steps = [
        ("👋 Welcome", _step_welcome),
        ("👤 Personal Info", _step_personal),
        ("💰 Current Savings", _step_savings),
        ("💼 Income Sources", _step_income),
        ("🎯 Retirement Goals", _step_goals),
        ("📊 Risk Assessment", _step_risk),
        ("✅ Review & Create", _step_review),
    ]

    # Progress bar
    progress = ob["step"] / (len(steps) - 1)
    st.progress(progress)
    step_name, step_func = steps[ob["step"]]
    st.caption(f"Step {ob['step'] + 1} of {len(steps)}: **{step_name}**")

    # Render current step
    step_func(ob)

    # Navigation
    st.divider()
    c1, c2, c3 = st.columns([1, 2, 1])

    with c1:
        if ob["step"] > 0:
            if st.button("⬅️ Back", width="stretch"):
                ob["step"] -= 1
                st.rerun()

    with c3:
        if ob["step"] < len(steps) - 1:
            if st.button("Next ➡️", type="primary", width="stretch"):
                ob["step"] += 1
                st.rerun()
        elif ob["step"] == len(steps) - 1:
            if st.button("🚀 Create Plan", type="primary", width="stretch"):
                _create_scenario_from_onboarding(ob)


def _step_welcome(_ob):
    st.header("👋 Welcome to Monte Carlo Retire")
    st.markdown("""
    ### Let's build your personalized retirement plan in just a few minutes.

    This wizard will walk you through **7 simple steps** to create your first scenario.
    You'll need to know:

    - 📅 Your **age** and when you want to **retire**
    - 💰 Your current **savings** (401k, IRA, brokerage, etc.)
    - 💼 Your **income** and how much you're **saving**
    - 🎯 Your retirement **spending goal**

    Don't worry — you can always change these later!
    """)
    st.info("💡 **This takes about 3 minutes.** Your data is saved locally and never sent anywhere.")


def _step_personal(ob):
    d = ob["data"]
    st.header("👤 Personal Information")

    d["name"] = st.text_input("Your Name (for the plan)", d.get("name", "My Retirement Plan"))

    c1, c2 = st.columns(2)
    d["age"] = c1.number_input("Current Age", 18, 80, d.get("age", 35))
    d["state"] = c2.text_input("State (2-letter)", d.get("state", "CA"), max_chars=2)

    d["has_spouse"] = st.checkbox("I have a spouse/partner", d.get("has_spouse", False))
    if d["has_spouse"]:
        d["spouse_age"] = st.number_input("Spouse's Age", 18, 80, d.get("spouse_age", 35))


def _step_savings(ob):
    d = ob["data"]
    st.header("💰 Current Savings")
    st.markdown("Enter the approximate current balances of your accounts.")

    d["savings_401k"] = st.number_input("401(k) / 403(b) Balance $", 0, 50_000_000, d.get("savings_401k", 200000), 5000)
    d["savings_roth"] = st.number_input("Roth IRA Balance $", 0, 10_000_000, d.get("savings_roth", 50000), 1000)
    d["savings_brokerage"] = st.number_input("Taxable Brokerage $", 0, 50_000_000, d.get("savings_brokerage", 100000), 5000)
    d["savings_hsa"] = st.number_input("HSA Balance $", 0, 500_000, d.get("savings_hsa", 0), 500)

    total = d["savings_401k"] + d["savings_roth"] + d["savings_brokerage"] + d["savings_hsa"]
    st.metric("Total Savings", f"${total:,.0f}")


def _step_income(ob):
    d = ob["data"]
    st.header("💼 Income & Contributions")

    d["gross_income"] = st.number_input("Gross Annual Income $", 0, 5_000_000, d.get("gross_income", 150000), 5000)
    d["annual_contrib"] = st.number_input(
        "Total Yearly Savings to Retirement $", 0, 500_000, d.get("annual_contrib", 30000), 1000,
        help="How much you put away each year across all accounts",
    )

    st.markdown("#### Social Security")
    d["ss_benefit"] = st.number_input(
        "Est. Monthly SS Benefit at FRA $", 0, 10000, d.get("ss_benefit", 2500), 100,
        help="Check ssa.gov/myaccount for your estimate",
    )
    d["ss_claiming_age"] = st.slider("Planned SS Claiming Age", 62, 70, d.get("ss_claiming_age", 67))


def _step_goals(ob):
    d = ob["data"]
    st.header("🎯 Retirement Goals")

    d["retire_age"] = st.slider("Target Retirement Age", d.get("age", 35) + 1, 80, d.get("retire_age", 65))
    d["life_expectancy"] = st.slider("Plan Through Age", d.get("retire_age", 65) + 1, 110, d.get("life_expectancy", 95))
    d["annual_expenses"] = st.number_input(
        "Annual Spending in Retirement $", 0, 1_000_000, d.get("annual_expenses", 80000), 5000,
        help="How much you'll need per year in retirement (today's dollars)",
    )

    years_to_retire = d["retire_age"] - d.get("age", 35)
    retirement_years = d["life_expectancy"] - d["retire_age"]
    st.info(f"📅 **{years_to_retire} years** to save, **{retirement_years} years** in retirement")


def _step_risk(ob):
    from retire.models.onboarding import RISK_QUESTIONS, calculate_risk_score

    st.header("📊 Risk Assessment")
    st.markdown("Answer these 5 questions to help us understand your investment comfort level.")

    # Initialize answers as list of indices (integers)
    if "risk_answers" not in ob or not ob["risk_answers"]:
        ob["risk_answers"] = [0] * len(RISK_QUESTIONS)
    answers = ob["risk_answers"]

    # Ensure we have enough answer slots
    while len(answers) < len(RISK_QUESTIONS):
        answers.append(0)

    for i, q in enumerate(RISK_QUESTIONS):
        # Create a styled question card
        with st.container():
            st.markdown(f"#### {i+1}. {q.question}")

            # Extract labels from RiskOption objects for display
            option_labels = [opt.label for opt in q.options]

            # Ensure current answer index is valid
            current_index = answers[i] if isinstance(answers[i], int) and 0 <= answers[i] < len(option_labels) else 0

            # Radio with clean formatting - use labels, track by index
            selected_label = st.radio(
                label=f"Question {i+1}",
                options=option_labels,
                index=current_index,
                key=f"risk_q_{i}",
                label_visibility="collapsed",
                horizontal=False,
            )

            # Convert selected label back to index
            answers[i] = option_labels.index(selected_label) if selected_label in option_labels else 0

            st.markdown("---")

    ob["risk_answers"] = answers
    score, risk_tolerance = calculate_risk_score(answers)
    ob["data"]["risk_score"] = score

    # Display risk profile result with visual styling
    st.markdown("### Your Risk Profile")

    # Use the returned risk_tolerance for profile display
    profile_map = {
        "aggressive": ("🚀 Aggressive Growth", "You're comfortable with market volatility in pursuit of higher returns."),
        "moderate": ("⚖️ Moderate Balanced", "You prefer a balance between growth potential and stability."),
        "conservative": ("🛡️ Conservative", "You prioritize capital preservation over aggressive growth."),
    }
    profile, desc = profile_map.get(risk_tolerance.value, profile_map["moderate"])

    col1, col2 = st.columns([1, 2])
    with col1:
        st.metric("Risk Score", f"{score}/100")
    with col2:
        st.markdown(f"**{profile}**")
        st.caption(desc)


def _step_review(ob):
    d = ob["data"]
    st.header("✅ Review Your Plan")

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### 👤 Personal")
        st.write(f"**Name:** {d.get('name', 'My Plan')}")
        st.write(f"**Age:** {d.get('age', 35)}")
        st.write(f"**State:** {d.get('state', 'CA')}")
        st.write(f"**Spouse:** {'Yes' if d.get('has_spouse') else 'No'}")

        st.markdown("#### 🎯 Goals")
        st.write(f"**Retire at:** {d.get('retire_age', 65)}")
        st.write(f"**Plan through:** {d.get('life_expectancy', 95)}")
        st.write(f"**Annual spending:** ${d.get('annual_expenses', 80000):,.0f}")

    with c2:
        total = d.get("savings_401k", 0) + d.get("savings_roth", 0) + \
                d.get("savings_brokerage", 0) + d.get("savings_hsa", 0)
        st.markdown("#### 💰 Savings")
        st.write(f"**Total:** ${total:,.0f}")
        st.write(f"**Annual contributions:** ${d.get('annual_contrib', 0):,.0f}")

        st.markdown("#### 💼 Income")
        st.write(f"**Monthly SS:** ${d.get('ss_benefit', 2500):,.0f}")
        st.write(f"**SS claiming age:** {d.get('ss_claiming_age', 67)}")

        risk = d.get("risk_score", 50)
        st.markdown(f"#### 📊 Risk: {risk}/100")

    st.success("🎉 Everything looks good! Click **Create Plan** to generate your personalized scenario.")


def _create_scenario_from_onboarding(ob):
    """Build a Scenario from onboarding data and save it."""
    from retire.models.scenario import Scenario
    from retire.models.person import Person
    from retire.models.account import Account, AccountType
    from utils.persistence import save_scenarios, save_last_scenario_id
    from datetime import datetime

    d = ob["data"]
    today = date.today()
    age = d.get("age", 35)
    birth_date = date(today.year - age, today.month, today.day)

    # Map risk score to expected return
    risk = d.get("risk_score", 50)
    if risk >= 70:
        exp_return, std_dev = 0.08, 0.16
    elif risk >= 40:
        exp_return, std_dev = 0.07, 0.14
    else:
        exp_return, std_dev = 0.06, 0.10

    person = Person(
        name="Primary",
        birth_date=birth_date,
        retirement_age=d.get("retire_age", 65),
        life_expectancy=d.get("life_expectancy", 95),
        ss_claiming_age=d.get("ss_claiming_age", 67),
        estimated_ss_benefit=d.get("ss_benefit", 2500),
        state_of_residence=d.get("state", "CA").upper(),
    )

    contrib = d.get("annual_contrib", 30000)
    accounts = []
    if d.get("savings_401k", 0) > 0:
        accounts.append(Account(
            name="401(k)", account_type=AccountType.TRADITIONAL_401K,
            balance=d["savings_401k"], annual_contribution=int(contrib * 0.6), owner="primary",
        ))
    if d.get("savings_roth", 0) > 0:
        accounts.append(Account(
            name="Roth IRA", account_type=AccountType.ROTH_IRA,
            balance=d["savings_roth"], annual_contribution=min(7000, int(contrib * 0.2)), owner="primary",
        ))
    if d.get("savings_brokerage", 0) > 0:
        accounts.append(Account(
            name="Brokerage", account_type=AccountType.TAXABLE_BROKERAGE,
            balance=d["savings_brokerage"], annual_contribution=int(contrib * 0.15), owner="primary",
        ))
    if d.get("savings_hsa", 0) > 0:
        accounts.append(Account(
            name="HSA", account_type=AccountType.HSA,
            balance=d["savings_hsa"], annual_contribution=min(4150, int(contrib * 0.05)), owner="primary",
        ))

    if not accounts:
        accounts.append(Account(
            name="Savings", account_type=AccountType.TAXABLE_BROKERAGE,
            balance=10000, annual_contribution=contrib, owner="primary",
        ))

    scenario = Scenario(
        id=datetime.now().strftime("%Y%m%d_%H%M%S"),
        name=d.get("name", "My Retirement Plan"),
        primary=person,
        accounts=accounts,
        withdrawal_rate=0.04,
        expected_return=exp_return,
        return_std_dev=std_dev,
        annual_expenses=d.get("annual_expenses", 80000),
    )

    db = st.session_state.db
    db[scenario.id] = scenario.model_dump()
    save_scenarios(db)
    st.session_state.db = db
    st.session_state.scenario = scenario
    st.session_state.result = None
    save_last_scenario_id(scenario.id)

    # Clear onboarding state
    del st.session_state.onboarding

    st.success("🎉 Your retirement plan has been created! Head to the Monte Carlo tab to run a simulation.")
    st.balloons()
    st.rerun()
