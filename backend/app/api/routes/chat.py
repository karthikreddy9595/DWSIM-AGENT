"""Chat/conversation endpoints."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ...main import get_app_state, AppState

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatRequest(BaseModel):
    """Request model for chat endpoint."""
    message: str
    session_id: str | None = None


class ChatResponse(BaseModel):
    """Response model for chat endpoint."""
    session_id: str
    response: str
    tool_results: list[dict] | None = None
    simulation_state: dict | None = None
    visualizations: list[dict] | None = None
    error: str | None = None


class SessionInfo(BaseModel):
    """Session information model."""
    id: str
    title: str | None = None
    created_at: str
    message_count: int


class MessageInfo(BaseModel):
    """Message information model."""
    role: str
    content: str
    timestamp: str


class SessionDetail(BaseModel):
    """Detailed session information with messages."""
    id: str
    title: str | None = None
    messages: list[MessageInfo]
    simulation_state: dict | None = None


@router.post("/", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """Send a message and get a response from the DWSIM agent."""
    state = get_app_state()

    if not state.agent:
        raise HTTPException(
            status_code=503,
            detail="Agent not available. Check server configuration.",
        )

    session_id = request.session_id or str(uuid.uuid4())

    try:
        # Process message with the agent
        response = await state.agent.process_message(
            user_message=request.message,
            session_id=session_id,
        )

        return ChatResponse(
            session_id=session_id,
            response=response.content,
            tool_results=response.tool_results,
            simulation_state=response.simulation_state,
            visualizations=response.visualizations,
            error=response.error,
        )
    except Exception as e:
        return ChatResponse(
            session_id=session_id,
            response="",
            error=str(e),
        )


@router.get("/sessions", response_model=list[SessionInfo])
async def list_sessions():
    """List all chat sessions."""
    state = get_app_state()

    if not state.memory:
        return []

    sessions = []
    for session_id in state.memory.list_sessions():
        summary = state.memory.get_session_summary(session_id)
        if summary and summary.get("exists"):
            sessions.append(SessionInfo(
                id=session_id,
                title=summary.get("title"),
                created_at=summary.get("first_message", ""),
                message_count=summary.get("message_count", 0),
            ))

    return sessions


@router.get("/sessions/{session_id}", response_model=SessionDetail)
async def get_session(session_id: str):
    """Get session details and message history."""
    state = get_app_state()

    if not state.memory or not state.memory.session_exists(session_id):
        raise HTTPException(status_code=404, detail="Session not found")

    history = state.memory.get_history(session_id)
    messages = []

    for msg in history:
        messages.append(MessageInfo(
            role=msg.role,
            content=msg.content,
            timestamp=getattr(msg, 'timestamp', ''),
        ))

    # Get simulation state if available
    simulation_state = None
    if state.executor:
        simulation_state = state.executor.get_state(session_id)

    return SessionDetail(
        id=session_id,
        messages=messages,
        simulation_state=simulation_state,
    )


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    """Delete a session and its history."""
    state = get_app_state()

    # Clear conversation history
    if state.memory:
        state.memory.clear_session(session_id)

    # Clear simulation state
    if state.executor:
        state.executor.clear_session(session_id)

    return {"status": "deleted", "session_id": session_id}
