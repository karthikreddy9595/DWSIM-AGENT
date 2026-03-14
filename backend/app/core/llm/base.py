"""Abstract base class for LLM providers."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, AsyncIterator


@dataclass
class Message:
    """A chat message."""
    role: str  # "system", "user", "assistant", "tool"
    content: str
    tool_calls: list[dict] | None = None
    tool_call_id: str | None = None
    name: str | None = None


@dataclass
class ToolDefinition:
    """Definition of a tool/function for the LLM."""
    name: str
    description: str
    parameters: dict  # JSON Schema


@dataclass
class ToolCall:
    """A tool call from the LLM."""
    id: str
    name: str
    arguments: dict


@dataclass
class LLMResponse:
    """Response from the LLM."""
    content: str | None = None
    tool_calls: list[ToolCall] | None = None
    finish_reason: str = "stop"
    usage: dict | None = None


@dataclass
class StreamChunk:
    """A chunk of streamed response."""
    type: str  # "content", "tool_call_start", "tool_call_delta", "done"
    content: str | None = None
    tool_call: ToolCall | None = None


class BaseLLMProvider(ABC):
    """Abstract base class for LLM providers."""

    def __init__(self, config: dict):
        """Initialize the provider with configuration.

        Args:
            config: Provider-specific configuration dict containing:
                - api_key: API key for the provider
                - model: Model name/ID to use
                - max_tokens: Maximum tokens in response
                - temperature: Sampling temperature
                - base_url: Optional base URL for API
        """
        self.config = config
        self.model = config.get("model", "")
        self.temperature = config.get("temperature", 0.7)
        self.max_tokens = config.get("max_tokens", 4096)

    @abstractmethod
    async def generate(
        self,
        messages: list[Message],
        tools: list[ToolDefinition] | None = None,
        tool_choice: str | dict | None = None,
    ) -> LLMResponse:
        """Generate a response from the LLM.

        Args:
            messages: List of conversation messages
            tools: Optional list of tool definitions
            tool_choice: Optional tool choice ("auto", "none", or specific tool)

        Returns:
            LLMResponse with content and/or tool calls
        """
        pass

    @abstractmethod
    async def stream(
        self,
        messages: list[Message],
        tools: list[ToolDefinition] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        """Stream a response from the LLM.

        Args:
            messages: List of conversation messages
            tools: Optional list of tool definitions

        Yields:
            StreamChunk objects with content or tool call deltas
        """
        pass

    @property
    @abstractmethod
    def supports_tool_calling(self) -> bool:
        """Check if the provider supports tool/function calling."""
        pass

    @property
    @abstractmethod
    def supports_streaming(self) -> bool:
        """Check if the provider supports streaming."""
        pass

    @property
    def provider_name(self) -> str:
        """Get the provider name."""
        return self.__class__.__name__.replace("Provider", "").lower()
