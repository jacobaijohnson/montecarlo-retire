"""Scenario editor — full-featured multi-section configuration form.

Extracted from streamlit_app.py tab_editor(). Handles:
- Personal details (primary + spouse)
- Account management (add / edit / delete)
- Returns & withdrawal settings
- Roth conversion strategy with conversion window
- Equity & RSU section
- Save / delete persistence
"""

from __future__ import annotations

from datetime import date
from typing import Any, Optional

import streamlit as st

from ui_pages.help_tooltips import (
    show_help_expander,
    show_contextual_help,
    TOOLTIPS,
    get_tooltip,
)


def render_scenario_editor(
    scenario: Any = None,
    db: Optional[dict] = None,
) -> None:
    """Render the full scenario editor tab.

    This is the complete extraction of tab_editor() from streamlit_app.py.
    It reads from st.session_state for backward compatibility and writes
    updated scenario/result back into session state on save.

    Args:
        scenario: Current Scenario object (falls back to session_state)
        db: Persistence dict (falls back to session_state)
    """
    from retire.models.scenario import Scenario
    from retire.models.person import Person
    from retire.models.account import Account, AccountType
    from retire.models.provider import (
        Provider,
        get_workplace_providers,
        get_individual_providers,
        get_hsa_providers,
    )
    from utils.persistence import save_scenarios, save_last_scenario_id
    from ui.components.equity_planning import (
        render_equity_section_for_scenario_settings,
        get_equity_data,
    )

    s = scenario if scenario is not None else st.session_state.get("scenario")
    if not s:
        st.info("👈 Create or load a scenario to get started!")
        return

    db = db if db is not None else st.session_state.get("db", {})

    st.header("⚙️ Scenario Settings")

    # Workflow guidance
    st.info("""
    💡 **This is where you configure your retirement scenario.**
    - **Personal Details**: Your age, retirement age, Social Security
    - **Accounts**: All your 401(k)s, IRAs, HSAs, brokerage accounts
    - **Settings**: Expected returns, withdrawal rate, inflation

    After making changes, click **Save Changes** then go to 🎲 **Monte Carlo** to run a simulation.
    """)

    col1, col2 = st.columns([1, 1])

    with col1:
        name, current_age, retire_age, life_exp, ss_age, ss_benefit, state, \
            add_spouse, spouse_data = _render_personal_details(s)
        exp_return, std_dev, wr, inflation, expenses = _render_simulation_settings(s)
        roth_enabled, roth_limit, roth_start_age, roth_end_age = _render_roth_settings(s)

    with col2:
        accounts_to_keep = _render_accounts_section(s)

    # Equity & RSU section
    st.divider()
    render_equity_section_for_scenario_settings()

    from utils.validation import (
        show_age_validation_feedback,
        validate_financial_params,
    )

    st.divider()
    st.subheader("✅ Validation")
    v_col1, v_col2 = st.columns(2)

    with v_col1:
        ages_ok = show_age_validation_feedback(current_age, retire_age, life_exp)

    with v_col2:
        fin_ok, fin_msg = validate_financial_params(wr, exp_return, inflation)
        if fin_ok:
            real_return = exp_return - inflation
            st.success("✅ Financial parameters look good!")
            st.caption(
                f"📊 Real return: {real_return*100:.1f}% | "
                f"WR: {wr*100:.1f}% | "
                f"{'✅ WR < real return' if wr <= real_return else '⚠️ WR > real return'}"
            )
        else:
            st.error(fin_msg)

    # Show warning if validation issues exist
    if not ages_ok or not fin_ok:
        st.warning("⚠️ Please address validation issues above before saving.")

    st.divider()
    c1, c2, c3 = st.columns([1, 1, 2])

    with c1:
        if st.button("💾 Save Changes", type="primary", width="stretch"):
            try:
                today = date.today()
                birth_year = today.year - current_age
                birth_date = date(birth_year, today.month, today.day)

                updated_person = Person(
                    name=s.primary.name,
                    birth_date=birth_date,
                    retirement_age=retire_age,
                    life_expectancy=life_exp,
                    ss_claiming_age=ss_age,
                    estimated_ss_benefit=ss_benefit,
                    state_of_residence=state.upper(),
                )

                updated_scenario = Scenario(
                    id=s.id,
                    name=name,
                    primary=updated_person,
                    spouse=spouse_data if add_spouse else None,
                    accounts=accounts_to_keep if accounts_to_keep else s.accounts,
                    expected_return=exp_return,
                    return_std_dev=std_dev,
                    withdrawal_rate=wr,
                    inflation_rate=inflation,
                    annual_expenses=expenses,
                    withdrawal_strategy=s.withdrawal_strategy,
                    filing_status="married_filing_jointly" if add_spouse else "single",
                    include_state_tax=s.include_state_tax,
                    roth_conversion_strategy=roth_enabled,
                    roth_conversion_limit=roth_limit,
                    roth_conversion_start_age=roth_start_age if roth_enabled else None,
                    roth_conversion_end_age=roth_end_age if roth_enabled else None,
                )

                db[s.id] = updated_scenario.model_dump()
                db[f"{s.id}_equity"] = get_equity_data()
                save_scenarios(db)
                st.session_state.db = db
                st.session_state.scenario = updated_scenario
                st.session_state.result = None
                save_last_scenario_id(s.id)
                st.success("✅ Saved!")
                st.rerun()
            except Exception as e:
                st.error(f"❌ {e}")

    with c2:
        if st.button("🗑️ Delete Scenario", type="secondary", width="stretch"):
            if s.id in db:
                del db[s.id]
                save_scenarios(db)
                st.session_state.db = db
                st.session_state.scenario = None
                st.session_state.result = None
                st.success("🗑️ Deleted!")
                st.rerun()

    with c3:
        accs = accounts_to_keep if accounts_to_keep else s.accounts
        total = sum(a.balance for a in accs)
        yearly_contrib = sum(a.annual_contribution for a in accs)
        st.metric("Total Portfolio", f"${total:,.0f}")
        st.caption(f"Yearly savings: ${yearly_contrib:,.0f}")


# Sub-sections

def _render_personal_details(s):
    """Render personal details section. Returns all field values."""
    from retire.models.person import Person

    st.subheader("👤 Personal Details")

    with st.expander("Primary Person", expanded=True):
        name = st.text_input("Scenario Name", s.name, key="ed_name")
        c1, c2 = st.columns(2)
        current_age = c1.number_input("Current Age", 18, 90, s.primary.current_age, key="ed_age")
        retire_age = c2.number_input("Retirement Age", current_age + 1, 90, s.primary.retirement_age, key="ed_retire")
        life_exp = c1.number_input("Life Expectancy", retire_age + 1, 120, s.primary.life_expectancy, key="ed_life")
        ss_age = c2.number_input("SS Claiming Age", 62, 70, s.primary.ss_claiming_age, key="ed_ss_age")
        ss_benefit = st.number_input(
            "Est. Monthly SS $", 0, 15000, int(s.primary.estimated_ss_benefit or 2500), key="ed_ss",
            help="Your estimated monthly Social Security benefit at full retirement age",
        )
        state = st.text_input("State", s.primary.state_of_residence, max_chars=2, key="ed_state")

    # Spouse section
    has_spouse = s.spouse is not None
    add_spouse = st.checkbox("👫 Include Spouse", value=has_spouse, key="ed_has_spouse")

    spouse_data = None
    if add_spouse:
        with st.expander("Spouse Details", expanded=True):
            sp_c1, sp_c2 = st.columns(2)

            sp_current_age = s.spouse.current_age if s.spouse else current_age
            sp_retire_age = s.spouse.retirement_age if s.spouse else retire_age
            sp_life_exp = s.spouse.life_expectancy if s.spouse else life_exp
            sp_ss_age = s.spouse.ss_claiming_age if s.spouse else 67
            sp_ss_benefit = s.spouse.estimated_ss_benefit if s.spouse else 2000
            sp_state = s.spouse.state_of_residence if s.spouse else state

            spouse_age = sp_c1.number_input("Spouse Age", 18, 90, sp_current_age, key="ed_sp_age")
            spouse_retire = sp_c2.number_input("Spouse Retire Age", spouse_age + 1, 90, sp_retire_age, key="ed_sp_retire")
            spouse_life = sp_c1.number_input("Spouse Life Exp", spouse_retire + 1, 120, sp_life_exp, key="ed_sp_life")
            spouse_ss_age = sp_c2.number_input("Spouse SS Age", 62, 70, sp_ss_age, key="ed_sp_ss_age")
            spouse_ss = st.number_input(
                "Spouse Monthly SS $", 0, 15000, int(sp_ss_benefit or 2000), key="ed_sp_ss",
                help="Spouse's estimated monthly Social Security benefit",
            )

            today = date.today()
            sp_birth_year = today.year - spouse_age
            sp_birth_date = date(sp_birth_year, today.month, today.day)

            spouse_data = Person(
                name="Spouse",
                birth_date=sp_birth_date,
                retirement_age=spouse_retire,
                life_expectancy=spouse_life,
                ss_claiming_age=spouse_ss_age,
                estimated_ss_benefit=spouse_ss,
                state_of_residence=sp_state.upper() if sp_state else state.upper(),
            )

            st.divider()
            combined_ss = (ss_benefit + spouse_ss) * 12
            st.info(f"💰 **Combined SS**: ${combined_ss:,.0f}/year (${(ss_benefit + spouse_ss):,.0f}/month)")

    return name, current_age, retire_age, life_exp, ss_age, ss_benefit, state, add_spouse, spouse_data


def _render_simulation_settings(s):
    """Render returns & withdrawals expander. Returns field values."""
    st.subheader("⚙️ Simulation Settings")

    with st.expander("Returns & Withdrawals", expanded=True):
        c1, c2 = st.columns(2)
        exp_return = c1.slider("Expected Return %", 1.0, 15.0, s.expected_return * 100, 0.25, key="ed_ret") / 100
        std_dev = c2.slider("Volatility (Std Dev) %", 5.0, 30.0, s.return_std_dev * 100, 0.5, key="ed_std") / 100
        wr = c1.slider("Withdrawal Rate %", 1.0, 10.0, s.withdrawal_rate * 100, 0.25, key="ed_wr") / 100
        inflation = c2.slider("Inflation %", 1.0, 6.0, s.inflation_rate * 100, 0.25, key="ed_infl") / 100
        expenses = st.number_input(
            "Yearly Spending (in retirement) $", 0, 2_000_000, int(s.annual_expenses), 1000, key="ed_exp",
        )

    return exp_return, std_dev, wr, inflation, expenses


def _render_roth_settings(s):
    """Render Roth conversion strategy expander. Returns field values."""
    with st.expander("💰 Roth Conversion Strategy", expanded=False):
        st.caption("""
        **Roth Conversion Ladder**: Convert pre-tax (401k/IRA) to Roth during early retirement
        when your income is lower. This fills lower tax brackets and reduces future RMD taxes.
        """)

        roth_enabled = st.checkbox(
            "Enable Roth Conversions",
            value=getattr(s, 'roth_conversion_strategy', False),
            key="ed_roth_enabled",
            help="Automatically convert pre-tax to Roth during low-income years",
        )

        if roth_enabled:
            roth_limit = st.number_input(
                "Annual Conversion Limit $",
                min_value=0, max_value=500_000,
                value=int(getattr(s, 'roth_conversion_limit', 50000)),
                step=5000, key="ed_roth_limit",
                help="Maximum amount to convert per year. Strategy fills 12% bracket first.",
            )

            rmd_age = 73 if s.primary.birth_date.year >= 1951 else 72
            if s.primary.birth_date.year >= 1960:
                rmd_age = 75

            st.markdown("##### Conversion Window")
            st.caption("Set when to start and stop Roth conversions")

            col_start, col_end = st.columns(2)
            with col_start:
                default_start = getattr(s, 'roth_conversion_start_age', None) or s.primary.retirement_age
                roth_start_age = st.number_input(
                    "Start Age", min_value=50, max_value=80,
                    value=default_start, step=1, key="ed_roth_start",
                    help="Age to start conversions (often at retirement when income drops)",
                )
            with col_end:
                default_end = getattr(s, 'roth_conversion_end_age', None) or rmd_age
                roth_end_age = st.number_input(
                    "End Age", min_value=roth_start_age, max_value=85,
                    value=max(default_end, roth_start_age), step=1, key="ed_roth_end",
                    help="Age to stop conversions (typically before RMDs start)",
                )

            conversion_years = max(0, roth_end_age - roth_start_age)
            if conversion_years > 0:
                total_potential = conversion_years * roth_limit
                st.info(f"""
                📅 **Conversion Window**: Ages {roth_start_age} to {roth_end_age} ({conversion_years} years)

                💰 **Potential Total**: Up to ${total_potential:,} converted over {conversion_years} years
                (${roth_limit:,}/year × {conversion_years} years)

                ⚠️ **Note**: RMDs start at age {rmd_age}. Converting before RMDs reduces future forced withdrawals.
                """)
            else:
                st.warning("⚠️ No conversion window - end age must be greater than start age.")
        else:
            roth_limit = getattr(s, 'roth_conversion_limit', 50000)
            roth_start_age = None
            roth_end_age = None

    return roth_enabled, roth_limit, roth_start_age, roth_end_age


def _render_accounts_section(s):
    """Render the accounts column with existing + add-new. Returns accounts list."""
    from retire.models.account import Account, AccountType
    from retire.models.provider import (
        Provider,
        get_workplace_providers,
        get_individual_providers,
        get_hsa_providers,
    )

    st.subheader("💼 Accounts")
    st.caption("📝 Add all your retirement accounts here: 401(k), IRA, Roth, HSA, brokerage, etc.")

    account_types = {
        AccountType.TRADITIONAL_401K: "401(k) Traditional",
        AccountType.ROTH_401K: "401(k) Roth",
        AccountType.TRADITIONAL_IRA: "IRA Traditional",
        AccountType.ROTH_IRA: "IRA Roth / Backdoor Roth",
        AccountType.TAXABLE_BROKERAGE: "Taxable Brokerage",
        AccountType.HSA: "HSA",
    }

    accounts_to_keep = []
    for idx, acc in enumerate(s.accounts):
        with st.expander(f"📁 {acc.name} - ${acc.balance:,.0f}", expanded=False):
            c1, c2 = st.columns([3, 1])
            with c1:
                acc_name = st.text_input("Name", acc.name, key=f"acc_name_{idx}")
                acc_type = st.selectbox(
                    "Type", list(account_types.keys()),
                    index=list(account_types.keys()).index(acc.account_type),
                    format_func=lambda x: account_types[x], key=f"acc_type_{idx}",
                )
                acc_balance = st.number_input("Balance $", 0, 100_000_000, int(acc.balance), 1000, key=f"acc_bal_{idx}")
                acc_contrib = st.number_input("Yearly Contribution $", 0, 100_000, int(acc.annual_contribution), 500, key=f"acc_contrib_{idx}")

                st.caption("📅 Contribution Period (ages)")
                age_c1, age_c2 = st.columns(2)
                start_age = age_c1.number_input(
                    "Start Age", min_value=18, max_value=80,
                    value=acc.contribution_start_age or s.primary.current_age,
                    key=f"acc_start_{idx}", help="Age when contributions begin",
                )
                end_age = age_c2.number_input(
                    "End Age", min_value=start_age, max_value=90,
                    value=acc.contribution_end_age or s.primary.retirement_age,
                    key=f"acc_end_{idx}", help="Age when contributions stop",
                )

                acc_expense = st.number_input(
                    "Expense Ratio %", min_value=0.0, max_value=5.0,
                    value=(acc.expense_ratio or 0.0) * 100, step=0.01,
                    help="Annual fund fee as percentage. Index funds: 0.03-0.20%, Active funds: 0.50-1.50%",
                    key=f"acc_expense_{idx}",
                ) / 100

                acc_owner = st.selectbox(
                    "Owner", ["primary", "spouse"],
                    index=0 if acc.owner == "primary" else 1, key=f"acc_owner_{idx}",
                )

                # Provider selection
                st.caption("🏢 Provider (for action guidance)")
                if acc_type in [AccountType.TRADITIONAL_401K, AccountType.ROTH_401K]:
                    provider_list = get_workplace_providers()
                elif acc_type == AccountType.HSA:
                    provider_list = get_hsa_providers()
                else:
                    provider_list = get_individual_providers()

                provider_options = [(p, pname) for p, pname in provider_list if p != Provider.OTHER]
                provider_options.append((Provider.OTHER, "Other / Not Listed"))

                current_provider = getattr(acc, 'provider', None)
                provider_idx = 0
                for i, (p, _) in enumerate(provider_options):
                    if current_provider and current_provider == p.value:
                        provider_idx = i
                        break

                acc_provider = st.selectbox(
                    "Provider", [p for p, _ in provider_options],
                    index=provider_idx,
                    format_func=lambda x: next((pn for p, pn in provider_options if p == x), x.value),
                    key=f"acc_provider_{idx}",
                    help="Your account provider (Fidelity, Vanguard, etc.) - used for provider-specific guidance",
                )

            with c2:
                st.write("")
                st.write("")
                if st.button("🗑️", key=f"del_{idx}", help="Delete account"):
                    continue

            accounts_to_keep.append(Account(
                name=acc_name, account_type=acc_type, balance=acc_balance,
                annual_contribution=acc_contrib, contribution_start_age=start_age,
                contribution_end_age=end_age, expense_ratio=acc_expense, owner=acc_owner,
                provider=acc_provider.value if acc_provider else None,
                cost_basis=acc.cost_basis,
                employer_match_percent=acc.employer_match_percent,
                employer_match_limit=acc.employer_match_limit,
            ))

    # Add new account section
    st.divider()
    with st.expander("➕ Add New Account", expanded=False):
        new_name = st.text_input("Account Name", "New Account", key="new_acc_name")
        new_type = st.selectbox(
            "Account Type", list(account_types.keys()),
            format_func=lambda x: account_types[x], key="new_acc_type",
        )
        c1, c2 = st.columns(2)
        new_balance = c1.number_input("Balance $", 0, 100_000_000, 0, 1000, key="new_acc_bal")
        new_contrib = c2.number_input("Yearly Contribution $", 0, 100_000, 0, 500, key="new_acc_contrib")

        st.caption("📅 Contribution Period (ages)")
        age_c1, age_c2 = st.columns(2)
        new_start_age = age_c1.number_input(
            "Start Age", min_value=18, max_value=80,
            value=s.primary.current_age, key="new_acc_start",
            help="Age when contributions begin",
        )
        new_end_age = age_c2.number_input(
            "End Age", min_value=new_start_age, max_value=90,
            value=s.primary.retirement_age, key="new_acc_end",
            help="Age when contributions stop",
        )

        new_expense = st.number_input(
            "Expense Ratio %", min_value=0.0, max_value=5.0, value=0.10, step=0.01,
            help="Annual fund fee as percentage. Index funds: 0.03-0.20%, Active funds: 0.50-1.50%",
            key="new_acc_expense",
        ) / 100

        st.caption("🏢 Provider (for action guidance)")
        if new_type in [AccountType.TRADITIONAL_401K, AccountType.ROTH_401K]:
            new_provider_list = get_workplace_providers()
        elif new_type == AccountType.HSA:
            new_provider_list = get_hsa_providers()
        else:
            new_provider_list = get_individual_providers()

        new_provider_options = [(p, pname) for p, pname in new_provider_list if p != Provider.OTHER]
        new_provider_options.append((Provider.OTHER, "Other / Not Listed"))

        new_provider = st.selectbox(
            "Provider", [p for p, _ in new_provider_options],
            format_func=lambda x: next((pn for p, pn in new_provider_options if p == x), x.value),
            key="new_acc_provider",
            help="Your account provider - used for provider-specific guidance",
        )

        if st.button("➕ Add Account", type="secondary"):
            new_acc = Account(
                name=new_name, account_type=new_type, balance=new_balance,
                annual_contribution=new_contrib, contribution_start_age=new_start_age,
                contribution_end_age=new_end_age, expense_ratio=new_expense,
                owner="primary",
                provider=new_provider.value if new_provider else None,
            )
            accounts_to_keep.append(new_acc)
            st.success(f"✅ Added {new_name}")
            st.rerun()

    return accounts_to_keep
