"""RAG (Retrieval Augmented Generation) module."""

from .chunker import (
    Chunk,
    CodeChunker,
    DocumentChunker,
    MarkdownChunker,
    create_chunker,
)
from .embeddings import (
    BaseEmbeddingProvider,
    EmbeddingFactory,
    OllamaEmbeddingProvider,
    OpenAIEmbeddingProvider,
    SentenceTransformerEmbeddingProvider,
)
from .ingestion import (
    CompoundDataIngestion,
    DocumentIngestion,
)
from .retriever import (
    RAGRetriever,
    RetrievalResult,
)

__all__ = [
    # Chunker
    "Chunk",
    "DocumentChunker",
    "MarkdownChunker",
    "CodeChunker",
    "create_chunker",
    # Embeddings
    "BaseEmbeddingProvider",
    "OpenAIEmbeddingProvider",
    "OllamaEmbeddingProvider",
    "SentenceTransformerEmbeddingProvider",
    "EmbeddingFactory",
    # Retriever
    "RAGRetriever",
    "RetrievalResult",
    # Ingestion
    "DocumentIngestion",
    "CompoundDataIngestion",
]
