"""Ollama LLM provider for local models."""

import json
from typing import AsyncIterator

import ollama

from .base import (
    BaseLLMProvider,
    LLMResponse,
    Message,
    StreamChunk,
    ToolCall,
    ToolDefinition,
)


class OllamaProvider(BaseLLMProvider):
    """Ollama provider for local LLM models."""

    def __init__(self, config: dict):
        super().__init__(config)
        self.client = ollama.AsyncClient(
            host=config.get("base_url", "http://localhost:11434")
        )

    async def generate(
        self,
        messages: list[Message],
        tools: list[ToolDefinition] | None = None,
        tool_choice: str | dict | None = None,
    ) -> LLMResponse:
        """Generate a response from Ollama."""
        ollama_messages = self._convert_messages(messages)

        kwargs: dict = {
            "model": self.model,
            "messages": ollama_messages,
            "options": {
                "temperature": self.temperature,
                "num_predict": self.max_tokens,
            },
        }

        # Ollama supports tools in newer versions
        if tools:
            kwargs["tools"] = self._convert_tools(tools)

        response = await self.client.chat(**kwargs)

        return self._parse_response(response)

    async def stream(
        self,
        messages: list[Message],
        tools: list[ToolDefinition] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        """Stream a response from Ollama."""
        ollama_messages = self._convert_messages(messages)

        kwargs: dict = {
            "model": self.model,
            "messages": ollama_messages,
            "stream": True,
            "options": {
                "temperature": self.temperature,
                "num_predict": self.max_tokens,
            },
        }

        async for chunk in await self.client.chat(**kwargs):
            if chunk.get("message", {}).get("content"):
                yield StreamChunk(
                    type="content",
                    content=chunk["message"]["content"],
                )

        yield StreamChunk(type="done")

    @property
    def supports_tool_calling(self) -> bool:
        # Tool calling support depends on Ollama version and model
        return True

    @property
    def supports_streaming(self) -> bool:
        return True

    def _convert_messages(self, messages: list[Message]) -> list[dict]:
        """Convert internal messages to Ollama format."""
        ollama_messages = []

        for msg in messages:
            if msg.role == "tool":
                # Ollama tool response format
                ollama_messages.append({
                    "role": "tool",
                    "content": msg.content,
                })
            elif msg.role == "assistant" and msg.tool_calls:
                ollama_messages.append({
                    "role": "assistant",
                    "content": msg.content or "",
                    "tool_calls": [
                        {
                            "function": {
                                "name": tc["name"],
                                "arguments": tc["arguments"],
                            }
                        }
                        for tc in msg.tool_calls
                    ],
                })
            else:
                ollama_messages.append({
                    "role": msg.role,
                    "content": msg.content,
                })

        return ollama_messages

    def _convert_tools(self, tools: list[ToolDefinition]) -> list[dict]:
        """Convert tool definitions to Ollama format."""
        return [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.parameters,
                },
            }
            for tool in tools
        ]

    def _parse_response(self, response: dict) -> LLMResponse:
        """Parse Ollama response to internal format."""
        message = response.get("message", {})

        tool_calls = None
        if message.get("tool_calls"):
            tool_calls = [
                ToolCall(
                    id=f"call_{i}",
                    name=tc["function"]["name"],
                    arguments=tc["function"].get("arguments", {}),
                )
                for i, tc in enumerate(message["tool_calls"])
            ]

        return LLMResponse(
            content=message.get("content"),
            tool_calls=tool_calls,
            finish_reason="stop",
            usage={
                "input_tokens": response.get("prompt_eval_count", 0),
                "output_tokens": response.get("eval_count", 0),
            },
        )
