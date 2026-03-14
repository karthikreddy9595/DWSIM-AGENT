"""Anthropic Claude LLM provider."""

import json
from typing import AsyncIterator

import anthropic

from .base import (
    BaseLLMProvider,
    LLMResponse,
    Message,
    StreamChunk,
    ToolCall,
    ToolDefinition,
)


class ClaudeProvider(BaseLLMProvider):
    """Anthropic Claude LLM provider."""

    # Default configuration
    DEFAULT_MODEL = "claude-sonnet-4-20250514"
    DEFAULT_MAX_TOKENS = 4096

    def __init__(self, config: dict):
        # Set defaults before calling parent
        if not config.get("model"):
            config["model"] = self.DEFAULT_MODEL
        if not config.get("max_tokens"):
            config["max_tokens"] = self.DEFAULT_MAX_TOKENS

        super().__init__(config)
        self.client = anthropic.AsyncAnthropic(api_key=config.get("api_key", ""))

    async def generate(
        self,
        messages: list[Message],
        tools: list[ToolDefinition] | None = None,
        tool_choice: str | dict | None = None,
    ) -> LLMResponse:
        """Generate a response from Claude."""
        # Convert messages to Claude format
        claude_messages = self._convert_messages(messages)

        # Build request kwargs
        kwargs: dict = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "messages": claude_messages,
        }

        # Extract system message
        system_msg = next((m for m in messages if m.role == "system"), None)
        if system_msg:
            kwargs["system"] = system_msg.content

        # Add tools if provided
        if tools:
            kwargs["tools"] = self._convert_tools(tools)
            if tool_choice:
                kwargs["tool_choice"] = self._convert_tool_choice(tool_choice)

        # Make API call
        response = await self.client.messages.create(**kwargs)

        return self._parse_response(response)

    async def stream(
        self,
        messages: list[Message],
        tools: list[ToolDefinition] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        """Stream a response from Claude."""
        claude_messages = self._convert_messages(messages)

        kwargs: dict = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "messages": claude_messages,
        }

        system_msg = next((m for m in messages if m.role == "system"), None)
        if system_msg:
            kwargs["system"] = system_msg.content

        if tools:
            kwargs["tools"] = self._convert_tools(tools)

        async with self.client.messages.stream(**kwargs) as stream:
            async for text in stream.text_stream:
                yield StreamChunk(type="content", content=text)

        yield StreamChunk(type="done")

    @property
    def supports_tool_calling(self) -> bool:
        return True

    @property
    def supports_streaming(self) -> bool:
        return True

    def _convert_messages(self, messages: list[Message]) -> list[dict]:
        """Convert internal messages to Claude API format."""
        claude_messages = []

        for msg in messages:
            if msg.role == "system":
                # System messages are handled separately
                continue

            if msg.role == "tool":
                # Tool results in Claude format
                claude_messages.append({
                    "role": "user",
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": msg.tool_call_id,
                            "content": msg.content,
                        }
                    ],
                })
            elif msg.role == "assistant" and msg.tool_calls:
                # Assistant message with tool calls
                content = []
                if msg.content:
                    content.append({"type": "text", "text": msg.content})
                for tc in msg.tool_calls:
                    content.append({
                        "type": "tool_use",
                        "id": tc["id"],
                        "name": tc["name"],
                        "input": tc["arguments"],
                    })
                claude_messages.append({"role": "assistant", "content": content})
            else:
                claude_messages.append({
                    "role": msg.role,
                    "content": msg.content,
                })

        return claude_messages

    def _convert_tools(self, tools: list[ToolDefinition]) -> list[dict]:
        """Convert tool definitions to Claude format."""
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "input_schema": tool.parameters,
            }
            for tool in tools
        ]

    def _convert_tool_choice(self, tool_choice: str | dict) -> dict:
        """Convert tool choice to Claude format."""
        if isinstance(tool_choice, str):
            if tool_choice == "auto":
                return {"type": "auto"}
            elif tool_choice == "none":
                return {"type": "none"}
            else:
                return {"type": "tool", "name": tool_choice}
        return tool_choice

    def _parse_response(self, response) -> LLMResponse:
        """Parse Claude API response to internal format."""
        content = None
        tool_calls = []

        for block in response.content:
            if block.type == "text":
                content = block.text
            elif block.type == "tool_use":
                tool_calls.append(
                    ToolCall(
                        id=block.id,
                        name=block.name,
                        arguments=block.input,
                    )
                )

        return LLMResponse(
            content=content,
            tool_calls=tool_calls if tool_calls else None,
            finish_reason=response.stop_reason or "stop",
            usage={
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
            },
        )
