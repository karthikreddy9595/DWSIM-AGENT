"""Conversation memory management."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from ..llm.base import Message


@dataclass
class ConversationTurn:
    """A single turn in the conversation."""
    message: Message
    timestamp: datetime = field(default_factory=datetime.utcnow)
    metadata: dict = field(default_factory=dict)


class ConversationMemory:
    """Manage conversation history for multiple sessions."""

    def __init__(self, max_messages: int = 50):
        """Initialize memory manager.

        Args:
            max_messages: Maximum messages to keep per session
        """
        self.max_messages = max_messages
        self._sessions: dict[str, list[ConversationTurn]] = defaultdict(list)

    def add_message(
        self,
        session_id: str,
        message: Message,
        metadata: dict | None = None,
    ) -> None:
        """Add a message to a session's history.

        Args:
            session_id: Session identifier
            message: Message to add
            metadata: Optional metadata for the message
        """
        turn = ConversationTurn(
            message=message,
            metadata=metadata or {},
        )
        self._sessions[session_id].append(turn)

        # Trim to max messages (keep system message + recent messages)
        history = self._sessions[session_id]
        if len(history) > self.max_messages:
            # Keep first message if it's a system message, plus recent messages
            if history[0].message.role == "system":
                self._sessions[session_id] = [history[0]] + history[-(self.max_messages - 1):]
            else:
                self._sessions[session_id] = history[-self.max_messages:]

    def get_history(self, session_id: str) -> list[Message]:
        """Get message history for a session.

        Args:
            session_id: Session identifier

        Returns:
            List of messages in chronological order
        """
        return [turn.message for turn in self._sessions[session_id]]

    def get_turns(self, session_id: str) -> list[ConversationTurn]:
        """Get full conversation turns with metadata.

        Args:
            session_id: Session identifier

        Returns:
            List of conversation turns
        """
        return self._sessions[session_id].copy()

    def clear_session(self, session_id: str) -> None:
        """Clear history for a session.

        Args:
            session_id: Session identifier
        """
        self._sessions.pop(session_id, None)

    def session_exists(self, session_id: str) -> bool:
        """Check if a session exists.

        Args:
            session_id: Session identifier

        Returns:
            True if session has history
        """
        return session_id in self._sessions and len(self._sessions[session_id]) > 0

    def get_session_summary(self, session_id: str) -> dict:
        """Get summary information about a session.

        Args:
            session_id: Session identifier

        Returns:
            Dict with session info
        """
        history = self._sessions.get(session_id, [])

        if not history:
            return {
                "session_id": session_id,
                "message_count": 0,
                "exists": False,
            }

        return {
            "session_id": session_id,
            "message_count": len(history),
            "exists": True,
            "first_message": history[0].timestamp.isoformat() if history else None,
            "last_message": history[-1].timestamp.isoformat() if history else None,
        }

    def list_sessions(self) -> list[str]:
        """List all session IDs.

        Returns:
            List of session IDs
        """
        return list(self._sessions.keys())

    def export_session(self, session_id: str) -> list[dict]:
        """Export session history as serializable dicts.

        Args:
            session_id: Session identifier

        Returns:
            List of message dicts
        """
        return [
            {
                "role": turn.message.role,
                "content": turn.message.content,
                "tool_calls": turn.message.tool_calls,
                "tool_call_id": turn.message.tool_call_id,
                "timestamp": turn.timestamp.isoformat(),
                "metadata": turn.metadata,
            }
            for turn in self._sessions.get(session_id, [])
        ]

    def import_session(
        self,
        session_id: str,
        messages: list[dict],
    ) -> None:
        """Import session history from dicts.

        Args:
            session_id: Session identifier
            messages: List of message dicts
        """
        self._sessions[session_id] = []
        for msg_dict in messages:
            message = Message(
                role=msg_dict["role"],
                content=msg_dict["content"],
                tool_calls=msg_dict.get("tool_calls"),
                tool_call_id=msg_dict.get("tool_call_id"),
            )
            turn = ConversationTurn(
                message=message,
                timestamp=datetime.fromisoformat(msg_dict.get("timestamp", datetime.utcnow().isoformat())),
                metadata=msg_dict.get("metadata", {}),
            )
            self._sessions[session_id].append(turn)
