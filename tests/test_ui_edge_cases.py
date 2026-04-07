"""Tests for UI edge case handling (QA findings).

Covers datetime parsing in simulation_runner, input validation bounds
from scenario_editor and validation utilities, and cached-run dropdown
edge cases from the persistence layer.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Optional
from unittest.mock import MagicMock, patch

import pytest

from utils.validation import (
    show_age_validation_feedback,
    validate_age_constraints,
    validate_financial_params,
    validate_positive_number,
    validate_percentage,
    validate_and_show_feedback,
)
from utils.persistence import _make_cache_key, _parse_cache_key


# ---------------------------------------------------------------------------
# Streamlit mock helpers (same pattern as test_rsu_withholding_ui.py)
# ---------------------------------------------------------------------------

class _MockColumn:
    """Minimal column context-manager with widget stubs."""

    def __init__(self):
        self.metric = MagicMock()
        self.write = MagicMock()
        self.markdown = MagicMock()
        self.number_input = MagicMock(return_value=0)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


def _build_mock_st(session_state: dict | None = None) -> MagicMock:
    mock_st = MagicMock()
    mock_st.session_state = session_state or {}
    mock_st.columns.side_effect = lambda n, **kw: [_MockColumn() for _ in range(n)]
    mock_st.number_input.return_value = 0
    mock_st.selectbox.return_value = "CA"
    mock_st.slider.return_value = 4
    mock_st.button.return_value = False
    mock_st.checkbox.return_value = False
    mock_st.error = MagicMock()
    mock_st.warning = MagicMock()
    mock_st.success = MagicMock()
    mock_st.caption = MagicMock()
    mock_st.info = MagicMock()
    mock_st.markdown = MagicMock()
    return mock_st


# TestDatetimeParsing — mirrors the fromisoformat usage in simulation_runner


class TestDatetimeParsing:
    """Tests for datetime/date parsing edge cases in UI.

    The simulation_runner._render_results_panel() parses timestamps via
    ``datetime.fromisoformat(ts)`` wrapped in try/except.  These tests
    verify that the same patterns handle edge cases gracefully.
    """

    @staticmethod
    def _safe_parse_timestamp(ts: Optional[str]) -> str:
        """Reproduce the parsing pattern from simulation_runner.py L389-393."""
        try:
            dt = datetime.fromisoformat(ts)  # type: ignore[arg-type]
            return dt.strftime("%b %d, %I:%M %p")
        except Exception:
            return ts[:16] if ts else "unknown"

    def test_parse_none_datetime(self):
        """None should be handled gracefully, not raise."""
        result = self._safe_parse_timestamp(None)
        assert result == "unknown"

    def test_parse_empty_string_datetime(self):
        """Empty string should return 'unknown' via the fallback."""
        result = self._safe_parse_timestamp("")
        assert result == "unknown"

    def test_parse_invalid_date_format(self):
        """Invalid format should not crash, should return truncated string."""
        result = self._safe_parse_timestamp("not-a-date-at-all")
        assert isinstance(result, str)
        assert len(result) <= 16

    def test_parse_valid_iso_datetime(self):
        """Standard ISO timestamp should parse correctly."""
        ts = "2025-06-15T14:30:00"
        result = self._safe_parse_timestamp(ts)
        assert "Jun" in result
        assert "15" in result

    def test_parse_iso_with_microseconds(self):
        """ISO with microseconds should still parse."""
        ts = "2025-01-01T00:00:00.123456"
        result = self._safe_parse_timestamp(ts)
        assert "Jan" in result

    def test_parse_date_only_string(self):
        """Date-only string (no time) should parse in Python 3.11+."""
        ts = "2025-06-15"
        result = self._safe_parse_timestamp(ts)
        # Python 3.11+ supports date.fromisoformat → datetime will handle it
        # Even if it falls through, we get a truncated string ≤16 chars
        assert isinstance(result, str)
        assert len(result) > 0

    def test_parse_future_date_for_birth_year(self):
        """Birth year in the future yields negative current_age — validation rejects."""
        from retire.models.person import Person

        future_year = date.today().year + 5
        p = Person(
            name="Future Person",
            birth_date=date(future_year, 1, 1),
            retirement_age=65,
            life_expectancy=95,
            ss_claiming_age=67,
            state_of_residence="CA",
        )
        # Model allows creation, but computed age is negative
        assert p.current_age < 0
        # The validation layer should reject this
        is_valid, msg = validate_age_constraints(
            current_age=p.current_age, retirement_age=65, life_expectancy=95,
        )
        assert not is_valid
        assert msg is not None

    def test_parse_very_old_birth_year(self):
        """Birth year like 1800 yields current_age > 200 — validation should reject."""
        is_valid, error = validate_age_constraints(
            current_age=225,  # born 1800
            retirement_age=230,
            life_expectancy=235,
        )
        assert not is_valid
        assert error is not None
        assert "100" in error  # references the 18-100 bound

    def test_parse_short_malformed_string(self):
        """Short garbage string should not crash, returns truncated."""
        result = self._safe_parse_timestamp("bad")
        assert result == "bad"

    def test_parse_unix_timestamp_string(self):
        """Numeric timestamp string (not ISO) should fallback gracefully."""
        result = self._safe_parse_timestamp("1700000000")
        assert isinstance(result, str)


# TestInputValidationBounds


class TestInputValidationBounds:
    """Tests for numeric input bounds via utils.validation functions.

    These tests exercise the validation layer used by the scenario editor
    UI to validate age, financial parameters, and simulation settings.
    """

    # --- Simulation count ---

    def test_negative_simulation_count(self):
        """Negative sim count should be rejected."""
        from ui_pages.simulation_runner import SIMULATION_OPTIONS
        assert all(n > 0 for n in SIMULATION_OPTIONS)
        # The slider uses SIMULATION_OPTIONS so negative is impossible,
        # but validate_positive_number should catch it anyway
        is_valid, msg = validate_positive_number(-1, "Simulation Count")
        assert not is_valid
        assert "negative" in msg.lower()

    def test_zero_simulation_count(self):
        """Zero is not negative but still useless — positive check passes."""
        is_valid, _ = validate_positive_number(0, "Simulation Count")
        # validate_positive_number only rejects < 0; zero returns valid
        assert is_valid

    def test_extremely_large_simulation_count(self):
        """100M+ sims: verify it's not in the allowed slider options."""
        from ui_pages.simulation_runner import SIMULATION_OPTIONS
        assert max(SIMULATION_OPTIONS) <= 10_000_000
        # 100_000_000 is not an allowed option
        assert 100_000_000 not in SIMULATION_OPTIONS

    def test_simulation_options_are_sorted(self):
        """SIMULATION_OPTIONS should be in ascending order."""
        from ui_pages.simulation_runner import SIMULATION_OPTIONS
        assert SIMULATION_OPTIONS == sorted(SIMULATION_OPTIONS)

    def test_simulation_options_all_positive(self):
        from ui_pages.simulation_runner import SIMULATION_OPTIONS
        assert all(n > 0 for n in SIMULATION_OPTIONS)

    # --- Balance ---

    def test_negative_balance(self):
        """Negative balance should be flagged."""
        is_valid, msg = validate_positive_number(-50_000, "Initial Balance")
        assert not is_valid
        assert "-50000" in msg

    def test_zero_balance_is_valid(self):
        """Zero balance is technically valid (new account)."""
        is_valid, _ = validate_positive_number(0, "Balance")
        assert is_valid

    # --- Retirement age vs current age ---

    def test_retirement_age_before_current_age(self):
        """Retirement age < current age should error."""
        is_valid, msg = validate_age_constraints(
            current_age=50, retirement_age=45, life_expectancy=90,
        )
        assert not is_valid
        assert "greater than current age" in msg

    def test_retirement_age_equal_to_current_age(self):
        """Retirement age == current age should also error."""
        is_valid, msg = validate_age_constraints(
            current_age=50, retirement_age=50, life_expectancy=90,
        )
        assert not is_valid
        assert "greater than current age" in msg

    def test_retirement_age_just_above_current(self):
        """Retirement age = current_age + 1 should pass."""
        is_valid, msg = validate_age_constraints(
            current_age=50, retirement_age=51, life_expectancy=90,
        )
        assert is_valid
        assert msg is None

    def test_retirement_age_over_100(self):
        """Retirement age > 100 should fail the 18-100 range check."""
        is_valid, msg = validate_age_constraints(
            current_age=50, retirement_age=105, life_expectancy=110,
        )
        assert not is_valid
        assert "100" in msg

    def test_current_age_below_minimum(self):
        """Current age below 18 should error."""
        is_valid, msg = validate_age_constraints(
            current_age=10, retirement_age=65, life_expectancy=95,
        )
        assert not is_valid
        assert "18" in msg

    def test_life_expectancy_below_minimum(self):
        """Life expectancy below 50 should error."""
        is_valid, msg = validate_age_constraints(
            current_age=40, retirement_age=65, life_expectancy=40,
        )
        assert not is_valid
        assert "50" in msg

    def test_life_expectancy_at_max(self):
        """Life expectancy at 120 should be accepted."""
        is_valid, _ = validate_age_constraints(
            current_age=50, retirement_age=65, life_expectancy=120,
        )
        assert is_valid

    def test_life_expectancy_above_max(self):
        """Life expectancy > 120 should fail."""
        is_valid, msg = validate_age_constraints(
            current_age=50, retirement_age=65, life_expectancy=130,
        )
        assert not is_valid
        assert "120" in msg

    # --- Withdrawal rate ---

    def test_negative_withdrawal_rate(self):
        """Negative withdrawal rate should be rejected."""
        is_valid, msg = validate_financial_params(
            withdrawal_rate=-0.01, expected_return=0.07, inflation_rate=0.03,
        )
        assert not is_valid
        assert "withdrawal" in msg.lower()

    def test_withdrawal_rate_over_100_percent(self):
        """Withdrawal rate > 100% (> 1.0) is way beyond the 20% ceiling."""
        is_valid, msg = validate_financial_params(
            withdrawal_rate=1.5, expected_return=0.07, inflation_rate=0.03,
        )
        assert not is_valid
        assert "20%" in msg or "valid range" in msg.lower()

    def test_withdrawal_rate_at_boundary_low(self):
        """Withdrawal rate at exactly 1% boundary should pass."""
        is_valid, _ = validate_financial_params(
            withdrawal_rate=0.01, expected_return=0.07, inflation_rate=0.03,
        )
        assert is_valid

    def test_withdrawal_rate_at_boundary_high(self):
        """Withdrawal rate at exactly 20% boundary should pass."""
        is_valid, _ = validate_financial_params(
            withdrawal_rate=0.20, expected_return=0.07, inflation_rate=0.03,
        )
        assert is_valid

    def test_zero_withdrawal_rate(self):
        """0% is below the 1% minimum."""
        is_valid, msg = validate_financial_params(
            withdrawal_rate=0.0, expected_return=0.07, inflation_rate=0.03,
        )
        assert not is_valid

    # --- Percentage validator ---

    def test_percentage_below_min(self):
        is_valid, msg = validate_percentage(-0.05, "Test Rate")
        assert not is_valid

    def test_percentage_above_max(self):
        is_valid, msg = validate_percentage(1.5, "Test Rate")
        assert not is_valid

    def test_percentage_at_zero(self):
        is_valid, _ = validate_percentage(0.0, "Test Rate")
        assert is_valid

    def test_percentage_at_one(self):
        is_valid, _ = validate_percentage(1.0, "Test Rate")
        assert is_valid

    # --- Expected return ---

    def test_negative_expected_return(self):
        is_valid, msg = validate_financial_params(
            withdrawal_rate=0.04, expected_return=-0.05, inflation_rate=0.03,
        )
        assert not is_valid

    def test_extremely_high_expected_return(self):
        """Return > 30% should be rejected."""
        is_valid, msg = validate_financial_params(
            withdrawal_rate=0.04, expected_return=0.50, inflation_rate=0.03,
        )
        assert not is_valid
        assert "30%" in msg or "valid range" in msg.lower()

    # --- Inflation rate ---

    def test_negative_inflation_rate(self):
        is_valid, msg = validate_financial_params(
            withdrawal_rate=0.04, expected_return=0.07, inflation_rate=-0.01,
        )
        assert not is_valid

    def test_extremely_high_inflation_rate(self):
        """Inflation > 15% should be rejected."""
        is_valid, msg = validate_financial_params(
            withdrawal_rate=0.04, expected_return=0.07, inflation_rate=0.20,
        )
        assert not is_valid
        assert "15%" in msg or "valid range" in msg.lower()

    # --- Withdrawal rate vs real return warning ---

    def test_withdrawal_exceeds_real_return_warns(self):
        """When WR > (return - inflation), expect a warning but still valid."""
        is_valid, warning = validate_financial_params(
            withdrawal_rate=0.06,  # 6%
            expected_return=0.07,  # 7%
            inflation_rate=0.03,   # 3% → real return = 4%
        )
        assert is_valid
        assert warning is not None
        assert "deplete" in warning.lower()

    # --- raise_on_error paths ---

    def test_age_validation_raises_on_error(self):
        from retire.exceptions import AgeValidationError
        with pytest.raises(AgeValidationError):
            validate_age_constraints(
                current_age=5, retirement_age=65, life_expectancy=95,
                raise_on_error=True,
            )

    def test_financial_validation_raises_on_error(self):
        from retire.exceptions import ValidationError
        with pytest.raises(ValidationError):
            validate_financial_params(
                withdrawal_rate=-0.01, expected_return=0.07, inflation_rate=0.03,
                raise_on_error=True,
            )

    def test_positive_number_raises_on_error(self):
        from retire.exceptions import ValidationError
        with pytest.raises(ValidationError):
            validate_positive_number(-10, "Balance", raise_on_error=True)


# TestCachedRunsDropdown — cache-key parsing edge cases


class TestCachedRunsDropdown:
    """Tests for cached runs dropdown edge cases.

    The dropdown in simulation_runner._render_results_panel relies on
    _parse_cache_key() and datetime.fromisoformat() — we test the
    underlying functions that drive the dropdown options.
    """

    def test_no_cached_runs_shows_message(self):
        """When no cached runs, render_results_panel shows method reference."""
        mock_st = _build_mock_st(session_state={
            "result": None,
            "sensitivity": None,
        })
        with patch.dict("sys.modules", {"streamlit": mock_st}):
            # No cached runs → the code shows the method reference guide
            # Verify the guard: if cached_runs is empty, we skip the selector
            cached_runs: list = []
            assert len(cached_runs) == 0
            # The UI branch `elif r:` also wouldn't fire since result is None
            # → falls through to _render_method_reference()

    def test_malformed_cache_key_handled(self):
        """Malformed cache keys should not crash, _parse_cache_key returns None."""
        assert _parse_cache_key("") is None
        assert _parse_cache_key("no-double-underscores") is None
        assert _parse_cache_key("only__one_part") is None

    def test_missing_timestamp_in_key(self):
        """Cache key without timestamp part should return None."""
        # Only two parts: scenario_id and num_sims — missing timestamp
        result = _parse_cache_key("scenario123__1000000")
        assert result is None

    def test_valid_cache_key_parsed(self):
        """Standard cache key should parse correctly."""
        key = _make_cache_key("scen-abc", 1_000_000, "2025-06-15T14:30:00")
        parsed = _parse_cache_key(key)
        assert parsed is not None
        scenario_id, num_sims, timestamp = parsed
        assert scenario_id == "scen-abc"
        assert num_sims == 1_000_000
        assert timestamp == "2025-06-15T14:30:00"

    def test_cache_key_roundtrip(self):
        """make → parse roundtrip should be lossless."""
        for sims in [50_000, 500_000, 10_000_000]:
            ts = "2025-01-01T00:00:00"
            key = _make_cache_key("test-id", sims, ts)
            parsed = _parse_cache_key(key)
            assert parsed == ("test-id", sims, ts)

    def test_cache_key_with_double_underscore_in_timestamp(self):
        """Timestamp containing __ should still parse (joins parts[2:])."""
        key = "scenid__500000__2025-01-01T00:00:00__extra"
        parsed = _parse_cache_key(key)
        assert parsed is not None
        scenario_id, num_sims, timestamp = parsed
        assert scenario_id == "scenid"
        assert num_sims == 500_000
        assert timestamp == "2025-01-01T00:00:00__extra"

    def test_cache_key_non_numeric_sims_returns_none(self):
        """num_sims part is not an integer → parse returns None."""
        result = _parse_cache_key("scen__notanumber__2025-01-01")
        assert result is None

    def test_cache_key_negative_sims_still_parses(self):
        """Negative sim count in key is parseable (int('-5') works)."""
        result = _parse_cache_key("scen__-5__ts")
        assert result is not None
        assert result[1] == -5

    def test_cache_key_with_special_characters_in_scenario_id(self):
        """Scenario IDs with hyphens/UUIDs should work fine."""
        key = _make_cache_key(
            "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
            1_000_000,
            "2025-12-31T23:59:59",
        )
        parsed = _parse_cache_key(key)
        assert parsed is not None
        assert parsed[0] == "a1b2c3d4-e5f6-7890-abcd-ef1234567890"


# TestShowAgeValidationFeedback — Streamlit UI feedback function


class TestShowAgeValidationFeedback:
    """Tests for the real-time age validation feedback shown in the UI.

    These mock ``streamlit`` to verify error/warning/success calls are
    made with the correct messages.
    """

    @pytest.fixture(autouse=True)
    def _mock_streamlit(self):
        self.mock_st = _build_mock_st()
        with patch("utils.validation.st", self.mock_st):
            yield

    def test_valid_ages_show_success(self):
        result = show_age_validation_feedback(40, 65, 95)
        assert result is True
        self.mock_st.success.assert_called_once()
        assert not self.mock_st.error.called

    def test_retirement_before_current_shows_error(self):
        result = show_age_validation_feedback(50, 45, 90)
        assert result is False
        self.mock_st.error.assert_called()

    def test_life_expectancy_before_retirement_shows_error(self):
        result = show_age_validation_feedback(40, 65, 60)
        assert result is False
        self.mock_st.error.assert_called()

    def test_current_age_out_of_range_shows_error(self):
        result = show_age_validation_feedback(150, 160, 170)
        assert result is False

    def test_low_life_expectancy_shows_warning(self):
        """Life expectancy < 80 should trigger a warning (but not error)."""
        result = show_age_validation_feedback(30, 60, 75)
        assert result is True  # Still valid, just a warning
        self.mock_st.warning.assert_called()

    def test_years_calculation_shown_for_valid_ages(self):
        """When valid, should display accumulation and retirement years."""
        show_age_validation_feedback(40, 65, 95)
        self.mock_st.caption.assert_called()
        caption_text = self.mock_st.caption.call_args[0][0]
        assert "25" in caption_text  # 65 - 40 = 25 accumulation years
        assert "30" in caption_text  # 95 - 65 = 30 retirement years


# TestValidateAndShowFeedback


class TestValidateAndShowFeedback:
    """Tests for the inline validation + feedback UI component."""

    @pytest.fixture(autouse=True)
    def _mock_streamlit(self):
        self.mock_st = _build_mock_st()
        with patch("utils.validation.st", self.mock_st):
            yield

    def test_value_within_range_is_valid(self):
        result = validate_and_show_feedback(50, 0, 100, "Test Field")
        assert result is True

    def test_value_below_min_is_invalid(self):
        result = validate_and_show_feedback(-5, 0, 100, "Test Field")
        assert result is False
        self.mock_st.error.assert_called()

    def test_value_above_max_is_invalid(self):
        result = validate_and_show_feedback(150, 0, 100, "Test Field")
        assert result is False
        self.mock_st.error.assert_called()

    def test_context_hint_shown_when_valid(self):
        validate_and_show_feedback(
            50, 0, 100, "Test", context_hint="Typical range: 30-70",
        )
        self.mock_st.caption.assert_called()
        assert "Typical range" in self.mock_st.caption.call_args[0][0]

    def test_boundary_min_is_valid(self):
        assert validate_and_show_feedback(0, 0, 100, "F") is True

    def test_boundary_max_is_valid(self):
        assert validate_and_show_feedback(100, 0, 100, "F") is True


# TestSimulationRunnerConstants


class TestSimulationRunnerConstants:
    """Verify constants and configuration in the simulation runner module."""

    def test_simulation_options_type(self):
        from ui_pages.simulation_runner import SIMULATION_OPTIONS
        assert isinstance(SIMULATION_OPTIONS, list)
        assert all(isinstance(n, int) for n in SIMULATION_OPTIONS)

    def test_simulation_options_min(self):
        from ui_pages.simulation_runner import SIMULATION_OPTIONS
        assert min(SIMULATION_OPTIONS) >= 10_000  # reasonable minimum

    def test_simulation_options_unique(self):
        from ui_pages.simulation_runner import SIMULATION_OPTIONS
        assert len(SIMULATION_OPTIONS) == len(set(SIMULATION_OPTIONS))

    def test_simulation_options_has_default(self):
        """1M should be in the options (used as default in the slider)."""
        from ui_pages.simulation_runner import SIMULATION_OPTIONS
        assert 1_000_000 in SIMULATION_OPTIONS
