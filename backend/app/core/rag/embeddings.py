"""Embedding providers for RAG pipeline."""

import logging
from abc import ABC, abstractmethod
from typing import Any

logger = logging.getLogger(__name__)


class BaseEmbeddingProvider(ABC):
    """Abstract base class for embedding providers."""

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Return the embedding dimension."""
        pass

    @abstractmethod
    async def embed(self, text: str) -> list[float]:
        """Generate embedding for a single text.

        Args:
            text: Text to embed

        Returns:
            Embedding vector as list of floats
        """
        pass

    @abstractmethod
    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for multiple texts.

        Args:
            texts: List of texts to embed

        Returns:
            List of embedding vectors
        """
        pass


class OpenAIEmbeddingProvider(BaseEmbeddingProvider):
    """OpenAI embedding provider using text-embedding models."""

    DIMENSION_MAP = {
        "text-embedding-3-small": 1536,
        "text-embedding-3-large": 3072,
        "text-embedding-ada-002": 1536,
    }

    def __init__(
        self,
        api_key: str,
        model: str = "text-embedding-3-small",
        base_url: str | None = None,
        dimension: int | None = None,
    ):
        """Initialize the OpenAI embedding provider.

        Args:
            api_key: OpenAI API key
            model: Embedding model name
            base_url: Optional custom API base URL
            dimension: Optional embedding dimension override
        """
        from openai import AsyncOpenAI

        client_kwargs = {"api_key": api_key}
        if base_url:
            client_kwargs["base_url"] = base_url

        self.client = AsyncOpenAI(**client_kwargs)
        self.model = model
        self._dimension = dimension or self.DIMENSION_MAP.get(model, 1536)

    @property
    def dimension(self) -> int:
        return self._dimension

    async def embed(self, text: str) -> list[float]:
        """Generate embedding for a single text."""
        response = await self.client.embeddings.create(
            model=self.model,
            input=text,
        )
        return response.data[0].embedding

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for multiple texts."""
        if not texts:
            return []

        # OpenAI supports batch embedding
        response = await self.client.embeddings.create(
            model=self.model,
            input=texts,
        )

        # Sort by index to maintain order
        embeddings = sorted(response.data, key=lambda x: x.index)
        return [e.embedding for e in embeddings]


class OllamaEmbeddingProvider(BaseEmbeddingProvider):
    """Ollama embedding provider for local models."""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "nomic-embed-text",
        dimension: int = 768,
    ):
        """Initialize the Ollama embedding provider.

        Args:
            base_url: Ollama server URL
            model: Embedding model name
            dimension: Embedding dimension
        """
        from ollama import AsyncClient

        self.client = AsyncClient(host=base_url)
        self.model = model
        self._dimension = dimension

    @property
    def dimension(self) -> int:
        return self._dimension

    async def embed(self, text: str) -> list[float]:
        """Generate embedding for a single text."""
        response = await self.client.embeddings(
            model=self.model,
            prompt=text,
        )
        return response["embedding"]

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for multiple texts."""
        # Ollama doesn't support batch, so we do sequential
        embeddings = []
        for text in texts:
            embedding = await self.embed(text)
            embeddings.append(embedding)
        return embeddings


class SentenceTransformerEmbeddingProvider(BaseEmbeddingProvider):
    """Local sentence-transformers embedding provider."""

    def __init__(
        self,
        model: str = "all-MiniLM-L6-v2",
    ):
        """Initialize the sentence-transformers provider.

        Args:
            model: Model name from HuggingFace
        """
        from sentence_transformers import SentenceTransformer

        self.model_name = model
        self._model = SentenceTransformer(model)
        self._dimension = self._model.get_sentence_embedding_dimension()

    @property
    def dimension(self) -> int:
        return self._dimension

    async def embed(self, text: str) -> list[float]:
        """Generate embedding for a single text."""
        # sentence-transformers is synchronous
        import asyncio
        embedding = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self._model.encode(text).tolist(),
        )
        return embedding

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for multiple texts."""
        import asyncio
        embeddings = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self._model.encode(texts).tolist(),
        )
        return embeddings


class EmbeddingFactory:
    """Factory for creating embedding providers."""

    _providers = {
        "openai": OpenAIEmbeddingProvider,
        "ollama": OllamaEmbeddingProvider,
        "sentence-transformers": SentenceTransformerEmbeddingProvider,
        "local": SentenceTransformerEmbeddingProvider,
    }

    @classmethod
    def create(cls, provider: str, **kwargs) -> BaseEmbeddingProvider:
        """Create an embedding provider.

        Args:
            provider: Provider name
            **kwargs: Provider-specific arguments

        Returns:
            Embedding provider instance
        """
        provider_class = cls._providers.get(provider.lower())
        if not provider_class:
            raise ValueError(f"Unknown embedding provider: {provider}")

        return provider_class(**kwargs)

    @classmethod
    def register(cls, name: str, provider_class: type):
        """Register a custom embedding provider."""
        cls._providers[name.lower()] = provider_class
