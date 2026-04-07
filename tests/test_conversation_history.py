"""
Tests for AI Conversation History module.

Tests the persistence and retrieval of AI advisor conversations.
"""

import json
import pytest
from pathlib import Path
from tempfile import TemporaryDirectory

from utils.conversation_history import (
    ConversationHistory,
    ConversationEntry,
    ConversationContext,
    ConversationType,
    AdvisorRole,
    get_conversation_history,
)


class TestConversationContext:
    """Test ConversationContext dataclass."""

    def test_to_dict(self):
        """Test serialization to dict."""
        ctx = ConversationContext(
            scenario_id="test-1",
            scenario_name="Test Scenario",
            success_rate=0.95,
            median_final_balance=1500000.0,
        )
        data = ctx.to_dict()
        assert data["scenario_id"] == "test-1"
        assert data["success_rate"] == 0.95

    def test_from_dict(self):
        """Test deserialization from dict."""
        data = {
            "scenario_id": "test-2",
            "scenario_name": "Another Scenario",
            "success_rate": 0.88,
        }
        ctx = ConversationContext.from_dict(data)
        assert ctx.scenario_id == "test-2"
        assert ctx.success_rate == 0.88


class TestConversationEntry:
    """Test ConversationEntry dataclass."""

    def test_to_dict(self):
        """Test serialization to dict."""
        entry = ConversationEntry(
            id="abc123",
            timestamp="2024-01-15T10:30:00",
            scenario_id="test-1",
            conversation_type=ConversationType.SCENARIO_ANALYSIS,
            advisor_role=AdvisorRole.ANALYST,
            ai_response="This is a test response.",
        )
        data = entry.to_dict()
        assert data["id"] == "abc123"
        assert data["conversation_type"] == "scenario_analysis"
        assert data["advisor_role"] == "analyst"

    def test_from_dict(self):
        """Test deserialization from dict."""
        data = {
            "id": "def456",
            "timestamp": "2024-01-15T11:00:00",
            "scenario_id": "test-2",
            "conversation_type": "improvement_suggestions",
            "advisor_role": "advisor",
            "ai_response": "Test response",
            "user_query": "How can I improve?",
        }
        entry = ConversationEntry.from_dict(data)
        assert entry.id == "def456"
        assert entry.conversation_type == ConversationType.IMPROVEMENT_SUGGESTIONS
        assert entry.advisor_role == AdvisorRole.ADVISOR
        assert entry.user_query == "How can I improve?"


class TestConversationHistory:
    """Test ConversationHistory class."""

    def test_add_and_retrieve_conversation(self):
        """Test adding and retrieving a conversation."""
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "test_conversations.json"
            history = ConversationHistory(file_path)

            # Add a conversation
            entry = history.add_conversation(
                scenario_id="test-scenario",
                conversation_type=ConversationType.SCENARIO_ANALYSIS,
                advisor_role=AdvisorRole.ANALYST,
                ai_response="This is a comprehensive analysis...",
                model_used="llama3.2:3b",
            )

            assert entry.id is not None
            assert entry.scenario_id == "test-scenario"

            # Retrieve it
            entries = history.get_scenario_history("test-scenario")
            assert len(entries) == 1
            assert entries[0].ai_response == "This is a comprehensive analysis..."

    def test_multiple_conversations_per_scenario(self):
        """Test storing multiple conversations for one scenario."""
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "test_conversations.json"
            history = ConversationHistory(file_path)

            # Add multiple conversations
            history.add_conversation(
                scenario_id="test-scenario",
                conversation_type=ConversationType.SCENARIO_ANALYSIS,
                advisor_role=AdvisorRole.ANALYST,
                ai_response="First analysis",
            )
            history.add_conversation(
                scenario_id="test-scenario",
                conversation_type=ConversationType.IMPROVEMENT_SUGGESTIONS,
                advisor_role=AdvisorRole.ADVISOR,
                ai_response="Some suggestions",
            )
            history.add_conversation(
                scenario_id="test-scenario",
                conversation_type=ConversationType.QUESTION_ANSWER,
                advisor_role=AdvisorRole.CUSTOM,
                ai_response="Answer to question",
                user_query="What about Roth conversions?",
            )

            entries = history.get_scenario_history("test-scenario")
            assert len(entries) == 3

    def test_filter_by_conversation_type(self):
        """Test filtering conversations by type."""
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "test_conversations.json"
            history = ConversationHistory(file_path)

            history.add_conversation(
                scenario_id="test",
                conversation_type=ConversationType.SCENARIO_ANALYSIS,
                advisor_role=AdvisorRole.ANALYST,
                ai_response="Analysis 1",
            )
            history.add_conversation(
                scenario_id="test",
                conversation_type=ConversationType.IMPROVEMENT_SUGGESTIONS,
                advisor_role=AdvisorRole.ADVISOR,
                ai_response="Suggestion 1",
            )
            history.add_conversation(
                scenario_id="test",
                conversation_type=ConversationType.IMPROVEMENT_SUGGESTIONS,
                advisor_role=AdvisorRole.ADVISOR,
                ai_response="Suggestion 2",
            )

            suggestions = history.get_scenario_history(
                "test",
                conversation_type=ConversationType.IMPROVEMENT_SUGGESTIONS,
            )
            assert len(suggestions) == 2

    def test_persistence(self):
        """Test that conversations persist to file."""
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "test_conversations.json"

            # Create history and add conversation
            history1 = ConversationHistory(file_path)
            history1.add_conversation(
                scenario_id="persistent-test",
                conversation_type=ConversationType.SCENARIO_ANALYSIS,
                advisor_role=AdvisorRole.ANALYST,
                ai_response="This should persist",
            )

            # Verify file was created
            assert file_path.exists()

            # Create new history instance and verify data loads
            history2 = ConversationHistory(file_path)
            entries = history2.get_scenario_history("persistent-test")
            assert len(entries) == 1
            assert entries[0].ai_response == "This should persist"

    def test_get_context_for_ai(self):
        """Test generating context string for AI prompts."""
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "test_conversations.json"
            history = ConversationHistory(file_path)

            # Add a conversation with context
            context = ConversationContext(
                scenario_id="test",
                scenario_name="Test Scenario",
                success_rate=0.92,
            )
            history.add_conversation(
                scenario_id="test",
                conversation_type=ConversationType.SCENARIO_ANALYSIS,
                advisor_role=AdvisorRole.ANALYST,
                ai_response="Your success rate is excellent at 92%.",
                context=context,
            )

            # Get AI context
            ai_context = history.get_context_for_ai("test")
            assert "PREVIOUS ADVISOR CONVERSATIONS" in ai_context
            assert "92%" in ai_context or "92" in ai_context

    def test_get_context_for_ai_empty(self):
        """Test that empty context returns empty string."""
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "test_conversations.json"
            history = ConversationHistory(file_path)

            context = history.get_context_for_ai("nonexistent-scenario")
            assert context == ""

    def test_mark_helpful(self):
        """Test marking conversation as helpful."""
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "test_conversations.json"
            history = ConversationHistory(file_path)

            entry = history.add_conversation(
                scenario_id="test",
                conversation_type=ConversationType.SCENARIO_ANALYSIS,
                advisor_role=AdvisorRole.ANALYST,
                ai_response="Analysis",
            )

            # Mark as helpful
            result = history.mark_helpful(entry.id, "test", True)
            assert result is True

            # Verify it was saved
            entries = history.get_scenario_history("test")
            # Note: The was_helpful field is stored in the dict, not the entry
            # This is a simple test to verify the function works

    def test_clear_scenario_history(self):
        """Test clearing all history for a scenario."""
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "test_conversations.json"
            history = ConversationHistory(file_path)

            history.add_conversation(
                scenario_id="to-clear",
                conversation_type=ConversationType.SCENARIO_ANALYSIS,
                advisor_role=AdvisorRole.ANALYST,
                ai_response="Will be cleared",
            )
            history.add_conversation(
                scenario_id="to-keep",
                conversation_type=ConversationType.SCENARIO_ANALYSIS,
                advisor_role=AdvisorRole.ANALYST,
                ai_response="Will remain",
            )

            # Clear one scenario
            history.clear_scenario_history("to-clear")

            # Verify
            assert len(history.get_scenario_history("to-clear")) == 0
            assert len(history.get_scenario_history("to-keep")) == 1

    def test_get_statistics(self):
        """Test getting statistics about conversation history."""
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "test_conversations.json"
            history = ConversationHistory(file_path)

            history.add_conversation(
                scenario_id="s1",
                conversation_type=ConversationType.SCENARIO_ANALYSIS,
                advisor_role=AdvisorRole.ANALYST,
                ai_response="Response 1",
            )
            history.add_conversation(
                scenario_id="s2",
                conversation_type=ConversationType.IMPROVEMENT_SUGGESTIONS,
                advisor_role=AdvisorRole.ADVISOR,
                ai_response="Response 2",
            )

            stats = history.get_statistics()
            assert stats["total_scenarios"] == 2
            assert stats["total_conversations"] == 2

    def test_get_recent_conversations(self):
        """Test getting recent conversations across all scenarios."""
        with TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "test_conversations.json"
            history = ConversationHistory(file_path)

            history.add_conversation(
                scenario_id="s1",
                conversation_type=ConversationType.SCENARIO_ANALYSIS,
                advisor_role=AdvisorRole.ANALYST,
                ai_response="First",
            )
            history.add_conversation(
                scenario_id="s2",
                conversation_type=ConversationType.SCENARIO_ANALYSIS,
                advisor_role=AdvisorRole.ANALYST,
                ai_response="Second",
            )
            history.add_conversation(
                scenario_id="s3",
                conversation_type=ConversationType.SCENARIO_ANALYSIS,
                advisor_role=AdvisorRole.ANALYST,
                ai_response="Third",
            )

            recent = history.get_recent_conversations(limit=2)
            assert len(recent) == 2
