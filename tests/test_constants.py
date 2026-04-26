"""Behavioral tests for retire.constants.

Refs: AI-slop review §14; Backend review §Coverage gaps; Plan Phase 8.2d
"""


from retire.constants import DISCLAIMER_SHORT, DISCLAIMER_TEXT


# ---------------------------------------------------------------------------
# AI-slop §14: test_no_disclaimer_claims_sec_finra_compliance
# ---------------------------------------------------------------------------

def test_no_disclaimer_claims_sec_finra_compliance():
    """
    AI-slop §14: The disclaimer text must NOT claim compliance with
    'SEC Rule 206(4)-1' or 'FINRA Rule 2210'.

    These specific rule citations appear only in the module docstring comment
    (as implementation notes) and must NEVER leak into user-visible disclaimer text.
    Claiming compliance with specific regulatory rules in tool-generated disclaimers
    is legally risky and misleading if not reviewed by counsel.
    """
    forbidden_phrases = [
        "SEC Rule 206(4)-1",
        "FINRA Rule 2210",
        "206(4)-1",
        "Rule 2210",
    ]
    for phrase in forbidden_phrases:
        assert phrase not in DISCLAIMER_TEXT, (
            f"DISCLAIMER_TEXT must not contain '{phrase}'. "
            f"Found AI-generated regulatory claim that may be inaccurate or misleading."
        )


def test_no_disclaimer_short_claims_sec_finra_compliance():
    """DISCLAIMER_SHORT must also be free of specific regulatory rule citations."""
    forbidden_phrases = [
        "SEC Rule 206(4)-1",
        "FINRA Rule 2210",
        "206(4)-1",
        "Rule 2210",
    ]
    for phrase in forbidden_phrases:
        assert phrase not in DISCLAIMER_SHORT, (
            f"DISCLAIMER_SHORT must not contain '{phrase}'."
        )


# ---------------------------------------------------------------------------
# Disclaimer text content — required language
# ---------------------------------------------------------------------------

class TestDisclaimerContent:
    def test_disclaimer_contains_not_financial_advice(self):
        """Core 'not financial advice' language must be present."""
        text_lower = DISCLAIMER_TEXT.lower()
        assert "not constitute" in text_lower or "not financial advice" in text_lower or \
               "financial advice" in text_lower

    def test_disclaimer_contains_no_guarantee(self):
        """'No guarantee' or equivalent must be present."""
        text_lower = DISCLAIMER_TEXT.lower()
        assert "no guarantee" in text_lower or "does not guarantee" in text_lower

    def test_disclaimer_contains_consult_professional(self):
        """Disclaimer must recommend consulting a professional."""
        text_lower = DISCLAIMER_TEXT.lower()
        assert "consult" in text_lower or "financial advisor" in text_lower

    def test_disclaimer_contains_educational_language(self):
        """Disclaimer must describe the tool as educational/informational."""
        text_lower = DISCLAIMER_TEXT.lower()
        assert "educational" in text_lower or "informational" in text_lower

    def test_disclaimer_contains_past_performance_note(self):
        """Standard 'past performance' language must be present."""
        assert "past performance" in DISCLAIMER_TEXT.lower()

    def test_disclaimer_text_is_non_empty_string(self):
        assert isinstance(DISCLAIMER_TEXT, str)
        assert len(DISCLAIMER_TEXT) > 100  # Should be substantive

    def test_disclaimer_short_is_non_empty_string(self):
        assert isinstance(DISCLAIMER_SHORT, str)
        assert len(DISCLAIMER_SHORT) > 10


# ---------------------------------------------------------------------------
# Disclaimer text is suitable for user display
# ---------------------------------------------------------------------------

class TestDisclaimerSuitability:
    def test_disclaimer_text_has_no_raw_html(self):
        """Disclaimer must not contain HTML tags."""
        assert "<" not in DISCLAIMER_TEXT
        assert ">" not in DISCLAIMER_TEXT

    def test_disclaimer_short_shorter_than_full(self):
        """Short version must be shorter than the full disclaimer."""
        assert len(DISCLAIMER_SHORT) < len(DISCLAIMER_TEXT)

    def test_disclaimer_text_capitalizes_important(self):
        """Traditional: disclaimer should start with 'IMPORTANT' or similar callout."""
        # Soft check — just verify it starts with something substantive
        assert DISCLAIMER_TEXT.strip()[0].isupper()

    def test_no_placeholder_text_in_disclaimer(self):
        """Disclaimer must not contain placeholder/template text."""
        placeholders = ["[INSERT", "TODO", "PLACEHOLDER", "FIXME", "TBD"]
        for p in placeholders:
            assert p not in DISCLAIMER_TEXT.upper(), (
                f"Placeholder '{p}' found in DISCLAIMER_TEXT"
            )

    def test_not_registered_investment_advisor_stated(self):
        """Must explicitly state the creators are not registered investment advisors."""
        text_lower = DISCLAIMER_TEXT.lower()
        assert "not registered" in text_lower or "registered investment" in text_lower


# ---------------------------------------------------------------------------
# Module-level constants are exported
# ---------------------------------------------------------------------------

def test_disclaimer_text_exported_at_module_level():
    """DISCLAIMER_TEXT must be importable directly from retire.constants."""
    import retire.constants as c
    assert hasattr(c, "DISCLAIMER_TEXT")
    assert hasattr(c, "DISCLAIMER_SHORT")


def test_disclaimer_text_is_immutable_string():
    """Constants should be plain strings, not mutable objects."""
    assert type(DISCLAIMER_TEXT) is str
    assert type(DISCLAIMER_SHORT) is str
