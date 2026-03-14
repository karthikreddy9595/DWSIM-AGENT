"""MCP Server for DWSIM simulation operations using dwsimpy.

This server exposes all dwsimpy functionality as MCP tools.
"""

import asyncio
import logging

import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class SimulationSession:
    """Container for a simulation session."""
    simulation: Any  # dwsimpy Simulation object
    streams: dict[str, Any] = field(default_factory=dict)
    unit_operations: dict[str, Any] = field(default_factory=dict)
    compounds: list[str] = field(default_factory=list)
    property_package: str = ""
    solved: bool = False
    name: str = ""
    file_path: str | None = None


class DWSIMMCPServer:
    """MCP Server for DWSIM simulation operations."""

    def __init__(
        self,
        dwsimpy_path: str = r"D:\Repositories\DWSIM\dwsimpy",
        dwsim_path: str | None = None,
        max_concurrent: int = 4,
    ):
        """Initialize the MCP server.

        Args:
            dwsimpy_path: Path to dwsimpy package
            dwsim_path: Path to DWSIM installation
            max_concurrent: Maximum concurrent operations
        """
        self.dwsimpy_path = dwsimpy_path
        self.dwsim_path = dwsim_path
        self.max_concurrent = max_concurrent

        # Add dwsimpy to path
        if dwsimpy_path not in sys.path:
            sys.path.insert(0, str(Path(dwsimpy_path).parent))

        # Session storage
        self._sessions: dict[str, SimulationSession] = {}

        # Thread pool for blocking operations
        self._executor = ThreadPoolExecutor(max_workers=max_concurrent)

        # Lazy-loaded dwsimpy module
        self._dw = None
        self._initialized = False

    def _get_dwsimpy(self):
        """Lazy load and initialize dwsimpy."""
        if self._dw is None:
            try:
                import dwsimpy as dw
                self._dw = dw
                logger.info("dwsimpy module loaded")
            except ImportError as e:
                logger.error(f"Failed to import dwsimpy: {e}")
                raise ImportError(
                    f"dwsimpy not found at {self.dwsimpy_path}. "
                    "Please ensure the path is correct."
                ) from e

        if not self._initialized:
            try:
                if self.dwsim_path:
                    self._dw.init(self.dwsim_path)
                else:
                    self._dw.init()
                self._initialized = True
                logger.info("dwsimpy initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize dwsimpy: {e}")
                raise

        return self._dw

    async def _run_in_executor(self, func, *args, **kwargs):
        """Run a blocking function in the thread pool."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            self._executor,
            lambda: func(*args, **kwargs),
        )

    # ==================== COMPOUND TOOLS ====================

    async def search_compounds(self, query: str, limit: int = 20) -> dict:
        """Search for compounds in the DWSIM database.

        Args:
            query: Search string (partial match)
            limit: Maximum number of results

        Returns:
            Dictionary with success status and matching compounds
        """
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
            results = await self._run_in_executor(_search)
            return {
                "success": True,
                "query": query,
                "count": len(results),
                "compounds": results,
            }
        except Exception as e:
            logger.exception(f"Failed to search compounds: {e}")
            return {"success": False, "error": str(e)}

    async def list_all_compounds(self) -> dict:
        """List all available compounds in the database.

        Returns:
            Dictionary with all compound names
        """
        def _list():
            dw = self._get_dwsimpy()
            from dwsimpy.thermo import list_all_compounds
            return list_all_compounds()

        try:
            compounds = await self._run_in_executor(_list)
            return {
                "success": True,
                "count": len(compounds),
                "compounds": compounds,
            }
        except Exception as e:
            logger.exception(f"Failed to list compounds: {e}")
            return {"success": False, "error": str(e)}

    async def get_compound_info(self, name: str) -> dict:
        """Get detailed information about a compound.

        Args:
            name: Compound name

        Returns:
            Dictionary with compound properties
        """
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
            info = await self._run_in_executor(_get_info)
            return {"success": True, "compound": info}
        except Exception as e:
            logger.exception(f"Failed to get compound info: {e}")
            return {"success": False, "error": str(e)}

    # ==================== SIMULATION MANAGEMENT ====================

    async def create_simulation(
        self,
        session_id: str,
        compounds: list[str],
        property_package: str,
        name: str | None = None,
    ) -> dict:
        """Create a new DWSIM simulation.

        Args:
            session_id: Session identifier
            compounds: List of compound names
            property_package: Thermodynamic property package
            name: Optional simulation name

        Returns:
            Dictionary with success status
        """
        def _create():
            dw = self._get_dwsimpy()

            sim = dw.Simulation()
            sim_name = name or f"Simulation_{session_id[:8]}"

            # Add compounds
            sim.add_compounds(compounds)

            # Set property package
            sim.set_property_package(property_package)

            return sim, sim_name

        try:
            sim, sim_name = await self._run_in_executor(_create)

            self._sessions[session_id] = SimulationSession(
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

    async def load_simulation(
        self,
        session_id: str,
        file_path: str,
    ) -> dict:
        """Load a simulation from file.

        Args:
            session_id: Session identifier
            file_path: Path to simulation file (.dwxmz, .dwxml)

        Returns:
            Dictionary with simulation info
        """
        def _load():
            dw = self._get_dwsimpy()

            sim = dw.Simulation()
            sim.load(file_path)

            # Get simulation info
            compounds = sim.compounds
            prop_pkg = sim.property_package

            # Get streams and units
            streams = {}
            units = {}

            return sim, compounds, prop_pkg, streams, units

        try:
            # Resolve to absolute path
            abs_path = str(Path(file_path).resolve())

            sim, compounds, prop_pkg, streams, units = await self._run_in_executor(_load)

            self._sessions[session_id] = SimulationSession(
                simulation=sim,
                compounds=compounds,
                property_package=prop_pkg,
                streams=streams,
                unit_operations=units,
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
        self,
        session_id: str,
        file_path: str,
        compress: bool = True,
    ) -> dict:
        """Save the simulation to file.

        Args:
            session_id: Session identifier
            file_path: Output file path
            compress: Whether to compress (.dwxmz)

        Returns:
            Dictionary with success status
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

        def _save():
            abs_path = str(Path(file_path).resolve())
            session.simulation.save(abs_path, compress=compress)
            return abs_path

        try:
            saved_path = await self._run_in_executor(_save)
            return {
                "success": True,
                "file_path": saved_path,
                "message": f"Simulation saved to {saved_path}",
            }
        except Exception as e:
            logger.exception(f"Failed to save simulation: {e}")
            return {"success": False, "error": str(e)}

    async def solve_simulation(
        self,
        session_id: str,
        timeout: int = 300,
    ) -> dict:
        """Solve the simulation.

        Args:
            session_id: Session identifier
            timeout: Maximum solve time in seconds

        Returns:
            Dictionary with solve results
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

        def _solve():
            result = session.simulation.solve(timeout=timeout)

            # Collect stream results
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
            result, stream_results = await self._run_in_executor(_solve)
            session.solved = result.success

            return {
                "success": result.success,
                "converged": result.success,
                "iterations": result.iterations,
                "errors": result.errors if not result.success else [],
                "streams": stream_results,
                "message": "Simulation converged" if result.success else f"Simulation failed: {result.error_message}",
            }
        except Exception as e:
            logger.exception(f"Failed to solve simulation: {e}")
            return {"success": False, "error": str(e)}

    # ==================== STREAM OPERATIONS ====================

    async def create_material_stream(
        self,
        session_id: str,
        name: str,
        temperature: float,
        pressure: float,
        molar_flow: float,
        composition: dict[str, float],
    ) -> dict:
        """Create a material stream.

        Args:
            session_id: Session identifier
            name: Stream name
            temperature: Temperature in K
            pressure: Pressure in Pa
            molar_flow: Molar flow rate in mol/s
            composition: Mole fractions {compound: fraction}

        Returns:
            Dictionary with stream info
        """
        session = self._sessions.get(session_id)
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
            stream = await self._run_in_executor(_create)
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
            logger.exception(f"Failed to create stream: {e}")
            return {"success": False, "error": str(e)}

    async def modify_stream(
        self,
        session_id: str,
        stream_name: str,
        temperature: float | None = None,
        pressure: float | None = None,
        molar_flow: float | None = None,
        composition: dict[str, float] | None = None,
    ) -> dict:
        """Modify an existing stream's properties.

        Args:
            session_id: Session identifier
            stream_name: Name of stream to modify
            temperature: New temperature in K (optional)
            pressure: New pressure in Pa (optional)
            molar_flow: New molar flow in mol/s (optional)
            composition: New composition (optional)

        Returns:
            Dictionary with updated stream properties
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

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
            props, modified = await self._run_in_executor(_modify)

            return {
                "success": True,
                "stream_name": stream_name,
                "modified": modified,
                "properties": props,
                "message": f"Modified stream '{stream_name}': {', '.join(modified)}",
            }
        except Exception as e:
            logger.exception(f"Failed to modify stream: {e}")
            return {"success": False, "error": str(e)}

    async def get_stream_properties(
        self,
        session_id: str,
        stream_name: str,
    ) -> dict:
        """Get all properties of a stream.

        Args:
            session_id: Session identifier
            stream_name: Name of the stream

        Returns:
            Dictionary with stream properties
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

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
            props = await self._run_in_executor(_get_props)
            return {
                "success": True,
                "stream_name": stream_name,
                "properties": props,
            }
        except Exception as e:
            logger.exception(f"Failed to get stream properties: {e}")
            return {"success": False, "error": str(e)}

    # ==================== UNIT OPERATIONS ====================

    async def add_heater(
        self,
        session_id: str,
        name: str,
        outlet_temperature: float | None = None,
        heat_duty: float | None = None,
        efficiency: float = 1.0,
        inlet_stream: str | None = None,
        outlet_stream: str | None = None,
    ) -> dict:
        """Add a heater unit operation.

        Args:
            session_id: Session identifier
            name: Heater name
            outlet_temperature: Target outlet temperature in K
            heat_duty: Heat added in W
            efficiency: Efficiency (0-1)
            inlet_stream: Name of inlet stream to connect
            outlet_stream: Name for outlet stream

        Returns:
            Dictionary with heater info
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

        def _add():
            heater = session.simulation.add_heater(name)
            heater.efficiency = efficiency

            if outlet_temperature is not None:
                heater.outlet_temperature = outlet_temperature
            elif heat_duty is not None:
                heater.heat_duty = heat_duty

            # Connect streams
            if inlet_stream and inlet_stream in session.streams:
                heater.connect_inlet(session.streams[inlet_stream])

            if outlet_stream:
                out = session.simulation.create_material_stream(outlet_stream)
                heater.connect_outlet(out)
                session.streams[outlet_stream] = out

            return heater

        try:
            heater = await self._run_in_executor(_add)
            session.unit_operations[name] = heater

            return {
                "success": True,
                "name": name,
                "type": "heater",
                "outlet_temperature_K": outlet_temperature,
                "heat_duty_W": heat_duty,
                "efficiency": efficiency,
                "message": f"Heater '{name}' added",
            }
        except Exception as e:
            logger.exception(f"Failed to add heater: {e}")
            return {"success": False, "error": str(e)}

    async def add_cooler(
        self,
        session_id: str,
        name: str,
        outlet_temperature: float | None = None,
        heat_duty: float | None = None,
        efficiency: float = 1.0,
        inlet_stream: str | None = None,
        outlet_stream: str | None = None,
    ) -> dict:
        """Add a cooler unit operation.

        Args:
            session_id: Session identifier
            name: Cooler name
            outlet_temperature: Target outlet temperature in K
            heat_duty: Heat removed in W (positive value)
            efficiency: Efficiency (0-1)
            inlet_stream: Name of inlet stream
            outlet_stream: Name for outlet stream

        Returns:
            Dictionary with cooler info
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

        def _add():
            cooler = session.simulation.add_cooler(name)
            cooler.efficiency = efficiency

            if outlet_temperature is not None:
                cooler.outlet_temperature = outlet_temperature
            elif heat_duty is not None:
                cooler.heat_duty = -abs(heat_duty)  # Cooling is negative

            if inlet_stream and inlet_stream in session.streams:
                cooler.connect_inlet(session.streams[inlet_stream])

            if outlet_stream:
                out = session.simulation.create_material_stream(outlet_stream)
                cooler.connect_outlet(out)
                session.streams[outlet_stream] = out

            return cooler

        try:
            cooler = await self._run_in_executor(_add)
            session.unit_operations[name] = cooler

            return {
                "success": True,
                "name": name,
                "type": "cooler",
                "outlet_temperature_K": outlet_temperature,
                "heat_duty_W": heat_duty,
                "message": f"Cooler '{name}' added",
            }
        except Exception as e:
            logger.exception(f"Failed to add cooler: {e}")
            return {"success": False, "error": str(e)}

    async def add_pump(
        self,
        session_id: str,
        name: str,
        outlet_pressure: float | None = None,
        pressure_increase: float | None = None,
        efficiency: float = 0.75,
        inlet_stream: str | None = None,
        outlet_stream: str | None = None,
    ) -> dict:
        """Add a pump unit operation.

        Args:
            session_id: Session identifier
            name: Pump name
            outlet_pressure: Outlet pressure in Pa
            pressure_increase: Pressure increase in Pa
            efficiency: Pump efficiency (0-1)
            inlet_stream: Name of inlet stream
            outlet_stream: Name for outlet stream

        Returns:
            Dictionary with pump info
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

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
            pump = await self._run_in_executor(_add)
            session.unit_operations[name] = pump

            return {
                "success": True,
                "name": name,
                "type": "pump",
                "outlet_pressure_Pa": outlet_pressure,
                "pressure_increase_Pa": pressure_increase,
                "efficiency": efficiency,
                "message": f"Pump '{name}' added",
            }
        except Exception as e:
            logger.exception(f"Failed to add pump: {e}")
            return {"success": False, "error": str(e)}

    async def add_valve(
        self,
        session_id: str,
        name: str,
        outlet_pressure: float | None = None,
        pressure_drop: float | None = None,
        inlet_stream: str | None = None,
        outlet_stream: str | None = None,
    ) -> dict:
        """Add a valve unit operation.

        Args:
            session_id: Session identifier
            name: Valve name
            outlet_pressure: Outlet pressure in Pa
            pressure_drop: Pressure drop in Pa
            inlet_stream: Name of inlet stream
            outlet_stream: Name for outlet stream

        Returns:
            Dictionary with valve info
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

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
            valve = await self._run_in_executor(_add)
            session.unit_operations[name] = valve

            return {
                "success": True,
                "name": name,
                "type": "valve",
                "outlet_pressure_Pa": outlet_pressure,
                "pressure_drop_Pa": pressure_drop,
                "message": f"Valve '{name}' added",
            }
        except Exception as e:
            logger.exception(f"Failed to add valve: {e}")
            return {"success": False, "error": str(e)}

    async def add_mixer(
        self,
        session_id: str,
        name: str,
        inlet_streams: list[str] | None = None,
        outlet_stream: str | None = None,
        pressure_calculation: str = "Minimum",
    ) -> dict:
        """Add a mixer unit operation.

        Args:
            session_id: Session identifier
            name: Mixer name
            inlet_streams: Names of inlet streams
            outlet_stream: Name for outlet stream
            pressure_calculation: "Minimum", "Maximum", "Average"

        Returns:
            Dictionary with mixer info
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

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
            mixer = await self._run_in_executor(_add)
            session.unit_operations[name] = mixer

            return {
                "success": True,
                "name": name,
                "type": "mixer",
                "inlet_streams": inlet_streams,
                "outlet_stream": outlet_stream,
                "message": f"Mixer '{name}' added",
            }
        except Exception as e:
            logger.exception(f"Failed to add mixer: {e}")
            return {"success": False, "error": str(e)}

    async def add_splitter(
        self,
        session_id: str,
        name: str,
        split_ratios: list[float],
        inlet_stream: str | None = None,
        outlet_streams: list[str] | None = None,
    ) -> dict:
        """Add a splitter unit operation.

        Args:
            session_id: Session identifier
            name: Splitter name
            split_ratios: List of split fractions (must sum to 1)
            inlet_stream: Name of inlet stream
            outlet_streams: Names for outlet streams

        Returns:
            Dictionary with splitter info
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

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
            splitter = await self._run_in_executor(_add)
            session.unit_operations[name] = splitter

            return {
                "success": True,
                "name": name,
                "type": "splitter",
                "split_ratios": split_ratios,
                "message": f"Splitter '{name}' added",
            }
        except Exception as e:
            logger.exception(f"Failed to add splitter: {e}")
            return {"success": False, "error": str(e)}

    async def add_flash(
        self,
        session_id: str,
        name: str,
        temperature: float | None = None,
        pressure: float | None = None,
        heat_duty: float | None = None,
        inlet_stream: str | None = None,
        vapor_outlet: str | None = None,
        liquid_outlet: str | None = None,
    ) -> dict:
        """Add a flash separator unit operation.

        Args:
            session_id: Session identifier
            name: Flash name
            temperature: Flash temperature in K
            pressure: Flash pressure in Pa
            heat_duty: Heat duty in W
            inlet_stream: Name of inlet stream
            vapor_outlet: Name for vapor outlet stream
            liquid_outlet: Name for liquid outlet stream

        Returns:
            Dictionary with flash info
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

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
            flash = await self._run_in_executor(_add)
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
            logger.exception(f"Failed to add flash: {e}")
            return {"success": False, "error": str(e)}

    async def add_cstr(
        self,
        session_id: str,
        name: str,
        volume: float,
        temperature: float | None = None,
        pressure: float | None = None,
        isothermal: bool = True,
        inlet_stream: str | None = None,
        outlet_stream: str | None = None,
    ) -> dict:
        """Add a CSTR (Continuous Stirred Tank Reactor).

        Args:
            session_id: Session identifier
            name: CSTR name
            volume: Reactor volume in m³
            temperature: Operating temperature in K
            pressure: Operating pressure in Pa
            isothermal: Whether reactor is isothermal
            inlet_stream: Name of inlet stream
            outlet_stream: Name for outlet stream

        Returns:
            Dictionary with CSTR info
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

        def _add():
            cstr = session.simulation.add_cstr(name)
            cstr.volume = volume
            cstr.isothermal = isothermal

            if temperature is not None:
                cstr.temperature = temperature
            if pressure is not None:
                cstr.pressure = pressure

            if inlet_stream and inlet_stream in session.streams:
                cstr.connect_inlet(session.streams[inlet_stream])

            if outlet_stream:
                out = session.simulation.create_material_stream(outlet_stream)
                cstr.connect_outlet(out)
                session.streams[outlet_stream] = out

            return cstr

        try:
            cstr = await self._run_in_executor(_add)
            session.unit_operations[name] = cstr

            return {
                "success": True,
                "name": name,
                "type": "cstr",
                "volume_m3": volume,
                "isothermal": isothermal,
                "message": f"CSTR '{name}' added",
            }
        except Exception as e:
            logger.exception(f"Failed to add CSTR: {e}")
            return {"success": False, "error": str(e)}

    async def connect_streams(
        self,
        session_id: str,
        unit_name: str,
        inlet_streams: list[str] | None = None,
        outlet_streams: list[str] | None = None,
    ) -> dict:
        """Connect streams to a unit operation.

        Args:
            session_id: Session identifier
            unit_name: Name of unit operation
            inlet_streams: Names of inlet streams to connect
            outlet_streams: Names of outlet streams to connect

        Returns:
            Dictionary with connection status
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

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
            connected = await self._run_in_executor(_connect)

            return {
                "success": True,
                "unit_name": unit_name,
                "connected": connected,
                "message": f"Connected streams to '{unit_name}'",
            }
        except Exception as e:
            logger.exception(f"Failed to connect streams: {e}")
            return {"success": False, "error": str(e)}

    # ==================== SENSITIVITY ANALYSIS ====================

    async def run_sensitivity_analysis(
        self,
        session_id: str,
        variable_object: str,
        variable_property: str,
        min_value: float,
        max_value: float,
        steps: int,
        output_objects: list[str],
        output_properties: list[str],
    ) -> dict:
        """Run sensitivity analysis.

        Args:
            session_id: Session identifier
            variable_object: Name of object to vary (stream or unit)
            variable_property: Property to vary (temperature, pressure, molar_flow)
            min_value: Minimum value
            max_value: Maximum value
            steps: Number of steps
            output_objects: Names of objects to track
            output_properties: Properties to track

        Returns:
            Dictionary with sensitivity data
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

        def _run():
            import numpy as np

            # Get the variable object
            var_obj = session.streams.get(variable_object) or session.unit_operations.get(variable_object)
            if not var_obj:
                raise ValueError(f"Object '{variable_object}' not found")

            # Generate sweep values
            sweep_values = np.linspace(min_value, max_value, steps)

            # Results storage
            results = {
                "input": {
                    "object": variable_object,
                    "property": variable_property,
                    "values": sweep_values.tolist(),
                },
                "outputs": {},
            }

            # Initialize output arrays
            for obj_name, prop_name in zip(output_objects, output_properties):
                key = f"{obj_name}.{prop_name}"
                results["outputs"][key] = []

            # Run sweep
            for val in sweep_values:
                # Set input value
                setattr(var_obj, variable_property, val)

                # Solve
                session.simulation.solve(timeout=60)

                # Collect outputs
                for obj_name, prop_name in zip(output_objects, output_properties):
                    out_obj = session.streams.get(obj_name) or session.unit_operations.get(obj_name)
                    if out_obj:
                        try:
                            value = getattr(out_obj, prop_name)
                        except:
                            value = None
                    else:
                        value = None

                    key = f"{obj_name}.{prop_name}"
                    results["outputs"][key].append(value)

            return results

        try:
            results = await self._run_in_executor(_run)

            return {
                "success": True,
                "sensitivity_data": results,
                "message": f"Sensitivity analysis completed with {steps} steps",
            }
        except Exception as e:
            logger.exception(f"Failed to run sensitivity analysis: {e}")
            return {"success": False, "error": str(e)}

    # ==================== STATE MANAGEMENT ====================

    def get_state(self, session_id: str) -> dict | None:
        """Get the current simulation state."""
        session = self._sessions.get(session_id)
        if not session:
            return None

        return {
            "name": session.name,
            "compounds": session.compounds,
            "property_package": session.property_package,
            "streams": list(session.streams.keys()),
            "unit_operations": list(session.unit_operations.keys()),
            "solved": session.solved,
            "file_path": session.file_path,
        }

    def clear_session(self, session_id: str) -> bool:
        """Clear a simulation session."""
        if session_id in self._sessions:
            try:
                session = self._sessions[session_id]
                if session.simulation:
                    session.simulation.close()
            except:
                pass
            del self._sessions[session_id]
            return True
        return False

    def shutdown(self):
        """Shutdown the server and release resources."""
        self._executor.shutdown(wait=True)
        for session_id in list(self._sessions.keys()):
            self.clear_session(session_id)
        self._sessions.clear()

    # ==================== TOOL DEFINITIONS ====================

    def get_tool_definitions(self) -> list[dict]:
        """Get all available tool definitions for the agent."""
        return [
            {
                "name": "dwsim_search_compounds",
                "description": "Search for compounds in the DWSIM database by name.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Search query (partial match)",
                        },
                        "limit": {
                            "type": "integer",
                            "description": "Maximum results (default 20)",
                            "default": 20,
                        },
                    },
                    "required": ["query"],
                },
            },
            {
                "name": "dwsim_get_compound_info",
                "description": "Get detailed information about a specific compound.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {
                            "type": "string",
                            "description": "Compound name",
                        },
                    },
                    "required": ["name"],
                },
            },
            {
                "name": "dwsim_create_simulation",
                "description": "Create a new DWSIM simulation with compounds and property package.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "compounds": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "List of compound names",
                        },
                        "property_package": {
                            "type": "string",
                            "description": "Thermodynamic property package (NRTL, UNIQUAC, Peng-Robinson, SRK, etc.)",
                        },
                        "name": {
                            "type": "string",
                            "description": "Optional simulation name",
                        },
                    },
                    "required": ["compounds", "property_package"],
                },
            },
            {
                "name": "dwsim_load_simulation",
                "description": "Load an existing DWSIM simulation file.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "file_path": {
                            "type": "string",
                            "description": "Path to simulation file (.dwxmz, .dwxml)",
                        },
                    },
                    "required": ["file_path"],
                },
            },
            {
                "name": "dwsim_save_simulation",
                "description": "Save the current simulation to a file.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "file_path": {
                            "type": "string",
                            "description": "Output file path",
                        },
                        "compress": {
                            "type": "boolean",
                            "description": "Compress the file (default true)",
                            "default": True,
                        },
                    },
                    "required": ["file_path"],
                },
            },
            {
                "name": "dwsim_create_stream",
                "description": "Create a material stream with specified conditions.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {
                            "type": "string",
                            "description": "Stream name",
                        },
                        "temperature": {
                            "type": "number",
                            "description": "Temperature in Kelvin",
                        },
                        "pressure": {
                            "type": "number",
                            "description": "Pressure in Pascal",
                        },
                        "molar_flow": {
                            "type": "number",
                            "description": "Molar flow rate in mol/s",
                        },
                        "composition": {
                            "type": "object",
                            "description": "Mole fractions as {compound: fraction}",
                        },
                    },
                    "required": ["name", "temperature", "pressure", "molar_flow", "composition"],
                },
            },
            {
                "name": "dwsim_modify_stream",
                "description": "Modify properties of an existing stream.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "stream_name": {
                            "type": "string",
                            "description": "Name of stream to modify",
                        },
                        "temperature": {
                            "type": "number",
                            "description": "New temperature in K",
                        },
                        "pressure": {
                            "type": "number",
                            "description": "New pressure in Pa",
                        },
                        "molar_flow": {
                            "type": "number",
                            "description": "New molar flow in mol/s",
                        },
                        "composition": {
                            "type": "object",
                            "description": "New composition",
                        },
                    },
                    "required": ["stream_name"],
                },
            },
            {
                "name": "dwsim_get_stream_properties",
                "description": "Get all thermodynamic properties of a stream.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "stream_name": {
                            "type": "string",
                            "description": "Stream name",
                        },
                    },
                    "required": ["stream_name"],
                },
            },
            {
                "name": "dwsim_add_heater",
                "description": "Add a heater to the flowsheet.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "Heater name"},
                        "outlet_temperature": {"type": "number", "description": "Target temperature in K"},
                        "heat_duty": {"type": "number", "description": "Heat added in W"},
                        "efficiency": {"type": "number", "description": "Efficiency 0-1"},
                        "inlet_stream": {"type": "string", "description": "Inlet stream name"},
                        "outlet_stream": {"type": "string", "description": "Outlet stream name"},
                    },
                    "required": ["name"],
                },
            },
            {
                "name": "dwsim_add_cooler",
                "description": "Add a cooler to the flowsheet.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "Cooler name"},
                        "outlet_temperature": {"type": "number", "description": "Target temperature in K"},
                        "heat_duty": {"type": "number", "description": "Heat removed in W"},
                        "efficiency": {"type": "number", "description": "Efficiency 0-1"},
                        "inlet_stream": {"type": "string", "description": "Inlet stream name"},
                        "outlet_stream": {"type": "string", "description": "Outlet stream name"},
                    },
                    "required": ["name"],
                },
            },
            {
                "name": "dwsim_add_pump",
                "description": "Add a pump to the flowsheet.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "Pump name"},
                        "outlet_pressure": {"type": "number", "description": "Outlet pressure in Pa"},
                        "pressure_increase": {"type": "number", "description": "Pressure increase in Pa"},
                        "efficiency": {"type": "number", "description": "Efficiency 0-1"},
                        "inlet_stream": {"type": "string", "description": "Inlet stream name"},
                        "outlet_stream": {"type": "string", "description": "Outlet stream name"},
                    },
                    "required": ["name"],
                },
            },
            {
                "name": "dwsim_add_valve",
                "description": "Add a valve to the flowsheet.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "Valve name"},
                        "outlet_pressure": {"type": "number", "description": "Outlet pressure in Pa"},
                        "pressure_drop": {"type": "number", "description": "Pressure drop in Pa"},
                        "inlet_stream": {"type": "string", "description": "Inlet stream name"},
                        "outlet_stream": {"type": "string", "description": "Outlet stream name"},
                    },
                    "required": ["name"],
                },
            },
            {
                "name": "dwsim_add_mixer",
                "description": "Add a mixer to combine multiple streams.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "Mixer name"},
                        "inlet_streams": {"type": "array", "items": {"type": "string"}, "description": "Inlet stream names"},
                        "outlet_stream": {"type": "string", "description": "Outlet stream name"},
                        "pressure_calculation": {"type": "string", "description": "Minimum, Maximum, or Average"},
                    },
                    "required": ["name"],
                },
            },
            {
                "name": "dwsim_add_splitter",
                "description": "Add a splitter to divide a stream.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "Splitter name"},
                        "split_ratios": {"type": "array", "items": {"type": "number"}, "description": "Split fractions"},
                        "inlet_stream": {"type": "string", "description": "Inlet stream name"},
                        "outlet_streams": {"type": "array", "items": {"type": "string"}, "description": "Outlet stream names"},
                    },
                    "required": ["name", "split_ratios"],
                },
            },
            {
                "name": "dwsim_add_flash",
                "description": "Add a flash separator.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "Flash name"},
                        "temperature": {"type": "number", "description": "Flash temperature in K"},
                        "pressure": {"type": "number", "description": "Flash pressure in Pa"},
                        "inlet_stream": {"type": "string", "description": "Inlet stream name"},
                        "vapor_outlet": {"type": "string", "description": "Vapor outlet stream name"},
                        "liquid_outlet": {"type": "string", "description": "Liquid outlet stream name"},
                    },
                    "required": ["name"],
                },
            },
            {
                "name": "dwsim_add_cstr",
                "description": "Add a CSTR (Continuous Stirred Tank Reactor).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "CSTR name"},
                        "volume": {"type": "number", "description": "Reactor volume in m³"},
                        "temperature": {"type": "number", "description": "Temperature in K"},
                        "pressure": {"type": "number", "description": "Pressure in Pa"},
                        "isothermal": {"type": "boolean", "description": "Isothermal operation"},
                        "inlet_stream": {"type": "string", "description": "Inlet stream name"},
                        "outlet_stream": {"type": "string", "description": "Outlet stream name"},
                    },
                    "required": ["name", "volume"],
                },
            },
            {
                "name": "dwsim_connect_streams",
                "description": "Connect streams to a unit operation.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "unit_name": {"type": "string", "description": "Unit operation name"},
                        "inlet_streams": {"type": "array", "items": {"type": "string"}, "description": "Inlet stream names"},
                        "outlet_streams": {"type": "array", "items": {"type": "string"}, "description": "Outlet stream names"},
                    },
                    "required": ["unit_name"],
                },
            },
            {
                "name": "dwsim_solve",
                "description": "Solve the simulation and get results.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "timeout": {
                            "type": "integer",
                            "description": "Max solve time in seconds (default 300)",
                            "default": 300,
                        },
                    },
                },
            },
            {
                "name": "dwsim_sensitivity_analysis",
                "description": "Run sensitivity analysis by varying a parameter.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "variable_object": {"type": "string", "description": "Object to vary (stream or unit name)"},
                        "variable_property": {"type": "string", "description": "Property to vary (temperature, pressure, molar_flow)"},
                        "min_value": {"type": "number", "description": "Minimum value"},
                        "max_value": {"type": "number", "description": "Maximum value"},
                        "steps": {"type": "integer", "description": "Number of steps"},
                        "output_objects": {"type": "array", "items": {"type": "string"}, "description": "Objects to track"},
                        "output_properties": {"type": "array", "items": {"type": "string"}, "description": "Properties to track"},
                    },
                    "required": ["variable_object", "variable_property", "min_value", "max_value", "steps", "output_objects", "output_properties"],
                },
            },
        ]
