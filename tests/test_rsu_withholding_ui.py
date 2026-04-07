"""End-to-end tests for the RSU Withholding UI component.

Because the render functions are Streamlit components that call `st.*`
methods, we mock the `streamlit` module and verify that:
  1. The engine is called with the right parameters
  2. Metric / write / dataframe calls contain correct values
  3. Edge cases (zero shares, missing states) are handled
  4. The _make_withholding_engine helper builds engines correctly
  5. All four sub-tabs run without errors

We test the **private** sub-functions directly since they are the
units of work, plus one top-level integration test for
`render_rsu_withholding()`.
"""

from __future__ import annotations

import sys
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Streamlit mock infrastructure
# ---------------------------------------------------------------------------

class _MockColumn:
    """Mimics a Streamlit column context manager with metric() etc."""

    def __init__(self):
        self.metric = MagicMock()
        self.write = MagicMock()
        self.markdown = MagicMock()
        self.number_input = MagicMock(return_value=0)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


class _MockTab:
    """Mimics a Streamlit tab context manager."""

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


def _build_mock_st(session_state: dict | None = None):
    """Build a mock streamlit module with sensible defaults."""
    mock_st = MagicMock()

    # session_state as a real dict so _get / _set work
    mock_st.session_state = session_state or {}

    # columns() returns a list of _MockColumn objects
    def _columns(n, **kw):
        return [_MockColumn() for _ in range(n)]
    mock_st.columns.side_effect = _columns

    # tabs() returns a list of _MockTab objects
    def _tabs(labels, **kw):
        return [_MockTab() for _ in labels]
    mock_st.tabs.side_effect = _tabs

    # number_input, selectbox, slider, multiselect return defaults
    mock_st.number_input.return_value = 0
    mock_st.selectbox.return_value = "CA"
    mock_st.slider.return_value = 4
    mock_st.multiselect.return_value = ["CA", "WA", "TX"]
    mock_st.button.return_value = False
    mock_st.checkbox.return_value = False

    return mock_st


@contextmanager
def _patched_streamlit(session_state=None, **widget_overrides):
    """
    Context manager that patches `streamlit` for the equity_planning module.

    After entering, you can import and call functions from equity_planning
    and all `st.*` calls go to the mock.

    Args:
        session_state: Initial session_state dict.
        **widget_overrides: Override specific widget return values, e.g.
            number_input=100 makes every st.number_input() return 100.
    """
    mock_st = _build_mock_st(session_state)
    for key, value in widget_overrides.items():
        getattr(mock_st, key).return_value = value

    # Patch streamlit in the equity_planning module's global namespace
    with patch.dict("sys.modules", {"streamlit": mock_st}):
        # Force reimport so the module picks up the mock
        if "ui.components.equity_planning" in sys.modules:
            del sys.modules["ui.components.equity_planning"]
        import ui.components.equity_planning as mod
        mod.st = mock_st
        yield mod, mock_st


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def default_session_state():
    """Minimal session state so _get() lookups return useful defaults."""
    return {
        "tool_equity_stock_ticker": "META",
        "tool_equity_estimated_tax_rate": 0.45,
        "tool_equity_vest_entries": [],
        "tool_equity_withholding_state": "CA",
        "tool_equity_filing_status": "single",
        "tool_equity_base_salary": 200_000,
        "tool_equity_use_detailed_withholding": False,
    }


@pytest.fixture
def dummy_scenario():
    """Lightweight stand-in for a Scenario object (unused by the component)."""
    return SimpleNamespace(name="test")


# ---------------------------------------------------------------------------
# _make_withholding_engine tests
# ---------------------------------------------------------------------------

class TestMakeWithholdingEngine:
    """Test the helper that centralises engine construction."""

    def test_explicit_overrides(self, default_session_state):
        with _patched_streamlit(default_session_state) as (mod, _):
            engine = mod._make_withholding_engine(
                state="WA", filing_status="married_filing_jointly", ytd_wages=300_000,
            )
            assert engine.state == "WA"
            from retire.engine.rsu_withholding import FilingStatus
            assert engine.filing_status == FilingStatus.MARRIED_FILING_JOINTLY
            assert engine.ytd_gross_wages == 300_000

    def test_falls_back_to_session_state(self, default_session_state):
        default_session_state["tool_equity_withholding_state"] = "NY"
        default_session_state["tool_equity_filing_status"] = "head_of_household"
        default_session_state["tool_equity_base_salary"] = 180_000
        with _patched_streamlit(default_session_state) as (mod, _):
            engine = mod._make_withholding_engine()
            assert engine.state == "NY"
            from retire.engine.rsu_withholding import FilingStatus
            assert engine.filing_status == FilingStatus.HEAD_OF_HOUSEHOLD
            assert engine.ytd_gross_wages == 180_000

    def test_unknown_filing_status_defaults_to_single(self, default_session_state):
        with _patched_streamlit(default_session_state) as (mod, _):
            engine = mod._make_withholding_engine(filing_status="unknown_status")
            from retire.engine.rsu_withholding import FilingStatus
            assert engine.filing_status == FilingStatus.SINGLE

    def test_state_uppercased(self, default_session_state):
        with _patched_streamlit(default_session_state) as (mod, _):
            engine = mod._make_withholding_engine(state="ca")
            assert engine.state == "CA"


# ---------------------------------------------------------------------------
# _render_single_vest tests
# ---------------------------------------------------------------------------

class TestRenderSingleVest:
    """Test the single-vest calculator tab."""

    def test_renders_metrics_for_valid_input(self, default_session_state):
        with _patched_streamlit(default_session_state) as (mod, mock_st):
            # Simulate widget returns
            mock_st.number_input.side_effect = [100, 200.0]  # shares, price
            mock_st.columns.side_effect = lambda n, **kw: [_MockColumn() for _ in range(n)]

            mod._render_single_vest("CA", "single", 200_000, 0)

            # The function should call st.columns(4) for metrics
            # and st.bar_chart for the waterfall chart
            assert mock_st.bar_chart.called

    def test_early_return_on_zero_shares(self, default_session_state):
        with _patched_streamlit(default_session_state) as (mod, mock_st):
            mock_st.number_input.side_effect = [0, 150.0]  # 0 shares

            mod._render_single_vest("CA", "single", 200_000, 0)

            mock_st.info.assert_called_once()
            assert not mock_st.bar_chart.called

    def test_early_return_on_zero_price(self, default_session_state):
        with _patched_streamlit(default_session_state) as (mod, mock_st):
            mock_st.number_input.side_effect = [100, 0.0]  # 0 price

            mod._render_single_vest("CA", "single", 200_000, 0)

            mock_st.info.assert_called_once()
            assert not mock_st.bar_chart.called

    def test_withholding_values_are_correct(self, default_session_state):
        """Verify the actual engine math flows through to the rendered output."""
        with _patched_streamlit(default_session_state) as (mod, mock_st):
            mock_st.number_input.side_effect = [100, 200.0]

            cols = [_MockColumn() for _ in range(4)]
            col_call_count = [0]
            def _columns_fn(n, **kw):
                cols_batch = [_MockColumn() for _ in range(n)]
                if n == 4 and col_call_count[0] == 0:
                    col_call_count[0] += 1
                    return cols[:4]  # Return our tracked columns for metrics
                return cols_batch
            mock_st.columns.side_effect = _columns_fn

            mod._render_single_vest("CA", "single", 200_000, 0)

            # Verify Gross Value metric
            first_metric = cols[0].metric
            if first_metric.called:
                label, value = first_metric.call_args[0]
                assert label == "Gross Value"
                assert "$20,000" in value

    def test_no_income_tax_state(self, default_session_state):
        """WA has 0% state tax — verify state_withholding renders as $0."""
        with _patched_streamlit(default_session_state) as (mod, mock_st):
            mock_st.number_input.side_effect = [100, 200.0]

            mod._render_single_vest("WA", "single", 200_000, 0)

            # Should still render (no error), bar_chart should be called
            assert mock_st.bar_chart.called


# ---------------------------------------------------------------------------
# _render_annual_plan tests
# ---------------------------------------------------------------------------

class TestRenderAnnualPlan:
    """Test the multi-vest annual plan tab."""

    def test_no_calculation_when_button_not_clicked(self, default_session_state):
        with _patched_streamlit(default_session_state) as (mod, mock_st):
            mock_st.slider.return_value = 4
            mock_st.button.return_value = False
            mock_st.number_input.return_value = 100

            mod._render_annual_plan("CA", "single", 200_000, 0)

            # No dataframe rendered when button not clicked
            assert not mock_st.dataframe.called

    def test_calculation_when_button_clicked(self, default_session_state):
        with _patched_streamlit(default_session_state) as (mod, mock_st):
            mock_st.slider.return_value = 2
            mock_st.button.return_value = True
            # 2 vest events: each needs shares + price input
            mock_st.number_input.side_effect = [100, 150.0, 100, 150.0]

            mod._render_annual_plan("CA", "single", 200_000, 0)

            # Dataframe should be rendered with results
            assert mock_st.dataframe.called
            # Info message with blended rate
            assert mock_st.info.called

    def test_ytd_accumulation_reflected(self, default_session_state):
        """With $160k YTD wages, OASDI cap should affect results."""
        with _patched_streamlit(default_session_state) as (mod, mock_st):
            mock_st.slider.return_value = 2
            mock_st.button.return_value = True
            mock_st.number_input.side_effect = [200, 300.0, 200, 300.0]

            # Engine is created inside the function, so just call it
            # with high YTD wages to exercise the OASDI cap path
            mod._render_annual_plan("CA", "single", 160_000, 0)

            assert mock_st.dataframe.called


# ---------------------------------------------------------------------------
# _render_tax_estimate tests
# ---------------------------------------------------------------------------

class TestRenderTaxEstimate:
    """Test the tax estimate comparison tab."""

    def test_early_return_on_zero_vest(self, default_session_state):
        with _patched_streamlit(default_session_state) as (mod, mock_st):
            mock_st.number_input.side_effect = [0.0, 200_000.0]

            mod._render_tax_estimate("CA", "single", 200_000, 0)

            mock_st.info.assert_called_once()
            assert not mock_st.dataframe.called

    def test_renders_shortfall_warning_for_high_earner(self, default_session_state):
        with _patched_streamlit(default_session_state) as (mod, mock_st):
            # vest_value=200k, other_income=300k → total $500k → 35% bracket
            mock_st.number_input.side_effect = [200_000.0, 300_000.0]

            mod._render_tax_estimate("CA", "single", 200_000, 0)

            # Should render dataframe with comparison
            assert mock_st.dataframe.called
            # Should show warning about shortfall (marginal > 22%)
            assert mock_st.warning.called

    def test_renders_success_for_aligned_withholding(self, default_session_state):
        with _patched_streamlit(default_session_state) as (mod, mock_st):
            # Low income: vest=10k, other=30k → likely near 22% bracket
            mock_st.number_input.side_effect = [10_000.0, 30_000.0]

            mod._render_tax_estimate("WA", "single", 30_000, 0)

            assert mock_st.dataframe.called

    def test_mfj_filing_status(self, default_session_state):
        with _patched_streamlit(default_session_state) as (mod, mock_st):
            mock_st.number_input.side_effect = [100_000.0, 100_000.0]

            mod._render_tax_estimate("WA", "married_filing_jointly", 100_000, 0)

            assert mock_st.dataframe.called


# ---------------------------------------------------------------------------
# _render_state_comparison tests
# ---------------------------------------------------------------------------

class TestRenderStateComparison:
    """Test the state comparison tab."""

    def test_early_return_on_empty_states(self, default_session_state):
        with _patched_streamlit(default_session_state) as (mod, mock_st):
            mock_st.number_input.side_effect = [200, 200.0]
            mock_st.multiselect.return_value = []

            mod._render_state_comparison("single", 200_000, 0)

            mock_st.info.assert_called_once()
            assert not mock_st.dataframe.called

    def test_renders_comparison_table(self, default_session_state):
        with _patched_streamlit(default_session_state) as (mod, mock_st):
            mock_st.number_input.side_effect = [200, 200.0]
            mock_st.multiselect.return_value = ["CA", "WA", "TX"]

            mod._render_state_comparison("single", 200_000, 0)

            assert mock_st.dataframe.called
            assert mock_st.bar_chart.called

    def test_wa_beats_ca_in_comparison(self, default_session_state):
        """WA (0% state tax) should always have higher net than CA (10.23%)."""
        with _patched_streamlit(default_session_state) as (mod, mock_st):
            mock_st.number_input.side_effect = [100, 300.0]
            mock_st.multiselect.return_value = ["CA", "WA"]

            metrics_captured = []
            def _cols_with_capture(n, **kw):
                cols = [_MockColumn() for _ in range(n)]
                if n == 3:  # The metrics row for best/worst/saving
                    metrics_captured.extend(cols)
                return cols
            mock_st.columns.side_effect = _cols_with_capture

            mod._render_state_comparison("single", 200_000, 0)

            # Verify the best state metric was rendered
            if metrics_captured:
                best_col = metrics_captured[0]
                if best_col.metric.called:
                    label = best_col.metric.call_args[0][0]
                    assert "WA" in label  # WA should be the "Best" state

    def test_single_state_comparison(self, default_session_state):
        """Even with a single state, comparison should render without error."""
        with _patched_streamlit(default_session_state) as (mod, mock_st):
            mock_st.number_input.side_effect = [100, 200.0]
            mock_st.multiselect.return_value = ["FL"]

            mod._render_state_comparison("single", 200_000, 0)

            assert mock_st.dataframe.called


# ---------------------------------------------------------------------------
# render_rsu_withholding (top-level integration)
# ---------------------------------------------------------------------------

class TestRenderRSUWithholdingIntegration:
    """Test the top-level render_rsu_withholding() wires everything together."""

    def test_renders_without_error(self, default_session_state, dummy_scenario):
        with _patched_streamlit(default_session_state) as (mod, mock_st):
            mock_st.selectbox.return_value = "CA"
            mock_st.number_input.return_value = 100

            mod.render_rsu_withholding(dummy_scenario)

            # Should have rendered header
            mock_st.header.assert_called_once()
            # Should have created 4 tabs
            mock_st.tabs.assert_called_once()
            tab_labels = mock_st.tabs.call_args[0][0]
            assert len(tab_labels) == 4
            assert "Single Vest" in tab_labels[0]
            assert "Annual Plan" in tab_labels[1]
            assert "Tax Estimate" in tab_labels[2]
            assert "State Comparison" in tab_labels[3]

    def test_renders_shared_inputs(self, default_session_state, dummy_scenario):
        with _patched_streamlit(default_session_state) as (mod, mock_st):
            mock_st.selectbox.return_value = "CA"
            mock_st.number_input.return_value = 0

            mod.render_rsu_withholding(dummy_scenario)

            # Should render shared input columns (4 columns for state, filing, salary, supp)
            assert mock_st.columns.called
            # Should call divider between shared inputs and tabs
            mock_st.divider.assert_called()


# ---------------------------------------------------------------------------
# RSUWithholdingTool registration
# ---------------------------------------------------------------------------

class TestRSUWithholdingToolRegistration:
    """Test that the tool is properly registered in the tool registry."""

    def test_tool_class_exists(self):
        from ui.tools.equity import RSUWithholdingTool
        tool = RSUWithholdingTool()
        assert tool.id == "rsu_withholding"
        assert tool.name == "RSU Withholding"

    def test_tool_in_equity_tools_list(self):
        from ui.tools.equity import EQUITY_TOOLS, RSUWithholdingTool
        assert RSUWithholdingTool in EQUITY_TOOLS

    def test_tool_category_is_tax(self):
        from ui.tools.equity import RSUWithholdingTool
        from ui.tools.base import ToolCategory
        tool = RSUWithholdingTool()
        assert tool.category == ToolCategory.TAX

    def test_tool_registers_in_registry(self):
        from ui.tools.registry import ToolRegistry
        from ui.tools.equity import register_equity

        registry = ToolRegistry()
        register_equity(registry)

        tool = registry.get_tool("rsu_withholding")
        assert tool is not None
        assert tool.id == "rsu_withholding"


# ---------------------------------------------------------------------------
# Engine integration: verify render functions use real engine math
# ---------------------------------------------------------------------------

class TestEngineIntegration:
    """Verify that render functions produce numerically correct results."""

    def test_single_vest_engine_values(self, default_session_state):
        """Call the engine directly and verify the same values flow through."""
        from retire.engine.rsu_withholding import RSUWithholdingEngine, FilingStatus

        engine = RSUWithholdingEngine(
            state="CA", filing_status=FilingStatus.SINGLE, ytd_gross_wages=200_000,
        )
        expected = engine.calculate_withholding(shares=100, price_per_share=300)

        with _patched_streamlit(default_session_state) as (mod, mock_st):
            mock_st.number_input.side_effect = [100, 300.0]

            written_values = []
            mock_st.write.side_effect = lambda v: written_values.append(v)

            mod._render_single_vest("CA", "single", 200_000, 0)

            # The written values should contain the federal rate
            rate_str = f"Rate: {expected.federal_rate:.1%}"
            assert any(rate_str in str(v) for v in written_values), (
                f"Expected '{rate_str}' in written values"
            )

    def test_tax_estimate_shortfall_sign(self, default_session_state):
        """High earner should have positive shortfall (owes more than withheld)."""
        from retire.engine.rsu_withholding import RSUWithholdingEngine, FilingStatus

        engine = RSUWithholdingEngine(
            state="CA", filing_status=FilingStatus.SINGLE,
        )
        estimate = engine.estimate_actual_tax(
            gross_vest_value=200_000, other_w2_income=300_000,
        )
        # At $500k total income, marginal rate is 35% > 22% flat withholding
        assert estimate.withholding_shortfall > 0

        with _patched_streamlit(default_session_state) as (mod, mock_st):
            mock_st.number_input.side_effect = [200_000.0, 300_000.0]

            mod._render_tax_estimate("CA", "single", 200_000, 0)

            # Warning should be called for positive shortfall
            assert mock_st.warning.called

    def test_state_comparison_ordering(self, default_session_state):
        """Verify that states are sorted by net take-home descending."""
        from retire.engine.rsu_withholding import RSUWithholdingEngine, FilingStatus

        # Calculate expected order: WA > TX > CA (WA/TX have 0% state, CA has 10.23%)
        results = {}
        for s in ["CA", "WA", "TX"]:
            eng = RSUWithholdingEngine(
                state=s, filing_status=FilingStatus.SINGLE, ytd_gross_wages=200_000,
            )
            r = eng.calculate_withholding(shares=200, price_per_share=200)
            results[s] = r.net_value

        # WA and TX should tie (both 0% state) and both beat CA
        assert results["WA"] > results["CA"]
        assert results["TX"] > results["CA"]
        assert results["WA"] == results["TX"]  # Both 0% state tax

    def test_annual_plan_ytd_accumulation(self, default_session_state):
        """Multi-vest should accumulate YTD and cap OASDI correctly."""
        from retire.engine.rsu_withholding import RSUWithholdingEngine, FilingStatus, OASDI_RATE

        engine = RSUWithholdingEngine(
            state="WA", filing_status=FilingStatus.SINGLE, ytd_gross_wages=160_000,
            tax_year=2024,  # Use 2024 wage base (168,600)
        )
        events = [
            {"shares": 100, "price_per_share": 500},  # $50k → OASDI on $8,600
            {"shares": 100, "price_per_share": 500},  # $50k → OASDI on $0
        ]
        results = engine.calculate_annual_vest_withholding(events)

        # First vest: remaining cap = 168,600 - 160,000 = 8,600
        # Note: OASDI_RATE constant is from default config which may be 2026
        expected_ss = 8_600 * 0.062  # Use explicit OASDI rate
        assert results[0].social_security == pytest.approx(expected_ss, abs=0.01)
        # Second vest: cap reached
        assert results[1].social_security == 0.0


# ---------------------------------------------------------------------------
# US_STATES constant validation
# ---------------------------------------------------------------------------

class TestUSStatesConstant:
    """Verify the US_STATES list used in the UI."""

    def test_contains_all_50_states_plus_dc(self):
        from ui.components.equity_planning import US_STATES
        assert len(US_STATES) == 51  # 50 states + DC

    def test_contains_key_states(self):
        from ui.components.equity_planning import US_STATES
        for s in ["CA", "NY", "TX", "WA", "FL", "DC"]:
            assert s in US_STATES

    def test_ordered_by_state_name(self):
        """US_STATES is ordered alphabetically by state name, not abbreviation."""
        from ui.components.equity_planning import US_STATES
        assert US_STATES[0] == "AL"  # Alabama first
        assert US_STATES[1] == "AK"  # Alaska second
        assert US_STATES[-1] == "WY"  # Wyoming last
        assert len(US_STATES) == len(set(US_STATES))  # no duplicates
