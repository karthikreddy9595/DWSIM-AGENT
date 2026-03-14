"""Health check endpoints."""

from fastapi import APIRouter

from ...config import get_settings
from ...main import get_app_state

router = APIRouter(prefix="/api/health", tags=["health"])


@router.get("/")
async def health_check():
    """Basic health check endpoint."""
    settings = get_settings()
    return {
        "status": "healthy",
        "app": settings.app.name,
        "version": settings.app.version,
    }


@router.get("/ready")
async def readiness_check():
    """Readiness check - verifies all dependencies are available."""
    state = get_app_state()

    checks = {
        "agent": state.agent is not None,
        "executor": state.executor is not None,
        "rag_retriever": state.rag_retriever is not None,
        "memory": state.memory is not None,
    }

    # Additional check for RAG connectivity
    if state.rag_retriever:
        try:
            stats = state.rag_retriever.get_stats()
            checks["qdrant"] = stats.get("status") != "error"
        except Exception:
            checks["qdrant"] = False
    else:
        checks["qdrant"] = False

    all_ready = all(checks.values())

    return {
        "status": "ready" if all_ready else "degraded",
        "checks": checks,
    }


@router.get("/detailed")
async def detailed_health():
    """Detailed health information about all components."""
    state = get_app_state()
    settings = get_settings()

    components = {
        "app": {
            "name": settings.app.name,
            "version": settings.app.version,
            "debug": settings.app.debug,
        },
        "llm": {
            "provider": settings.llm.provider,
            "configured": state.agent is not None,
        },
        "simulation": {
            "available": state.executor is not None,
            "dwsim_path": settings.dwsim.path or "auto-detect",
            "max_concurrent": settings.dwsim.max_concurrent,
        },
        "rag": {
            "retriever_available": state.rag_retriever is not None,
            "ingestion_available": state.rag_ingestion is not None,
            "embedding_provider": settings.embeddings.provider,
        },
        "memory": {
            "available": state.memory is not None,
            "max_history": settings.sessions.max_history_messages,
        },
    }

    # Get RAG stats if available
    if state.rag_retriever:
        try:
            components["rag"]["stats"] = state.rag_retriever.get_stats()
        except Exception as e:
            components["rag"]["stats_error"] = str(e)

    return components
