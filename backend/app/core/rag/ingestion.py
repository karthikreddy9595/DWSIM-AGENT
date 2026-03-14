"""Document ingestion pipeline for RAG."""

import logging
import mimetypes
from pathlib import Path
from typing import BinaryIO

from .chunker import Chunk, DocumentChunker, MarkdownChunker, CodeChunker, create_chunker
from .retriever import RAGRetriever

logger = logging.getLogger(__name__)


# File extension to document type mapping
FILE_TYPE_MAP = {
    ".md": "markdown",
    ".markdown": "markdown",
    ".txt": "text",
    ".py": "code",
    ".js": "code",
    ".ts": "code",
    ".json": "text",
    ".yaml": "text",
    ".yml": "text",
    ".xml": "text",
    ".html": "text",
    ".htm": "text",
    ".csv": "text",
}

# Document type to chunker type mapping
DOC_TYPE_CHUNKER = {
    "markdown": "markdown",
    "code": "code",
    "text": None,  # Use default chunker
}


class DocumentIngestion:
    """Pipeline for ingesting documents into the RAG knowledge base."""

    def __init__(
        self,
        retriever: RAGRetriever,
        chunk_size: int = 512,
        chunk_overlap: int = 50,
        chunk_strategy: str = "sentence",
    ):
        """Initialize the ingestion pipeline.

        Args:
            retriever: RAG retriever for storing documents
            chunk_size: Target chunk size
            chunk_overlap: Overlap between chunks
            chunk_strategy: Chunking strategy
        """
        self.retriever = retriever
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.chunk_strategy = chunk_strategy

        # Pre-create chunkers for each type
        self._chunkers = {
            None: DocumentChunker(chunk_size, chunk_overlap, chunk_strategy),
            "markdown": MarkdownChunker(chunk_size, chunk_overlap, chunk_strategy),
            "code": CodeChunker(chunk_size, chunk_overlap, chunk_strategy),
        }

    async def ingest_text(
        self,
        content: str,
        source: str,
        doc_type: str = "documentation",
        metadata: dict | None = None,
    ) -> int:
        """Ingest text content.

        Args:
            content: Text content to ingest
            source: Source identifier
            doc_type: Document type (documentation, examples, compounds)
            metadata: Additional metadata

        Returns:
            Number of chunks ingested
        """
        if not content.strip():
            return 0

        # Get appropriate chunker
        chunker_type = DOC_TYPE_CHUNKER.get(doc_type)
        chunker = self._chunkers.get(chunker_type, self._chunkers[None])

        # Chunk the document
        chunks = chunker.chunk_document(
            content=content,
            source=source,
            doc_type=doc_type,
            metadata=metadata,
        )

        if not chunks:
            return 0

        # Convert chunks to documents
        documents = [chunk.to_dict() for chunk in chunks]

        # Add to retriever
        count = await self.retriever.add_documents(documents)
        logger.info(f"Ingested {count} chunks from '{source}'")
        return count

    async def ingest_file(
        self,
        file_path: str | Path,
        doc_type: str | None = None,
        metadata: dict | None = None,
    ) -> int:
        """Ingest a file.

        Args:
            file_path: Path to the file
            doc_type: Override document type (auto-detected if None)
            metadata: Additional metadata

        Returns:
            Number of chunks ingested
        """
        file_path = Path(file_path)

        if not file_path.exists():
            logger.error(f"File not found: {file_path}")
            return 0

        # Read file content
        try:
            content = file_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            logger.warning(f"Could not read {file_path} as text, trying binary")
            try:
                content = file_path.read_bytes().decode("utf-8", errors="ignore")
            except Exception as e:
                logger.error(f"Could not read file {file_path}: {e}")
                return 0

        # Auto-detect document type from extension
        if doc_type is None:
            ext = file_path.suffix.lower()
            file_type = FILE_TYPE_MAP.get(ext, "text")
            doc_type = file_type if file_type in ("markdown", "code") else "documentation"

        # Add filename to metadata
        file_metadata = {
            **(metadata or {}),
            "filename": file_path.name,
            "extension": file_path.suffix,
        }

        return await self.ingest_text(
            content=content,
            source=str(file_path),
            doc_type=doc_type,
            metadata=file_metadata,
        )

    async def ingest_directory(
        self,
        directory: str | Path,
        pattern: str = "*",
        doc_type: str | None = None,
        metadata: dict | None = None,
        recursive: bool = True,
    ) -> int:
        """Ingest all matching files in a directory.

        Args:
            directory: Directory path
            pattern: Glob pattern for files (e.g., "*.md", "*.py")
            doc_type: Override document type
            metadata: Additional metadata
            recursive: Whether to search recursively

        Returns:
            Total number of chunks ingested
        """
        directory = Path(directory)

        if not directory.exists() or not directory.is_dir():
            logger.error(f"Directory not found: {directory}")
            return 0

        # Find matching files
        if recursive:
            files = list(directory.rglob(pattern))
        else:
            files = list(directory.glob(pattern))

        # Filter to only files
        files = [f for f in files if f.is_file()]

        if not files:
            logger.warning(f"No files matching '{pattern}' in {directory}")
            return 0

        total_chunks = 0
        for file_path in files:
            try:
                chunks = await self.ingest_file(file_path, doc_type, metadata)
                total_chunks += chunks
            except Exception as e:
                logger.error(f"Failed to ingest {file_path}: {e}")

        logger.info(f"Ingested {total_chunks} total chunks from {len(files)} files")
        return total_chunks

    async def ingest_uploaded_file(
        self,
        file: BinaryIO,
        filename: str,
        doc_type: str | None = None,
        metadata: dict | None = None,
    ) -> int:
        """Ingest an uploaded file.

        Args:
            file: File-like object
            filename: Original filename
            doc_type: Override document type
            metadata: Additional metadata

        Returns:
            Number of chunks ingested
        """
        try:
            content = file.read()
            if isinstance(content, bytes):
                content = content.decode("utf-8", errors="ignore")
        except Exception as e:
            logger.error(f"Could not read uploaded file: {e}")
            return 0

        # Auto-detect type from filename
        if doc_type is None:
            ext = Path(filename).suffix.lower()
            file_type = FILE_TYPE_MAP.get(ext, "text")
            doc_type = file_type if file_type in ("markdown", "code") else "documentation"

        file_metadata = {
            **(metadata or {}),
            "filename": filename,
            "upload": True,
        }

        return await self.ingest_text(
            content=content,
            source=filename,
            doc_type=doc_type,
            metadata=file_metadata,
        )


class CompoundDataIngestion:
    """Specialized ingestion for DWSIM compound data."""

    def __init__(
        self,
        retriever: RAGRetriever,
    ):
        """Initialize compound data ingestion.

        Args:
            retriever: RAG retriever for storage
        """
        self.retriever = retriever

    async def ingest_compounds(
        self,
        compounds: list[dict],
    ) -> int:
        """Ingest compound property data.

        Args:
            compounds: List of compound dictionaries with properties

        Returns:
            Number of compounds ingested
        """
        documents = []

        for compound in compounds:
            name = compound.get("name", "Unknown")

            # Format compound info as text
            content_parts = [f"Compound: {name}"]

            if "formula" in compound:
                content_parts.append(f"Formula: {compound['formula']}")
            if "cas_number" in compound:
                content_parts.append(f"CAS Number: {compound['cas_number']}")
            if "molecular_weight" in compound:
                content_parts.append(f"Molecular Weight: {compound['molecular_weight']} g/mol")
            if "boiling_point" in compound:
                content_parts.append(f"Normal Boiling Point: {compound['boiling_point']} K")
            if "melting_point" in compound:
                content_parts.append(f"Melting Point: {compound['melting_point']} K")
            if "critical_temperature" in compound:
                content_parts.append(f"Critical Temperature: {compound['critical_temperature']} K")
            if "critical_pressure" in compound:
                content_parts.append(f"Critical Pressure: {compound['critical_pressure']} Pa")
            if "acentric_factor" in compound:
                content_parts.append(f"Acentric Factor: {compound['acentric_factor']}")

            content = "\n".join(content_parts)

            documents.append({
                "content": content,
                "source": f"compound:{name}",
                "doc_type": "compounds",
                "metadata": compound,
            })

        if not documents:
            return 0

        count = await self.retriever.add_documents(documents)
        logger.info(f"Ingested {count} compound entries")
        return count
