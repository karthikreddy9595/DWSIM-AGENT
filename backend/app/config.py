"""Configuration management for DWSIM Agent."""

import os
import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel
from pydantic_settings import BaseSettings


def _resolve_env_vars(value: Any) -> Any:
    """Recursively resolve environment variables in config values."""
    if isinstance(value, str):
        # Match ${VAR_NAME} or ${VAR_NAME:default}
        pattern = r'\$\{([^}:]+)(?::([^}]*))?\}'

        def replacer(match):
            var_name = match.group(1)
            default = match.group(2) if match.group(2) is not None else ""
            return os.environ.get(var_name, default)

        return re.sub(pattern, replacer, value)
    elif isinstance(value, dict):
        return {k: _resolve_env_vars(v) for k, v in value.items()}
    elif isinstance(value, list):
        return [_resolve_env_vars(item) for item in value]
    return value


class LLMProviderConfig(BaseModel):
    """Configuration for a single LLM provider."""
    api_key: str = ""
    base_url: str = ""
    model: str = ""
    max_tokens: int = 4096
    temperature: float = 0.7


class LLMConfig(BaseModel):
    """LLM configuration."""
    provider: str = "claude"
    providers: dict[str, LLMProviderConfig] = {}


class EmbeddingProviderConfig(BaseModel):
    """Configuration for embedding provider."""
    api_key: str = ""
    base_url: str = ""
    model: str = ""
    dimension: int = 1536


class EmbeddingsConfig(BaseModel):
    """Embeddings configuration."""
    provider: str = "openai"
    providers: dict[str, EmbeddingProviderConfig] = {}


class QdrantConfig(BaseModel):
    """Qdrant configuration."""
    host: str = "localhost"
    port: int = 6333
    collection_name: str = "dwsim_docs"
    api_key: str = ""


class DatabaseConfig(BaseModel):
    """Database configuration."""
    path: str = "./data/dwsim_agent.db"


class DWSIMConfig(BaseModel):
    """DWSIM configuration."""
    path: str = ""
    default_timeout: int = 120
    max_concurrent: int = 4


class StorageConfig(BaseModel):
    """File storage configuration."""
    upload_dir: str = "./data/uploads"
    export_dir: str = "./data/exports"
    max_file_size_mb: int = 100
    allowed_extensions: list[str] = [".dwxmz", ".dwxml", ".dwsim"]


class RAGConfig(BaseModel):
    """RAG configuration."""
    chunk_size: int = 512
    chunk_overlap: int = 50
    chunk_strategy: str = "sentence"
    default_top_k: int = 5


class AgentConfig(BaseModel):
    """Agent configuration."""
    max_tool_iterations: int = 10
    include_rag_context: bool = True


class SessionsConfig(BaseModel):
    """Session management configuration."""
    max_history_messages: int = 50
    session_timeout_hours: int = 24


class ServerConfig(BaseModel):
    """Server configuration."""
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: list[str] = ["http://localhost:3000"]


class AppConfig(BaseModel):
    """Application configuration."""
    name: str = "DWSIM Simulation Agent"
    version: str = "0.1.0"
    debug: bool = False
    log_level: str = "INFO"


class Settings(BaseSettings):
    """Main settings class combining all configurations."""

    app: AppConfig = AppConfig()
    server: ServerConfig = ServerConfig()
    llm: LLMConfig = LLMConfig()
    embeddings: EmbeddingsConfig = EmbeddingsConfig()
    qdrant: QdrantConfig = QdrantConfig()
    database: DatabaseConfig = DatabaseConfig()
    dwsim: DWSIMConfig = DWSIMConfig()
    storage: StorageConfig = StorageConfig()
    rag: RAGConfig = RAGConfig()
    agent: AgentConfig = AgentConfig()
    sessions: SessionsConfig = SessionsConfig()

    class Config:
        env_prefix = "DWSIM_AGENT_"


def load_config(config_path: str | Path | None = None) -> Settings:
    """Load configuration from YAML file and environment variables."""

    # Default config path
    if config_path is None:
        config_path = Path(__file__).parent.parent / "config" / "config.yaml"
    else:
        config_path = Path(config_path)

    # Load YAML config if exists
    config_data = {}
    if config_path.exists():
        with open(config_path) as f:
            raw_config = yaml.safe_load(f)
            if raw_config:
                config_data = _resolve_env_vars(raw_config)

    # Convert nested dicts to proper config objects
    settings_data = {}

    if "app" in config_data:
        settings_data["app"] = AppConfig(**config_data["app"])

    if "server" in config_data:
        settings_data["server"] = ServerConfig(**config_data["server"])

    if "llm" in config_data:
        llm_data = config_data["llm"]
        providers = {}
        for name, pconfig in llm_data.get("providers", {}).items():
            providers[name] = LLMProviderConfig(**pconfig)
        settings_data["llm"] = LLMConfig(
            provider=llm_data.get("provider", "claude"),
            providers=providers
        )

    if "embeddings" in config_data:
        emb_data = config_data["embeddings"]
        providers = {}
        for name, pconfig in emb_data.get("providers", {}).items():
            providers[name] = EmbeddingProviderConfig(**pconfig)
        settings_data["embeddings"] = EmbeddingsConfig(
            provider=emb_data.get("provider", "openai"),
            providers=providers
        )

    if "qdrant" in config_data:
        settings_data["qdrant"] = QdrantConfig(**config_data["qdrant"])

    if "database" in config_data:
        settings_data["database"] = DatabaseConfig(**config_data["database"])

    if "dwsim" in config_data:
        settings_data["dwsim"] = DWSIMConfig(**config_data["dwsim"])

    if "storage" in config_data:
        settings_data["storage"] = StorageConfig(**config_data["storage"])

    if "rag" in config_data:
        settings_data["rag"] = RAGConfig(**config_data["rag"])

    if "agent" in config_data:
        settings_data["agent"] = AgentConfig(**config_data["agent"])

    if "sessions" in config_data:
        settings_data["sessions"] = SessionsConfig(**config_data["sessions"])

    return Settings(**settings_data)


# Global settings instance
_settings: Settings | None = None


def get_settings() -> Settings:
    """Get the global settings instance."""
    global _settings
    if _settings is None:
        _settings = load_config()
    return _settings
