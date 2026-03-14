"""RAG retriever for querying the vector database."""

import logging
from dataclasses import dataclass
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PointStruct,
    SearchParams,
    VectorParams,
)

from .embeddings import BaseEmbeddingProvider

logger = logging.getLogger(__name__)


@dataclass
class RetrievalResult:
    """A single retrieval result."""
    content: str
    source: str
    doc_type: str
    score: float
    metadata: dict | None = None


class RAGRetriever:
    """Retriever for querying the RAG knowledge base."""

    def __init__(
        self,
        embedding_provider: BaseEmbeddingProvider,
        qdrant_host: str = "localhost",
        qdrant_port: int = 6333,
        collection_name: str = "dwsim_docs",
    ):
        """Initialize the RAG retriever.

        Args:
            embedding_provider: Provider for generating query embeddings
            qdrant_host: Qdrant server host
            qdrant_port: Qdrant server port
            collection_name: Name of the Qdrant collection
        """
        self.embedding_provider = embedding_provider
        self.collection_name = collection_name

        # Initialize Qdrant client
        self.client = QdrantClient(host=qdrant_host, port=qdrant_port)

        # Ensure collection exists
        self._ensure_collection()

    def _ensure_collection(self):
        """Ensure the collection exists with correct schema."""
        try:
            collections = self.client.get_collections().collections
            exists = any(c.name == self.collection_name for c in collections)

            if not exists:
                self.client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=VectorParams(
                        size=self.embedding_provider.dimension,
                        distance=Distance.COSINE,
                    ),
                )
                logger.info(f"Created collection '{self.collection_name}'")
            else:
                logger.debug(f"Collection '{self.collection_name}' exists")

        except Exception as e:
            logger.warning(f"Could not ensure collection exists: {e}")

    async def retrieve(
        self,
        query: str,
        filter_type: str = "all",
        top_k: int = 5,
    ) -> list[RetrievalResult]:
        """Retrieve relevant documents for a query.

        Args:
            query: Search query
            filter_type: Filter by document type (documentation, examples, compounds, all)
            top_k: Number of results to return

        Returns:
            List of RetrievalResult objects
        """
        try:
            # Generate query embedding
            query_embedding = await self.embedding_provider.embed(query)

            # Build filter if needed
            search_filter = None
            if filter_type != "all":
                search_filter = Filter(
                    must=[
                        FieldCondition(
                            key="doc_type",
                            match=MatchValue(value=filter_type),
                        )
                    ]
                )

            # Search Qdrant
            results = self.client.search(
                collection_name=self.collection_name,
                query_vector=query_embedding,
                query_filter=search_filter,
                limit=top_k,
                with_payload=True,
                search_params=SearchParams(
                    hnsw_ef=128,
                    exact=False,
                ),
            )

            # Convert to RetrievalResult objects
            retrieval_results = []
            for result in results:
                payload = result.payload or {}
                retrieval_results.append(RetrievalResult(
                    content=payload.get("content", ""),
                    source=payload.get("source", "unknown"),
                    doc_type=payload.get("doc_type", "unknown"),
                    score=result.score,
                    metadata=payload.get("metadata"),
                ))

            logger.debug(f"Retrieved {len(retrieval_results)} results for query: {query[:50]}...")
            return retrieval_results

        except Exception as e:
            logger.exception(f"Retrieval error: {e}")
            return []

    async def add_documents(
        self,
        documents: list[dict],
    ) -> int:
        """Add documents to the vector database.

        Args:
            documents: List of document dicts with 'content', 'source', 'doc_type', 'metadata'

        Returns:
            Number of documents added
        """
        if not documents:
            return 0

        try:
            # Generate embeddings for all documents
            contents = [doc["content"] for doc in documents]
            embeddings = await self.embedding_provider.embed_batch(contents)

            # Create points for Qdrant
            points = []
            for i, (doc, embedding) in enumerate(zip(documents, embeddings)):
                point = PointStruct(
                    id=i + self._get_next_id(),
                    vector=embedding,
                    payload={
                        "content": doc["content"],
                        "source": doc.get("source", "unknown"),
                        "doc_type": doc.get("doc_type", "documentation"),
                        "metadata": doc.get("metadata", {}),
                    },
                )
                points.append(point)

            # Upsert to Qdrant
            self.client.upsert(
                collection_name=self.collection_name,
                points=points,
            )

            logger.info(f"Added {len(points)} documents to '{self.collection_name}'")
            return len(points)

        except Exception as e:
            logger.exception(f"Failed to add documents: {e}")
            return 0

    def _get_next_id(self) -> int:
        """Get the next available ID for the collection."""
        try:
            info = self.client.get_collection(self.collection_name)
            return info.points_count
        except Exception:
            return 0

    def get_stats(self) -> dict:
        """Get collection statistics.

        Returns:
            Dictionary with collection stats
        """
        try:
            info = self.client.get_collection(self.collection_name)
            return {
                "collection_name": self.collection_name,
                "points_count": info.points_count,
                "vectors_count": info.vectors_count,
                "status": info.status.value if info.status else "unknown",
            }
        except Exception as e:
            logger.warning(f"Could not get collection stats: {e}")
            return {
                "collection_name": self.collection_name,
                "points_count": 0,
                "vectors_count": 0,
                "status": "error",
                "error": str(e),
            }

    def clear(self) -> bool:
        """Clear all documents from the collection.

        Returns:
            True if successful
        """
        try:
            # Delete and recreate collection
            self.client.delete_collection(self.collection_name)
            self._ensure_collection()
            logger.info(f"Cleared collection '{self.collection_name}'")
            return True
        except Exception as e:
            logger.exception(f"Failed to clear collection: {e}")
            return False

    async def delete_by_source(self, source: str) -> int:
        """Delete documents by source.

        Args:
            source: Source identifier to delete

        Returns:
            Number of points deleted
        """
        try:
            result = self.client.delete(
                collection_name=self.collection_name,
                points_selector=Filter(
                    must=[
                        FieldCondition(
                            key="source",
                            match=MatchValue(value=source),
                        )
                    ]
                ),
            )
            logger.info(f"Deleted documents from source '{source}'")
            return 1  # Qdrant doesn't return count
        except Exception as e:
            logger.exception(f"Failed to delete by source: {e}")
            return 0
