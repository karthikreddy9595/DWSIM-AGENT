"""
HTTP REST API Server for DWSIM Simulation.

This server exposes DWSIM simulation capabilities as REST endpoints,
enabling LLMs to autonomously control chemical process simulations.

Run with:
    cd D:\\Repositories\\dwsim-agent\\backend
    uv run python -m app.mcp.http_server

Server will be available at: http://localhost:8100
API documentation at: http://localhost:8100/docs
"""

import asyncio
import json
import logging
import math
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field


def sanitize_for_json(obj: Any) -> Any:
    """Recursively sanitize an object for JSON serialization.

    Converts NaN, Infinity, -Infinity to None (null in JSON).
    """
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    elif isinstance(obj, dict):
        return {k: sanitize_for_json(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [sanitize_for_json(item) for item in obj]
    elif isinstance(obj, tuple):
        return [sanitize_for_json(item) for item in obj]
    else:
        return obj


class SafeJSONResponse(JSONResponse):
    """JSON response that handles NaN and Infinity values."""

    def render(self, content: Any) -> bytes:
        sanitized = sanitize_for_json(content)
        return json.dumps(
            sanitized,
            ensure_ascii=False,
            allow_nan=False,
            indent=None,
            separators=(",", ":"),
        ).encode("utf-8")

# Add paths
DWSIMPY_PATH = r"D:\Repositories\DWSIM\dwsimpy"
parent_path = str(Path(DWSIMPY_PATH).parent)
if parent_path not in sys.path:
    sys.path.insert(0, parent_path)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Import the DWSIM manager - use inline import to avoid mcp dependency
# from app.mcp.mcp_server import DWSIMManager
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field


@dataclass
class SimulationSession:
    """Container for a simulation session."""
    simulation: Any
    streams: dict[str, Any] = field(default_factory=dict)
    unit_operations: dict[str, Any] = field(default_factory=dict)
    compounds: list[str] = field(default_factory=list)
    property_package: str = ""
    solved: bool = False
    name: str = ""
    file_path: str | None = None


class DWSIMManager:
    """Manages DWSIM simulations."""

    def __init__(self, dwsimpy_path: str = DWSIMPY_PATH, dwsim_path: str | None = None):
        self.dwsimpy_path = dwsimpy_path
        self.dwsim_path = dwsim_path
        self._sessions: dict[str, SimulationSession] = {}
        self._executor = ThreadPoolExecutor(max_workers=4)
        self._dw = None
        self._initialized = False
        self._default_session = "default"

    def _get_dwsimpy(self):
        """Lazy load and initialize dwsimpy."""
        if self._dw is None:
            try:
                import dwsimpy as dw
                self._dw = dw
                logger.info("dwsimpy module loaded successfully")
            except ImportError as e:
                logger.error(f"Failed to import dwsimpy: {e}")
                raise ImportError(f"dwsimpy not found at {self.dwsimpy_path}") from e

        if not self._initialized:
            try:
                if self.dwsim_path:
                    self._dw.init(self.dwsim_path)
                else:
                    self._dw.init()
                self._initialized = True
                logger.info("DWSIM initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize DWSIM: {e}")
                raise
        return self._dw

    async def _run_async(self, func, *args, **kwargs):
        """Run a blocking function in thread pool."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(self._executor, lambda: func(*args, **kwargs))

    def _get_session(self, session_id: str | None = None) -> SimulationSession | None:
        return self._sessions.get(session_id or self._default_session)

    async def search_compounds(self, query: str, limit: int = 20) -> dict:
        def _search():
            dw = self._get_dwsimpy()
            from dwsimpy.thermo import search_compounds
            matches = search_compounds(query, limit)
            # search_compounds returns list of strings (compound names)
            return matches
        try:
            results = await self._run_async(_search)
            return {"success": True, "query": query, "count": len(results), "compounds": results}
        except Exception as e:
            logger.exception(f"search_compounds failed: {e}")
            return {"success": False, "error": str(e)}

    async def get_compound_info(self, name: str) -> dict:
        def _get():
            dw = self._get_dwsimpy()
            from dwsimpy.thermo import get_compound_info
            info = get_compound_info(name)
            if info is None:
                return None
            return {"name": info.name, "cas_number": info.cas_number, "formula": info.formula,
                    "molecular_weight_kg_mol": info.molecular_weight,
                    "normal_boiling_point_K": info.normal_boiling_point,
                    "critical_temperature_K": info.critical_temperature,
                    "critical_pressure_Pa": info.critical_pressure,
                    "acentric_factor": info.acentric_factor}
        try:
            info = await self._run_async(_get)
            if info is None:
                return {"success": False, "error": f"Compound '{name}' not found"}
            return {"success": True, "compound": info}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def create_simulation(self, compounds: list[str], property_package: str, name: str | None = None, session_id: str | None = None) -> dict:
        sid = session_id or self._default_session
        def _create():
            dw = self._get_dwsimpy()
            sim = dw.Simulation()
            sim.add_compounds(compounds)
            sim.set_property_package(property_package)
            return sim
        try:
            sim = await self._run_async(_create)
            sim_name = name or f"Simulation_{sid[:8]}"
            self._sessions[sid] = SimulationSession(simulation=sim, compounds=compounds, property_package=property_package, name=sim_name)
            return {"success": True, "name": sim_name, "compounds": compounds, "property_package": property_package}
        except Exception as e:
            logger.exception(f"create_simulation failed: {e}")
            return {"success": False, "error": str(e)}

    async def load_simulation(self, file_path: str, session_id: str | None = None) -> dict:
        sid = session_id or self._default_session
        def _load():
            dw = self._get_dwsimpy()
            sim = dw.Simulation()
            sim.load(file_path)
            return sim, sim.compounds, sim.property_package
        try:
            abs_path = str(Path(file_path).resolve())
            sim, compounds, prop_pkg = await self._run_async(_load)
            self._sessions[sid] = SimulationSession(simulation=sim, compounds=compounds, property_package=prop_pkg, file_path=abs_path, name=Path(file_path).stem)
            return {"success": True, "file_path": abs_path, "compounds": compounds, "property_package": prop_pkg}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def save_simulation(self, file_path: str, compress: bool = True, session_id: str | None = None) -> dict:
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists"}
        def _save():
            abs_path = str(Path(file_path).resolve())
            session.simulation.save(abs_path, compress=compress)
            return abs_path
        try:
            saved_path = await self._run_async(_save)
            return {"success": True, "file_path": saved_path}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def solve_simulation(self, timeout: int = 300, session_id: str | None = None) -> dict:
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists"}
        def _solve():
            result = session.simulation.solve(timeout=timeout)
            stream_results = {}
            for name, stream in session.streams.items():
                try:
                    stream_results[name] = {"temperature_K": stream.temperature, "pressure_Pa": stream.pressure,
                                            "molar_flow_mol_s": stream.molar_flow, "vapor_fraction": stream.vapor_fraction,
                                            "enthalpy_J_mol": stream.enthalpy, "composition": stream.composition}
                except Exception as e:
                    stream_results[name] = {"error": str(e)}
            return result, stream_results
        try:
            result, stream_results = await self._run_async(_solve)
            session.solved = result.success
            return {"success": result.success, "converged": result.success, "iterations": result.iterations,
                    "errors": result.errors if not result.success else [], "streams": stream_results}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def create_material_stream(self, name: str, temperature: float, pressure: float, molar_flow: float,
                                     composition: dict[str, float], session_id: str | None = None) -> dict:
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists"}
        def _create():
            stream = session.simulation.create_material_stream(name)
            stream.temperature = temperature
            stream.pressure = pressure
            stream.molar_flow = molar_flow
            stream.composition = composition
            return stream
        try:
            stream = await self._run_async(_create)
            session.streams[name] = stream
            return {"success": True, "name": name, "temperature_K": temperature, "pressure_Pa": pressure,
                    "molar_flow_mol_s": molar_flow, "composition": composition}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def modify_stream(self, stream_name: str, temperature: float | None = None, pressure: float | None = None,
                           molar_flow: float | None = None, composition: dict[str, float] | None = None,
                           session_id: str | None = None) -> dict:
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists"}
        stream = session.streams.get(stream_name)
        if not stream:
            return {"success": False, "error": f"Stream '{stream_name}' not found"}
        def _modify():
            modified = []
            if temperature is not None:
                stream.temperature = temperature
                modified.append(f"temperature={temperature}K")
            if pressure is not None:
                stream.pressure = pressure
                modified.append(f"pressure={pressure}Pa")
            if molar_flow is not None:
                stream.molar_flow = molar_flow
                modified.append(f"molar_flow={molar_flow}mol/s")
            if composition is not None:
                stream.composition = composition
                modified.append("composition updated")
            return {"temperature_K": stream.temperature, "pressure_Pa": stream.pressure,
                    "molar_flow_mol_s": stream.molar_flow, "composition": stream.composition}, modified
        try:
            props, modified = await self._run_async(_modify)
            return {"success": True, "stream_name": stream_name, "modified": modified, "properties": props}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def get_stream_properties(self, stream_name: str, session_id: str | None = None) -> dict:
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists"}
        stream = session.streams.get(stream_name)
        if not stream:
            return {"success": False, "error": f"Stream '{stream_name}' not found"}
        def _get():
            return {"temperature_K": stream.temperature, "pressure_Pa": stream.pressure, "molar_flow_mol_s": stream.molar_flow,
                    "mass_flow_kg_s": stream.mass_flow, "volumetric_flow_m3_s": stream.volumetric_flow,
                    "vapor_fraction": stream.vapor_fraction, "liquid_fraction": stream.liquid_fraction,
                    "enthalpy_J_mol": stream.enthalpy, "entropy_J_mol_K": stream.entropy,
                    "density_kg_m3": stream.density, "molecular_weight_kg_mol": stream.molecular_weight,
                    "composition": stream.composition}
        try:
            props = await self._run_async(_get)
            return {"success": True, "stream_name": stream_name, "properties": props}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def add_heater(self, name: str, outlet_temperature: float | None = None, heat_duty: float | None = None,
                        efficiency: float = 1.0, inlet_stream: str | None = None, outlet_stream: str | None = None,
                        session_id: str | None = None) -> dict:
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create a simulation first."}

        # Check if inlet stream exists before proceeding
        warnings = []
        if inlet_stream and inlet_stream not in session.streams:
            warnings.append(f"Inlet stream '{inlet_stream}' not found. Available streams: {list(session.streams.keys())}. Create the stream first.")

        def _add():
            heater = session.simulation.add_heater(name)
            heater.efficiency = efficiency
            if outlet_temperature is not None:
                heater.outlet_temperature = outlet_temperature
            elif heat_duty is not None:
                heater.heat_duty = heat_duty
            inlet_connected = False
            if inlet_stream and inlet_stream in session.streams:
                heater.connect_inlet(session.streams[inlet_stream])
                inlet_connected = True
            outlet_connected = False
            if outlet_stream:
                out = session.simulation.create_material_stream(outlet_stream)
                heater.connect_outlet(out)
                session.streams[outlet_stream] = out
                outlet_connected = True
            return heater, inlet_connected, outlet_connected
        try:
            heater, inlet_connected, outlet_connected = await self._run_async(_add)
            session.unit_operations[name] = heater
            result = {"success": True, "name": name, "type": "heater"}
            if inlet_stream:
                result["inlet_stream"] = inlet_stream
                result["inlet_connected"] = inlet_connected
            if outlet_stream:
                result["outlet_stream"] = outlet_stream
                result["outlet_connected"] = outlet_connected
            if warnings:
                result["warnings"] = warnings
            return result
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def add_cooler(self, name: str, outlet_temperature: float | None = None, heat_duty: float | None = None,
                        efficiency: float = 1.0, inlet_stream: str | None = None, outlet_stream: str | None = None,
                        session_id: str | None = None) -> dict:
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create a simulation first."}

        warnings = []
        if inlet_stream and inlet_stream not in session.streams:
            warnings.append(f"Inlet stream '{inlet_stream}' not found. Available streams: {list(session.streams.keys())}. Create the stream first.")

        def _add():
            cooler = session.simulation.add_cooler(name)
            cooler.efficiency = efficiency
            if outlet_temperature is not None:
                cooler.outlet_temperature = outlet_temperature
            elif heat_duty is not None:
                cooler.heat_duty = -abs(heat_duty)
            inlet_connected = False
            if inlet_stream and inlet_stream in session.streams:
                cooler.connect_inlet(session.streams[inlet_stream])
                inlet_connected = True
            outlet_connected = False
            if outlet_stream:
                out = session.simulation.create_material_stream(outlet_stream)
                cooler.connect_outlet(out)
                session.streams[outlet_stream] = out
                outlet_connected = True
            return cooler, inlet_connected, outlet_connected
        try:
            cooler, inlet_connected, outlet_connected = await self._run_async(_add)
            session.unit_operations[name] = cooler
            result = {"success": True, "name": name, "type": "cooler"}
            if inlet_stream:
                result["inlet_stream"] = inlet_stream
                result["inlet_connected"] = inlet_connected
            if outlet_stream:
                result["outlet_stream"] = outlet_stream
                result["outlet_connected"] = outlet_connected
            if warnings:
                result["warnings"] = warnings
            return result
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def add_pump(self, name: str, outlet_pressure: float | None = None, pressure_increase: float | None = None,
                      efficiency: float = 0.75, inlet_stream: str | None = None, outlet_stream: str | None = None,
                      session_id: str | None = None) -> dict:
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create a simulation first."}

        warnings = []
        if inlet_stream and inlet_stream not in session.streams:
            warnings.append(f"Inlet stream '{inlet_stream}' not found. Available streams: {list(session.streams.keys())}. Create the stream first.")

        def _add():
            pump = session.simulation.add_pump(name)
            pump.efficiency = efficiency
            if outlet_pressure is not None:
                pump.outlet_pressure = outlet_pressure
            elif pressure_increase is not None:
                pump.pressure_increase = pressure_increase
            inlet_connected = False
            if inlet_stream and inlet_stream in session.streams:
                pump.connect_inlet(session.streams[inlet_stream])
                inlet_connected = True
            outlet_connected = False
            if outlet_stream:
                out = session.simulation.create_material_stream(outlet_stream)
                pump.connect_outlet(out)
                session.streams[outlet_stream] = out
                outlet_connected = True
            return pump, inlet_connected, outlet_connected
        try:
            pump, inlet_connected, outlet_connected = await self._run_async(_add)
            session.unit_operations[name] = pump
            result = {"success": True, "name": name, "type": "pump"}
            if inlet_stream:
                result["inlet_stream"] = inlet_stream
                result["inlet_connected"] = inlet_connected
            if outlet_stream:
                result["outlet_stream"] = outlet_stream
                result["outlet_connected"] = outlet_connected
            if warnings:
                result["warnings"] = warnings
            return result
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def add_valve(self, name: str, outlet_pressure: float | None = None, pressure_drop: float | None = None,
                       inlet_stream: str | None = None, outlet_stream: str | None = None,
                       session_id: str | None = None) -> dict:
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create a simulation first."}

        warnings = []
        if inlet_stream and inlet_stream not in session.streams:
            warnings.append(f"Inlet stream '{inlet_stream}' not found. Available streams: {list(session.streams.keys())}. Create the stream first.")

        def _add():
            valve = session.simulation.add_valve(name)
            if outlet_pressure is not None:
                valve.outlet_pressure = outlet_pressure
            elif pressure_drop is not None:
                valve.pressure_drop = pressure_drop
            inlet_connected = False
            if inlet_stream and inlet_stream in session.streams:
                valve.connect_inlet(session.streams[inlet_stream])
                inlet_connected = True
            outlet_connected = False
            if outlet_stream:
                out = session.simulation.create_material_stream(outlet_stream)
                valve.connect_outlet(out)
                session.streams[outlet_stream] = out
                outlet_connected = True
            return valve, inlet_connected, outlet_connected
        try:
            valve, inlet_connected, outlet_connected = await self._run_async(_add)
            session.unit_operations[name] = valve
            result = {"success": True, "name": name, "type": "valve"}
            if inlet_stream:
                result["inlet_stream"] = inlet_stream
                result["inlet_connected"] = inlet_connected
            if outlet_stream:
                result["outlet_stream"] = outlet_stream
                result["outlet_connected"] = outlet_connected
            if warnings:
                result["warnings"] = warnings
            return result
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def add_mixer(self, name: str, inlet_streams: list[str] | None = None, outlet_stream: str | None = None,
                       pressure_calculation: str = "Minimum", session_id: str | None = None) -> dict:
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists"}
        def _add():
            mixer = session.simulation.add_mixer(name)
            mixer.pressure_calculation = pressure_calculation
            if inlet_streams:
                for sn in inlet_streams:
                    if sn in session.streams:
                        mixer.add_inlet(session.streams[sn])
            if outlet_stream:
                out = session.simulation.create_material_stream(outlet_stream)
                mixer.connect_outlet(out)
                session.streams[outlet_stream] = out
            return mixer
        try:
            mixer = await self._run_async(_add)
            session.unit_operations[name] = mixer
            return {"success": True, "name": name, "type": "mixer"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def add_splitter(self, name: str, split_ratios: list[float], inlet_stream: str | None = None,
                          outlet_streams: list[str] | None = None, session_id: str | None = None) -> dict:
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists"}
        def _add():
            splitter = session.simulation.add_splitter(name)
            splitter.split_ratios = split_ratios
            if inlet_stream and inlet_stream in session.streams:
                splitter.connect_inlet(session.streams[inlet_stream])
            if outlet_streams:
                for i, sn in enumerate(outlet_streams):
                    out = session.simulation.create_material_stream(sn)
                    splitter.connect_outlet(out, port_index=i)
                    session.streams[sn] = out
            return splitter
        try:
            splitter = await self._run_async(_add)
            session.unit_operations[name] = splitter
            return {"success": True, "name": name, "type": "splitter"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def add_flash(self, name: str, temperature: float | None = None, pressure: float | None = None,
                       heat_duty: float | None = None, inlet_stream: str | None = None,
                       vapor_outlet: str | None = None, liquid_outlet: str | None = None,
                       session_id: str | None = None) -> dict:
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists"}
        def _add():
            flash = session.simulation.add_flash(name)
            if temperature is not None:
                flash.temperature = temperature
            if pressure is not None:
                flash.pressure = pressure
            if heat_duty is not None:
                flash.heat_duty = heat_duty
            if inlet_stream and inlet_stream in session.streams:
                flash.connect_inlet(session.streams[inlet_stream])
            if vapor_outlet:
                vap = session.simulation.create_material_stream(vapor_outlet)
                flash.vapor_outlet = vap
                session.streams[vapor_outlet] = vap
            if liquid_outlet:
                liq = session.simulation.create_material_stream(liquid_outlet)
                flash.liquid_outlet = liq
                session.streams[liquid_outlet] = liq
            return flash
        try:
            flash = await self._run_async(_add)
            session.unit_operations[name] = flash
            return {"success": True, "name": name, "type": "flash"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def connect_streams(self, unit_name: str, inlet_streams: list[str] | None = None,
                             outlet_streams: list[str] | None = None, session_id: str | None = None) -> dict:
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists"}
        unit = session.unit_operations.get(unit_name)
        if not unit:
            return {"success": False, "error": f"Unit '{unit_name}' not found"}
        def _connect():
            connected = []
            if inlet_streams:
                for i, sn in enumerate(inlet_streams):
                    if sn in session.streams:
                        unit.connect_inlet(session.streams[sn], port_index=i)
                        connected.append(f"inlet: {sn}")
            if outlet_streams:
                for i, sn in enumerate(outlet_streams):
                    if sn in session.streams:
                        unit.connect_outlet(session.streams[sn], port_index=i)
                        connected.append(f"outlet: {sn}")
            return connected
        try:
            connected = await self._run_async(_connect)
            return {"success": True, "unit_name": unit_name, "connected": connected}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def get_simulation_state(self, session_id: str | None = None) -> dict:
        session = self._get_session(session_id)
        if not session:
            return {"success": True, "has_simulation": False, "message": "No simulation loaded"}
        return {"success": True, "has_simulation": True, "name": session.name, "compounds": session.compounds,
                "property_package": session.property_package, "streams": list(session.streams.keys()),
                "unit_operations": list(session.unit_operations.keys()), "solved": session.solved}

    def shutdown(self):
        self._executor.shutdown(wait=True)
        for sid in list(self._sessions.keys()):
            try:
                if self._sessions[sid].simulation:
                    self._sessions[sid].simulation.close()
            except:
                pass
        self._sessions.clear()


# ==================== PYDANTIC MODELS ====================

class ToolCall(BaseModel):
    """Request model for executing any tool."""
    tool_name: str = Field(..., description="Name of the tool to execute")
    arguments: dict[str, Any] = Field(default_factory=dict, description="Tool arguments")


class ToolDefinition(BaseModel):
    """Definition of an available tool."""
    name: str
    description: str
    parameters: dict[str, Any]


class SearchCompoundsRequest(BaseModel):
    query: str = Field(..., description="Search query (partial match)")
    limit: int = Field(default=20, description="Maximum number of results")


class GetCompoundInfoRequest(BaseModel):
    name: str = Field(..., description="Exact compound name")


class CreateSimulationRequest(BaseModel):
    compounds: list[str] = Field(..., description="List of compound names")
    property_package: str = Field(..., description="Thermodynamic property package (NRTL, Peng-Robinson, SRK, etc.)")
    name: str | None = Field(default=None, description="Optional simulation name")


class LoadSimulationRequest(BaseModel):
    file_path: str = Field(..., description="Path to simulation file")


class SaveSimulationRequest(BaseModel):
    file_path: str = Field(..., description="Output file path")
    compress: bool = Field(default=True, description="Whether to compress")


class CreateStreamRequest(BaseModel):
    name: str = Field(..., description="Stream name")
    temperature: float = Field(..., description="Temperature in Kelvin")
    pressure: float = Field(..., description="Pressure in Pascal")
    molar_flow: float = Field(..., description="Molar flow rate in mol/s")
    composition: dict[str, float] = Field(..., description="Mole fractions {compound: fraction}")


class ModifyStreamRequest(BaseModel):
    stream_name: str = Field(..., description="Name of stream to modify")
    temperature: float | None = Field(default=None, description="New temperature in Kelvin")
    pressure: float | None = Field(default=None, description="New pressure in Pascal")
    molar_flow: float | None = Field(default=None, description="New molar flow in mol/s")
    composition: dict[str, float] | None = Field(default=None, description="New composition")


class GetStreamPropertiesRequest(BaseModel):
    stream_name: str = Field(..., description="Name of stream")


class AddHeaterRequest(BaseModel):
    name: str = Field(..., description="Heater name (e.g., 'E-101')")
    outlet_temperature: float | None = Field(default=None, description="Target outlet temperature in K")
    heat_duty: float | None = Field(default=None, description="Heat added in Watts")
    efficiency: float = Field(default=1.0, description="Efficiency 0-1")
    inlet_stream: str | None = Field(default=None, description="Inlet stream name")
    outlet_stream: str | None = Field(default=None, description="Outlet stream name")


class AddCoolerRequest(BaseModel):
    name: str = Field(..., description="Cooler name")
    outlet_temperature: float | None = Field(default=None, description="Target outlet temperature in K")
    heat_duty: float | None = Field(default=None, description="Heat removed in Watts")
    efficiency: float = Field(default=1.0, description="Efficiency 0-1")
    inlet_stream: str | None = Field(default=None, description="Inlet stream name")
    outlet_stream: str | None = Field(default=None, description="Outlet stream name")


class AddPumpRequest(BaseModel):
    name: str = Field(..., description="Pump name")
    outlet_pressure: float | None = Field(default=None, description="Outlet pressure in Pa")
    pressure_increase: float | None = Field(default=None, description="Pressure increase in Pa")
    efficiency: float = Field(default=0.75, description="Efficiency 0-1")
    inlet_stream: str | None = Field(default=None, description="Inlet stream name")
    outlet_stream: str | None = Field(default=None, description="Outlet stream name")


class AddValveRequest(BaseModel):
    name: str = Field(..., description="Valve name")
    outlet_pressure: float | None = Field(default=None, description="Outlet pressure in Pa")
    pressure_drop: float | None = Field(default=None, description="Pressure drop in Pa")
    inlet_stream: str | None = Field(default=None, description="Inlet stream name")
    outlet_stream: str | None = Field(default=None, description="Outlet stream name")


class AddMixerRequest(BaseModel):
    name: str = Field(..., description="Mixer name")
    inlet_streams: list[str] | None = Field(default=None, description="Inlet stream names")
    outlet_stream: str | None = Field(default=None, description="Outlet stream name")
    pressure_calculation: str = Field(default="Minimum", description="Minimum, Maximum, or Average")


class AddSplitterRequest(BaseModel):
    name: str = Field(..., description="Splitter name")
    split_ratios: list[float] = Field(..., description="Split fractions (must sum to 1)")
    inlet_stream: str | None = Field(default=None, description="Inlet stream name")
    outlet_streams: list[str] | None = Field(default=None, description="Outlet stream names")


class AddFlashRequest(BaseModel):
    name: str = Field(..., description="Flash drum name")
    temperature: float | None = Field(default=None, description="Flash temperature in K")
    pressure: float | None = Field(default=None, description="Flash pressure in Pa")
    heat_duty: float | None = Field(default=None, description="Heat duty in Watts")
    inlet_stream: str | None = Field(default=None, description="Inlet stream name")
    vapor_outlet: str | None = Field(default=None, description="Vapor outlet stream name")
    liquid_outlet: str | None = Field(default=None, description="Liquid outlet stream name")


class ConnectStreamsRequest(BaseModel):
    unit_name: str = Field(..., description="Unit operation name")
    inlet_streams: list[str] | None = Field(default=None, description="Inlet stream names")
    outlet_streams: list[str] | None = Field(default=None, description="Outlet stream names")


class SolveRequest(BaseModel):
    timeout: int = Field(default=300, description="Maximum solve time in seconds")


# ==================== GLOBAL MANAGER ====================

manager: DWSIMManager | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifecycle."""
    global manager
    logger.info("Starting DWSIM HTTP Server...")
    manager = DWSIMManager()
    yield
    logger.info("Shutting down DWSIM HTTP Server...")
    if manager:
        manager.shutdown()


# ==================== FASTAPI APP ====================

app = FastAPI(
    title="DWSIM Simulation API",
    description="""
REST API for controlling DWSIM chemical process simulations.

## Overview
This API allows LLMs and applications to autonomously control DWSIM simulations.
All values use SI units: temperature in Kelvin, pressure in Pascal, flow in mol/s.

## Workflow
1. **Create simulation** with compounds and property package
2. **Create streams** with thermodynamic conditions
3. **Add unit operations** (heaters, pumps, etc.)
4. **Connect streams** to unit operations
5. **Solve** the simulation
6. **Get results** from stream properties

## For LLM Integration
- Call `/tools` to get all available operations
- Call `/execute` with tool_name and arguments
- Or use individual endpoints for each operation
    """,
    version="1.0.0",
    lifespan=lifespan,
    default_response_class=SafeJSONResponse,  # Handle NaN/Infinity in responses
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==================== TOOL DISCOVERY ENDPOINT ====================

@app.get("/tools", response_model=list[ToolDefinition], tags=["Discovery"])
async def get_available_tools():
    """
    Get all available DWSIM tools.

    Use this endpoint to discover what operations are available.
    The LLM can use this to understand what tools to call for a given user request.
    """
    return [
        ToolDefinition(
            name="search_compounds",
            description="Search for chemical compounds in the DWSIM database by name. Use this to find correct compound names.",
            parameters={
                "query": {"type": "string", "description": "Search query (partial match)"},
                "limit": {"type": "integer", "description": "Max results (default 20)"},
            },
        ),
        ToolDefinition(
            name="get_compound_info",
            description="Get detailed thermodynamic information about a compound (molecular weight, boiling point, critical properties).",
            parameters={
                "name": {"type": "string", "description": "Exact compound name"},
            },
        ),
        ToolDefinition(
            name="create_simulation",
            description="Create a new DWSIM simulation. Must be called first before adding streams or units.",
            parameters={
                "compounds": {"type": "array", "description": "List of compound names"},
                "property_package": {"type": "string", "description": "NRTL, Peng-Robinson, SRK, Steam Tables, etc."},
                "name": {"type": "string", "description": "Optional simulation name"},
            },
        ),
        ToolDefinition(
            name="load_simulation",
            description="Load an existing DWSIM simulation from file (.dwxmz, .dwxml).",
            parameters={
                "file_path": {"type": "string", "description": "Path to simulation file"},
            },
        ),
        ToolDefinition(
            name="save_simulation",
            description="Save the current simulation to a file.",
            parameters={
                "file_path": {"type": "string", "description": "Output file path"},
                "compress": {"type": "boolean", "description": "Compress file (default true)"},
            },
        ),
        ToolDefinition(
            name="create_stream",
            description="Create a material stream with thermodynamic conditions. Use SI units: K, Pa, mol/s.",
            parameters={
                "name": {"type": "string", "description": "Stream name"},
                "temperature": {"type": "number", "description": "Temperature in Kelvin"},
                "pressure": {"type": "number", "description": "Pressure in Pascal"},
                "molar_flow": {"type": "number", "description": "Molar flow in mol/s"},
                "composition": {"type": "object", "description": "Mole fractions {compound: fraction}"},
            },
        ),
        ToolDefinition(
            name="modify_stream",
            description="Modify properties of an existing stream. Use this to CHANGE TEMPERATURE, pressure, flow, or composition.",
            parameters={
                "stream_name": {"type": "string", "description": "Name of stream to modify"},
                "temperature": {"type": "number", "description": "New temperature in Kelvin"},
                "pressure": {"type": "number", "description": "New pressure in Pascal"},
                "molar_flow": {"type": "number", "description": "New molar flow in mol/s"},
                "composition": {"type": "object", "description": "New composition"},
            },
        ),
        ToolDefinition(
            name="get_stream_properties",
            description="Get all thermodynamic properties of a stream (T, P, composition, enthalpy, density, etc.).",
            parameters={
                "stream_name": {"type": "string", "description": "Stream name"},
            },
        ),
        ToolDefinition(
            name="add_heater",
            description="Add a heater to increase stream temperature. Specify outlet_temperature OR heat_duty.",
            parameters={
                "name": {"type": "string", "description": "Heater name"},
                "outlet_temperature": {"type": "number", "description": "Target temperature in K"},
                "heat_duty": {"type": "number", "description": "Heat added in Watts"},
                "inlet_stream": {"type": "string", "description": "Inlet stream name"},
                "outlet_stream": {"type": "string", "description": "Outlet stream name"},
            },
        ),
        ToolDefinition(
            name="add_cooler",
            description="Add a cooler to decrease stream temperature.",
            parameters={
                "name": {"type": "string", "description": "Cooler name"},
                "outlet_temperature": {"type": "number", "description": "Target temperature in K"},
                "inlet_stream": {"type": "string", "description": "Inlet stream name"},
                "outlet_stream": {"type": "string", "description": "Outlet stream name"},
            },
        ),
        ToolDefinition(
            name="add_pump",
            description="Add a pump to increase liquid pressure.",
            parameters={
                "name": {"type": "string", "description": "Pump name"},
                "outlet_pressure": {"type": "number", "description": "Outlet pressure in Pa"},
                "inlet_stream": {"type": "string", "description": "Inlet stream name"},
                "outlet_stream": {"type": "string", "description": "Outlet stream name"},
            },
        ),
        ToolDefinition(
            name="add_valve",
            description="Add a valve for pressure reduction (throttling).",
            parameters={
                "name": {"type": "string", "description": "Valve name"},
                "outlet_pressure": {"type": "number", "description": "Outlet pressure in Pa"},
                "inlet_stream": {"type": "string", "description": "Inlet stream name"},
                "outlet_stream": {"type": "string", "description": "Outlet stream name"},
            },
        ),
        ToolDefinition(
            name="add_mixer",
            description="Add a mixer to combine multiple streams.",
            parameters={
                "name": {"type": "string", "description": "Mixer name"},
                "inlet_streams": {"type": "array", "description": "Inlet stream names"},
                "outlet_stream": {"type": "string", "description": "Outlet stream name"},
            },
        ),
        ToolDefinition(
            name="add_splitter",
            description="Add a splitter to divide a stream.",
            parameters={
                "name": {"type": "string", "description": "Splitter name"},
                "split_ratios": {"type": "array", "description": "Split fractions (sum to 1)"},
                "inlet_stream": {"type": "string", "description": "Inlet stream name"},
                "outlet_streams": {"type": "array", "description": "Outlet stream names"},
            },
        ),
        ToolDefinition(
            name="add_flash",
            description="Add a flash separator for vapor-liquid separation.",
            parameters={
                "name": {"type": "string", "description": "Flash name"},
                "temperature": {"type": "number", "description": "Flash temperature in K"},
                "pressure": {"type": "number", "description": "Flash pressure in Pa"},
                "inlet_stream": {"type": "string", "description": "Inlet stream"},
                "vapor_outlet": {"type": "string", "description": "Vapor outlet stream"},
                "liquid_outlet": {"type": "string", "description": "Liquid outlet stream"},
            },
        ),
        ToolDefinition(
            name="connect_streams",
            description="Connect streams to unit operation ports.",
            parameters={
                "unit_name": {"type": "string", "description": "Unit operation name"},
                "inlet_streams": {"type": "array", "description": "Inlet stream names"},
                "outlet_streams": {"type": "array", "description": "Outlet stream names"},
            },
        ),
        ToolDefinition(
            name="solve",
            description="Solve the simulation flowsheet. Returns convergence status and stream results.",
            parameters={
                "timeout": {"type": "integer", "description": "Max solve time in seconds"},
            },
        ),
        ToolDefinition(
            name="get_state",
            description="Get current simulation state (compounds, streams, units, solve status).",
            parameters={},
        ),
    ]


# ==================== UNIFIED EXECUTE ENDPOINT ====================

@app.post("/execute", tags=["Execution"])
async def execute_tool(request: ToolCall):
    """
    Execute any DWSIM tool by name.

    This is the main endpoint for LLM integration. The LLM should:
    1. Call GET /tools to see available operations
    2. Call POST /execute with tool_name and arguments

    Example:
    ```json
    {
        "tool_name": "modify_stream",
        "arguments": {
            "stream_name": "Feed",
            "temperature": 350.0
        }
    }
    ```
    """
    if not manager:
        raise HTTPException(status_code=500, detail="Server not initialized")

    tool_handlers = {
        "search_compounds": lambda args: manager.search_compounds(**args),
        "get_compound_info": lambda args: manager.get_compound_info(**args),
        "create_simulation": lambda args: manager.create_simulation(**args),
        "load_simulation": lambda args: manager.load_simulation(**args),
        "save_simulation": lambda args: manager.save_simulation(**args),
        "create_stream": lambda args: manager.create_material_stream(**args),
        "modify_stream": lambda args: manager.modify_stream(**args),
        "get_stream_properties": lambda args: manager.get_stream_properties(**args),
        "add_heater": lambda args: manager.add_heater(**args),
        "add_cooler": lambda args: manager.add_cooler(**args),
        "add_pump": lambda args: manager.add_pump(**args),
        "add_valve": lambda args: manager.add_valve(**args),
        "add_mixer": lambda args: manager.add_mixer(**args),
        "add_splitter": lambda args: manager.add_splitter(**args),
        "add_flash": lambda args: manager.add_flash(**args),
        "connect_streams": lambda args: manager.connect_streams(**args),
        "solve": lambda args: manager.solve_simulation(**args),
        "get_state": lambda args: manager.get_simulation_state(),
    }

    handler = tool_handlers.get(request.tool_name)
    if not handler:
        raise HTTPException(status_code=400, detail=f"Unknown tool: {request.tool_name}")

    try:
        result = await handler(request.arguments)
        return result
    except Exception as e:
        logger.exception(f"Error executing {request.tool_name}")
        raise HTTPException(status_code=500, detail=str(e))


# ==================== INDIVIDUAL ENDPOINTS ====================

@app.post("/compounds/search", tags=["Compounds"])
async def search_compounds(request: SearchCompoundsRequest):
    """Search for compounds in the DWSIM database."""
    return await manager.search_compounds(query=request.query, limit=request.limit)


@app.post("/compounds/info", tags=["Compounds"])
async def get_compound_info(request: GetCompoundInfoRequest):
    """Get detailed information about a compound."""
    return await manager.get_compound_info(name=request.name)


@app.post("/simulation/create", tags=["Simulation"])
async def create_simulation(request: CreateSimulationRequest):
    """Create a new DWSIM simulation."""
    return await manager.create_simulation(
        compounds=request.compounds,
        property_package=request.property_package,
        name=request.name,
    )


@app.post("/simulation/load", tags=["Simulation"])
async def load_simulation(request: LoadSimulationRequest):
    """Load a simulation from file."""
    return await manager.load_simulation(file_path=request.file_path)


@app.post("/simulation/save", tags=["Simulation"])
async def save_simulation(request: SaveSimulationRequest):
    """Save the simulation to file."""
    return await manager.save_simulation(file_path=request.file_path, compress=request.compress)


@app.post("/simulation/solve", tags=["Simulation"])
async def solve_simulation(request: SolveRequest = SolveRequest()):
    """Solve the simulation flowsheet."""
    return await manager.solve_simulation(timeout=request.timeout)


@app.get("/simulation/state", tags=["Simulation"])
async def get_simulation_state():
    """Get current simulation state."""
    return await manager.get_simulation_state()


@app.post("/streams/create", tags=["Streams"])
async def create_stream(request: CreateStreamRequest):
    """Create a material stream."""
    return await manager.create_material_stream(
        name=request.name,
        temperature=request.temperature,
        pressure=request.pressure,
        molar_flow=request.molar_flow,
        composition=request.composition,
    )


@app.post("/streams/modify", tags=["Streams"])
async def modify_stream(request: ModifyStreamRequest):
    """
    Modify an existing stream's properties.

    Use this to change temperature, pressure, flow rate, or composition of a stream.
    Only provide the properties you want to change.

    Example - change temperature to 350K:
    ```json
    {
        "stream_name": "Feed",
        "temperature": 350.0
    }
    ```
    """
    return await manager.modify_stream(
        stream_name=request.stream_name,
        temperature=request.temperature,
        pressure=request.pressure,
        molar_flow=request.molar_flow,
        composition=request.composition,
    )


@app.post("/streams/properties", tags=["Streams"])
async def get_stream_properties(request: GetStreamPropertiesRequest):
    """Get all properties of a stream."""
    return await manager.get_stream_properties(stream_name=request.stream_name)


@app.post("/units/heater", tags=["Unit Operations"])
async def add_heater(request: AddHeaterRequest):
    """Add a heater unit operation."""
    return await manager.add_heater(
        name=request.name,
        outlet_temperature=request.outlet_temperature,
        heat_duty=request.heat_duty,
        efficiency=request.efficiency,
        inlet_stream=request.inlet_stream,
        outlet_stream=request.outlet_stream,
    )


@app.post("/units/cooler", tags=["Unit Operations"])
async def add_cooler(request: AddCoolerRequest):
    """Add a cooler unit operation."""
    return await manager.add_cooler(
        name=request.name,
        outlet_temperature=request.outlet_temperature,
        heat_duty=request.heat_duty,
        efficiency=request.efficiency,
        inlet_stream=request.inlet_stream,
        outlet_stream=request.outlet_stream,
    )


@app.post("/units/pump", tags=["Unit Operations"])
async def add_pump(request: AddPumpRequest):
    """Add a pump unit operation."""
    return await manager.add_pump(
        name=request.name,
        outlet_pressure=request.outlet_pressure,
        pressure_increase=request.pressure_increase,
        efficiency=request.efficiency,
        inlet_stream=request.inlet_stream,
        outlet_stream=request.outlet_stream,
    )


@app.post("/units/valve", tags=["Unit Operations"])
async def add_valve(request: AddValveRequest):
    """Add a valve unit operation."""
    return await manager.add_valve(
        name=request.name,
        outlet_pressure=request.outlet_pressure,
        pressure_drop=request.pressure_drop,
        inlet_stream=request.inlet_stream,
        outlet_stream=request.outlet_stream,
    )


@app.post("/units/mixer", tags=["Unit Operations"])
async def add_mixer(request: AddMixerRequest):
    """Add a mixer unit operation."""
    return await manager.add_mixer(
        name=request.name,
        inlet_streams=request.inlet_streams,
        outlet_stream=request.outlet_stream,
        pressure_calculation=request.pressure_calculation,
    )


@app.post("/units/splitter", tags=["Unit Operations"])
async def add_splitter(request: AddSplitterRequest):
    """Add a splitter unit operation."""
    return await manager.add_splitter(
        name=request.name,
        split_ratios=request.split_ratios,
        inlet_stream=request.inlet_stream,
        outlet_streams=request.outlet_streams,
    )


@app.post("/units/flash", tags=["Unit Operations"])
async def add_flash(request: AddFlashRequest):
    """Add a flash separator."""
    return await manager.add_flash(
        name=request.name,
        temperature=request.temperature,
        pressure=request.pressure,
        heat_duty=request.heat_duty,
        inlet_stream=request.inlet_stream,
        vapor_outlet=request.vapor_outlet,
        liquid_outlet=request.liquid_outlet,
    )


@app.post("/units/connect", tags=["Unit Operations"])
async def connect_streams(request: ConnectStreamsRequest):
    """Connect streams to a unit operation."""
    return await manager.connect_streams(
        unit_name=request.unit_name,
        inlet_streams=request.inlet_streams,
        outlet_streams=request.outlet_streams,
    )


# ==================== MAIN ====================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8100)
