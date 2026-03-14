"""WebSocket handler for streaming chat."""

import json
import logging
import math
import uuid
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..main import get_app_state

logger = logging.getLogger(__name__)


def sanitize_for_json(obj: Any) -> Any:
    """Recursively sanitize an object for JSON serialization.

    Converts NaN, Infinity, -Infinity to None (null in JSON).
    """
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    elif isinstance(obj, dict):
        return {k: sanitize_for_json(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [sanitize_for_json(item) for item in obj]
    elif isinstance(obj, tuple):
        return [sanitize_for_json(item) for item in obj]
    else:
        return obj

router = APIRouter()


class ConnectionManager:
    """Manage WebSocket connections."""

    def __init__(self):
        self.active_connections: dict[str, WebSocket] = {}
        self.cancellation_flags: dict[str, bool] = {}

    async def connect(self, websocket: WebSocket, session_id: str):
        """Accept and store a connection."""
        await websocket.accept()
        self.active_connections[session_id] = websocket
        self.cancellation_flags[session_id] = False
        logger.info(f"WebSocket connected: {session_id}")

    def disconnect(self, session_id: str):
        """Remove a connection."""
        self.active_connections.pop(session_id, None)
        self.cancellation_flags.pop(session_id, None)
        logger.info(f"WebSocket disconnected: {session_id}")

    async def send_message(self, session_id: str, message: dict):
        """Send a message to a specific connection."""
        if session_id in self.active_connections:
            # Sanitize message to handle NaN/Infinity values
            sanitized = sanitize_for_json(message)
            await self.active_connections[session_id].send_json(sanitized)

    async def broadcast(self, message: dict):
        """Broadcast a message to all connections."""
        # Sanitize message to handle NaN/Infinity values
        sanitized = sanitize_for_json(message)
        for connection in self.active_connections.values():
            await connection.send_json(sanitized)

    def request_cancellation(self, session_id: str):
        """Request cancellation for a session."""
        self.cancellation_flags[session_id] = True

    def is_cancelled(self, session_id: str) -> bool:
        """Check if a session is cancelled."""
        return self.cancellation_flags.get(session_id, False)

    def reset_cancellation(self, session_id: str):
        """Reset cancellation flag for a session."""
        self.cancellation_flags[session_id] = False


manager = ConnectionManager()


async def send_safe_json(websocket: WebSocket, message: dict):
    """Send JSON message with NaN/Infinity sanitization."""
    sanitized = sanitize_for_json(message)
    await websocket.send_json(sanitized)


@router.websocket("/ws/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    """WebSocket endpoint for streaming chat with the DWSIM agent."""
    await manager.connect(websocket, session_id)
    state = get_app_state()

    try:
        while True:
            # Receive message from client
            data = await websocket.receive_json()
            msg_type = data.get("type")

            if msg_type == "ping":
                # Heartbeat
                await send_safe_json(websocket,{"type": "pong"})

            elif msg_type == "message":
                # Process chat message with agent streaming
                user_message = data.get("content", "")
                file_ids = data.get("file_ids", [])
                api_settings = data.get("api_settings", {})
                simulation_settings = data.get("simulation_settings", {})
                message_id = str(uuid.uuid4())

                # Get execution mode (default to headless)
                execution_mode = simulation_settings.get("execution_mode", "headless")

                # If files were uploaded, augment the message to load them
                if file_ids:
                    file_context = "\n\n[User has uploaded simulation files with IDs: " + ", ".join(file_ids) + "]\n"
                    file_context += "Use the load_simulation_file tool to load these files before making any modifications."
                    user_message = user_message + file_context

                # Send acknowledgment
                await send_safe_json(websocket,{
                    "type": "ack",
                    "message_id": message_id,
                })

                # Get or create LLM provider based on API settings
                llm_provider = None
                if api_settings and api_settings.get("api_key"):
                    provider_name = api_settings.get("provider", "claude")
                    api_key = api_settings.get("api_key", "")
                    model = api_settings.get("model")
                    llm_provider = state.get_or_create_llm_provider(provider_name, api_key, model)

                # Check if we have a valid LLM provider
                if not llm_provider and not state.agent:
                    await send_safe_json(websocket,{
                        "type": "error",
                        "message": "No API key configured. Please add your API key in Settings.",
                    })
                    continue

                # Get the appropriate executor based on mode
                executor = state.get_executor(execution_mode)

                # Create a temporary agent with the provided LLM provider if needed
                from ..core.agent.orchestrator import DWSIMAgent

                if llm_provider or execution_mode == "visible":
                    agent = DWSIMAgent(
                        llm_provider=llm_provider if llm_provider else state.agent.llm if state.agent else None,
                        simulation_executor=executor,
                        rag_retriever=state.rag_retriever,
                        memory=state.memory,
                    )
                else:
                    agent = state.agent

                if not agent:
                    await send_safe_json(websocket,{
                        "type": "error",
                        "message": "Agent not available. Check server configuration.",
                    })
                    continue

                # Reset cancellation flag
                manager.reset_cancellation(session_id)

                try:
                    # Stream response from agent
                    async for event in agent.stream_response(
                        user_message=user_message,
                        session_id=session_id,
                    ):
                        # Check for cancellation
                        if manager.is_cancelled(session_id):
                            await send_safe_json(websocket,{
                                "type": "cancelled",
                            })
                            break

                        # Convert event to websocket message
                        if event.type == "tool_start":
                            await send_safe_json(websocket,{
                                "type": "tool_start",
                                "tool": event.tool,
                                "arguments": event.tool_args,
                            })

                        elif event.type == "tool_result":
                            await send_safe_json(websocket,{
                                "type": "tool_result",
                                "tool": event.tool,
                                "result": event.result,
                            })

                        elif event.type == "content":
                            await send_safe_json(websocket,{
                                "type": "content",
                                "content": event.content,
                            })

                        elif event.type == "complete":
                            await send_safe_json(websocket,{
                                "type": "complete",
                                "simulation_state": event.simulation_state,
                            })

                        elif event.type == "error":
                            await send_safe_json(websocket,{
                                "type": "error",
                                "message": event.content,
                            })

                except Exception as e:
                    logger.exception(f"Agent streaming error: {e}")
                    await send_safe_json(websocket,{
                        "type": "error",
                        "message": str(e),
                    })

            elif msg_type == "cancel":
                # Request cancellation of current operation
                manager.request_cancellation(session_id)
                await send_safe_json(websocket,{
                    "type": "cancelled",
                })

            elif msg_type == "get_state":
                # Get current simulation state
                simulation_state = None
                if state.executor:
                    simulation_state = state.executor.get_state(session_id)

                await send_safe_json(websocket,{
                    "type": "state",
                    "simulation_state": simulation_state,
                })

            else:
                await send_safe_json(websocket,{
                    "type": "error",
                    "message": f"Unknown message type: {msg_type}",
                })

    except WebSocketDisconnect:
        manager.disconnect(session_id)
    except Exception as e:
        logger.exception(f"WebSocket error: {e}")
        manager.disconnect(session_id)
