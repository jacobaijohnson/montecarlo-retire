"""
AI Conversation History for the Monte Carlo Retire.

Stores and retrieves AI advisor conversations to enable:
- Historical context for the AI
- Conversation continuity across sessions
- Recommendation tracking and follow-up
- Analysis of advice patterns over time
"""

import json
import logging
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Optional
import uuid

logger = logging.getLogger(__name__)

# File paths
DATA_DIR = Path(__file__).parent.parent / "data"
CONVERSATIONS_FILE = DATA_DIR / "ai_conversations.json"


class AdvisorRole(str, Enum):
    """Type of advisor interaction."""
    ANALYST = "analyst"           # Detailed analysis
    ADVISOR = "advisor"           # Practical recommendations
    EXPLAINER = "explainer"       # Simple explanations
    ELI5 = "eli5"                 # Super-simple explanations
    CUSTOM = "custom"             # Custom question


class ConversationType(str, Enum):
    """Type of conversation/analysis."""
    SCENARIO_ANALYSIS = "scenario_analysis"
    SUCCESS_RATE_EXPLANATION = "success_rate_explanation"
    IMPROVEMENT_SUGGESTIONS = "improvement_suggestions"
    QUESTION_ANSWER = "question_answer"
    COMPLETE_REVIEW = "complete_review"
    DOCUMENT_EXTRACTION = "document_extraction"
    COMPARISON = "comparison"


@dataclass
class ConversationContext:
    """Context snapshot at time of conversation."""
    scenario_id: str
    scenario_name: str
    success_rate: Optional[float] = None
    median_final_balance: Optional[float] = None
    withdrawal_rate: Optional[float] = None
    years_to_retirement: Optional[int] = None
    current_portfolio_value: Optional[float] = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ConversationContext":
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


@dataclass
class ConversationEntry:
    """A single AI conversation entry."""
    id: str
    timestamp: str
    scenario_id: str
    conversation_type: ConversationType
    advisor_role: AdvisorRole

    # The conversation content
    user_query: Optional[str] = None    # User's question (if any)
    ai_response: str = ""               # AI's response

    # Context at time of conversation
    context: Optional[ConversationContext] = None

    # Metadata
    model_used: str = "unknown"
    response_time_ms: Optional[int] = None
    tokens_used: Optional[int] = None

    # Tracking
    was_helpful: Optional[bool] = None  # User feedback
    follow_up_actions: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result['conversation_type'] = self.conversation_type.value
        result['advisor_role'] = self.advisor_role.value
        if self.context:
            result['context'] = self.context.to_dict()
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ConversationEntry":
        # Handle enum conversion
        data = data.copy()
        if 'conversation_type' in data:
            data['conversation_type'] = ConversationType(data['conversation_type'])
        if 'advisor_role' in data:
            data['advisor_role'] = AdvisorRole(data['advisor_role'])
        if 'context' in data and data['context']:
            data['context'] = ConversationContext.from_dict(data['context'])

        # Only pass known fields
        known_fields = cls.__dataclass_fields__.keys()
        filtered_data = {k: v for k, v in data.items() if k in known_fields}
        return cls(**filtered_data)


@dataclass
class ConversationSummary:
    """Summary of a conversation for quick reference."""
    id: str
    timestamp: str
    scenario_id: str
    conversation_type: str
    preview: str  # First 200 chars of response
    success_rate_at_time: Optional[float] = None


class ConversationHistory:
    """Manages AI conversation history persistence and retrieval."""

    def __init__(self, file_path: Optional[Path] = None):
        """Initialize conversation history manager.

        Args:
            file_path: Custom file path for storage. Uses default if not provided.
        """
        self.file_path = file_path or CONVERSATIONS_FILE
        self._conversations: dict[str, list[dict[str, Any]]] = {}
        self._loaded = False

    def _ensure_loaded(self) -> None:
        """Load conversations from file if not already loaded."""
        if self._loaded:
            return

        if not self.file_path.exists():
            self._conversations = {}
            self._loaded = True
            return

        MAX_CONVERSATION_FILE_SIZE = 50 * 1024 * 1024  # 50 MB limit
        try:
            file_size = self.file_path.stat().st_size
            if file_size > MAX_CONVERSATION_FILE_SIZE:
                logger.warning(
                    f"Conversation file exceeds {MAX_CONVERSATION_FILE_SIZE // (1024*1024)}MB limit. "
                    f"Truncating to most recent conversations."
                )
        except OSError:
            pass  # If we can't stat the file, proceed with loading anyway

        try:
            with open(self.file_path, 'r', encoding='utf-8') as f:
                self._conversations = json.load(f)
            logger.info(f"Loaded conversation history from {self.file_path}")
            self._loaded = True
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in conversations file: {e}")
            self._conversations = {}
            self._loaded = True
        except Exception as e:
            logger.exception(f"Error loading conversations: {e}")
            self._conversations = {}
            self._loaded = True

    def _save(self) -> bool:
        """Save conversations to file.

        Returns:
            True if save succeeded, False otherwise.
        """
        try:
            self.file_path.parent.mkdir(parents=True, exist_ok=True)

            with open(self.file_path, 'w', encoding='utf-8') as f:
                try:
                    json.dump(self._conversations, f, indent=2, default=str)
                except (TypeError, ValueError) as e:
                    logger.error(f"Failed to serialize conversation data: {e}")
                    return False

            logger.info(f"Saved conversations to {self.file_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to save conversations: {e}")
            return False

    def add_conversation(
        self,
        scenario_id: str,
        conversation_type: ConversationType,
        advisor_role: AdvisorRole,
        ai_response: str,
        user_query: Optional[str] = None,
        context: Optional[ConversationContext] = None,
        model_used: str = "unknown",
        response_time_ms: Optional[int] = None,
        tags: Optional[list[str]] = None,
    ) -> ConversationEntry:
        """Add a new conversation to history.

        Args:
            scenario_id: ID of the scenario being discussed
            conversation_type: Type of conversation
            advisor_role: AI role used
            ai_response: The AI's response
            user_query: User's question (if applicable)
            context: Snapshot of scenario context
            model_used: Name of AI model used
            response_time_ms: Response time in milliseconds
            tags: Optional tags for categorization

        Returns:
            The created ConversationEntry
        """
        self._ensure_loaded()

        entry = ConversationEntry(
            id=str(uuid.uuid4())[:8],
            timestamp=datetime.now().isoformat(),
            scenario_id=scenario_id,
            conversation_type=conversation_type,
            advisor_role=advisor_role,
            user_query=user_query,
            ai_response=ai_response,
            context=context,
            model_used=model_used,
            response_time_ms=response_time_ms,
            tags=tags or [],
        )

        # Store by scenario ID
        if scenario_id not in self._conversations:
            self._conversations[scenario_id] = []

        self._conversations[scenario_id].append(entry.to_dict())
        self._save()

        logger.info(
            f"Added conversation {entry.id} for scenario {scenario_id} "
            f"({conversation_type.value})"
        )

        return entry

    def get_scenario_history(
        self,
        scenario_id: str,
        limit: Optional[int] = None,
        conversation_type: Optional[ConversationType] = None,
    ) -> list[ConversationEntry]:
        """Get conversation history for a scenario.

        Args:
            scenario_id: The scenario ID
            limit: Maximum number of conversations to return (most recent first)
            conversation_type: Filter by type

        Returns:
            List of ConversationEntry objects, most recent first
        """
        self._ensure_loaded()

        if scenario_id not in self._conversations:
            return []

        entries = [
            ConversationEntry.from_dict(data)
            for data in self._conversations[scenario_id]
        ]

        # Filter by type if specified
        if conversation_type:
            entries = [e for e in entries if e.conversation_type == conversation_type]

        # Sort by timestamp (most recent first)
        entries.sort(key=lambda x: x.timestamp, reverse=True)

        # Apply limit
        if limit:
            entries = entries[:limit]

        return entries

    def get_recent_conversations(
        self,
        limit: int = 10,
        scenario_ids: Optional[list[str]] = None,
    ) -> list[ConversationEntry]:
        """Get most recent conversations across all scenarios.

        Args:
            limit: Maximum number to return
            scenario_ids: Filter to specific scenarios

        Returns:
            List of ConversationEntry objects, most recent first
        """
        self._ensure_loaded()

        all_entries = []
        for sid, convos in self._conversations.items():
            if scenario_ids and sid not in scenario_ids:
                continue
            for data in convos:
                all_entries.append(ConversationEntry.from_dict(data))

        # Sort by timestamp (most recent first)
        all_entries.sort(key=lambda x: x.timestamp, reverse=True)

        return all_entries[:limit]

    def get_recommendations_history(
        self,
        scenario_id: str,
        limit: int = 5,
    ) -> list[str]:
        """Get previous AI recommendations for a scenario.

        Extracts key recommendations from past improvement suggestions.
        Useful for AI context to avoid repeating same advice.

        Args:
            scenario_id: The scenario ID
            limit: Maximum number of past sessions to include

        Returns:
            List of past recommendation summaries
        """
        history = self.get_scenario_history(
            scenario_id,
            limit=limit,
            conversation_type=ConversationType.IMPROVEMENT_SUGGESTIONS,
        )

        summaries = []
        for entry in history:
            # Extract first few lines as summary
            lines = entry.ai_response.split('\n')
            preview = '\n'.join(lines[:5])
            if len(preview) > 500:
                preview = preview[:500] + "..."

            summaries.append(
                f"[{entry.timestamp[:10]}] {preview}"
            )

        return summaries

    def get_context_for_ai(
        self,
        scenario_id: str,
        max_history: int = 3,
    ) -> str:
        """Generate historical context string for AI prompt.

        Creates a summary of past conversations that can be included
        in AI prompts for continuity.

        Args:
            scenario_id: The scenario ID
            max_history: Maximum past conversations to include

        Returns:
            Formatted context string for AI prompt
        """
        history = self.get_scenario_history(scenario_id, limit=max_history)

        if not history:
            return ""

        context_parts = ["=== PREVIOUS ADVISOR CONVERSATIONS ===\n"]

        for entry in history:
            context_parts.append(f"Date: {entry.timestamp[:10]}")
            context_parts.append(f"Type: {entry.conversation_type.value}")

            if entry.user_query:
                context_parts.append(f"User asked: {entry.user_query[:200]}...")

            # Include key metrics from that time
            if entry.context:
                ctx = entry.context
                if ctx.success_rate:
                    context_parts.append(f"Success rate at time: {ctx.success_rate:.1%}")

            # Truncate response for context
            response_preview = entry.ai_response[:500]
            if len(entry.ai_response) > 500:
                response_preview += "..."
            context_parts.append(f"Advisor said: {response_preview}")
            context_parts.append("---")

        context_parts.append(
            "\nConsider the above history when providing advice. "
            "Avoid repeating the same recommendations. "
            "Note any changes in success rate or metrics.\n"
        )

        return '\n'.join(context_parts)

    def get_scenario_summaries(
        self,
        scenario_id: str,
    ) -> list[ConversationSummary]:
        """Get summaries of all conversations for a scenario.

        Useful for UI display without loading full responses.

        Args:
            scenario_id: The scenario ID

        Returns:
            List of ConversationSummary objects
        """
        history = self.get_scenario_history(scenario_id)

        summaries = []
        for entry in history:
            preview = entry.ai_response[:200]
            if len(entry.ai_response) > 200:
                preview += "..."

            summaries.append(ConversationSummary(
                id=entry.id,
                timestamp=entry.timestamp,
                scenario_id=entry.scenario_id,
                conversation_type=entry.conversation_type.value,
                preview=preview,
                success_rate_at_time=entry.context.success_rate if entry.context else None,
            ))

        return summaries

    def mark_helpful(
        self,
        conversation_id: str,
        scenario_id: str,
        helpful: bool,
    ) -> bool:
        """Mark a conversation as helpful or not.

        Args:
            conversation_id: The conversation ID
            scenario_id: The scenario ID
            helpful: Whether the response was helpful

        Returns:
            True if updated, False if not found
        """
        self._ensure_loaded()

        if scenario_id not in self._conversations:
            return False

        for conv in self._conversations[scenario_id]:
            if conv.get('id') == conversation_id:
                conv['was_helpful'] = helpful
                self._save()
                return True

        return False

    def add_follow_up_action(
        self,
        conversation_id: str,
        scenario_id: str,
        action: str,
    ) -> bool:
        """Add a follow-up action to a conversation.

        Tracks actions the user took based on AI advice.

        Args:
            conversation_id: The conversation ID
            scenario_id: The scenario ID
            action: Description of the action taken

        Returns:
            True if updated, False if not found
        """
        self._ensure_loaded()

        if scenario_id not in self._conversations:
            return False

        for conv in self._conversations[scenario_id]:
            if conv.get('id') == conversation_id:
                if 'follow_up_actions' not in conv:
                    conv['follow_up_actions'] = []
                conv['follow_up_actions'].append({
                    'action': action,
                    'timestamp': datetime.now().isoformat(),
                })
                self._save()
                return True

        return False

    def clear_scenario_history(self, scenario_id: str) -> bool:
        """Clear all conversation history for a scenario.

        Args:
            scenario_id: The scenario ID

        Returns:
            True if cleared, False if not found
        """
        self._ensure_loaded()

        if scenario_id in self._conversations:
            del self._conversations[scenario_id]
            self._save()
            return True

        return False

    def get_statistics(self) -> dict[str, Any]:
        """Get statistics about conversation history.

        Returns:
            Dictionary with conversation statistics
        """
        self._ensure_loaded()

        total_conversations = sum(
            len(convos) for convos in self._conversations.values()
        )

        type_counts: dict[str, int] = {}
        helpful_count = 0
        unhelpful_count = 0

        for convos in self._conversations.values():
            for conv in convos:
                conv_type = conv.get('conversation_type', 'unknown')
                type_counts[conv_type] = type_counts.get(conv_type, 0) + 1

                if conv.get('was_helpful') is True:
                    helpful_count += 1
                elif conv.get('was_helpful') is False:
                    unhelpful_count += 1

        return {
            'total_scenarios': len(self._conversations),
            'total_conversations': total_conversations,
            'conversations_by_type': type_counts,
            'helpful_count': helpful_count,
            'unhelpful_count': unhelpful_count,
            'unrated_count': total_conversations - helpful_count - unhelpful_count,
        }


# Global instance
_conversation_history: Optional[ConversationHistory] = None


def get_conversation_history() -> ConversationHistory:
    """Get the global conversation history instance."""
    global _conversation_history
    if _conversation_history is None:
        _conversation_history = ConversationHistory()
    return _conversation_history
