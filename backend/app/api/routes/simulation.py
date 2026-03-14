"""Simulation management endpoints."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ...main import get_app_state

router = APIRouter(prefix="/api/simulation", tags=["simulation"])


class CreateSimulationRequest(BaseModel):
    """Request to create a new simulation."""
    session_id: str
    compounds: list[str]
    property_package: str
    name: str | None = None


class StreamRequest(BaseModel):
    """Request to create a material stream."""
    session_id: str
    name: str
    temperature: float  # K
    pressure: float  # Pa
    molar_flow: float  # mol/s
    composition: dict[str, float]


class UnitOperationRequest(BaseModel):
    """Request to add a unit operation."""
    session_id: str
    unit_type: str
    name: str
    specifications: dict = {}
    inlet_stream: str | None = None
    outlet_stream: str | None = None


class ConnectStreamsRequest(BaseModel):
    """Request to connect streams to a unit operation."""
    session_id: str
    unit_name: str
    inlet_streams: list[str] = []
    outlet_streams: list[str] = []


class SolveRequest(BaseModel):
    """Request to solve simulation."""
    session_id: str
    timeout: int = 120


class SensitivityRequest(BaseModel):
    """Request for sensitivity analysis."""
    session_id: str
    variable: dict  # {object_name, property_name, min_value, max_value, steps}
    outputs: list[dict]  # [{object_name, property_name}, ...]


@router.post("/create")
async def create_simulation(request: CreateSimulationRequest):
    """Create a new DWSIM simulation."""
    state = get_app_state()

    if not state.executor:
        raise HTTPException(status_code=503, detail="Simulation executor not available")

    result = await state.executor.create_simulation(
        session_id=request.session_id,
        compounds=request.compounds,
        property_package=request.property_package,
        name=request.name,
    )

    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Failed to create simulation"))

    return result


@router.post("/stream")
async def create_stream(request: StreamRequest):
    """Create a material stream in the simulation."""
    state = get_app_state()

    if not state.executor:
        raise HTTPException(status_code=503, detail="Simulation executor not available")

    result = await state.executor.create_stream(
        session_id=request.session_id,
        name=request.name,
        temperature=request.temperature,
        pressure=request.pressure,
        molar_flow=request.molar_flow,
        composition=request.composition,
    )

    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Failed to create stream"))

    return result


@router.post("/unit-operation")
async def add_unit_operation(request: UnitOperationRequest):
    """Add a unit operation to the simulation."""
    state = get_app_state()

    if not state.executor:
        raise HTTPException(status_code=503, detail="Simulation executor not available")

    result = await state.executor.add_unit_operation(
        session_id=request.session_id,
        unit_type=request.unit_type,
        name=request.name,
        specifications=request.specifications,
        inlet_stream=request.inlet_stream,
        outlet_stream=request.outlet_stream,
    )

    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Failed to add unit operation"))

    return result


@router.post("/connect-streams")
async def connect_streams(request: ConnectStreamsRequest):
    """Connect streams to a unit operation."""
    state = get_app_state()

    if not state.executor:
        raise HTTPException(status_code=503, detail="Simulation executor not available")

    result = await state.executor.connect_streams(
        session_id=request.session_id,
        unit_name=request.unit_name,
        inlet_streams=request.inlet_streams,
        outlet_streams=request.outlet_streams,
    )

    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Failed to connect streams"))

    return result


@router.post("/solve")
async def solve_simulation(request: SolveRequest):
    """Solve the current simulation."""
    state = get_app_state()

    if not state.executor:
        raise HTTPException(status_code=503, detail="Simulation executor not available")

    result = await state.executor.solve(
        session_id=request.session_id,
        timeout=request.timeout,
    )

    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Failed to solve simulation"))

    return result


@router.post("/sensitivity")
async def run_sensitivity(request: SensitivityRequest):
    """Run sensitivity analysis."""
    state = get_app_state()

    if not state.executor:
        raise HTTPException(status_code=503, detail="Simulation executor not available")

    result = await state.executor.run_sensitivity(
        session_id=request.session_id,
        variable=request.variable,
        outputs=request.outputs,
    )

    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Failed to run sensitivity analysis"))

    return result


@router.get("/{session_id}/state")
async def get_simulation_state(session_id: str):
    """Get current simulation state."""
    state = get_app_state()

    if not state.executor:
        raise HTTPException(status_code=503, detail="Simulation executor not available")

    sim_state = state.executor.get_state(session_id)

    if not sim_state:
        return {
            "compounds": [],
            "property_package": None,
            "streams": [],
            "unit_operations": [],
            "solved": False,
        }

    return sim_state


@router.get("/{session_id}/stream/{stream_name}")
async def get_stream_properties(session_id: str, stream_name: str):
    """Get properties of a specific stream."""
    state = get_app_state()

    if not state.executor:
        raise HTTPException(status_code=503, detail="Simulation executor not available")

    result = await state.executor.get_stream_properties(
        session_id=session_id,
        stream_name=stream_name,
    )

    if not result.get("success"):
        raise HTTPException(status_code=404, detail=result.get("error", "Stream not found"))

    return result


@router.delete("/{session_id}")
async def clear_simulation(session_id: str):
    """Clear a simulation session."""
    state = get_app_state()

    if state.executor:
        state.executor.clear_session(session_id)

    return {"status": "cleared", "session_id": session_id}


@router.get("/compounds/search")
async def search_compounds(query: str, limit: int = 20):
    """Search for compounds in the DWSIM database."""
    state = get_app_state()

    if not state.executor:
        raise HTTPException(status_code=503, detail="Simulation executor not available")

    result = await state.executor.search_compounds(
        query=query,
        limit=limit,
    )

    return result


@router.get("/property-packages")
async def list_property_packages():
    """List available property packages."""
    return {
        "packages": [
            {
                "name": "NRTL",
                "category": "Activity Coefficient",
                "description": "Non-Random Two-Liquid model for polar/non-ideal mixtures",
            },
            {
                "name": "UNIQUAC",
                "category": "Activity Coefficient",
                "description": "Universal Quasi-Chemical model for non-ideal mixtures",
            },
            {
                "name": "Wilson",
                "category": "Activity Coefficient",
                "description": "Wilson equation for miscible liquid systems",
            },
            {
                "name": "UNIFAC",
                "category": "Activity Coefficient",
                "description": "UNIFAC group contribution method",
            },
            {
                "name": "Peng-Robinson",
                "category": "Equation of State",
                "description": "Cubic EOS for hydrocarbons and natural gas",
            },
            {
                "name": "SRK",
                "category": "Equation of State",
                "description": "Soave-Redlich-Kwong EOS",
            },
            {
                "name": "Steam Tables",
                "category": "Specialized",
                "description": "IAPWS-IF97 for water/steam systems",
            },
            {
                "name": "CoolProp",
                "category": "Specialized",
                "description": "High-accuracy pure fluid properties",
            },
        ]
    }
