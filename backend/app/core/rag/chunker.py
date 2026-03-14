"""Document chunking utilities for RAG pipeline."""

import re
import logging
from dataclasses import dataclass
from typing import Callable

logger = logging.getLogger(__name__)


@dataclass
class Chunk:
    """A document chunk with metadata."""
    content: str
    source: str
    doc_type: str
    chunk_index: int
    metadata: dict | None = None

    def to_dict(self) -> dict:
        """Convert to dictionary for storage."""
        return {
            "content": self.content,
            "source": self.source,
            "doc_type": self.doc_type,
            "chunk_index": self.chunk_index,
            "metadata": self.metadata or {},
        }


class DocumentChunker:
    """Splits documents into chunks for embedding."""

    def __init__(
        self,
        chunk_size: int = 512,
        chunk_overlap: int = 50,
        strategy: str = "sentence",
    ):
        """Initialize the chunker.

        Args:
            chunk_size: Target chunk size in characters
            chunk_overlap: Overlap between chunks
            strategy: Chunking strategy (sentence, paragraph, fixed)
        """
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.strategy = strategy

        self._strategies = {
            "sentence": self._chunk_by_sentence,
            "paragraph": self._chunk_by_paragraph,
            "fixed": self._chunk_fixed_size,
        }

    def chunk_document(
        self,
        content: str,
        source: str,
        doc_type: str = "documentation",
        metadata: dict | None = None,
    ) -> list[Chunk]:
        """Split a document into chunks.

        Args:
            content: Document content
            source: Source identifier (filename, URL, etc.)
            doc_type: Document type (documentation, examples, compounds)
            metadata: Additional metadata

        Returns:
            List of Chunk objects
        """
        if not content.strip():
            return []

        # Get chunking strategy
        chunker = self._strategies.get(self.strategy, self._chunk_by_sentence)

        # Generate text chunks
        text_chunks = chunker(content)

        # Convert to Chunk objects
        chunks = []
        for i, text in enumerate(text_chunks):
            chunk = Chunk(
                content=text.strip(),
                source=source,
                doc_type=doc_type,
                chunk_index=i,
                metadata=metadata,
            )
            chunks.append(chunk)

        logger.debug(f"Chunked '{source}' into {len(chunks)} chunks")
        return chunks

    def _chunk_by_sentence(self, content: str) -> list[str]:
        """Chunk by sentences with size target."""
        # Split into sentences
        sentences = re.split(r'(?<=[.!?])\s+', content)

        chunks = []
        current_chunk = []
        current_size = 0

        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue

            sentence_size = len(sentence)

            # If single sentence exceeds chunk size, split it
            if sentence_size > self.chunk_size:
                # Flush current chunk first
                if current_chunk:
                    chunks.append(" ".join(current_chunk))
                    current_chunk = []
                    current_size = 0

                # Split long sentence into fixed chunks
                for i in range(0, len(sentence), self.chunk_size - self.chunk_overlap):
                    chunks.append(sentence[i:i + self.chunk_size])
                continue

            # Check if adding sentence exceeds chunk size
            if current_size + sentence_size + 1 > self.chunk_size:
                # Save current chunk
                if current_chunk:
                    chunks.append(" ".join(current_chunk))

                # Start new chunk with overlap
                if self.chunk_overlap > 0 and current_chunk:
                    # Keep last few sentences for overlap
                    overlap_text = " ".join(current_chunk)
                    if len(overlap_text) > self.chunk_overlap:
                        # Take last chunk_overlap characters
                        overlap_start = overlap_text[-self.chunk_overlap:]
                        # Find sentence boundary
                        match = re.search(r'^[^.!?]*[.!?]\s*', overlap_start)
                        if match:
                            overlap_start = overlap_start[match.end():]
                        current_chunk = [overlap_start] if overlap_start.strip() else []
                        current_size = len(overlap_start)
                    else:
                        current_chunk = []
                        current_size = 0
                else:
                    current_chunk = []
                    current_size = 0

            current_chunk.append(sentence)
            current_size += sentence_size + 1

        # Don't forget the last chunk
        if current_chunk:
            chunks.append(" ".join(current_chunk))

        return chunks

    def _chunk_by_paragraph(self, content: str) -> list[str]:
        """Chunk by paragraphs with size target."""
        # Split into paragraphs
        paragraphs = re.split(r'\n\s*\n', content)

        chunks = []
        current_chunk = []
        current_size = 0

        for para in paragraphs:
            para = para.strip()
            if not para:
                continue

            para_size = len(para)

            # If single paragraph exceeds chunk size, use sentence chunking
            if para_size > self.chunk_size:
                if current_chunk:
                    chunks.append("\n\n".join(current_chunk))
                    current_chunk = []
                    current_size = 0

                # Fall back to sentence chunking for this paragraph
                sentence_chunks = self._chunk_by_sentence(para)
                chunks.extend(sentence_chunks)
                continue

            if current_size + para_size + 2 > self.chunk_size:
                if current_chunk:
                    chunks.append("\n\n".join(current_chunk))
                current_chunk = []
                current_size = 0

            current_chunk.append(para)
            current_size += para_size + 2

        if current_chunk:
            chunks.append("\n\n".join(current_chunk))

        return chunks

    def _chunk_fixed_size(self, content: str) -> list[str]:
        """Chunk into fixed-size pieces with overlap."""
        chunks = []

        for i in range(0, len(content), self.chunk_size - self.chunk_overlap):
            chunk = content[i:i + self.chunk_size]
            if chunk.strip():
                chunks.append(chunk)

        return chunks


class MarkdownChunker(DocumentChunker):
    """Specialized chunker for Markdown documents."""

    def chunk_document(
        self,
        content: str,
        source: str,
        doc_type: str = "documentation",
        metadata: dict | None = None,
    ) -> list[Chunk]:
        """Split a Markdown document preserving structure.

        Args:
            content: Markdown content
            source: Source identifier
            doc_type: Document type
            metadata: Additional metadata

        Returns:
            List of Chunk objects
        """
        if not content.strip():
            return []

        # Split by headers
        sections = self._split_by_headers(content)

        chunks = []
        for section in sections:
            header = section.get("header", "")
            body = section.get("body", "")

            if not body.strip():
                continue

            # Chunk section body
            section_metadata = {
                **(metadata or {}),
                "section_header": header,
            }

            # Use parent chunking on body
            body_chunks = super().chunk_document(
                body,
                source,
                doc_type,
                section_metadata,
            )

            # Prepend header context to first chunk
            if body_chunks and header:
                body_chunks[0].content = f"{header}\n\n{body_chunks[0].content}"

            chunks.extend(body_chunks)

        # Re-index chunks
        for i, chunk in enumerate(chunks):
            chunk.chunk_index = i

        return chunks

    def _split_by_headers(self, content: str) -> list[dict]:
        """Split content by Markdown headers."""
        # Pattern for Markdown headers (# through ######)
        header_pattern = re.compile(r'^(#{1,6})\s+(.+)$', re.MULTILINE)

        sections = []
        last_pos = 0
        current_header = ""

        for match in header_pattern.finditer(content):
            # Save previous section
            if last_pos < match.start():
                body = content[last_pos:match.start()].strip()
                if body or current_header:
                    sections.append({
                        "header": current_header,
                        "body": body,
                    })

            current_header = match.group(0)
            last_pos = match.end()

        # Don't forget the last section
        if last_pos < len(content):
            body = content[last_pos:].strip()
            if body or current_header:
                sections.append({
                    "header": current_header,
                    "body": body,
                })

        return sections


class CodeChunker(DocumentChunker):
    """Specialized chunker for code files."""

    def chunk_document(
        self,
        content: str,
        source: str,
        doc_type: str = "examples",
        metadata: dict | None = None,
    ) -> list[Chunk]:
        """Split code preserving function/class boundaries.

        Args:
            content: Code content
            source: Source identifier
            doc_type: Document type
            metadata: Additional metadata

        Returns:
            List of Chunk objects
        """
        if not content.strip():
            return []

        # Try to split by function/class definitions
        blocks = self._split_code_blocks(content)

        chunks = []
        for i, block in enumerate(blocks):
            if not block.strip():
                continue

            # If block is too large, fall back to line-based chunking
            if len(block) > self.chunk_size:
                sub_chunks = self._chunk_code_lines(block)
                for j, sub in enumerate(sub_chunks):
                    chunks.append(Chunk(
                        content=sub,
                        source=source,
                        doc_type=doc_type,
                        chunk_index=len(chunks),
                        metadata=metadata,
                    ))
            else:
                chunks.append(Chunk(
                    content=block,
                    source=source,
                    doc_type=doc_type,
                    chunk_index=len(chunks),
                    metadata=metadata,
                ))

        return chunks

    def _split_code_blocks(self, content: str) -> list[str]:
        """Split code by function/class definitions."""
        # Pattern for Python function/class definitions
        pattern = re.compile(
            r'^(?:(?:async\s+)?def\s+\w+|class\s+\w+)',
            re.MULTILINE
        )

        matches = list(pattern.finditer(content))

        if not matches:
            # No definitions found, return as single block
            return [content]

        blocks = []

        # Content before first definition
        if matches[0].start() > 0:
            preamble = content[:matches[0].start()].strip()
            if preamble:
                blocks.append(preamble)

        # Each definition until next
        for i, match in enumerate(matches):
            start = match.start()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
            block = content[start:end].strip()
            if block:
                blocks.append(block)

        return blocks

    def _chunk_code_lines(self, content: str) -> list[str]:
        """Chunk code by lines with overlap."""
        lines = content.split('\n')
        chunks = []
        current_lines = []
        current_size = 0

        for line in lines:
            line_size = len(line) + 1  # +1 for newline

            if current_size + line_size > self.chunk_size and current_lines:
                chunks.append('\n'.join(current_lines))

                # Keep some overlap
                overlap_lines = current_lines[-3:] if len(current_lines) > 3 else []
                current_lines = overlap_lines
                current_size = sum(len(l) + 1 for l in current_lines)

            current_lines.append(line)
            current_size += line_size

        if current_lines:
            chunks.append('\n'.join(current_lines))

        return chunks


def create_chunker(
    chunk_size: int = 512,
    chunk_overlap: int = 50,
    strategy: str = "sentence",
    doc_type: str | None = None,
) -> DocumentChunker:
    """Create an appropriate chunker based on document type.

    Args:
        chunk_size: Target chunk size
        chunk_overlap: Overlap between chunks
        strategy: Chunking strategy
        doc_type: Document type (markdown, code, or None for default)

    Returns:
        DocumentChunker instance
    """
    if doc_type == "markdown":
        return MarkdownChunker(chunk_size, chunk_overlap, strategy)
    elif doc_type == "code":
        return CodeChunker(chunk_size, chunk_overlap, strategy)
    else:
        return DocumentChunker(chunk_size, chunk_overlap, strategy)
