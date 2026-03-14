"""Pydantic models/schemas for API validation."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


# ============ Session Schemas ============

class SessionCreate(BaseModel):
    """Schema for creating a new session."""
    title: str | None = None
    metadata: dict[str, Any] | None = None


class SessionUpdate(BaseModel):
    """Schema for updating a session."""
    title: str | None = None
    metadata: dict[str, Any] | None = None


class SessionResponse(BaseModel):
    """Schema for session response."""
    id: str
    title: str | None
    created_at: datetime
    updated_at: datetime | None
    message_count: int = 0

    model_config = ConfigDict(from_attributes=True)


# ============ Message Schemas ============

class MessageCreate(BaseModel):
    """Schema for creating a message."""
    role: str
    content: str
    tool_calls: list[dict] | None = None
    tool_call_id: str | None = None
    metadata: dict[str, Any] | None = None


class MessageResponse(BaseModel):
    """Schema for message response."""
    id: int
    session_id: str
    role: str
    content: str
    tool_calls: list[dict] | None = None
    tool_call_id: str | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ============ File Schemas ============

class FileUploadResponse(BaseModel):
    """Schema for file upload response."""
    id: str
    filename: str
    original_filename: str
    file_type: str
    file_size: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FileMetadata(BaseModel):
    """Schema for file metadata."""
    id: str
    filename: str
    original_filename: str
    file_type: str
    file_size: int
    session_id: str | None
    created_at: datetime


# ============ Simulation Schemas ============

class SimulationCreate(BaseModel):
    """Schema for creating a simulation."""
    compounds: list[str]
    property_package: str
    name: str | None = None


class StreamCreate(BaseModel):
    """Schema for creating a stream."""
    name: str
    temperature: float = Field(..., description="Temperature in Kelvin")
    pressure: float = Field(..., description="Pressure in Pascal")
    molar_flow: float = Field(..., description="Molar flow in mol/s")
    composition: dict[str, float] = Field(..., description="Mole fractions by compound")


class UnitOperationCreate(BaseModel):
    """Schema for creating a unit operation."""
    unit_type: str
    name: str
    specifications: dict[str, Any] = {}
    inlet_stream: str | None = None
    outlet_stream: str | None = None


class SensitivityVariable(BaseModel):
    """Schema for sensitivity analysis variable."""
    object_name: str
    property_name: str
    min_value: float
    max_value: float
    steps: int = 10


class SensitivityOutput(BaseModel):
    """Schema for sensitivity analysis output."""
    object_name: str
    property_name: str


class SensitivityCreate(BaseModel):
    """Schema for running sensitivity analysis."""
    variable: SensitivityVariable
    outputs: list[SensitivityOutput]


class SimulationResultResponse(BaseModel):
    """Schema for simulation result response."""
    id: int
    session_id: str
    name: str | None
    compounds: list[str]
    property_package: str
    converged: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ============ Stream Properties Schema ============

class StreamProperties(BaseModel):
    """Schema for stream thermodynamic properties."""
    temperature_K: float | None = None
    pressure_Pa: float | None = None
    molar_flow_mol_s: float | None = None
    mass_flow_kg_s: float | None = None
    vapor_fraction: float | None = None
    liquid_fraction: float | None = None
    molar_enthalpy_J_mol: float | None = None
    molar_entropy_J_mol_K: float | None = None
    density_kg_m3: float | None = None
    composition: dict[str, float] | None = None


# ============ RAG Schemas ============

class DocumentIngest(BaseModel):
    """Schema for document ingestion."""
    content: str
    source: str
    doc_type: str = "documentation"
    metadata: dict[str, Any] | None = None


class RAGQuery(BaseModel):
    """Schema for RAG query."""
    query: str
    filter_type: str = "all"
    top_k: int = 5


class RAGResult(BaseModel):
    """Schema for RAG query result."""
    content: str
    source: str
    doc_type: str
    score: float
    metadata: dict[str, Any] | None = None


# ============ Chat Schemas ============

class ChatMessage(BaseModel):
    """Schema for chat message."""
    message: str
    session_id: str | None = None


class ChatResponse(BaseModel):
    """Schema for chat response."""
    session_id: str
    response: str
    tool_results: list[dict] | None = None
    simulation_state: dict | None = None
    visualizations: list[dict] | None = None
    error: str | None = None


# ============ WebSocket Schemas ============

class WSMessage(BaseModel):
    """Schema for WebSocket incoming message."""
    type: str
    content: str | None = None
    data: dict[str, Any] | None = None


class WSEvent(BaseModel):
    """Schema for WebSocket outgoing event."""
    type: str
    content: str | None = None
    tool: str | None = None
    arguments: dict | None = None
    result: dict | None = None
    simulation_state: dict | None = None
    message: str | None = None
