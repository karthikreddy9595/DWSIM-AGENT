"""
MCP (Model Context Protocol) Server for DWSIM Simulation.

This server exposes DWSIM simulation capabilities as MCP tools,
enabling LLMs like Claude to autonomously control chemical process simulations.

Usage:
    python -m app.mcp.mcp_server

Or add to Claude Code settings:
    "mcpServers": {
        "dwsim": {
            "command": "python",
            "args": ["-m", "app.mcp.mcp_server"],
            "cwd": "D:\\Repositories\\dwsim-agent\\backend"
        }
    }
"""

import asyncio
import json
import logging
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# MCP imports
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    Tool,
    TextContent,
    CallToolResult,
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.FileHandler("dwsim_mcp.log"), logging.StreamHandler(sys.stderr)],
)
logger = logging.getLogger(__name__)

# Configuration
DWSIMPY_PATH = r"D:\Repositories\DWSIM\dwsimpy"
DWSIM_PATH = None  # Auto-detect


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
    """Manages DWSIM simulations and provides tool implementations."""

    def __init__(self, dwsimpy_path: str = DWSIMPY_PATH, dwsim_path: str | None = DWSIM_PATH):
        self.dwsimpy_path = dwsimpy_path
        self.dwsim_path = dwsim_path

        # Add dwsimpy to path
        parent_path = str(Path(dwsimpy_path).parent)
        if parent_path not in sys.path:
            sys.path.insert(0, parent_path)

        self._sessions: dict[str, SimulationSession] = {}
        self._executor = ThreadPoolExecutor(max_workers=4)
        self._dw = None
        self._initialized = False

        # Default session for single-user CLI usage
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
                raise ImportError(
                    f"dwsimpy not found. Ensure it's at {self.dwsimpy_path}"
                ) from e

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

    def _run_sync(self, func, *args, **kwargs):
        """Run a function synchronously (for thread pool)."""
        return func(*args, **kwargs)

    async def _run_async(self, func, *args, **kwargs):
        """Run a blocking function in the thread pool."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            self._executor, lambda: func(*args, **kwargs)
        )

    def _get_session(self, session_id: str | None = None) -> SimulationSession | None:
        """Get simulation session."""
        sid = session_id or self._default_session
        return self._sessions.get(sid)

    # ==================== COMPOUND TOOLS ====================

    async def search_compounds(self, query: str, limit: int = 20) -> dict:
        """Search for compounds in DWSIM database."""
        def _search():
            dw = self._get_dwsimpy()
            from dwsimpy.thermo import search_compounds
            matches = search_compounds(query, limit)
            return [
                {
                    "name": c.name,
                    "formula": c.formula,
                    "cas": c.cas_number,
                    "molecular_weight": c.molecular_weight,
                }
                for c in matches
            ]

        try:
            results = await self._run_async(_search)
            return {
                "success": True,
                "query": query,
                "count": len(results),
                "compounds": results,
            }
        except Exception as e:
            logger.exception(f"Failed to search compounds: {e}")
            return {"success": False, "error": str(e)}

    async def get_compound_info(self, name: str) -> dict:
        """Get detailed information about a compound."""
        def _get_info():
            dw = self._get_dwsimpy()
            from dwsimpy.thermo import get_compound_info
            info = get_compound_info(name)
            return {
                "name": info.name,
                "cas_number": info.cas_number,
                "formula": info.formula,
                "molecular_weight": info.molecular_weight,
                "normal_boiling_point_K": info.normal_boiling_point,
                "critical_temperature_K": info.critical_temperature,
                "critical_pressure_Pa": info.critical_pressure,
                "acentric_factor": info.acentric_factor,
            }

        try:
            info = await self._run_async(_get_info)
            return {"success": True, "compound": info}
        except Exception as e:
            return {"success": False, "error": str(e)}

    # ==================== SIMULATION MANAGEMENT ====================

    async def create_simulation(
        self,
        compounds: list[str],
        property_package: str,
        name: str | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Create a new DWSIM simulation."""
        sid = session_id or self._default_session

        def _create():
            dw = self._get_dwsimpy()
            sim = dw.Simulation()
            sim_name = name or f"Simulation_{sid[:8]}"
            sim.add_compounds(compounds)
            sim.set_property_package(property_package)
            return sim, sim_name

        try:
            sim, sim_name = await self._run_async(_create)
            self._sessions[sid] = SimulationSession(
                simulation=sim,
                compounds=compounds,
                property_package=property_package,
                name=sim_name,
            )
            return {
                "success": True,
                "name": sim_name,
                "compounds": compounds,
                "property_package": property_package,
                "message": f"Simulation '{sim_name}' created with {len(compounds)} compounds using {property_package}",
            }
        except Exception as e:
            logger.exception(f"Failed to create simulation: {e}")
            return {"success": False, "error": str(e)}

    async def load_simulation(self, file_path: str, session_id: str | None = None) -> dict:
        """Load a simulation from file."""
        sid = session_id or self._default_session

        def _load():
            dw = self._get_dwsimpy()
            sim = dw.Simulation()
            sim.load(file_path)
            compounds = sim.compounds
            prop_pkg = sim.property_package
            return sim, compounds, prop_pkg

        try:
            abs_path = str(Path(file_path).resolve())
            sim, compounds, prop_pkg = await self._run_async(_load)

            self._sessions[sid] = SimulationSession(
                simulation=sim,
                compounds=compounds,
                property_package=prop_pkg,
                file_path=abs_path,
                name=Path(file_path).stem,
            )

            return {
                "success": True,
                "file_path": abs_path,
                "compounds": compounds,
                "property_package": prop_pkg,
                "message": f"Simulation loaded from {abs_path}",
            }
        except Exception as e:
            logger.exception(f"Failed to load simulation: {e}")
            return {"success": False, "error": str(e)}

    async def save_simulation(
        self, file_path: str, compress: bool = True, session_id: str | None = None
    ) -> dict:
        """Save the current simulation."""
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

        def _save():
            abs_path = str(Path(file_path).resolve())
            session.simulation.save(abs_path, compress=compress)
            return abs_path

        try:
            saved_path = await self._run_async(_save)
            return {
                "success": True,
                "file_path": saved_path,
                "message": f"Simulation saved to {saved_path}",
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def solve_simulation(self, timeout: int = 300, session_id: str | None = None) -> dict:
        """Solve the simulation."""
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

        def _solve():
            result = session.simulation.solve(timeout=timeout)
            stream_results = {}
            for name, stream in session.streams.items():
                try:
                    stream_results[name] = {
                        "temperature_K": stream.temperature,
                        "pressure_Pa": stream.pressure,
                        "molar_flow_mol_s": stream.molar_flow,
                        "mass_flow_kg_s": stream.mass_flow,
                        "vapor_fraction": stream.vapor_fraction,
                        "liquid_fraction": stream.liquid_fraction,
                        "enthalpy_J_mol": stream.enthalpy,
                        "composition": stream.composition,
                    }
                except Exception as e:
                    stream_results[name] = {"error": str(e)}
            return result, stream_results

        try:
            result, stream_results = await self._run_async(_solve)
            session.solved = result.success

            return {
                "success": result.success,
                "converged": result.success,
                "iterations": result.iterations,
                "errors": result.errors if not result.success else [],
                "streams": stream_results,
                "message": "Simulation converged" if result.success else f"Failed: {result.error_message}",
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    # ==================== STREAM OPERATIONS ====================

    async def create_material_stream(
        self,
        name: str,
        temperature: float,
        pressure: float,
        molar_flow: float,
        composition: dict[str, float],
        session_id: str | None = None,
    ) -> dict:
        """Create a material stream."""
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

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

            return {
                "success": True,
                "name": name,
                "temperature_K": temperature,
                "pressure_Pa": pressure,
                "molar_flow_mol_s": molar_flow,
                "composition": composition,
                "message": f"Stream '{name}' created",
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def modify_stream(
        self,
        stream_name: str,
        temperature: float | None = None,
        pressure: float | None = None,
        molar_flow: float | None = None,
        composition: dict[str, float] | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Modify an existing stream's properties."""
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists."}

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

            return {
                "temperature_K": stream.temperature,
                "pressure_Pa": stream.pressure,
                "molar_flow_mol_s": stream.molar_flow,
                "composition": stream.composition,
            }, modified

        try:
            props, modified = await self._run_async(_modify)
            return {
                "success": True,
                "stream_name": stream_name,
                "modified": modified,
                "properties": props,
                "message": f"Modified stream '{stream_name}': {', '.join(modified)}",
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def get_stream_properties(self, stream_name: str, session_id: str | None = None) -> dict:
        """Get all properties of a stream."""
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists."}

        stream = session.streams.get(stream_name)
        if not stream:
            return {"success": False, "error": f"Stream '{stream_name}' not found"}

        def _get_props():
            return {
                "temperature_K": stream.temperature,
                "pressure_Pa": stream.pressure,
                "molar_flow_mol_s": stream.molar_flow,
                "mass_flow_kg_s": stream.mass_flow,
                "volumetric_flow_m3_s": stream.volumetric_flow,
                "vapor_fraction": stream.vapor_fraction,
                "liquid_fraction": stream.liquid_fraction,
                "enthalpy_J_mol": stream.enthalpy,
                "entropy_J_mol_K": stream.entropy,
                "heat_capacity_J_mol_K": stream.heat_capacity,
                "density_kg_m3": stream.density,
                "viscosity_Pa_s": stream.viscosity,
                "thermal_conductivity_W_m_K": stream.thermal_conductivity,
                "molecular_weight_kg_mol": stream.molecular_weight,
                "composition": stream.composition,
            }

        try:
            props = await self._run_async(_get_props)
            return {"success": True, "stream_name": stream_name, "properties": props}
        except Exception as e:
            return {"success": False, "error": str(e)}

    # ==================== UNIT OPERATIONS ====================

    async def add_heater(
        self,
        name: str,
        outlet_temperature: float | None = None,
        heat_duty: float | None = None,
        efficiency: float = 1.0,
        inlet_stream: str | None = None,
        outlet_stream: str | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Add a heater unit operation."""
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists."}

        def _add():
            heater = session.simulation.add_heater(name)
            heater.efficiency = efficiency
            if outlet_temperature is not None:
                heater.outlet_temperature = outlet_temperature
            elif heat_duty is not None:
                heater.heat_duty = heat_duty

            if inlet_stream and inlet_stream in session.streams:
                heater.connect_inlet(session.streams[inlet_stream])
            if outlet_stream:
                out = session.simulation.create_material_stream(outlet_stream)
                heater.connect_outlet(out)
                session.streams[outlet_stream] = out
            return heater

        try:
            heater = await self._run_async(_add)
            session.unit_operations[name] = heater
            return {
                "success": True,
                "name": name,
                "type": "heater",
                "outlet_temperature_K": outlet_temperature,
                "heat_duty_W": heat_duty,
                "message": f"Heater '{name}' added",
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def add_cooler(
        self,
        name: str,
        outlet_temperature: float | None = None,
        heat_duty: float | None = None,
        efficiency: float = 1.0,
        inlet_stream: str | None = None,
        outlet_stream: str | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Add a cooler unit operation."""
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists."}

        def _add():
            cooler = session.simulation.add_cooler(name)
            cooler.efficiency = efficiency
            if outlet_temperature is not None:
                cooler.outlet_temperature = outlet_temperature
            elif heat_duty is not None:
                cooler.heat_duty = -abs(heat_duty)

            if inlet_stream and inlet_stream in session.streams:
                cooler.connect_inlet(session.streams[inlet_stream])
            if outlet_stream:
                out = session.simulation.create_material_stream(outlet_stream)
                cooler.connect_outlet(out)
                session.streams[outlet_stream] = out
            return cooler

        try:
            cooler = await self._run_async(_add)
            session.unit_operations[name] = cooler
            return {
                "success": True,
                "name": name,
                "type": "cooler",
                "outlet_temperature_K": outlet_temperature,
                "message": f"Cooler '{name}' added",
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def add_pump(
        self,
        name: str,
        outlet_pressure: float | None = None,
        pressure_increase: float | None = None,
        efficiency: float = 0.75,
        inlet_stream: str | None = None,
        outlet_stream: str | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Add a pump unit operation."""
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists."}

        def _add():
            pump = session.simulation.add_pump(name)
            pump.efficiency = efficiency
            if outlet_pressure is not None:
                pump.outlet_pressure = outlet_pressure
            elif pressure_increase is not None:
                pump.pressure_increase = pressure_increase

            if inlet_stream and inlet_stream in session.streams:
                pump.connect_inlet(session.streams[inlet_stream])
            if outlet_stream:
                out = session.simulation.create_material_stream(outlet_stream)
                pump.connect_outlet(out)
                session.streams[outlet_stream] = out
            return pump

        try:
            pump = await self._run_async(_add)
            session.unit_operations[name] = pump
            return {
                "success": True,
                "name": name,
                "type": "pump",
                "outlet_pressure_Pa": outlet_pressure,
                "message": f"Pump '{name}' added",
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def add_valve(
        self,
        name: str,
        outlet_pressure: float | None = None,
        pressure_drop: float | None = None,
        inlet_stream: str | None = None,
        outlet_stream: str | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Add a valve unit operation."""
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists."}

        def _add():
            valve = session.simulation.add_valve(name)
            if outlet_pressure is not None:
                valve.outlet_pressure = outlet_pressure
            elif pressure_drop is not None:
                valve.pressure_drop = pressure_drop

            if inlet_stream and inlet_stream in session.streams:
                valve.connect_inlet(session.streams[inlet_stream])
            if outlet_stream:
                out = session.simulation.create_material_stream(outlet_stream)
                valve.connect_outlet(out)
                session.streams[outlet_stream] = out
            return valve

        try:
            valve = await self._run_async(_add)
            session.unit_operations[name] = valve
            return {
                "success": True,
                "name": name,
                "type": "valve",
                "outlet_pressure_Pa": outlet_pressure,
                "message": f"Valve '{name}' added",
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def add_mixer(
        self,
        name: str,
        inlet_streams: list[str] | None = None,
        outlet_stream: str | None = None,
        pressure_calculation: str = "Minimum",
        session_id: str | None = None,
    ) -> dict:
        """Add a mixer unit operation."""
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists."}

        def _add():
            mixer = session.simulation.add_mixer(name)
            mixer.pressure_calculation = pressure_calculation

            if inlet_streams:
                for stream_name in inlet_streams:
                    if stream_name in session.streams:
                        mixer.add_inlet(session.streams[stream_name])

            if outlet_stream:
                out = session.simulation.create_material_stream(outlet_stream)
                mixer.connect_outlet(out)
                session.streams[outlet_stream] = out
            return mixer

        try:
            mixer = await self._run_async(_add)
            session.unit_operations[name] = mixer
            return {
                "success": True,
                "name": name,
                "type": "mixer",
                "inlet_streams": inlet_streams,
                "message": f"Mixer '{name}' added",
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def add_splitter(
        self,
        name: str,
        split_ratios: list[float],
        inlet_stream: str | None = None,
        outlet_streams: list[str] | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Add a splitter unit operation."""
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists."}

        def _add():
            splitter = session.simulation.add_splitter(name)
            splitter.split_ratios = split_ratios

            if inlet_stream and inlet_stream in session.streams:
                splitter.connect_inlet(session.streams[inlet_stream])

            if outlet_streams:
                for i, stream_name in enumerate(outlet_streams):
                    out = session.simulation.create_material_stream(stream_name)
                    splitter.connect_outlet(out, port_index=i)
                    session.streams[stream_name] = out
            return splitter

        try:
            splitter = await self._run_async(_add)
            session.unit_operations[name] = splitter
            return {
                "success": True,
                "name": name,
                "type": "splitter",
                "split_ratios": split_ratios,
                "message": f"Splitter '{name}' added",
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def add_flash(
        self,
        name: str,
        temperature: float | None = None,
        pressure: float | None = None,
        heat_duty: float | None = None,
        inlet_stream: str | None = None,
        vapor_outlet: str | None = None,
        liquid_outlet: str | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Add a flash separator."""
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists."}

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
            return {
                "success": True,
                "name": name,
                "type": "flash",
                "temperature_K": temperature,
                "pressure_Pa": pressure,
                "message": f"Flash '{name}' added",
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def connect_streams(
        self,
        unit_name: str,
        inlet_streams: list[str] | None = None,
        outlet_streams: list[str] | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Connect streams to a unit operation."""
        session = self._get_session(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists."}

        unit = session.unit_operations.get(unit_name)
        if not unit:
            return {"success": False, "error": f"Unit '{unit_name}' not found"}

        def _connect():
            connected = []
            if inlet_streams:
                for i, stream_name in enumerate(inlet_streams):
                    if stream_name in session.streams:
                        unit.connect_inlet(session.streams[stream_name], port_index=i)
                        connected.append(f"inlet: {stream_name}")
            if outlet_streams:
                for i, stream_name in enumerate(outlet_streams):
                    if stream_name in session.streams:
                        unit.connect_outlet(session.streams[stream_name], port_index=i)
                        connected.append(f"outlet: {stream_name}")
            return connected

        try:
            connected = await self._run_async(_connect)
            return {
                "success": True,
                "unit_name": unit_name,
                "connected": connected,
                "message": f"Connected streams to '{unit_name}'",
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def get_simulation_state(self, session_id: str | None = None) -> dict:
        """Get current simulation state."""
        session = self._get_session(session_id)
        if not session:
            return {
                "success": True,
                "has_simulation": False,
                "message": "No simulation loaded",
            }

        return {
            "success": True,
            "has_simulation": True,
            "name": session.name,
            "compounds": session.compounds,
            "property_package": session.property_package,
            "streams": list(session.streams.keys()),
            "unit_operations": list(session.unit_operations.keys()),
            "solved": session.solved,
            "file_path": session.file_path,
        }

    def shutdown(self):
        """Shutdown and cleanup."""
        self._executor.shutdown(wait=True)
        for sid in list(self._sessions.keys()):
            try:
                session = self._sessions[sid]
                if session.simulation:
                    session.simulation.close()
            except Exception:
                pass
        self._sessions.clear()


# ==================== MCP SERVER SETUP ====================

# Create the MCP server
server = Server("dwsim-mcp-server")
manager = DWSIMManager()


def get_tool_definitions() -> list[Tool]:
    """Get all MCP tool definitions."""
    return [
        Tool(
            name="dwsim_search_compounds",
            description="Search for chemical compounds in the DWSIM database by name. Use this to find correct compound names before adding them to a simulation.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query (partial match, e.g., 'eth' matches Ethanol, Ethane, etc.)",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of results (default 20)",
                        "default": 20,
                    },
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="dwsim_get_compound_info",
            description="Get detailed thermodynamic information about a specific compound including molecular weight, boiling point, critical properties, etc.",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Exact compound name (e.g., 'Water', 'Ethanol')",
                    },
                },
                "required": ["name"],
            },
        ),
        Tool(
            name="dwsim_create_simulation",
            description="Create a new DWSIM chemical process simulation with specified compounds and thermodynamic property package. This must be called before adding streams or unit operations.",
            inputSchema={
                "type": "object",
                "properties": {
                    "compounds": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of compound names to include (e.g., ['Water', 'Ethanol', 'Methanol'])",
                    },
                    "property_package": {
                        "type": "string",
                        "description": "Thermodynamic property package: 'NRTL', 'UNIQUAC', 'Peng-Robinson', 'SRK', 'Steam Tables', 'UNIFAC', etc. Use NRTL/UNIQUAC for polar mixtures, Peng-Robinson/SRK for hydrocarbons.",
                    },
                    "name": {
                        "type": "string",
                        "description": "Optional name for the simulation",
                    },
                },
                "required": ["compounds", "property_package"],
            },
        ),
        Tool(
            name="dwsim_load_simulation",
            description="Load an existing DWSIM simulation from a file (.dwxmz, .dwxml, or .dwsim format).",
            inputSchema={
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Path to the simulation file",
                    },
                },
                "required": ["file_path"],
            },
        ),
        Tool(
            name="dwsim_save_simulation",
            description="Save the current simulation to a file.",
            inputSchema={
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Output file path (e.g., 'output.dwxmz')",
                    },
                    "compress": {
                        "type": "boolean",
                        "description": "Whether to compress the file (default true)",
                        "default": True,
                    },
                },
                "required": ["file_path"],
            },
        ),
        Tool(
            name="dwsim_create_stream",
            description="Create a material stream with specified thermodynamic conditions. All values use SI units: temperature in Kelvin, pressure in Pascal, flow in mol/s.",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Stream name/identifier (e.g., 'Feed', 'S1', 'Product')",
                    },
                    "temperature": {
                        "type": "number",
                        "description": "Temperature in Kelvin (e.g., 298.15 for 25°C, 373.15 for 100°C)",
                    },
                    "pressure": {
                        "type": "number",
                        "description": "Pressure in Pascal (e.g., 101325 for 1 atm, 500000 for 5 bar)",
                    },
                    "molar_flow": {
                        "type": "number",
                        "description": "Total molar flow rate in mol/s",
                    },
                    "composition": {
                        "type": "object",
                        "description": "Mole fractions as {compound: fraction}. Must sum to 1.0. Example: {'Water': 0.5, 'Ethanol': 0.5}",
                    },
                },
                "required": ["name", "temperature", "pressure", "molar_flow", "composition"],
            },
        ),
        Tool(
            name="dwsim_modify_stream",
            description="Modify properties of an existing material stream. Use this to change temperature, pressure, flow rate, or composition of a stream.",
            inputSchema={
                "type": "object",
                "properties": {
                    "stream_name": {
                        "type": "string",
                        "description": "Name of the stream to modify",
                    },
                    "temperature": {
                        "type": "number",
                        "description": "New temperature in Kelvin (optional)",
                    },
                    "pressure": {
                        "type": "number",
                        "description": "New pressure in Pascal (optional)",
                    },
                    "molar_flow": {
                        "type": "number",
                        "description": "New molar flow rate in mol/s (optional)",
                    },
                    "composition": {
                        "type": "object",
                        "description": "New composition as {compound: fraction} (optional)",
                    },
                },
                "required": ["stream_name"],
            },
        ),
        Tool(
            name="dwsim_get_stream_properties",
            description="Get all thermodynamic properties of a material stream including temperature, pressure, composition, enthalpy, density, phase fractions, etc.",
            inputSchema={
                "type": "object",
                "properties": {
                    "stream_name": {
                        "type": "string",
                        "description": "Name of the stream to query",
                    },
                },
                "required": ["stream_name"],
            },
        ),
        Tool(
            name="dwsim_add_heater",
            description="Add a heater unit operation to increase stream temperature. Specify either outlet_temperature OR heat_duty, not both.",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Heater name (e.g., 'E-101')"},
                    "outlet_temperature": {"type": "number", "description": "Target outlet temperature in Kelvin"},
                    "heat_duty": {"type": "number", "description": "Heat added in Watts"},
                    "efficiency": {"type": "number", "description": "Heater efficiency 0-1 (default 1.0)"},
                    "inlet_stream": {"type": "string", "description": "Name of inlet stream to connect"},
                    "outlet_stream": {"type": "string", "description": "Name for new outlet stream"},
                },
                "required": ["name"],
            },
        ),
        Tool(
            name="dwsim_add_cooler",
            description="Add a cooler unit operation to decrease stream temperature. Specify either outlet_temperature OR heat_duty, not both.",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Cooler name (e.g., 'E-102')"},
                    "outlet_temperature": {"type": "number", "description": "Target outlet temperature in Kelvin"},
                    "heat_duty": {"type": "number", "description": "Heat removed in Watts (positive value)"},
                    "efficiency": {"type": "number", "description": "Cooler efficiency 0-1 (default 1.0)"},
                    "inlet_stream": {"type": "string", "description": "Name of inlet stream to connect"},
                    "outlet_stream": {"type": "string", "description": "Name for new outlet stream"},
                },
                "required": ["name"],
            },
        ),
        Tool(
            name="dwsim_add_pump",
            description="Add a pump to increase liquid pressure. Specify either outlet_pressure OR pressure_increase.",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Pump name (e.g., 'P-101')"},
                    "outlet_pressure": {"type": "number", "description": "Outlet pressure in Pascal"},
                    "pressure_increase": {"type": "number", "description": "Pressure increase in Pascal"},
                    "efficiency": {"type": "number", "description": "Pump efficiency 0-1 (default 0.75)"},
                    "inlet_stream": {"type": "string", "description": "Name of inlet stream"},
                    "outlet_stream": {"type": "string", "description": "Name for outlet stream"},
                },
                "required": ["name"],
            },
        ),
        Tool(
            name="dwsim_add_valve",
            description="Add a valve for isenthalpic pressure reduction (throttling).",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Valve name (e.g., 'V-101')"},
                    "outlet_pressure": {"type": "number", "description": "Outlet pressure in Pascal"},
                    "pressure_drop": {"type": "number", "description": "Pressure drop in Pascal"},
                    "inlet_stream": {"type": "string", "description": "Name of inlet stream"},
                    "outlet_stream": {"type": "string", "description": "Name for outlet stream"},
                },
                "required": ["name"],
            },
        ),
        Tool(
            name="dwsim_add_mixer",
            description="Add a mixer to combine multiple streams into one outlet stream.",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Mixer name (e.g., 'M-101')"},
                    "inlet_streams": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Names of inlet streams to mix",
                    },
                    "outlet_stream": {"type": "string", "description": "Name for outlet stream"},
                    "pressure_calculation": {
                        "type": "string",
                        "description": "How to calculate outlet pressure: 'Minimum', 'Maximum', or 'Average'",
                    },
                },
                "required": ["name"],
            },
        ),
        Tool(
            name="dwsim_add_splitter",
            description="Add a splitter to divide one stream into multiple outlet streams.",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Splitter name (e.g., 'SP-101')"},
                    "split_ratios": {
                        "type": "array",
                        "items": {"type": "number"},
                        "description": "Split fractions for each outlet (must sum to 1.0)",
                    },
                    "inlet_stream": {"type": "string", "description": "Name of inlet stream"},
                    "outlet_streams": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Names for outlet streams",
                    },
                },
                "required": ["name", "split_ratios"],
            },
        ),
        Tool(
            name="dwsim_add_flash",
            description="Add a flash separator for vapor-liquid equilibrium separation.",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Flash drum name (e.g., 'F-101')"},
                    "temperature": {"type": "number", "description": "Flash temperature in Kelvin"},
                    "pressure": {"type": "number", "description": "Flash pressure in Pascal"},
                    "heat_duty": {"type": "number", "description": "Heat duty in Watts"},
                    "inlet_stream": {"type": "string", "description": "Name of inlet stream"},
                    "vapor_outlet": {"type": "string", "description": "Name for vapor outlet stream"},
                    "liquid_outlet": {"type": "string", "description": "Name for liquid outlet stream"},
                },
                "required": ["name"],
            },
        ),
        Tool(
            name="dwsim_connect_streams",
            description="Connect streams to a unit operation's inlet or outlet ports.",
            inputSchema={
                "type": "object",
                "properties": {
                    "unit_name": {"type": "string", "description": "Name of the unit operation"},
                    "inlet_streams": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Names of streams to connect as inlets",
                    },
                    "outlet_streams": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Names of streams to connect as outlets",
                    },
                },
                "required": ["unit_name"],
            },
        ),
        Tool(
            name="dwsim_solve",
            description="Solve the simulation flowsheet. This calculates all stream properties and unit operation outputs. Returns convergence status and stream results.",
            inputSchema={
                "type": "object",
                "properties": {
                    "timeout": {
                        "type": "integer",
                        "description": "Maximum solve time in seconds (default 300)",
                        "default": 300,
                    },
                },
            },
        ),
        Tool(
            name="dwsim_get_state",
            description="Get the current state of the simulation including loaded compounds, streams, unit operations, and solve status.",
            inputSchema={
                "type": "object",
                "properties": {},
            },
        ),
    ]


@server.list_tools()
async def list_tools() -> list[Tool]:
    """List all available DWSIM tools."""
    return get_tool_definitions()


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    """Handle tool calls from the LLM."""
    logger.info(f"Tool called: {name} with args: {arguments}")

    try:
        # Route to appropriate handler
        if name == "dwsim_search_compounds":
            result = await manager.search_compounds(
                query=arguments["query"],
                limit=arguments.get("limit", 20),
            )
        elif name == "dwsim_get_compound_info":
            result = await manager.get_compound_info(name=arguments["name"])
        elif name == "dwsim_create_simulation":
            result = await manager.create_simulation(
                compounds=arguments["compounds"],
                property_package=arguments["property_package"],
                name=arguments.get("name"),
            )
        elif name == "dwsim_load_simulation":
            result = await manager.load_simulation(file_path=arguments["file_path"])
        elif name == "dwsim_save_simulation":
            result = await manager.save_simulation(
                file_path=arguments["file_path"],
                compress=arguments.get("compress", True),
            )
        elif name == "dwsim_create_stream":
            result = await manager.create_material_stream(
                name=arguments["name"],
                temperature=arguments["temperature"],
                pressure=arguments["pressure"],
                molar_flow=arguments["molar_flow"],
                composition=arguments["composition"],
            )
        elif name == "dwsim_modify_stream":
            result = await manager.modify_stream(
                stream_name=arguments["stream_name"],
                temperature=arguments.get("temperature"),
                pressure=arguments.get("pressure"),
                molar_flow=arguments.get("molar_flow"),
                composition=arguments.get("composition"),
            )
        elif name == "dwsim_get_stream_properties":
            result = await manager.get_stream_properties(stream_name=arguments["stream_name"])
        elif name == "dwsim_add_heater":
            result = await manager.add_heater(
                name=arguments["name"],
                outlet_temperature=arguments.get("outlet_temperature"),
                heat_duty=arguments.get("heat_duty"),
                efficiency=arguments.get("efficiency", 1.0),
                inlet_stream=arguments.get("inlet_stream"),
                outlet_stream=arguments.get("outlet_stream"),
            )
        elif name == "dwsim_add_cooler":
            result = await manager.add_cooler(
                name=arguments["name"],
                outlet_temperature=arguments.get("outlet_temperature"),
                heat_duty=arguments.get("heat_duty"),
                efficiency=arguments.get("efficiency", 1.0),
                inlet_stream=arguments.get("inlet_stream"),
                outlet_stream=arguments.get("outlet_stream"),
            )
        elif name == "dwsim_add_pump":
            result = await manager.add_pump(
                name=arguments["name"],
                outlet_pressure=arguments.get("outlet_pressure"),
                pressure_increase=arguments.get("pressure_increase"),
                efficiency=arguments.get("efficiency", 0.75),
                inlet_stream=arguments.get("inlet_stream"),
                outlet_stream=arguments.get("outlet_stream"),
            )
        elif name == "dwsim_add_valve":
            result = await manager.add_valve(
                name=arguments["name"],
                outlet_pressure=arguments.get("outlet_pressure"),
                pressure_drop=arguments.get("pressure_drop"),
                inlet_stream=arguments.get("inlet_stream"),
                outlet_stream=arguments.get("outlet_stream"),
            )
        elif name == "dwsim_add_mixer":
            result = await manager.add_mixer(
                name=arguments["name"],
                inlet_streams=arguments.get("inlet_streams"),
                outlet_stream=arguments.get("outlet_stream"),
                pressure_calculation=arguments.get("pressure_calculation", "Minimum"),
            )
        elif name == "dwsim_add_splitter":
            result = await manager.add_splitter(
                name=arguments["name"],
                split_ratios=arguments["split_ratios"],
                inlet_stream=arguments.get("inlet_stream"),
                outlet_streams=arguments.get("outlet_streams"),
            )
        elif name == "dwsim_add_flash":
            result = await manager.add_flash(
                name=arguments["name"],
                temperature=arguments.get("temperature"),
                pressure=arguments.get("pressure"),
                heat_duty=arguments.get("heat_duty"),
                inlet_stream=arguments.get("inlet_stream"),
                vapor_outlet=arguments.get("vapor_outlet"),
                liquid_outlet=arguments.get("liquid_outlet"),
            )
        elif name == "dwsim_connect_streams":
            result = await manager.connect_streams(
                unit_name=arguments["unit_name"],
                inlet_streams=arguments.get("inlet_streams"),
                outlet_streams=arguments.get("outlet_streams"),
            )
        elif name == "dwsim_solve":
            result = await manager.solve_simulation(timeout=arguments.get("timeout", 300))
        elif name == "dwsim_get_state":
            result = await manager.get_simulation_state()
        else:
            result = {"success": False, "error": f"Unknown tool: {name}"}

        return [TextContent(type="text", text=json.dumps(result, indent=2))]

    except Exception as e:
        logger.exception(f"Error executing tool {name}: {e}")
        return [TextContent(type="text", text=json.dumps({"success": False, "error": str(e)}))]


async def main():
    """Run the MCP server."""
    logger.info("Starting DWSIM MCP Server...")

    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options(),
        )


if __name__ == "__main__":
    asyncio.run(main())
