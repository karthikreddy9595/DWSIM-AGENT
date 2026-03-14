"""RAG (Retrieval Augmented Generation) endpoints."""

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from ...main import get_app_state

router = APIRouter(prefix="/api/rag", tags=["rag"])


class IngestRequest(BaseModel):
    """Request to ingest a document."""
    content: str
    source: str
    doc_type: str = "documentation"  # documentation, examples, compounds
    metadata: dict | None = None


class QueryRequest(BaseModel):
    """Request to query the knowledge base."""
    query: str
    filter_type: str = "all"
    top_k: int = 5


class QueryResult(BaseModel):
    """A single query result."""
    content: str
    score: float
    source: str
    doc_type: str
    metadata: dict | None = None


@router.post("/ingest")
async def ingest_document(request: IngestRequest):
    """Ingest a document into the knowledge base."""
    state = get_app_state()

    if not state.rag_ingestion:
        raise HTTPException(status_code=503, detail="RAG ingestion not available")

    try:
        chunks_created = await state.rag_ingestion.ingest_text(
            content=request.content,
            source=request.source,
            doc_type=request.doc_type,
            metadata=request.metadata,
        )

        return {
            "status": "ingested",
            "source": request.source,
            "doc_type": request.doc_type,
            "chunks_created": chunks_created,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/ingest/file")
async def ingest_file(
    file: UploadFile = File(...),
    doc_type: str = "documentation",
):
    """Ingest a file into the knowledge base."""
    state = get_app_state()

    if not state.rag_ingestion:
        raise HTTPException(status_code=503, detail="RAG ingestion not available")

    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename required")

    # Check file type
    allowed_types = [".txt", ".md", ".rst", ".py", ".json", ".yaml", ".yml"]
    ext = "." + file.filename.split(".")[-1].lower()
    if ext not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type. Allowed: {allowed_types}",
        )

    try:
        chunks_created = await state.rag_ingestion.ingest_uploaded_file(
            file=file.file,
            filename=file.filename,
            doc_type=doc_type,
        )

        return {
            "status": "ingested",
            "filename": file.filename,
            "doc_type": doc_type,
            "chunks_created": chunks_created,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/query", response_model=list[QueryResult])
async def query_knowledge_base(request: QueryRequest):
    """Query the knowledge base."""
    state = get_app_state()

    if not state.rag_retriever:
        raise HTTPException(status_code=503, detail="RAG retriever not available")

    try:
        results = await state.rag_retriever.retrieve(
            query=request.query,
            filter_type=request.filter_type,
            top_k=request.top_k,
        )

        return [
            QueryResult(
                content=r.content,
                score=r.score,
                source=r.source,
                doc_type=r.doc_type,
                metadata=r.metadata,
            )
            for r in results
        ]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/stats")
async def get_rag_stats():
    """Get knowledge base statistics."""
    state = get_app_state()

    if not state.rag_retriever:
        return {
            "status": "unavailable",
            "total_documents": 0,
            "total_chunks": 0,
        }

    try:
        stats = state.rag_retriever.get_stats()
        return {
            "status": "available",
            "collection_name": stats.get("collection_name"),
            "total_chunks": stats.get("points_count", 0),
            "vectors_count": stats.get("vectors_count", 0),
            "collection_status": stats.get("status", "unknown"),
        }
    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "total_chunks": 0,
        }


@router.delete("/clear")
async def clear_knowledge_base(doc_type: str | None = None):
    """Clear knowledge base (optionally by type)."""
    state = get_app_state()

    if not state.rag_retriever:
        raise HTTPException(status_code=503, detail="RAG retriever not available")

    try:
        if doc_type:
            # Delete by document type
            await state.rag_retriever.delete_by_source(doc_type)
        else:
            # Clear entire collection
            state.rag_retriever.clear()

        return {
            "status": "cleared",
            "doc_type": doc_type or "all",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/ingest/directory")
async def ingest_directory(
    directory: str,
    pattern: str = "*.md",
    doc_type: str = "documentation",
    recursive: bool = True,
):
    """Ingest all matching files from a directory."""
    state = get_app_state()

    if not state.rag_ingestion:
        raise HTTPException(status_code=503, detail="RAG ingestion not available")

    try:
        chunks_created = await state.rag_ingestion.ingest_directory(
            directory=directory,
            pattern=pattern,
            doc_type=doc_type,
            recursive=recursive,
        )

        return {
            "status": "ingested",
            "directory": directory,
            "pattern": pattern,
            "doc_type": doc_type,
            "chunks_created": chunks_created,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
