"""Settings management endpoints."""

from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ...config import get_settings
from ...main import get_app_state

router = APIRouter(prefix="/api/settings", tags=["settings"])


class ProviderInfo(BaseModel):
    """Provider information."""
    name: str
    label: str
    description: str


class ProvidersResponse(BaseModel):
    """Response containing available providers."""
    providers: list[ProviderInfo]
    current: str


class UpdateProviderRequest(BaseModel):
    """Request to update the API provider."""
    provider: str
    api_key: Optional[str] = None


class UpdateProviderResponse(BaseModel):
    """Response after updating provider."""
    status: str
    provider: str


class ValidateKeyRequest(BaseModel):
    """Request to validate an API key."""
    provider: str
    api_key: str


class ValidateKeyResponse(BaseModel):
    """Response after validating API key."""
    valid: bool
    message: Optional[str] = None


# Define available providers
AVAILABLE_PROVIDERS = [
    ProviderInfo(
        name="claude",
        label="Claude (Anthropic)",
        description="Anthropic's Claude models including Claude 3.5 Sonnet and Claude 3 Opus",
    ),
    ProviderInfo(
        name="openai",
        label="OpenAI",
        description="OpenAI's GPT-4 and other models",
    ),
    ProviderInfo(
        name="azure",
        label="Azure OpenAI",
        description="Microsoft Azure hosted OpenAI models",
    ),
    ProviderInfo(
        name="ollama",
        label="Ollama",
        description="Local models via Ollama (no API key required)",
    ),
]


@router.get("/providers", response_model=ProvidersResponse)
async def get_providers():
    """Get available API providers and current selection."""
    settings = get_settings()
    return ProvidersResponse(
        providers=AVAILABLE_PROVIDERS,
        current=settings.llm.provider,
    )


@router.post("/provider", response_model=UpdateProviderResponse)
async def update_provider(request: UpdateProviderRequest):
    """Update the active API provider."""
    # Validate provider name
    valid_providers = [p.name for p in AVAILABLE_PROVIDERS]
    if request.provider not in valid_providers:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid provider. Must be one of: {', '.join(valid_providers)}",
        )

    # Note: In a production environment, you would persist this to a database
    # or configuration file and potentially reinitialize the LLM provider.
    # For now, we just acknowledge the request.

    return UpdateProviderResponse(
        status="success",
        provider=request.provider,
    )


@router.post("/validate-key", response_model=ValidateKeyResponse)
async def validate_api_key(request: ValidateKeyRequest):
    """Validate an API key for a given provider."""
    # Ollama doesn't require an API key
    if request.provider == "ollama":
        return ValidateKeyResponse(
            valid=True,
            message="Ollama does not require an API key",
        )

    # Basic validation - check if key is non-empty and has reasonable format
    if not request.api_key or len(request.api_key) < 10:
        return ValidateKeyResponse(
            valid=False,
            message="API key is too short or empty",
        )

    # Provider-specific format validation
    if request.provider == "claude":
        if not request.api_key.startswith("sk-ant-"):
            return ValidateKeyResponse(
                valid=False,
                message="Claude API keys typically start with 'sk-ant-'",
            )
    elif request.provider == "openai":
        if not request.api_key.startswith("sk-"):
            return ValidateKeyResponse(
                valid=False,
                message="OpenAI API keys typically start with 'sk-'",
            )

    # Note: In production, you might want to make a test API call
    # to fully validate the key works.

    return ValidateKeyResponse(
        valid=True,
        message="API key format appears valid",
    )
