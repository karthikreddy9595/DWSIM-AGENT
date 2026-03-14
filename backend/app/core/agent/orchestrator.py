"""Main agent orchestrator for DWSIM simulation."""

import json
import logging
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

from ..llm.base import BaseLLMProvider, Message, ToolDefinition
from ..rag.retriever import RAGRetriever
from ..simulation.executor import SimulationExecutor
from .memory import ConversationMemory
from .prompts import SYSTEM_PROMPT
from .tools import SimulationTools

logger = logging.getLogger(__name__)


@dataclass
class AgentResponse:
    """Response from the agent."""
    content: str
    tool_results: list[dict] | None = None
    simulation_state: dict | None = None
    visualizations: list[dict] | None = None
    error: str | None = None


@dataclass
class StreamEvent:
    """Event during streaming response."""
    type: str  # "content", "tool_start", "tool_result", "error", "complete"
    content: str | None = None
    tool: str | None = None
    tool_args: dict | None = None
    result: dict | None = None
    simulation_state: dict | None = None


class DWSIMAgent:
    """Main agent orchestrator for DWSIM simulation interactions."""

    def __init__(
        self,
        llm_provider: BaseLLMProvider,
        simulation_executor: SimulationExecutor,
        rag_retriever: RAGRetriever | None = None,
        memory: ConversationMemory | None = None,
        max_iterations: int = 10,
    ):
        """Initialize the agent.

        Args:
            llm_provider: LLM provider for generating responses
            simulation_executor: Executor for DWSIM operations
            rag_retriever: Optional RAG retriever for knowledge queries
            memory: Optional conversation memory manager
            max_iterations: Maximum tool execution iterations
        """
        self.llm = llm_provider
        self.executor = simulation_executor
        self.rag = rag_retriever
        self.memory = memory or ConversationMemory()
        self.max_iterations = max_iterations
        self.tools = SimulationTools.get_all_tools()

    async def process_message(
        self,
        user_message: str,
        session_id: str,
    ) -> AgentResponse:
        """Process a user message and return agent response.

        Args:
            user_message: The user's message
            session_id: Session identifier for conversation history

        Returns:
            AgentResponse with content and optional tool results
        """
        # Add user message to memory
        self.memory.add_message(
            session_id,
            Message(role="user", content=user_message),
        )

        # Build messages for LLM
        messages = self._build_messages(session_id)

        # Run agent loop
        tool_results = []
        response_content = None

        try:
            for iteration in range(self.max_iterations):
                logger.debug(f"Agent iteration {iteration + 1}")

                response = await self.llm.generate(
                    messages=messages,
                    tools=self.tools,
                    tool_choice="auto",
                )

                if response.tool_calls:
                    # Execute each tool call
                    for tool_call in response.tool_calls:
                        logger.info(f"Executing tool: {tool_call.name}")

                        result = await self._execute_tool(
                            tool_call.name,
                            tool_call.arguments,
                            session_id,
                        )

                        tool_results.append({
                            "tool": tool_call.name,
                            "arguments": tool_call.arguments,
                            "result": result,
                        })

                        # Add tool result to messages for next iteration
                        messages.append(Message(
                            role="assistant",
                            content=response.content or "",
                            tool_calls=[{
                                "id": tool_call.id,
                                "name": tool_call.name,
                                "arguments": tool_call.arguments,
                            }],
                        ))
                        messages.append(Message(
                            role="tool",
                            content=json.dumps(result),
                            tool_call_id=tool_call.id,
                        ))
                else:
                    # No tool calls, we have the final response
                    response_content = response.content
                    break

            # Store assistant response in memory
            if response_content:
                self.memory.add_message(
                    session_id,
                    Message(role="assistant", content=response_content),
                )

            return AgentResponse(
                content=response_content or "I completed the requested actions.",
                tool_results=tool_results if tool_results else None,
                simulation_state=self.executor.get_state(session_id),
                visualizations=self._extract_visualizations(tool_results),
            )

        except Exception as e:
            logger.exception(f"Agent error: {e}")
            return AgentResponse(
                content="",
                error=str(e),
            )

    async def stream_response(
        self,
        user_message: str,
        session_id: str,
    ) -> AsyncIterator[StreamEvent]:
        """Stream agent response with tool execution updates.

        Args:
            user_message: The user's message
            session_id: Session identifier

        Yields:
            StreamEvent objects for each update
        """
        # Add user message to memory
        self.memory.add_message(
            session_id,
            Message(role="user", content=user_message),
        )

        messages = self._build_messages(session_id)

        try:
            for iteration in range(self.max_iterations):
                response = await self.llm.generate(
                    messages=messages,
                    tools=self.tools,
                    tool_choice="auto",
                )

                if response.tool_calls:
                    for tool_call in response.tool_calls:
                        # Yield tool start event
                        yield StreamEvent(
                            type="tool_start",
                            tool=tool_call.name,
                            tool_args=tool_call.arguments,
                        )

                        # Execute tool
                        result = await self._execute_tool(
                            tool_call.name,
                            tool_call.arguments,
                            session_id,
                        )

                        # Yield tool result event
                        yield StreamEvent(
                            type="tool_result",
                            tool=tool_call.name,
                            result=result,
                        )

                        # Update messages
                        messages.append(Message(
                            role="assistant",
                            content=response.content or "",
                            tool_calls=[{
                                "id": tool_call.id,
                                "name": tool_call.name,
                                "arguments": tool_call.arguments,
                            }],
                        ))
                        messages.append(Message(
                            role="tool",
                            content=json.dumps(result),
                            tool_call_id=tool_call.id,
                        ))
                else:
                    # No tool calls - we have the final response
                    # Use the content from the generate() call directly
                    final_content = response.content or ""

                    if final_content:
                        # Yield the content as a single event
                        yield StreamEvent(
                            type="content",
                            content=final_content,
                        )

                        # Store assistant response in memory
                        self.memory.add_message(
                            session_id,
                            Message(role="assistant", content=final_content),
                        )
                    break

            # Yield completion event
            yield StreamEvent(
                type="complete",
                simulation_state=self.executor.get_state(session_id),
            )

        except Exception as e:
            logger.exception(f"Streaming error: {e}")
            yield StreamEvent(
                type="error",
                content=str(e),
            )

    async def _execute_tool(
        self,
        tool_name: str,
        arguments: dict,
        session_id: str,
    ) -> dict:
        """Execute a tool and return the result.

        Args:
            tool_name: Name of the tool to execute
            arguments: Tool arguments
            session_id: Session identifier

        Returns:
            Tool execution result dict
        """
        tool_handlers = {
            "calculate_properties": self._handle_calculate_properties,
            "create_simulation": self._handle_create_simulation,
            "create_material_stream": self._handle_create_stream,
            "add_unit_operation": self._handle_add_unit_op,
            "connect_streams": self._handle_connect_streams,
            "solve_simulation": self._handle_solve,
            "get_stream_properties": self._handle_get_stream,
            "modify_stream": self._handle_modify_stream,
            "run_sensitivity_analysis": self._handle_sensitivity,
            "search_compounds": self._handle_search_compounds,
            "query_knowledge_base": self._handle_rag_query,
            "load_simulation_file": self._handle_load_file,
            "save_simulation": self._handle_save_simulation,
            "close_simulation": self._handle_close_simulation,
        }

        handler = tool_handlers.get(tool_name)
        if not handler:
            return {"success": False, "error": f"Unknown tool: {tool_name}"}

        try:
            return await handler(arguments, session_id)
        except Exception as e:
            logger.exception(f"Tool execution error: {e}")
            return {"success": False, "error": str(e)}

    async def _handle_calculate_properties(self, args: dict, session_id: str) -> dict:
        """Handle calculate_properties tool - simplified property calculation."""
        # Validate required fields
        required = ["compounds", "temperature", "pressure", "composition", "property_package"]
        missing = [f for f in required if f not in args or args[f] is None]
        if missing:
            return {
                "success": False,
                "error": f"Missing required fields: {', '.join(missing)}. "
                         f"Example: compounds=['Benzene'], temperature=373.15, pressure=200000, "
                         f"composition={{'Benzene': 1.0}}, property_package='Peng-Robinson'",
            }

        try:
            # Step 1: Create simulation
            sim_result = await self.executor.create_simulation(
                session_id=session_id,
                compounds=args["compounds"],
                property_package=args["property_package"],
                name="PropertyCalc",
            )
            if not sim_result.get("success"):
                return sim_result

            # Step 2: Create stream with specified conditions
            stream_result = await self.executor.create_stream(
                session_id=session_id,
                name="S1",
                temperature=args["temperature"],
                pressure=args["pressure"],
                molar_flow=100.0,  # Default flow rate
                composition=args["composition"],
            )
            if not stream_result.get("success"):
                return stream_result

            # Step 3: Get stream properties
            props_result = await self.executor.get_stream_properties(
                session_id=session_id,
                stream_name="S1",
            )

            if props_result.get("success"):
                props_result["compounds"] = args["compounds"]
                props_result["conditions"] = {
                    "temperature_K": args["temperature"],
                    "pressure_Pa": args["pressure"],
                    "composition": args["composition"],
                    "property_package": args["property_package"],
                }

            return props_result

        except Exception as e:
            logger.exception(f"calculate_properties error: {e}")
            return {"success": False, "error": str(e)}

    async def _handle_create_simulation(self, args: dict, session_id: str) -> dict:
        """Handle create_simulation tool."""
        return await self.executor.create_simulation(
            session_id=session_id,
            compounds=args["compounds"],
            property_package=args["property_package"],
            name=args.get("name"),
        )

    async def _handle_create_stream(self, args: dict, session_id: str) -> dict:
        """Handle create_material_stream tool."""
        # Validate required fields
        required_fields = ["name", "temperature", "pressure", "molar_flow", "composition"]
        missing = [f for f in required_fields if f not in args]
        if missing:
            return {
                "success": False,
                "error": f"Missing required fields: {', '.join(missing)}. "
                         f"Please provide all required parameters including composition as a dict "
                         f"like {{'Water': 0.5, 'Ethanol': 0.5}}.",
            }

        return await self.executor.create_stream(
            session_id=session_id,
            name=args["name"],
            temperature=args["temperature"],
            pressure=args["pressure"],
            molar_flow=args["molar_flow"],
            composition=args["composition"],
        )

    async def _handle_add_unit_op(self, args: dict, session_id: str) -> dict:
        """Handle add_unit_operation tool."""
        return await self.executor.add_unit_operation(
            session_id=session_id,
            unit_type=args["unit_type"],
            name=args["name"],
            specifications=args.get("specifications", {}),
            inlet_stream=args.get("inlet_stream"),
            outlet_stream=args.get("outlet_stream"),
        )

    async def _handle_connect_streams(self, args: dict, session_id: str) -> dict:
        """Handle connect_streams tool."""
        return await self.executor.connect_streams(
            session_id=session_id,
            unit_name=args["unit_name"],
            inlet_streams=args.get("inlet_streams", []),
            outlet_streams=args.get("outlet_streams", []),
        )

    async def _handle_solve(self, args: dict, session_id: str) -> dict:
        """Handle solve_simulation tool."""
        return await self.executor.solve(
            session_id=session_id,
            timeout=args.get("timeout", 120),
        )

    async def _handle_get_stream(self, args: dict, session_id: str) -> dict:
        """Handle get_stream_properties tool."""
        return await self.executor.get_stream_properties(
            session_id=session_id,
            stream_name=args["stream_name"],
        )

    async def _handle_modify_stream(self, args: dict, session_id: str) -> dict:
        """Handle modify_stream tool."""
        return await self.executor.modify_stream(
            session_id=session_id,
            stream_name=args["stream_name"],
            temperature=args.get("temperature"),
            pressure=args.get("pressure"),
            molar_flow=args.get("molar_flow"),
            composition=args.get("composition"),
        )

    async def _handle_sensitivity(self, args: dict, session_id: str) -> dict:
        """Handle run_sensitivity_analysis tool."""
        return await self.executor.run_sensitivity(
            session_id=session_id,
            variable=args["variable"],
            outputs=args["outputs"],
        )

    async def _handle_search_compounds(self, args: dict, session_id: str) -> dict:
        """Handle search_compounds tool."""
        return await self.executor.search_compounds(
            query=args["query"],
            limit=args.get("limit", 20),
        )

    async def _handle_rag_query(self, args: dict, session_id: str) -> dict:
        """Handle query_knowledge_base tool."""
        if not self.rag:
            return {
                "success": False,
                "error": "Knowledge base not configured",
            }

        results = await self.rag.retrieve(
            query=args["query"],
            filter_type=args.get("filter_type", "all"),
            top_k=args.get("top_k", 5),
        )

        return {
            "success": True,
            "results": [
                {
                    "content": r.content,
                    "source": r.source,
                    "score": r.score,
                }
                for r in results
            ],
        }

    async def _handle_load_file(self, args: dict, session_id: str) -> dict:
        """Handle load_simulation_file tool."""
        return await self.executor.load_file(
            session_id=session_id,
            file_id=args["file_id"],
        )

    async def _handle_save_simulation(self, args: dict, session_id: str) -> dict:
        """Handle save_simulation tool."""
        return await self.executor.save_simulation(
            session_id=session_id,
            filename=args["filename"],
            format=args.get("format", "dwxmz"),
        )

    async def _handle_close_simulation(self, args: dict, session_id: str) -> dict:
        """Handle close_simulation tool."""
        # Check if executor has close_simulation method (GUI executor)
        if hasattr(self.executor, 'close_simulation'):
            return await self.executor.close_simulation(session_id)
        else:
            # For headless executor, just clear the session
            self.executor.clear_session(session_id)
            return {"success": True, "message": "Session cleared"}

    def _build_messages(self, session_id: str) -> list[Message]:
        """Build message list with system prompt and history."""
        messages = [Message(role="system", content=SYSTEM_PROMPT)]
        messages.extend(self.memory.get_history(session_id))
        return messages

    def _extract_visualizations(self, tool_results: list[dict]) -> list[dict] | None:
        """Extract visualization data from tool results."""
        visualizations = []

        for result in tool_results:
            tool = result.get("tool")
            data = result.get("result", {})

            if tool == "run_sensitivity_analysis" and data.get("success"):
                visualizations.append({
                    "type": "sensitivity_plot",
                    "data": data,
                })
            elif tool == "solve_simulation" and data.get("success"):
                if "streams" in data:
                    visualizations.append({
                        "type": "stream_table",
                        "data": data["streams"],
                    })

        return visualizations if visualizations else None
