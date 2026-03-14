"""Session management service."""

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..models.database import Message, Session, SimulationResult

logger = logging.getLogger(__name__)


class SessionService:
    """Service for managing chat sessions and messages."""

    def __init__(self, db_session: AsyncSession):
        """Initialize the service.

        Args:
            db_session: SQLAlchemy async session
        """
        self.db = db_session

    async def create_session(
        self,
        session_id: str | None = None,
        title: str | None = None,
        metadata: dict | None = None,
    ) -> Session:
        """Create a new session.

        Args:
            session_id: Optional session ID (generated if not provided)
            title: Optional session title
            metadata: Optional metadata dict

        Returns:
            Created Session object
        """
        session = Session(
            title=title,
            metadata_=metadata or {},
        )
        if session_id:
            session.id = session_id

        self.db.add(session)
        await self.db.commit()
        await self.db.refresh(session)

        logger.info(f"Created session: {session.id}")
        return session

    async def get_session(self, session_id: str) -> Session | None:
        """Get a session by ID.

        Args:
            session_id: Session ID

        Returns:
            Session object or None
        """
        result = await self.db.execute(
            select(Session)
            .where(Session.id == session_id)
            .options(selectinload(Session.messages))
        )
        return result.scalar_one_or_none()

    async def get_or_create_session(
        self,
        session_id: str,
        title: str | None = None,
    ) -> Session:
        """Get an existing session or create a new one.

        Args:
            session_id: Session ID
            title: Title for new session

        Returns:
            Session object
        """
        session = await self.get_session(session_id)
        if not session:
            session = await self.create_session(session_id=session_id, title=title)
        return session

    async def update_session(
        self,
        session_id: str,
        title: str | None = None,
        metadata: dict | None = None,
    ) -> Session | None:
        """Update a session.

        Args:
            session_id: Session ID
            title: New title
            metadata: New metadata

        Returns:
            Updated Session or None
        """
        session = await self.get_session(session_id)
        if not session:
            return None

        if title is not None:
            session.title = title
        if metadata is not None:
            session.metadata_ = metadata
        session.updated_at = datetime.utcnow()

        await self.db.commit()
        await self.db.refresh(session)
        return session

    async def delete_session(self, session_id: str) -> bool:
        """Delete a session and all related data.

        Args:
            session_id: Session ID

        Returns:
            True if deleted
        """
        session = await self.get_session(session_id)
        if not session:
            return False

        await self.db.delete(session)
        await self.db.commit()

        logger.info(f"Deleted session: {session_id}")
        return True

    async def list_sessions(
        self,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Session]:
        """List all sessions.

        Args:
            limit: Maximum number of sessions
            offset: Offset for pagination

        Returns:
            List of Session objects
        """
        result = await self.db.execute(
            select(Session)
            .order_by(Session.updated_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    async def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        tool_calls: list[dict] | None = None,
        tool_call_id: str | None = None,
        metadata: dict | None = None,
    ) -> Message:
        """Add a message to a session.

        Args:
            session_id: Session ID
            role: Message role (user, assistant, system, tool)
            content: Message content
            tool_calls: Tool calls for assistant messages
            tool_call_id: Tool call ID for tool responses
            metadata: Optional metadata

        Returns:
            Created Message object
        """
        # Ensure session exists
        await self.get_or_create_session(session_id)

        message = Message(
            session_id=session_id,
            role=role,
            content=content,
            tool_calls=tool_calls,
            tool_call_id=tool_call_id,
            metadata_=metadata or {},
        )

        self.db.add(message)
        await self.db.commit()
        await self.db.refresh(message)

        return message

    async def get_messages(
        self,
        session_id: str,
        limit: int | None = None,
    ) -> list[Message]:
        """Get messages for a session.

        Args:
            session_id: Session ID
            limit: Maximum number of messages

        Returns:
            List of Message objects
        """
        query = (
            select(Message)
            .where(Message.session_id == session_id)
            .order_by(Message.created_at.asc())
        )

        if limit:
            query = query.limit(limit)

        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def get_recent_messages(
        self,
        session_id: str,
        count: int = 50,
    ) -> list[Message]:
        """Get the most recent messages for a session.

        Args:
            session_id: Session ID
            count: Number of recent messages

        Returns:
            List of Message objects (oldest to newest)
        """
        # Get recent messages in reverse order, then reverse again
        result = await self.db.execute(
            select(Message)
            .where(Message.session_id == session_id)
            .order_by(Message.created_at.desc())
            .limit(count)
        )
        messages = list(result.scalars().all())
        messages.reverse()  # Return in chronological order
        return messages

    async def clear_messages(self, session_id: str) -> int:
        """Clear all messages for a session.

        Args:
            session_id: Session ID

        Returns:
            Number of messages deleted
        """
        result = await self.db.execute(
            delete(Message).where(Message.session_id == session_id)
        )
        await self.db.commit()
        return result.rowcount

    async def save_simulation_result(
        self,
        session_id: str,
        name: str | None,
        compounds: list[str],
        property_package: str,
        streams: dict | None = None,
        unit_operations: dict | None = None,
        results: dict | None = None,
        converged: bool = False,
        file_id: str | None = None,
    ) -> SimulationResult:
        """Save a simulation result.

        Args:
            session_id: Session ID
            name: Simulation name
            compounds: List of compound names
            property_package: Property package used
            streams: Stream data
            unit_operations: Unit operation data
            results: Solved results
            converged: Whether simulation converged
            file_id: Optional exported file ID

        Returns:
            Created SimulationResult object
        """
        result = SimulationResult(
            session_id=session_id,
            name=name,
            compounds=compounds,
            property_package=property_package,
            streams=streams,
            unit_operations=unit_operations,
            results=results,
            converged=1 if converged else 0,
            file_id=file_id,
        )

        self.db.add(result)
        await self.db.commit()
        await self.db.refresh(result)

        return result

    async def get_simulation_results(
        self,
        session_id: str,
    ) -> list[SimulationResult]:
        """Get simulation results for a session.

        Args:
            session_id: Session ID

        Returns:
            List of SimulationResult objects
        """
        result = await self.db.execute(
            select(SimulationResult)
            .where(SimulationResult.session_id == session_id)
            .order_by(SimulationResult.created_at.desc())
        )
        return list(result.scalars().all())
