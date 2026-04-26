"""Behavioral tests for retire.models.onboarding.

Refs: Backend review §Coverage gaps; Plan Phase 8.2d
"""

import pytest

from retire.models.onboarding import (
    RISK_QUESTIONS,
    OnboardingStep,
    OnboardingWizard,
    RiskTolerance,
    UserProfile,
    calculate_risk_score,
)


# ---------------------------------------------------------------------------
# UserProfile construction
# ---------------------------------------------------------------------------


class TestUserProfileConstruction:
    def test_default_construction(self):
        profile = UserProfile()
        assert profile.current_step == OnboardingStep.WELCOME
        assert profile.completed_steps == []
        assert profile.is_complete() is False

    def test_risk_score_bounds_validated(self):
        with pytest.raises(Exception):
            UserProfile(risk_score=0)  # ge=1

        with pytest.raises(Exception):
            UserProfile(risk_score=101)  # le=100

    def test_target_retirement_age_bounds(self):
        with pytest.raises(Exception):
            UserProfile(target_retirement_age=49)  # ge=50

        with pytest.raises(Exception):
            UserProfile(target_retirement_age=81)  # le=80

    def test_state_must_be_two_chars(self):
        with pytest.raises(Exception):
            UserProfile(state_of_residence="CAL")  # max_length=2

        with pytest.raises(Exception):
            UserProfile(state_of_residence="C")  # min_length=2

    def test_valid_state_two_chars(self):
        profile = UserProfile(state_of_residence="CA")
        assert profile.state_of_residence == "CA"


# ---------------------------------------------------------------------------
# progress_percentage computed field
# ---------------------------------------------------------------------------


class TestProgressPercentage:
    def test_welcome_step_is_zero_percent(self):
        profile = UserProfile(current_step=OnboardingStep.WELCOME)
        assert profile.progress_percentage == pytest.approx(0.0)

    def test_complete_step_is_100_percent(self):
        profile = UserProfile(current_step=OnboardingStep.COMPLETE)
        assert profile.progress_percentage == pytest.approx(100.0)

    def test_progress_increases_with_steps(self):
        steps = list(OnboardingStep)
        percentages = [UserProfile(current_step=s).progress_percentage for s in steps]
        # Must be monotonically non-decreasing
        for i in range(len(percentages) - 1):
            assert percentages[i] <= percentages[i + 1]

    def test_progress_never_exceeds_100(self):
        for step in OnboardingStep:
            p = UserProfile(current_step=step).progress_percentage
            assert 0.0 <= p <= 100.0


# ---------------------------------------------------------------------------
# Backend §Medium — step order
# ---------------------------------------------------------------------------


def test_step_order_recomputed_correctly():
    """get_next_step() must follow enum declaration order exactly."""
    expected_order = [
        OnboardingStep.WELCOME,
        OnboardingStep.PERSONAL_INFO,
        OnboardingStep.CURRENT_SAVINGS,
        OnboardingStep.INCOME_SOURCES,
        OnboardingStep.RETIREMENT_GOALS,
        OnboardingStep.RISK_ASSESSMENT,
        OnboardingStep.REVIEW,
        OnboardingStep.COMPLETE,
    ]

    profile = UserProfile(current_step=expected_order[0])
    for expected_next in expected_order[1:]:
        actual_next = profile.get_next_step()
        assert (
            actual_next == expected_next
        ), f"Expected next step {expected_next} but got {actual_next}"
        profile.current_step = expected_next

    # After COMPLETE there is no next step
    profile.current_step = OnboardingStep.COMPLETE
    assert profile.get_next_step() is None


# ---------------------------------------------------------------------------
# Backend §Medium — no div-by-zero when answered_count is 1
# ---------------------------------------------------------------------------


def test_no_div_by_zero_when_answered_count_is_one():
    """calculate_risk_score with a single answered question must not raise ZeroDivisionError."""
    # answered_count=1, min_possible=1, max_possible=5 → (v-1)/(5-1)*99+1
    score, tolerance = calculate_risk_score({"time_horizon": 1})
    assert score == 1
    assert tolerance == RiskTolerance.CONSERVATIVE

    score_high, tolerance_high = calculate_risk_score({"time_horizon": 5})
    assert score_high == 100
    assert tolerance_high == RiskTolerance.VERY_AGGRESSIVE


def test_no_div_by_zero_empty_answers():
    """Empty answers dict returns default moderate score without raising."""
    score, tolerance = calculate_risk_score({})
    assert score == 50
    assert tolerance == RiskTolerance.MODERATE


# ---------------------------------------------------------------------------
# calculate_risk_score — full questionnaire
# ---------------------------------------------------------------------------


class TestCalculateRiskScore:
    def test_all_lowest_values_is_conservative(self):
        answers = {q.id: 1 for q in RISK_QUESTIONS}
        score, tolerance = calculate_risk_score(answers)
        assert score == 1
        assert tolerance == RiskTolerance.CONSERVATIVE

    def test_all_highest_values_is_very_aggressive(self):
        answers = {q.id: 5 for q in RISK_QUESTIONS}
        score, tolerance = calculate_risk_score(answers)
        assert score == 100
        assert tolerance == RiskTolerance.VERY_AGGRESSIVE

    def test_score_is_bounded_1_to_100(self):
        for val in range(1, 6):
            answers = {q.id: val for q in RISK_QUESTIONS}
            score, _ = calculate_risk_score(answers)
            assert 1 <= score <= 100

    def test_tolerance_thresholds(self):
        cases = [
            (RiskTolerance.CONSERVATIVE, {q.id: 1 for q in RISK_QUESTIONS}),
            (RiskTolerance.VERY_AGGRESSIVE, {q.id: 5 for q in RISK_QUESTIONS}),
        ]
        for expected_tol, answers in cases:
            _, tol = calculate_risk_score(answers)
            assert tol == expected_tol

    def test_unknown_question_id_ignored(self):
        """Extra keys that aren't question IDs are silently ignored."""
        answers = {"unknown_question": 5}
        score, tolerance = calculate_risk_score(answers)
        # answered_count = 0 → default
        assert score == 50
        assert tolerance == RiskTolerance.MODERATE


# ---------------------------------------------------------------------------
# OnboardingWizard flow
# ---------------------------------------------------------------------------


class TestOnboardingWizard:
    def test_start_onboarding_returns_profile(self):
        wizard = OnboardingWizard()
        profile = wizard.start_onboarding()
        assert isinstance(profile, UserProfile)
        assert profile.current_step == OnboardingStep.WELCOME
        assert profile.onboarding_started is not None

    def test_complete_step_advances_to_next(self):
        wizard = OnboardingWizard()
        profile = wizard.start_onboarding()
        # Complete WELCOME → should move to PERSONAL_INFO
        profile = wizard.complete_step(profile, OnboardingStep.WELCOME, {})
        assert profile.current_step == OnboardingStep.PERSONAL_INFO

    def test_complete_wrong_step_raises(self):
        wizard = OnboardingWizard()
        profile = wizard.start_onboarding()
        with pytest.raises(ValueError, match="Cannot complete"):
            wizard.complete_step(profile, OnboardingStep.PERSONAL_INFO, {})

    def test_personal_info_data_applied(self):
        wizard = OnboardingWizard()
        profile = wizard.start_onboarding()
        profile = wizard.complete_step(
            profile,
            OnboardingStep.WELCOME,
            {},
        )
        profile = wizard.complete_step(
            profile,
            OnboardingStep.PERSONAL_INFO,
            {"name": "Alice", "state_of_residence": "WA"},
        )
        assert profile.name == "Alice"
        assert profile.state_of_residence == "WA"

    def test_risk_assessment_sets_score_and_tolerance(self):
        wizard = OnboardingWizard()
        profile = UserProfile(current_step=OnboardingStep.RISK_ASSESSMENT)
        answers = {q.id: 5 for q in RISK_QUESTIONS}
        profile = wizard.complete_step(
            profile,
            OnboardingStep.RISK_ASSESSMENT,
            {"answers": answers},
        )
        assert profile.risk_score == 100
        assert profile.risk_tolerance == RiskTolerance.VERY_AGGRESSIVE
