"""
Equity & RSU planning tool render functions.

Provides the Streamlit UI for RSU vest tracking, price simulation,
RSU income by year, and equity settings.
These are integrated into the ~/retire project's Advanced Planning tab.
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# Ensure project root is on path
_project_root = Path(__file__).parent.parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

_src_root = _project_root / "src"
if str(_src_root) not in sys.path:
    sys.path.insert(0, str(_src_root))

from utils.stock_prices import (
    get_current_price,
    get_historical_price,
    get_ticker_info,
    validate_ticker,
)

from retire.engine.rsu_withholding import (
    RSUWithholdingEngine,
    FilingStatus as RSUFilingStatus, STATE_SUPPLEMENTAL_RATES,
)

if TYPE_CHECKING:
    from retire.models.scenario import Scenario


# Session State Helpers

_EQUITY_PREFIX = "tool_equity_"

_EQUITY_KEYS = [
    "stock_ticker", "estimated_tax_rate",
    "vest_entries",
    "use_detailed_withholding", "withholding_state", "base_salary",
]

_VEST_ENTRY_REQUIRED_KEYS = {"vest_date": str, "shares_granted": (int, float)}


def validate_equity_json(data: dict) -> tuple[bool, str]:
    """Validate equity JSON data against the expected schema.

    Returns (True, "") on success or (False, "error message") on failure.
    """
    if not isinstance(data, dict):
        return False, f"Expected a JSON object (dict), got {type(data).__name__}"

    _type_map: dict[str, type | tuple[type, ...]] = {
        "stock_ticker": str,
        "estimated_tax_rate": (int, float),
        "vest_entries": list,
    }

    for key, expected in _type_map.items():
        if key in data and not isinstance(data[key], expected):
            return False, (
                f"Key '{key}' should be {expected} but got "
                f"{type(data[key]).__name__}"
            )

    vest_entries = data.get("vest_entries")
    if vest_entries is not None:
        if not isinstance(vest_entries, list):
            return False, "Key 'vest_entries' must be a list"
        for idx, entry in enumerate(vest_entries):
            if not isinstance(entry, dict):
                return False, f"vest_entries[{idx}] must be a dict, got {type(entry).__name__}"
            for req_key, req_type in _VEST_ENTRY_REQUIRED_KEYS.items():
                if req_key not in entry:
                    return False, f"vest_entries[{idx}] missing required key '{req_key}'"
                if not isinstance(entry[req_key], req_type):
                    return False, (
                        f"vest_entries[{idx}]['{req_key}'] should be "
                        f"{req_type} but got {type(entry[req_key]).__name__}"
                    )

    return True, ""


def _get(key: str, default=None):
    return st.session_state.get(f"{_EQUITY_PREFIX}{key}", default)


def _set(key: str, value):
    st.session_state[f"{_EQUITY_PREFIX}{key}"] = value


def _init_equity_state():
    """Initialize equity-related session state if not present."""
    defaults = {
        "stock_ticker": "META",
        "estimated_tax_rate": 0.45,  # ~37% fed + ~9.3% CA; user-adjustable in Equity Settings
        "vest_entries": [],
    }
    for key, val in defaults.items():
        if _get(key) is None:
            _set(key, val)


def _get_vest_entries() -> list[dict]:
    """Get vest entries from session state as list of dicts."""
    _init_equity_state()
    return _get("vest_entries", [])


def _vest_dict_to_date(v: dict) -> date:
    """Convert vest_date string to date object."""
    d = v.get("vest_date", "")
    if isinstance(d, str):
        return date.fromisoformat(d)
    return d


def _make_withholding_engine(
    state: str | None = None,
    filing_status: str | None = None,
    ytd_wages: float | None = None,
) -> RSUWithholdingEngine:
    """Build an RSUWithholdingEngine from session state (or explicit overrides)."""
    _state = (state or _get("withholding_state", "CA")).upper()
    _filing = filing_status or _get("filing_status", "single")
    _ytd = ytd_wages if ytd_wages is not None else _get("base_salary", 200_000)
    fs_map = {
        "single": RSUFilingStatus.SINGLE,
        "married_filing_jointly": RSUFilingStatus.MARRIED_FILING_JOINTLY,
        "head_of_household": RSUFilingStatus.HEAD_OF_HOUSEHOLD,
    }
    return RSUWithholdingEngine(
        state=_state,
        filing_status=fs_map.get(_filing, RSUFilingStatus.SINGLE),
        ytd_gross_wages=_ytd,
    )


# 1. RSU Dashboard


def render_rsu_dashboard(scenario: "Scenario", result=None) -> None:
    """RSU Dashboard — forward-looking view of unvested RSUs only.

    Vested RSUs are already in your brokerage (Schwab) account and tracked
    there.  This tool focuses on what's still coming.
    """
    _init_equity_state()

    vests = _get_vest_entries()
    ticker = _get("stock_ticker", "META")
    tax_rate = _get("estimated_tax_rate", 0.45)

    if not vests:
        st.info(
            "📋 No vest entries yet. Use the **⚙️ Equity Settings** tool "
            "to add your RSU grants and vest schedule."
        )
        return

    current_price = get_current_price(ticker)
    if not current_price:
        st.error(f"Unable to fetch price for {ticker}. Check your internet connection.")
        return

    today = date.today()
    unvested = sorted(
        [v for v in vests if _vest_dict_to_date(v) > today],
        key=lambda v: _vest_dict_to_date(v),
    )

    if not unvested:
        st.warning("All RSUs have vested — nothing left to plan around. "
                    "Those shares are in your brokerage account now.")
        return

    total_unvested_shares = sum(v["shares_granted"] for v in unvested)
    total_unvested_value = total_unvested_shares * current_price
    if _get("use_detailed_withholding", False):
        engine = _make_withholding_engine()
        _wh = engine.calculate_withholding(shares=total_unvested_shares, price_per_share=current_price)
        total_after_tax = _wh.net_value
        effective_rate = _wh.effective_rate
    else:
        total_after_tax = total_unvested_value * (1 - tax_rate)
        effective_rate = tax_rate

    show_tax = st.toggle("Show after-tax values", value=True, key="rsu_dash_tax")

    # Metrics
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric(f"{ticker} Price", f"${current_price:,.2f}")
    with col2:
        st.metric("Unvested RSUs", f"{total_unvested_shares:,.1f}")
    with col3:
        val = total_after_tax if show_tax else total_unvested_value
        label = "Unvested Value (after tax)" if show_tax else "Unvested Value (pre-tax)"
        st.metric(label, f"${val:,.0f}")
    with col4:
        st.metric("Effective Tax Rate", f"{effective_rate:.1%}")

    st.divider()

    # Upcoming vests table
    st.subheader("📅 Upcoming Vests")
    rows = []
    for v in unvested:
        vd = _vest_dict_to_date(v)
        shares = v["shares_granted"]
        pre_tax = shares * current_price
        if _get("use_detailed_withholding", False):
            _eng = _make_withholding_engine()
            post_tax = _eng.calculate_withholding(shares=shares, price_per_share=current_price).net_value
        else:
            post_tax = pre_tax * (1 - tax_rate)
        rows.append({
            "Date": vd,
            "Shares": shares,
            "Value": f"${post_tax:,.0f}" if show_tax else f"${pre_tax:,.0f}",
            "Grant": v.get("vest_description", ""),
        })
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

    # Vest timeline chart
    st.subheader("📊 Vest Timeline")
    chart_data = []
    for v in unvested:
        vd = _vest_dict_to_date(v)
        shares = v["shares_granted"]
        if _get("use_detailed_withholding", False) and show_tax:
            _eng2 = _make_withholding_engine()
            val = _eng2.calculate_withholding(shares=shares, price_per_share=current_price).net_value
        else:
            val = shares * current_price * ((1 - tax_rate) if show_tax else 1)
        chart_data.append({
            "Date": vd,
            "Value": val,
            "Grant": v.get("vest_description", "Unknown"),
        })
    df = pd.DataFrame(chart_data)

    fig = go.Figure()
    for grant in df["Grant"].unique():
        gdf = df[df["Grant"] == grant]
        fig.add_trace(go.Bar(
            x=gdf["Date"], y=gdf["Value"], name=grant,
            hovertemplate="%{x}<br>$%{y:,.0f}<extra>%{fullData.name}</extra>",
        ))
    fig.update_layout(
        barmode="stack",
        yaxis_title="Value ($)",
        xaxis_title="Vest Date",
        height=400,
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    st.plotly_chart(fig, width="stretch")

    # Annual projection
    with st.expander("🔗 Projected RSU Income by Year"):
        annual_rsu = {}
        for v in unvested:
            year = _vest_dict_to_date(v).year
            if _get("use_detailed_withholding", False):
                _eng3 = _make_withholding_engine()
                val = _eng3.calculate_withholding(
                    shares=v["shares_granted"], price_per_share=current_price
                ).net_value
            else:
                val = v["shares_granted"] * current_price * (1 - tax_rate)
            annual_rsu[year] = annual_rsu.get(year, 0) + val

        for year in sorted(annual_rsu.keys()):
            st.markdown(f"- **{year}**: ${annual_rsu[year]:,.0f}")

        total_projected = sum(annual_rsu.values())
        st.markdown(f"\n**Total projected RSU income**: ${total_projected:,.0f}")
        st.caption(
            "💡 This income supplements your pre-retirement savings. "
            "Consider adding it as a bridge income stream in the Bridge Income tool."
        )

    # Vest history (collapsed by default — for reference only)
    vested = sorted(
        [v for v in vests if _vest_dict_to_date(v) <= today],
        key=lambda v: _vest_dict_to_date(v),
        reverse=True,
    )
    if vested:
        with st.expander(f"📜 Vest History ({len(vested)} vested — already in brokerage)"):
            st.caption(
                "These RSUs already vested and are in your brokerage account. "
                "They're shown here for reference only — not counted in projections."
            )
            hist_rows = []
            for v in vested:
                vd = _vest_dict_to_date(v)
                shares = v["shares_granted"]
                hist_rows.append({
                    "Date": vd,
                    "Shares": shares,
                    "Grant": v.get("vest_description", ""),
                })
            st.dataframe(pd.DataFrame(hist_rows), hide_index=True, width="stretch")


# 2. Price Simulator


def render_price_simulator(scenario: "Scenario", result=None) -> None:
    """What-if price simulator for unvested RSUs."""
    _init_equity_state()

    vests = _get_vest_entries()
    ticker = _get("stock_ticker", "META")
    tax_rate = _get("estimated_tax_rate", 0.45)

    if not vests:
        st.info("📋 No vest entries yet. Use **⚙️ Equity Settings** to add your RSU data.")
        return

    current_price = get_current_price(ticker)
    if not current_price:
        st.error(f"Unable to fetch price for {ticker}.")
        return

    today = date.today()
    unvested = sorted(
        [v for v in vests if _vest_dict_to_date(v) > today],
        key=lambda v: _vest_dict_to_date(v),
    )

    if not unvested:
        st.warning("All vests have already vested. No unvested RSUs to simulate.")
        return

    st.markdown(f"**Current {ticker} price: ${current_price:,.2f}**")

    # Slider
    min_price = current_price * 0.25
    max_price = current_price * 3.0
    sim_price = st.slider(
        "Simulated Stock Price",
        min_value=min_price,
        max_value=max_price,
        value=current_price * 1.25,
        step=1.0,
        format="$%.0f",
        key="sim_price_slider",
    )

    show_tax = st.toggle("Show after-tax values", value=True, key="sim_tax")

    total_shares = sum(v["shares_granted"] for v in unvested)
    if _get("use_detailed_withholding", False) and show_tax:
        _eng_cur = _make_withholding_engine()
        current_total = _eng_cur.calculate_withholding(
            shares=total_shares, price_per_share=current_price
        ).net_value
        _eng_sim = _make_withholding_engine()
        sim_total = _eng_sim.calculate_withholding(
            shares=total_shares, price_per_share=sim_price
        ).net_value
        tax_mult = 1.0  # already applied
    else:
        tax_mult = (1 - tax_rate) if show_tax else 1.0
        current_total = total_shares * current_price * tax_mult
        sim_total = total_shares * sim_price * tax_mult
    diff = sim_total - current_total
    pct = ((sim_price / current_price) - 1) * 100

    # Metrics
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.metric("Simulated Price", f"${sim_price:,.0f}", f"{pct:+.1f}%")
    with c2:
        st.metric("Unvested Shares", f"{total_shares:,.1f}")
    with c3:
        st.metric("Current Value", f"${current_total:,.0f}")
    with c4:
        st.metric("Simulated Value", f"${sim_total:,.0f}", f"${diff:+,.0f}")

    # Detail table
    if st.checkbox("Show detailed vest breakdown", value=False, key="sim_detail"):
        rows = []
        for v in unvested:
            shares = v["shares_granted"]
            cur_val = shares * current_price * tax_mult
            sim_val = shares * sim_price * tax_mult
            rows.append({
                "Vest Date": _vest_dict_to_date(v),
                "Shares": shares,
                "Current Value": round(cur_val, 2),
                "Simulated Value": round(sim_val, 2),
                "Difference": round(sim_val - cur_val, 2),
                "Grant": v.get("vest_description", ""),
            })
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


# 3. Total Compensation (RSU Income by Year)


def render_total_compensation(scenario: "Scenario", result=None) -> None:
    """RSU income by year — full history plus future projections.

    Shows all vest years for context, with clear labeling of what's already
    vested (and sitting in your brokerage) vs what's still coming.
    """
    _init_equity_state()

    vests = _get_vest_entries()
    ticker = _get("stock_ticker", "META")
    tax_rate = _get("estimated_tax_rate", 0.45)

    if not vests:
        st.info("📋 No vest entries yet. Use **⚙️ Equity Settings** to add your RSU data.")
        return

    current_price = get_current_price(ticker) if ticker else None
    if not current_price:
        st.warning(f"Unable to fetch {ticker} price.")
        return

    today = date.today()

    show_tax = st.toggle("Show after-tax values", value=True, key="tc_tax")
    if _get("use_detailed_withholding", False) and show_tax:
        tax_mult = None  # signal to use engine per-vest
    else:
        tax_mult = (1 - tax_rate) if show_tax else 1.0

    # Group by year — all years
    years = sorted(set(_vest_dict_to_date(v).year for v in vests))
    rows = []
    for year in years:
        year_vests = [v for v in vests if _vest_dict_to_date(v).year == year]
        shares = sum(v["shares_granted"] for v in year_vests)
        if tax_mult is None:
            _eng_tc = _make_withholding_engine()
            value = _eng_tc.calculate_withholding(
                shares=shares, price_per_share=current_price
            ).net_value
        else:
            value = shares * current_price * tax_mult
        status = "✅ Vested" if year < today.year else (
            "🔄 Partial" if year == today.year else "📅 Upcoming"
        )
        rows.append({
            "Year": year,
            "Status": status,
            "Vests": len(year_vests),
            "Shares": round(shares, 2),
            "RSU Value": round(value, 0),
        })

    st.subheader(f"📊 RSU Income by Year ({ticker} @ ${current_price:,.2f})")
    st.caption(
        "⚠️ Vested RSU values shown at **today's** price for comparison. "
        "Actual vested value depends on price at vest date. "
        "Vested shares are already in your brokerage account — don't double-count."
    )
    df = pd.DataFrame(rows)
    st.dataframe(
        df.style.format({"RSU Value": "${:,.0f}", "Shares": "{:,.2f}"}),
        hide_index=True, width="stretch",
    )

    # Bar chart — color-code vested vs upcoming
    fig = go.Figure()
    vested_rows = [r for r in rows if r["Status"] in ("✅ Vested", "🔄 Partial")]
    upcoming_rows = [r for r in rows if r["Status"] == "📅 Upcoming"]

    if vested_rows:
        fig.add_trace(go.Bar(
            x=[r["Year"] for r in vested_rows],
            y=[r["RSU Value"] for r in vested_rows],
            name="Vested (in brokerage)",
            marker_color="#9E9E9E",
            opacity=0.5,
        ))
    if upcoming_rows:
        fig.add_trace(go.Bar(
            x=[r["Year"] for r in upcoming_rows],
            y=[r["RSU Value"] for r in upcoming_rows],
            name="Upcoming (future income)",
            marker_color="#4CAF50",
        ))
    # Current year partial
    partial_rows = [r for r in rows if r["Status"] == "🔄 Partial"]
    if partial_rows:
        fig.add_trace(go.Bar(
            x=[r["Year"] for r in partial_rows],
            y=[r["RSU Value"] for r in partial_rows],
            name="Current year (mixed)",
            marker_color="#FFC107",
        ))

    fig.update_layout(
        barmode="group",
        yaxis_title="RSU Value ($)",
        height=350,
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    st.plotly_chart(fig, width="stretch")

    # Totals — clearly separated
    unvested_total = sum(r["RSU Value"] for r in rows if r["Status"] == "📅 Upcoming")
    vested_total = sum(r["RSU Value"] for r in rows if r["Status"] in ("✅ Vested", "🔄 Partial"))
    c1, c2 = st.columns(2)
    with c1:
        st.metric("📅 Upcoming RSU Income", f"${unvested_total:,.0f}")
        st.caption("Future income — not yet in your accounts")
    with c2:
        st.metric("✅ Vested RSU Income", f"${vested_total:,.0f}", help="Already in brokerage")
        st.caption("Already in brokerage — don't count again")


# 5. Equity Settings


def render_equity_settings(scenario: "Scenario", result=None) -> None:
    """Settings for equity tracking — ticker, grants, vest schedule."""
    _init_equity_state()

    st.markdown("### Stock Configuration")

    col1, col2 = st.columns(2)

    with col1:
        ticker = st.text_input(
            "Stock Ticker", value=_get("stock_ticker", "META"), key="eq_ticker_input"
        )
        if ticker != _get("stock_ticker"):
            _set("stock_ticker", ticker.upper())

    with col2:
        tax_rate = st.number_input(
            "Estimated Tax Rate %",
            min_value=0.0, max_value=70.0,
            value=_get("estimated_tax_rate", 0.45) * 100,
            step=1.0,
            key="eq_tax_input",
        )
        _set("estimated_tax_rate", tax_rate / 100)

    st.caption(
        "💡 Tip: Estimated combined tax rates — 37-45% (CA high earner), "
        "30-35% (TX/FL/WA), 22-28% (low-mid income). "
        "Adjust based on your total income and state."
    )

    # Detailed withholding option
    use_detailed = st.checkbox(
        "Use detailed RSU withholding model",
        value=_get("use_detailed_withholding", False),
        help="Calculate withholding using IRS supplemental wage rules (22% federal + FICA + state)",
        key="eq_use_detailed",
    )
    _set("use_detailed_withholding", use_detailed)

    if use_detailed:
        state_col1, state_col2 = st.columns(2)
        with state_col1:
            states = sorted(STATE_SUPPLEMENTAL_RATES.keys())
            default_idx = states.index("CA") if "CA" in states else 0
            selected_state = st.selectbox(
                "State", states, index=default_idx,
                key="eq_state",
                help="State for supplemental wage withholding",
            )
            _set("withholding_state", selected_state)
        with state_col2:
            base_salary = st.number_input(
                "Base Salary ($)", value=_get("base_salary", 200000),
                min_value=0, step=10000, key="eq_base_salary",
                help="Annual base salary (affects FICA and Additional Medicare thresholds)",
            )
            _set("base_salary", base_salary)

    # Validate tickers
    if ticker:
        price = get_current_price(ticker.upper())
        if price:
            st.success(f"✅ {ticker.upper()} — ${price:,.2f}")
        else:
            st.warning(f"⚠️ Could not fetch price for {ticker}")

    st.divider()
    st.markdown("### 🎁 Grant Generator")
    st.caption("Generate a vest schedule from grant details")

    gc1, gc2, gc3 = st.columns(3)
    with gc1:
        grant_name = st.text_input("Grant Name", "2025 Refresher", key="eq_gname")
        grant_date = st.date_input("Grant Date", date(2025, 3, 15), key="eq_gdate")
    with gc2:
        total_shares = st.number_input(
            "Total Shares", min_value=0.0, value=100.0, step=10.0, key="eq_gshares"
        )
        vest_years = st.number_input(
            "Vesting Period (years)", min_value=1, max_value=6, value=4, key="eq_gperiod"
        )
    with gc3:
        vests_per_year = st.selectbox(
            "Vests per Year", [1, 2, 4, 12], index=2, key="eq_gfreq"
        )
        cliff_months = st.number_input(
            "Cliff (months)", min_value=0, max_value=24, value=0, key="eq_gcliff"
        )

    if st.button("➕ Generate Vest Schedule", key="eq_gen_btn", type="primary"):
        total_vests = vest_years * vests_per_year
        months_between = 12 // vests_per_year
        shares_per_vest = total_shares / total_vests

        adj_cliff_month = grant_date.month + cliff_months % 12
        cliff_year_add = cliff_months // 12 + (1 if adj_cliff_month > 12 else 0)
        cliff_month_final = adj_cliff_month if adj_cliff_month <= 12 else adj_cliff_month - 12
        cliff_date = date(grant_date.year + cliff_year_add, cliff_month_final, grant_date.day)

        new_entries = []
        cliff_accumulator = 0.0

        for i in range(1, total_vests + 1):
            months_offset = i * months_between
            vest_year = grant_date.year + (grant_date.month - 1 + months_offset) // 12
            vest_month = (grant_date.month - 1 + months_offset) % 12 + 1
            vest_d = date(vest_year, vest_month, 15)

            if vest_d < cliff_date:
                cliff_accumulator += shares_per_vest
                continue

            shares = shares_per_vest + cliff_accumulator
            cliff_accumulator = 0.0

            new_entries.append({
                "vest_date": vest_d.isoformat(),
                "shares_granted": round(shares, 4),
                "date_granted": grant_date.isoformat(),
                "vest_description": grant_name,
                "stock_ticker": _get("stock_ticker", "META"),
            })

        current = _get_vest_entries()
        current.extend(new_entries)
        _set("vest_entries", current)
        st.success(f"✅ Generated {len(new_entries)} vest entries for **{grant_name}**")
        st.rerun()

    # Current vest table
    st.divider()
    st.markdown("### 📋 Current Vest Schedule")

    vests = _get_vest_entries()
    if vests:
        # Grant summary
        grants = {}
        for v in vests:
            name = v.get("vest_description", "Unknown")
            if name not in grants:
                grants[name] = {"count": 0, "shares": 0.0}
            grants[name]["count"] += 1
            grants[name]["shares"] += v["shares_granted"]

        st.markdown("**Grant Summary:**")
        summary_rows = []
        for name, info in grants.items():
            summary_rows.append({
                "Grant": name,
                "Vests": info["count"],
                "Total Shares": round(info["shares"], 2),
            })
        st.dataframe(pd.DataFrame(summary_rows), hide_index=True)

        # Full editable table
        with st.expander(f"📝 Full Vest Table ({len(vests)} entries)", expanded=False):
            df = pd.DataFrame(vests)
            edited = st.data_editor(
                df,
                num_rows="dynamic",
                hide_index=True,
                width="stretch",
                key="eq_vest_editor",
            )
            if st.button("💾 Save Changes", key="eq_save_vests"):
                _set("vest_entries", edited.to_dict(orient="records"))
                st.success("Vest entries updated!")
                st.rerun()

        # Clear all
        if st.button("🗑️ Clear All Vests", key="eq_clear", type="secondary"):
            _set("vest_entries", [])
            st.rerun()
    else:
        st.caption("No vest entries. Use the Grant Generator above to add entries.")

    # Import / Export
    st.divider()
    st.markdown("### 📁 Import / Export")

    c1, c2 = st.columns(2)
    with c1:
        if st.button("📤 Export to JSON", key="eq_export"):
            data = get_equity_data()
            json_str = json.dumps(data, indent=2)
            st.download_button(
                "⬇️ Download JSON",
                data=json_str,
                file_name="equity_data.json",
                mime="application/json",
                key="eq_download",
            )

    with c2:
        uploaded = st.file_uploader("📥 Import JSON", type="json", key="eq_upload")
        if uploaded:
            try:
                data = json.loads(uploaded.read())
                valid, err = validate_equity_json(data)
                if not valid:
                    st.error(f"Invalid equity data: {err}")
                else:
                    set_equity_data(data)
                    st.success("✅ Data imported successfully!")
                    st.rerun()
            except Exception as e:
                st.error(f"Failed to import: {e}")

    # Quick-load sample data
    st.divider()
    if st.button("📋 Load Sample Data (META)", key="eq_sample"):
        sample_path = Path(__file__).parent.parent.parent / "data" / "sample_equity_data.json"
        if sample_path.exists():
            with open(sample_path) as f:
                data = json.load(f)
            valid, err = validate_equity_json(data)
            if not valid:
                st.error(f"Invalid sample data: {err}")
            else:
                set_equity_data(data)
                st.success("✅ Sample META data loaded!")
                st.rerun()
        else:
            st.warning("Sample data file not found.")


# Persistence — save/load equity data alongside the scenario


def get_equity_data() -> dict:
    """Get all equity data from session state as a serializable dict."""
    _init_equity_state()
    return {key: _get(key) for key in _EQUITY_KEYS}


def set_equity_data(data: dict) -> None:
    """Restore equity data from a dict into session state."""
    if not data:
        return
    for key in _EQUITY_KEYS:
        if key in data:
            _set(key, data[key])


def render_equity_section_for_scenario_settings() -> None:
    """Compact equity/RSU section for the Scenario Settings tab.

    Sits alongside accounts — covers ticker, comp, and grants.
    """
    _init_equity_state()

    st.subheader("📈 Equity & RSU")
    st.caption(
        "Track RSU grants and compensation. "
        "Saved with your scenario — edit anytime."
    )

    # Row 1: Ticker + Tax Rate
    c1, c2 = st.columns(2)
    with c1:
        ticker = st.text_input(
            "Stock Ticker",
            value=_get("stock_ticker", "META"),
            key="ss_eq_ticker",
        )
        _set("stock_ticker", ticker.upper().strip())
    with c2:
        tax_pct = st.number_input(
            "Est. Tax Rate %",
            min_value=0.0, max_value=70.0,
            value=_get("estimated_tax_rate", 0.45) * 100,
            step=1.0,
            key="ss_eq_tax",
        )
        _set("estimated_tax_rate", tax_pct / 100)

    # Detailed withholding option
    use_detailed = st.checkbox(
        "Use detailed RSU withholding model",
        value=_get("use_detailed_withholding", False),
        help="Calculate withholding using IRS supplemental wage rules (22% federal + FICA + state)",
        key="ss_eq_use_detailed",
    )
    _set("use_detailed_withholding", use_detailed)

    if use_detailed:
        state_col1, state_col2 = st.columns(2)
        with state_col1:
            states = sorted(STATE_SUPPLEMENTAL_RATES.keys())
            default_idx = states.index("CA") if "CA" in states else 0
            selected_state = st.selectbox(
                "State", states, index=default_idx,
                key="ss_eq_state",
                help="State for supplemental wage withholding",
            )
            _set("withholding_state", selected_state)
        with state_col2:
            base_salary = st.number_input(
                "Base Salary ($)", value=_get("base_salary", 200000),
                min_value=0, step=10000, key="ss_eq_base_salary",
                help="Annual base salary (affects FICA and Additional Medicare thresholds)",
            )
            _set("base_salary", base_salary)

    # Live price check
    if ticker.strip():
        price = get_current_price(ticker.upper().strip())
        if price:
            st.caption(f"✅ {ticker.upper().strip()} — ${price:,.2f}")

    # Grants section
    vests = _get_vest_entries()
    vest_count = len(vests)
    unvested_count = sum(
        1 for v in vests if _vest_dict_to_date(v) > date.today()
    ) if vests else 0

    # Grant summary
    if vests:
        grants = {}
        for v in vests:
            name = v.get("vest_description", "Unknown")
            if name not in grants:
                grants[name] = {"count": 0, "shares": 0.0}
            grants[name]["count"] += 1
            grants[name]["shares"] += v["shares_granted"]

        st.markdown(f"**{len(grants)} grant(s)** — {vest_count} vests ({unvested_count} unvested)")
        for name, info in grants.items():
            st.caption(f"  • {name}: {info['count']} vests, {info['shares']:.1f} shares")

    # Add grant expander
    with st.expander("➕ Add Grant", expanded=not vests):
        gc1, gc2 = st.columns(2)
        with gc1:
            grant_name = st.text_input("Grant Name", "2025 Refresher", key="ss_gname")
            grant_date = st.date_input("Grant Date", date(2025, 3, 15), key="ss_gdate")
            total_shares = st.number_input(
                "Total Shares", min_value=0.0, value=100.0,
                step=10.0, key="ss_gshares",
            )
        with gc2:
            vest_years = st.number_input(
                "Vesting Period (years)", min_value=1, max_value=6,
                value=4, key="ss_gperiod",
            )
            vests_per_year = st.selectbox(
                "Vests per Year", [1, 2, 4, 12], index=2, key="ss_gfreq",
            )
            cliff_months = st.number_input(
                "Cliff (months)", min_value=0, max_value=24,
                value=0, key="ss_gcliff",
            )

        if st.button("➕ Generate Vest Schedule", key="ss_gen_btn", type="secondary"):
            total_vests = vest_years * vests_per_year
            months_between = 12 // vests_per_year
            shares_per_vest = total_shares / total_vests

            adj_cliff_month = grant_date.month + cliff_months % 12
            cliff_year_add = cliff_months // 12 + (1 if adj_cliff_month > 12 else 0)
            cliff_month_final = adj_cliff_month if adj_cliff_month <= 12 else adj_cliff_month - 12
            cliff_date = date(grant_date.year + cliff_year_add, cliff_month_final, grant_date.day)

            new_entries = []
            cliff_accumulator = 0.0
            for i in range(1, total_vests + 1):
                months_offset = i * months_between
                vest_year = grant_date.year + (grant_date.month - 1 + months_offset) // 12
                vest_month = (grant_date.month - 1 + months_offset) % 12 + 1
                vest_d = date(vest_year, vest_month, 15)
                if vest_d < cliff_date:
                    cliff_accumulator += shares_per_vest
                    continue
                shares = shares_per_vest + cliff_accumulator
                cliff_accumulator = 0.0
                new_entries.append({
                    "vest_date": vest_d.isoformat(),
                    "shares_granted": round(shares, 4),
                    "date_granted": grant_date.isoformat(),
                    "vest_description": grant_name,
                    "stock_ticker": _get("stock_ticker", "META"),
                })

            current = _get_vest_entries()
            current.extend(new_entries)
            _set("vest_entries", current)
            st.success(f"✅ Generated {len(new_entries)} vests for **{grant_name}**")
            st.rerun()

    # Editable vest table
    if vests:
        with st.expander(f"📝 Edit Vest Table ({vest_count} entries)"):
            df = pd.DataFrame(vests)
            edited = st.data_editor(
                df, num_rows="dynamic", hide_index=True,
                width="stretch", key="ss_vest_editor",
            )
            col_a, col_b = st.columns(2)
            with col_a:
                if st.button("💾 Save Vest Edits", key="ss_save_vests"):
                    _set("vest_entries", edited.to_dict(orient="records"))
                    st.success("Updated!")
                    st.rerun()
            with col_b:
                if st.button("🗑️ Clear All Vests", key="ss_clear_vests"):
                    _set("vest_entries", [])
                    st.rerun()

    # Import/export + sample data
    ic1, ic2, ic3 = st.columns(3)
    with ic1:
        sample_path = Path(__file__).parent.parent.parent / "data" / "sample_equity_data.json"
        if st.button("📋 Load Sample (META)", key="ss_eq_sample"):
            if sample_path.exists():
                with open(sample_path) as f:
                    data = json.load(f)
                valid, err = validate_equity_json(data)
                if not valid:
                    st.error(f"Invalid sample data: {err}")
                else:
                    set_equity_data(data)
                    st.success("✅ Sample loaded!")
                    st.rerun()
    with ic2:
        uploaded = st.file_uploader("📥 Import", type="json", key="ss_eq_upload", label_visibility="collapsed")
        if uploaded:
            try:
                data = json.loads(uploaded.read())
                valid, err = validate_equity_json(data)
                if not valid:
                    st.error(f"Invalid equity data: {err}")
                else:
                    set_equity_data(data)
                    st.success("✅ Imported!")
                    st.rerun()
            except Exception as e:
                st.error(f"Import failed: {e}")
    with ic3:
        if vests and st.button("📤 Export", key="ss_eq_export"):
            json_str = json.dumps(get_equity_data(), indent=2)
            st.download_button(
                "⬇️ Download", data=json_str,
                file_name="equity_data.json", mime="application/json",
                key="ss_eq_dl",
            )


# RSU Withholding Calculator


US_STATES = [
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DC", "DE", "FL",
    "GA", "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME",
    "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH",
    "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI",
    "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI",
    "WY",
]


def render_rsu_withholding(scenario) -> None:
    """
    Full RSU Withholding Calculator component.

    Four tabs:
      1. Single Vest — calculate withholding for one vest event
      2. Annual Plan — multi-vest quarterly schedule with YTD accumulation
      3. Tax Estimate — actual tax vs withholding shortfall/refund
      4. State Comparison — compare net take-home across states
    """
    st.header("🏦 RSU Withholding Calculator")
    st.caption(
        "Estimate federal, FICA, and state withholding on RSU vests. "
        "Withholding ≠ final tax liability — use the Tax Estimate tab to see the difference."
    )

    scol1, scol2, scol3, scol4 = st.columns(4)
    with scol1:
        state = st.selectbox(
            "State",
            US_STATES,
            index=US_STATES.index(_get("withholding_state", "CA")),
            key="rsu_wh_state",
        )
    with scol2:
        filing_options = ["single", "married_filing_jointly", "head_of_household"]
        filing_labels = ["Single", "Married Filing Jointly", "Head of Household"]
        filing = st.selectbox(
            "Filing Status",
            filing_options,
            format_func=lambda x: filing_labels[filing_options.index(x)],
            key="rsu_wh_filing",
        )
    with scol3:
        base_salary = st.number_input(
            "YTD W-2 Wages ($)",
            min_value=0,
            value=int(_get("base_salary", 200_000)),
            step=10_000,
            key="rsu_wh_salary",
            help="Wages already earned this year (affects OASDI cap & Medicare thresholds)",
        )
    with scol4:
        ytd_supplemental = st.number_input(
            "YTD Supplemental Wages ($)",
            min_value=0,
            value=0,
            step=10_000,
            key="rsu_wh_supp",
            help="Prior supplemental wages this year (bonuses, earlier RSU vests). "
                 "Affects the $1M federal supplemental threshold.",
        )

    st.divider()

    tab1, tab2, tab3, tab4 = st.tabs([
        "💵 Single Vest",
        "📅 Annual Plan",
        "📊 Tax Estimate",
        "🗺️ State Comparison",
    ])

    with tab1:
        _render_single_vest(state, filing, base_salary, ytd_supplemental)

    with tab2:
        _render_annual_plan(state, filing, base_salary, ytd_supplemental)

    with tab3:
        _render_tax_estimate(state, filing, base_salary, ytd_supplemental)

    with tab4:
        _render_state_comparison(filing, base_salary, ytd_supplemental)


def _render_single_vest(state, filing, base_salary, ytd_supplemental):
    """Single vest event calculator."""
    c1, c2 = st.columns(2)
    with c1:
        shares = st.number_input(
            "Shares Vesting", min_value=0, value=100, step=10, key="sv_shares",
        )
    with c2:
        price = st.number_input(
            "Price per Share ($)", min_value=0.0, value=150.0, step=5.0,
            format="%.2f", key="sv_price",
        )

    if shares <= 0 or price <= 0:
        st.info("Enter shares and price to calculate withholding.")
        return

    engine = _make_withholding_engine(state, filing, base_salary)
    engine.ytd_supplemental_wages = float(ytd_supplemental)
    result = engine.calculate_withholding(shares=shares, price_per_share=price)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Gross Value", f"${result.gross_value:,.2f}")
    m2.metric("Total Withheld", f"${result.total_withholding:,.2f}")
    m3.metric("Net (Take-Home)", f"${result.net_value:,.2f}")
    m4.metric("Effective Rate", f"{result.effective_rate:.1%}")

    st.subheader("Withholding Breakdown")
    bc1, bc2, bc3 = st.columns(3)

    with bc1:
        st.markdown("**Federal**")
        st.write(f"Rate: {result.federal_rate:.1%}")
        st.write(f"Amount: ${result.federal_withholding:,.2f}")

    with bc2:
        st.markdown("**FICA**")
        st.write(f"Social Security: ${result.social_security:,.2f}")
        st.write(f"Medicare: ${result.medicare:,.2f}")
        if result.additional_medicare > 0:
            st.write(f"Add'l Medicare: ${result.additional_medicare:,.2f}")
        st.write(f"**Total FICA: ${result.total_fica:,.2f}**")

    with bc3:
        st.markdown(f"**State ({result.state})**")
        st.write(f"Rate: {result.state_rate:.2%}")
        st.write(f"Amount: ${result.state_withholding:,.2f}")

    import pandas as pd
    chart_data = pd.DataFrame({
        "Category": ["Gross", "Federal", "FICA", "State", "Net"],
        "Amount": [
            result.gross_value,
            -result.federal_withholding,
            -result.total_fica,
            -result.state_withholding,
            result.net_value,
        ],
    })
    st.bar_chart(chart_data.set_index("Category"), height=300)


def _render_annual_plan(state, filing, base_salary, ytd_supplemental):
    """Multi-vest annual plan with YTD accumulation."""
    st.subheader("Quarterly Vest Schedule")
    st.caption(
        "Enter each vest event for the year. YTD wages accumulate across events, "
        "so OASDI caps and the $1M federal threshold are tracked automatically."
    )

    num_vests = st.slider(
        "Number of vest events", min_value=1, max_value=12, value=4,
        key="ap_num_vests",
    )

    vest_events = []

    for row_start in range(0, num_vests, 4):
        row_end = min(row_start + 4, num_vests)
        cols = st.columns(row_end - row_start)
        for i, col in enumerate(cols):
            idx = row_start + i
            quarter_labels = ["Q1", "Q2", "Q3", "Q4", "V5", "V6", "V7", "V8", "V9", "V10", "V11", "V12"]
            label = quarter_labels[idx] if idx < len(quarter_labels) else f"V{idx + 1}"
            with col:
                st.markdown(f"**{label}**")
                s = st.number_input(
                    "Shares", min_value=0, value=100, step=10,
                    key=f"ap_shares_{idx}",
                )
                p = st.number_input(
                    "Price ($)", min_value=0.0, value=150.0, step=5.0,
                    format="%.2f", key=f"ap_price_{idx}",
                )
                vest_events.append({"shares": s, "price_per_share": p})

    if st.button("🧮 Calculate Annual Withholding", key="ap_calc", type="primary"):
        engine = _make_withholding_engine(state, filing, base_salary)
        engine.ytd_supplemental_wages = float(ytd_supplemental)
        results = engine.calculate_annual_vest_withholding(vest_events)

        if not results:
            st.warning("No vest events to calculate.")
            return

        import pandas as pd
        quarter_labels = ["Q1", "Q2", "Q3", "Q4", "V5", "V6", "V7", "V8", "V9", "V10", "V11", "V12"]
        rows = []
        for i, r in enumerate(results):
            label = quarter_labels[i] if i < len(quarter_labels) else f"V{i + 1}"
            rows.append({
                "Vest": label,
                "Shares": int(r.shares),
                "Price": f"${r.price_per_share:,.2f}",
                "Gross": f"${r.gross_value:,.2f}",
                "Federal": f"${r.federal_withholding:,.2f}",
                "FICA": f"${r.total_fica:,.2f}",
                "State": f"${r.state_withholding:,.2f}",
                "Net": f"${r.net_value:,.2f}",
                "Eff. Rate": f"{r.effective_rate:.1%}",
            })
        df = pd.DataFrame(rows)
        st.dataframe(df, width="stretch", hide_index=True)

        # Totals
        total_gross = sum(r.gross_value for r in results)
        total_fed = sum(r.federal_withholding for r in results)
        total_fica = sum(r.total_fica for r in results)
        total_state = sum(r.state_withholding for r in results)
        total_wh = sum(r.total_withholding for r in results)
        total_net = sum(r.net_value for r in results)

        st.divider()
        t1, t2, t3 = st.columns(3)
        t1.metric("Annual Gross", f"${total_gross:,.0f}")
        t2.metric("Total Withheld", f"${total_wh:,.0f}")
        t3.metric("Annual Net", f"${total_net:,.0f}")

        t4, t5, t6 = st.columns(3)
        t4.metric("Federal Total", f"${total_fed:,.0f}")
        t5.metric("FICA Total", f"${total_fica:,.0f}")
        t6.metric("State Total", f"${total_state:,.0f}")

        overall_rate = total_wh / total_gross if total_gross > 0 else 0
        st.info(f"📊 Blended effective withholding rate: **{overall_rate:.1%}**")


def _render_tax_estimate(state, filing, base_salary, ytd_supplemental):
    """Actual tax vs withholding comparison."""
    st.subheader("Withholding vs Actual Tax Estimate")
    st.caption(
        "RSU withholding uses a flat 22% federal rate (37% above $1M). Your actual "
        "marginal rate may be higher — especially if total income exceeds $200k. "
        "This tool estimates the gap so you can plan for April."
    )

    ec1, ec2 = st.columns(2)
    with ec1:
        vest_value = st.number_input(
            "Total RSU Vest Value ($)",
            min_value=0.0,
            value=100_000.0,
            step=5_000.0,
            format="%.0f",
            key="te_vest_value",
        )
    with ec2:
        other_income = st.number_input(
            "Other W-2 Income ($)",
            min_value=0.0,
            value=float(base_salary),
            step=10_000.0,
            format="%.0f",
            key="te_other_income",
            help="Base salary + bonuses + other W-2 income (excluding RSU)",
        )

    if vest_value <= 0:
        st.info("Enter a vest value to estimate your tax position.")
        return

    engine = _make_withholding_engine(state, filing, 0.0)
    engine.ytd_supplemental_wages = float(ytd_supplemental)
    estimate = engine.estimate_actual_tax(
        gross_vest_value=vest_value,
        other_w2_income=other_income,
    )

    # Also calculate withholding for comparison
    wh_engine = _make_withholding_engine(state, filing, float(base_salary))
    wh_engine.ytd_supplemental_wages = float(ytd_supplemental)
    wh_result = wh_engine.calculate_withholding(shares=1, price_per_share=vest_value)

    e1, e2, e3, e4 = st.columns(4)
    e1.metric(
        "Marginal Federal Rate",
        f"{estimate.marginal_federal_rate:.0%}",
        delta=f"{(estimate.marginal_federal_rate - 0.22):+.0%} vs 22% flat",
        delta_color="inverse",
    )
    e2.metric("Est. Total Tax on RSUs", f"${estimate.total_estimated_tax:,.0f}")
    e3.metric("Total Withholding", f"${wh_result.total_withholding:,.0f}")

    shortfall = estimate.withholding_shortfall
    if shortfall > 0:
        e4.metric(
            "Shortfall (Owe More)",
            f"${shortfall:,.0f}",
            delta=f"${shortfall:,.0f} underpaid",
            delta_color="inverse",
        )
    else:
        e4.metric(
            "Overpayment (Refund)",
            f"${abs(shortfall):,.0f}",
            delta=f"${abs(shortfall):,.0f} refund",
            delta_color="normal",
        )

    # Breakdown comparison
    st.subheader("Comparison Breakdown")
    import pandas as pd
    comp_df = pd.DataFrame({
        "Component": ["Federal", "FICA", "State", "Total"],
        "Withholding": [
            f"${wh_result.federal_withholding:,.2f}",
            f"${wh_result.total_fica:,.2f}",
            f"${wh_result.state_withholding:,.2f}",
            f"${wh_result.total_withholding:,.2f}",
        ],
        "Est. Actual Tax": [
            f"${estimate.estimated_federal_tax:,.2f}",
            f"${estimate.estimated_fica:,.2f}",
            f"${estimate.estimated_state_tax:,.2f}",
            f"${estimate.total_estimated_tax:,.2f}",
        ],
    })
    st.dataframe(comp_df, width="stretch", hide_index=True)

    if shortfall > 0:
        st.warning(
            f"⚠️ You may owe approximately **${shortfall:,.0f}** more at filing time. "
            "Consider making estimated tax payments or adjusting your W-4 withholding."
        )
    elif shortfall < -500:
        st.success(
            f"💰 You may be over-withheld by **${abs(shortfall):,.0f}** and "
            "could receive a refund. Consider adjusting W-4 to increase take-home pay."
        )
    else:
        st.success("✅ Withholding is closely aligned with estimated actual tax.")


def _render_state_comparison(filing, base_salary, ytd_supplemental):
    """Compare net take-home across states for the same vest."""
    st.subheader("State Tax Comparison")
    st.caption(
        "Compare how much you'd take home from the same RSU vest across different states. "
        "Useful for relocation planning."
    )

    sc1, sc2 = st.columns(2)
    with sc1:
        comp_shares = st.number_input(
            "Shares", min_value=1, value=200, step=50, key="sc_shares",
        )
    with sc2:
        comp_price = st.number_input(
            "Price ($)", min_value=0.01, value=200.0, step=10.0,
            format="%.2f", key="sc_price",
        )

    compare_states = st.multiselect(
        "States to compare",
        US_STATES,
        default=["CA", "WA", "TX", "NY", "CO", "FL"],
        key="sc_states",
    )

    if not compare_states or comp_shares <= 0:
        st.info("Select states and enter vest details to compare.")
        return

    import pandas as pd
    rows = []
    for s in compare_states:
        engine = _make_withholding_engine(s, filing, base_salary)
        engine.ytd_supplemental_wages = float(ytd_supplemental)
        r = engine.calculate_withholding(shares=comp_shares, price_per_share=comp_price)
        rows.append({
            "State": s,
            "State Rate": f"{r.state_rate:.2%}",
            "State Tax": r.state_withholding,
            "Total Withheld": r.total_withholding,
            "Net Take-Home": r.net_value,
            "Effective Rate": f"{r.effective_rate:.1%}",
        })

    df = pd.DataFrame(rows).sort_values("Net Take-Home", ascending=False)

    # Highlight best and worst
    best = df.iloc[0]
    worst = df.iloc[-1]
    saving = worst["Total Withheld"] - best["Total Withheld"]

    mc1, mc2, mc3 = st.columns(3)
    mc1.metric(
        f"Best: {best['State']}",
        f"${best['Net Take-Home']:,.0f}",
    )
    mc2.metric(
        f"Worst: {worst['State']}",
        f"${worst['Net Take-Home']:,.0f}",
    )
    mc3.metric(
        "Potential Saving",
        f"${saving:,.0f}",
        help=f"Difference in total withholding between {worst['State']} and {best['State']}",
    )

    # Format money columns for display
    display_df = df.copy()
    display_df["State Tax"] = display_df["State Tax"].apply(lambda x: f"${x:,.2f}")
    display_df["Total Withheld"] = display_df["Total Withheld"].apply(lambda x: f"${x:,.2f}")
    display_df["Net Take-Home"] = display_df["Net Take-Home"].apply(lambda x: f"${x:,.2f}")
    st.dataframe(display_df, width="stretch", hide_index=True)

    # Bar chart
    chart_df = df[["State", "Net Take-Home"]].set_index("State")
    st.bar_chart(chart_df, height=350)
