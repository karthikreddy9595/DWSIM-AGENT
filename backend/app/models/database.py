"""SQLAlchemy database models."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String, Text, create_engine
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import DeclarativeBase, relationship, sessionmaker


class Base(DeclarativeBase):
    """Base class for all models."""
    pass


class Session(Base):
    """Chat session model."""
    __tablename__ = "sessions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    title = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    metadata_ = Column("metadata", JSON, default=dict)

    # Relationships
    messages = relationship("Message", back_populates="session", cascade="all, delete-orphan")
    simulation_results = relationship("SimulationResult", back_populates="session", cascade="all, delete-orphan")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "message_count": len(self.messages) if self.messages else 0,
        }


class Message(Base):
    """Chat message model."""
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(36), ForeignKey("sessions.id"), nullable=False)
    role = Column(String(50), nullable=False)  # user, assistant, system, tool
    content = Column(Text, nullable=False)
    tool_calls = Column(JSON, nullable=True)  # For assistant messages with tool calls
    tool_call_id = Column(String(100), nullable=True)  # For tool response messages
    created_at = Column(DateTime, default=datetime.utcnow)
    metadata_ = Column("metadata", JSON, default=dict)

    # Relationships
    session = relationship("Session", back_populates="messages")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "role": self.role,
            "content": self.content,
            "tool_calls": self.tool_calls,
            "tool_call_id": self.tool_call_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class UploadedFile(Base):
    """Uploaded file metadata model."""
    __tablename__ = "uploaded_files"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id = Column(String(36), ForeignKey("sessions.id"), nullable=True)
    filename = Column(String(255), nullable=False)
    original_filename = Column(String(255), nullable=False)
    file_type = Column(String(50), nullable=False)  # dwxmz, dwxml, dwsim
    file_size = Column(Integer, nullable=False)  # Size in bytes
    file_path = Column(String(500), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    metadata_ = Column("metadata", JSON, default=dict)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "filename": self.filename,
            "original_filename": self.original_filename,
            "file_type": self.file_type,
            "file_size": self.file_size,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class SimulationResult(Base):
    """Saved simulation result model."""
    __tablename__ = "simulation_results"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(36), ForeignKey("sessions.id"), nullable=False)
    name = Column(String(255), nullable=True)
    compounds = Column(JSON, nullable=False)  # List of compound names
    property_package = Column(String(100), nullable=False)
    streams = Column(JSON, nullable=True)  # Stream data
    unit_operations = Column(JSON, nullable=True)  # Unit op data
    results = Column(JSON, nullable=True)  # Solved results
    converged = Column(Integer, default=0)  # Boolean as int
    created_at = Column(DateTime, default=datetime.utcnow)
    file_id = Column(String(36), nullable=True)  # Reference to exported file

    # Relationships
    session = relationship("Session", back_populates="simulation_results")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "name": self.name,
            "compounds": self.compounds,
            "property_package": self.property_package,
            "streams": self.streams,
            "unit_operations": self.unit_operations,
            "converged": bool(self.converged),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "file_id": self.file_id,
        }


class SensitivityResult(Base):
    """Sensitivity analysis result model."""
    __tablename__ = "sensitivity_results"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(36), ForeignKey("sessions.id"), nullable=False)
    variable = Column(JSON, nullable=False)  # Input variable spec
    outputs = Column(JSON, nullable=False)  # Output specs
    data = Column(JSON, nullable=False)  # Result data points
    created_at = Column(DateTime, default=datetime.utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "variable": self.variable,
            "outputs": self.outputs,
            "data": self.data,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


# Database engine and session factory
_async_engine = None
_async_session_factory = None


async def init_database(database_url: str = "sqlite+aiosqlite:///./data/dwsim_agent.db"):
    """Initialize the database connection.

    Args:
        database_url: SQLAlchemy database URL
    """
    global _async_engine, _async_session_factory

    _async_engine = create_async_engine(
        database_url,
        echo=False,
        future=True,
    )

    _async_session_factory = sessionmaker(
        bind=_async_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    # Create tables
    async with _async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_session() -> AsyncSession:
    """Get an async database session.

    Returns:
        AsyncSession instance
    """
    if _async_session_factory is None:
        raise RuntimeError("Database not initialized. Call init_database() first.")

    async with _async_session_factory() as session:
        yield session


async def close_database():
    """Close the database connection."""
    global _async_engine

    if _async_engine:
        await _async_engine.dispose()
        _async_engine = None
