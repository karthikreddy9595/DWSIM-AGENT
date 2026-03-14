"""FastAPI application entry point."""

import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .core.agent.memory import ConversationMemory
from .core.agent.orchestrator import DWSIMAgent
from .core.llm.factory import LLMProviderFactory
from .core.rag.embeddings import EmbeddingFactory
from .core.rag.ingestion import DocumentIngestion
from .core.rag.retriever import RAGRetriever
from .core.simulation.executor import SimulationExecutor

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


class AppState:
    """Application state container."""

    def __init__(self):
        self.agent: DWSIMAgent | None = None
        self.executor: SimulationExecutor | None = None
        self.gui_executor: Any = None  # GUI executor for visible mode
        self.rag_retriever: RAGRetriever | None = None
        self.rag_ingestion: DocumentIngestion | None = None
        self.memory: ConversationMemory | None = None
        self.llm_provider_cache: dict[str, Any] = {}  # Cache LLM providers by config hash

    def get_or_create_llm_provider(self, provider_name: str, api_key: str, model: str | None = None):
        """Get or create an LLM provider with the given settings."""
        cache_key = f"{provider_name}:{api_key[:8] if api_key else 'none'}:{model or 'default'}"

        if cache_key not in self.llm_provider_cache:
            config = {"api_key": api_key}
            if model:
                config["model"] = model
            try:
                self.llm_provider_cache[cache_key] = LLMProviderFactory.create(
                    provider_name=provider_name,
                    config=config,
                )
                logger.info(f"Created new LLM provider for: {provider_name} with model: {model or 'default'}")
            except Exception as e:
                logger.error(f"Failed to create LLM provider: {e}")
                return None

        return self.llm_provider_cache[cache_key]

    def get_executor(self, mode: str = "headless"):
        """Get the appropriate executor based on mode.

        Args:
            mode: Either 'headless' or 'visible'

        Returns:
            The appropriate simulation executor
        """
        if mode == "visible":
            if self.gui_executor is None:
                # Lazy-load GUI executor
                try:
                    from .core.simulation.gui_executor import DWSIMGUIExecutor
                    settings = get_settings()
                    self.gui_executor = DWSIMGUIExecutor(
                        dwsim_path=settings.dwsim.path,
                        max_concurrent=1,  # GUI mode is typically single instance
                        upload_dir=settings.storage.upload_dir,
                        export_dir=settings.storage.export_dir,
                    )
                    logger.info("GUI executor initialized")
                except Exception as e:
                    logger.warning(f"Failed to initialize GUI executor: {e}")
                    return self.executor  # Fall back to headless
            return self.gui_executor
        return self.executor


# Global app state
app_state = AppState()


def get_app_state() -> AppState:
    """Get the application state."""
    return app_state


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    settings = get_settings()
    logger.info(f"Starting {settings.app.name} v{settings.app.version}")

    # Initialize LLM provider
    llm_config = settings.llm.providers.get(settings.llm.provider)
    try:
        llm_provider = LLMProviderFactory.create(
            provider_name=settings.llm.provider,
            config=llm_config.model_dump() if llm_config else {},
        )
        logger.info(f"LLM provider initialized: {settings.llm.provider}")
    except Exception as e:
        logger.error(f"Failed to initialize LLM provider: {e}")
        llm_provider = None

    # Initialize simulation executor
    try:
        app_state.executor = SimulationExecutor(
            dwsim_path=settings.dwsim.path,
            max_concurrent=settings.dwsim.max_concurrent,
            upload_dir=settings.storage.upload_dir,
            export_dir=settings.storage.export_dir,
        )
        logger.info("Simulation executor initialized")
    except Exception as e:
        logger.error(f"Failed to initialize simulation executor: {e}")
        app_state.executor = None

    # Initialize RAG components
    try:
        # Create embedding provider
        embed_config = settings.embeddings.providers.get(settings.embeddings.provider)
        embedding_provider = EmbeddingFactory.create(
            provider=settings.embeddings.provider,
            **(embed_config.model_dump() if embed_config else {}),
        )

        # Create RAG retriever
        app_state.rag_retriever = RAGRetriever(
            embedding_provider=embedding_provider,
            qdrant_host=settings.qdrant.host,
            qdrant_port=settings.qdrant.port,
            collection_name=settings.qdrant.collection_name,
        )

        # Create ingestion pipeline
        app_state.rag_ingestion = DocumentIngestion(
            retriever=app_state.rag_retriever,
            chunk_size=settings.rag.chunk_size,
            chunk_overlap=settings.rag.chunk_overlap,
            chunk_strategy=settings.rag.chunk_strategy,
        )

        logger.info("RAG components initialized")
    except Exception as e:
        logger.warning(f"Failed to initialize RAG components: {e}")
        app_state.rag_retriever = None
        app_state.rag_ingestion = None

    # Initialize conversation memory
    app_state.memory = ConversationMemory(
        max_messages=settings.sessions.max_history_messages,
    )

    # Initialize the agent
    if llm_provider and app_state.executor:
        try:
            app_state.agent = DWSIMAgent(
                llm_provider=llm_provider,
                simulation_executor=app_state.executor,
                rag_retriever=app_state.rag_retriever,
                memory=app_state.memory,
                max_iterations=settings.agent.max_tool_iterations,
            )
            logger.info("DWSIM Agent initialized")
        except Exception as e:
            logger.error(f"Failed to initialize agent: {e}")
            app_state.agent = None
    else:
        logger.warning("Agent not initialized due to missing dependencies")

    yield

    # Cleanup on shutdown
    logger.info("Shutting down...")

    if app_state.executor:
        app_state.executor.shutdown()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title=settings.app.name,
        version=settings.app.version,
        description="AI-powered simulation agent for DWSIM chemical process simulation",
        lifespan=lifespan,
    )

    # Configure CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.server.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Register routes
    from .api.routes import chat, files, health, rag, settings, simulation

    app.include_router(health.router)
    app.include_router(chat.router)
    app.include_router(simulation.router)
    app.include_router(files.router)
    app.include_router(rag.router)
    app.include_router(settings.router)

    # Register WebSocket
    from .api.websocket import router as ws_router

    app.include_router(ws_router)

    return app


# Create the application instance
app = create_app()
