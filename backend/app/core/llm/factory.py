"""Factory for creating LLM provider instances."""

from typing import Type

from .base import BaseLLMProvider
from .claude import ClaudeProvider
from .openai_provider import OpenAIProvider
from .ollama_provider import OllamaProvider


class LLMProviderFactory:
    """Factory for creating LLM provider instances."""

    _providers: dict[str, Type[BaseLLMProvider]] = {
        "claude": ClaudeProvider,
        "anthropic": ClaudeProvider,
        "openai": OpenAIProvider,
        "gpt": OpenAIProvider,
        "ollama": OllamaProvider,
        "local": OllamaProvider,
    }

    @classmethod
    def create(cls, provider_name: str, config: dict) -> BaseLLMProvider:
        """Create an LLM provider instance.

        Args:
            provider_name: Name of the provider (claude, openai, ollama, etc.)
            config: Provider configuration dict

        Returns:
            Configured LLM provider instance

        Raises:
            ValueError: If provider name is unknown
        """
        provider_key = provider_name.lower()

        if provider_key not in cls._providers:
            available = ", ".join(sorted(set(cls._providers.keys())))
            raise ValueError(
                f"Unknown LLM provider: {provider_name}. "
                f"Available providers: {available}"
            )

        provider_class = cls._providers[provider_key]
        return provider_class(config)

    @classmethod
    def register_provider(
        cls,
        name: str,
        provider_class: Type[BaseLLMProvider],
    ) -> None:
        """Register a custom LLM provider.

        Args:
            name: Name to register the provider under
            provider_class: Provider class to register
        """
        cls._providers[name.lower()] = provider_class

    @classmethod
    def list_providers(cls) -> list[str]:
        """List all registered provider names."""
        return sorted(set(cls._providers.keys()))
