"""Real estate management — property portfolio UI.

Uses existing RealEstateAsset and RealEstatePortfolio from
retire.models.real_estate. Provides add/edit/delete property management
and portfolio summary dashboard.
"""

from __future__ import annotations

from typing import Any, Optional

import streamlit as st


def render_real_estate(
    scenario: Any = None,
    result: Optional[Any] = None,  # noqa: ARG001 — standard render_* interface
) -> None:
    """Render the real estate property management UI."""
    from retire.models.real_estate import RealEstateAsset, RealEstatePortfolio

    s = scenario if scenario is not None else st.session_state.get("scenario")
    if not s:
        st.info("👈 Create or load a scenario to get started!")
        return

    st.header("🏠 Real Estate Portfolio")
    st.markdown("Track properties, mortgages, rental income, and plan sales in retirement.")

    if "real_estate_portfolio" not in st.session_state:
        st.session_state.real_estate_portfolio = RealEstatePortfolio()

    portfolio: RealEstatePortfolio = st.session_state.real_estate_portfolio

    t1, t2 = st.tabs(["🏘️ Properties", "📊 Portfolio Summary"])

    with t1:
        _render_properties(portfolio, s, RealEstateAsset)
    with t2:
        _render_portfolio_summary(portfolio, s)


def _render_properties(portfolio, s, RealEstateAsset):
    """Render property list with add/edit/delete."""

    # Existing properties
    for i, prop in enumerate(portfolio.properties):
        with st.expander(f"🏠 {prop.name} — ${prop.current_value:,.0f}", expanded=False):
            c1, c2 = st.columns(2)
            with c1:
                st.markdown("**Property Details**")
                st.metric("Current Value", f"${prop.current_value:,.0f}")
                st.metric("Equity", f"${prop.equity:,.0f}")
                if prop.mortgage_balance > 0:
                    st.metric("Mortgage Balance", f"${prop.mortgage_balance:,.0f}")
                    st.caption(f"Rate: {prop.mortgage_rate*100:.2f}% | Payment: ${prop.payment_monthly:,.0f}/mo")
                    st.caption(f"LTV: {prop.loan_to_value*100:.0f}%")

            with c2:
                st.markdown("**Annual Costs**")
                annual_costs = prop.property_tax_annual + prop.insurance_annual + prop.maintenance_annual + (prop.hoa_monthly * 12)
                st.metric("Total Annual Costs", f"${annual_costs:,.0f}")
                st.caption(f"Tax: ${prop.property_tax_annual:,.0f} | Insurance: ${prop.insurance_annual:,.0f}")
                st.caption(f"Maintenance: ${prop.maintenance_annual:,.0f} | HOA: ${prop.hoa_monthly*12:,.0f}/yr")

                if prop.rental_income_monthly > 0:
                    st.metric("Net Rental Income", f"${prop.net_rental_income_monthly:,.0f}/mo")
                    st.caption(f"Gross: ${prop.rental_income_monthly:,.0f}/mo | Vacancy: {prop.vacancy_rate*100:.0f}%")
                    if prop.cap_rate:
                        st.caption(f"Cap Rate: {prop.cap_rate*100:.1f}%")

            if prop.planned_sale_age:
                st.info(f"📅 Planned sale at age {prop.planned_sale_age} — Net proceeds: ${prop.net_sale_proceeds:,.0f}")

            if st.button("🗑️ Remove Property", key=f"del_prop_{i}"):
                portfolio.remove_property(i)
                st.rerun()

    # Add new property
    st.divider()
    with st.expander("➕ Add New Property", expanded=len(portfolio.properties) == 0):
        name = st.text_input("Property Name", "Primary Residence", key="new_prop_name")

        prop_type = st.selectbox(
            "Type", ["primary_residence", "rental", "vacation_home"],
            format_func=lambda x: x.replace("_", " ").title(),
            key="new_prop_type",
        )

        c1, c2 = st.columns(2)
        value = c1.number_input("Current Value $", 0, 50_000_000, 500000, 10000, key="new_prop_value")
        purchase_price = c2.number_input("Purchase Price $", 0, 50_000_000, 400000, 10000, key="new_prop_purchase")

        st.markdown("##### 🏦 Mortgage")
        has_mortgage = st.checkbox("Has Mortgage", True, key="new_prop_has_mortgage")
        mortgage_balance = 0
        mortgage_rate = 0.0
        payment_monthly = 0
        if has_mortgage:
            mc1, mc2, mc3 = st.columns(3)
            mortgage_balance = mc1.number_input("Balance $", 0, 50_000_000, 300000, 5000, key="new_prop_mort_bal")
            mortgage_rate = mc2.number_input("Rate %", 0.0, 15.0, 6.5, 0.125, key="new_prop_mort_rate") / 100
            payment_monthly = mc3.number_input("Payment $/mo", 0, 50000, 2500, 100, key="new_prop_mort_pmt")

        st.markdown("##### 💸 Annual Costs")
        cc1, cc2 = st.columns(2)
        prop_tax = cc1.number_input("Property Tax $/yr", 0, 200000, 8000, 500, key="new_prop_tax")
        insurance = cc2.number_input("Insurance $/yr", 0, 50000, 2000, 100, key="new_prop_insurance")
        maintenance = cc1.number_input("Maintenance $/yr", 0, 100000, 5000, 500, key="new_prop_maint")
        hoa = cc2.number_input("HOA $/mo", 0, 5000, 0, 50, key="new_prop_hoa")

        st.markdown("##### 🏠 Rental Income")
        is_rental = prop_type == "rental"
        rental_income = 0
        vacancy = 0.0
        mgr_fee = 0.0
        if is_rental or st.checkbox("Has Rental Income", False, key="new_prop_is_rental"):
            rc1, rc2, rc3 = st.columns(3)
            rental_income = rc1.number_input("Rent $/mo", 0, 50000, 2500, 100, key="new_prop_rent")
            vacancy = rc2.number_input("Vacancy %", 0.0, 50.0, 5.0, 1.0, key="new_prop_vacancy") / 100
            mgr_fee = rc3.number_input("Manager Fee %", 0.0, 20.0, 0.0, 1.0, key="new_prop_mgr") / 100

        st.markdown("##### 📅 Sale Planning")
        plan_sale = st.checkbox("Plan to sell", False, key="new_prop_plan_sale")
        sale_age = None
        sale_costs = 0.06
        if plan_sale:
            sc1, sc2 = st.columns(2)
            sale_age = sc1.number_input("Sell at Age", s.primary.current_age, 100, 70, key="new_prop_sale_age")
            sale_costs = sc2.number_input("Sale Costs %", 0.0, 15.0, 6.0, 0.5, key="new_prop_sale_costs") / 100

        if st.button("➕ Add Property", type="primary"):
            new_prop = RealEstateAsset(
                name=name,
                property_type=prop_type,
                current_value=value,
                purchase_price=purchase_price,
                mortgage_balance=mortgage_balance,
                mortgage_rate=mortgage_rate,
                payment_monthly=payment_monthly,
                property_tax_annual=prop_tax,
                insurance_annual=insurance,
                maintenance_annual=maintenance,
                hoa_monthly=hoa,
                rental_income_monthly=rental_income,
                vacancy_rate=vacancy,
                property_manager_fee=mgr_fee,
                planned_sale_age=sale_age,
                sale_costs_percent=sale_costs,
            )
            portfolio.add_property(new_prop)
            st.success(f"✅ Added {name}")
            st.rerun()


def _render_portfolio_summary(portfolio, s):
    """Render portfolio-level summary and metrics."""
    if not portfolio.properties:
        st.info("➕ Add properties to see your portfolio summary.")
        return

    st.subheader("📊 Portfolio Summary")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Value", f"${portfolio.total_value:,.0f}")
    c2.metric("Total Equity", f"${portfolio.total_equity:,.0f}")
    c3.metric("Properties", len(portfolio.properties))
    c4.metric("Annual Cash Flow", f"${portfolio.total_annual_cash_flow:,.0f}")

    st.divider()

    # Property breakdown table
    import pandas as pd
    rows = []
    for prop in portfolio.properties:
        annual_costs = prop.property_tax_annual + prop.insurance_annual + prop.maintenance_annual + (prop.hoa_monthly * 12)
        annual_rent = prop.net_rental_income_monthly * 12 if prop.rental_income_monthly > 0 else 0
        rows.append({
            "Property": prop.name,
            "Type": prop.property_type.replace("_", " ").title(),
            "Value": f"${prop.current_value:,.0f}",
            "Equity": f"${prop.equity:,.0f}",
            "Mortgage": f"${prop.mortgage_balance:,.0f}" if prop.mortgage_balance > 0 else "—",
            "Annual Costs": f"${annual_costs:,.0f}",
            "Rental Income": f"${annual_rent:,.0f}/yr" if annual_rent > 0 else "—",
            "Sale Plan": f"Age {prop.planned_sale_age}" if prop.planned_sale_age else "—",
        })
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    # Impact on retirement
    st.divider()
    st.markdown("### 🎯 Impact on Retirement")

    total_equity = portfolio.total_equity
    total_costs = sum(
        p.property_tax_annual + p.insurance_annual + p.maintenance_annual + (p.hoa_monthly * 12)
        for p in portfolio.properties
    )
    total_rental = sum(p.net_rental_income_monthly * 12 for p in portfolio.properties if p.rental_income_monthly > 0)

    net_annual = total_rental - total_costs
    st.metric("Net Annual Real Estate Cash Flow", f"${net_annual:,.0f}",
              delta=f"{'Positive' if net_annual > 0 else 'Costs exceed income'}")

    if total_equity > 0:
        equity_pct_of_portfolio = total_equity / (s.total_balance + total_equity) * 100
        st.caption(f"🏠 Real estate equity is **{equity_pct_of_portfolio:.0f}%** of your total net worth")
