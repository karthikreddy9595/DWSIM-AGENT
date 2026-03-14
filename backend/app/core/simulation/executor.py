"""Simulation executor wrapping dwsimpy for DWSIM operations."""

import asyncio
import logging
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Property package mapping
PROPERTY_PACKAGES = {
    "NRTL": "NRTL",
    "UNIQUAC": "UNIQUAC",
    "Wilson": "UNIFAC",
    "UNIFAC": "UNIFAC",
    "Peng-Robinson": "Peng-Robinson",
    "PR": "Peng-Robinson",
    "SRK": "SRK",
    "Steam Tables": "Steam Tables (IAPWS-IF97)",
    "CoolProp": "CoolProp",
    "Ideal": "Ideal",
}

# Unit operation type mapping - only types supported by dwsimpy Simulation class
SUPPORTED_UNIT_TYPES = {
    "heater": "Heater - increase stream temperature",
    "cooler": "Cooler - decrease stream temperature",
    "pump": "Pump - increase liquid pressure",
    "valve": "Valve - reduce pressure (throttling)",
    "flash": "Flash - vapor-liquid separation",
    "mixer": "Mixer - combine multiple streams",
    "splitter": "Splitter - divide stream into multiple",
}


@dataclass
class SessionSimulation:
    """Container for a session's simulation state."""
    simulation: Any  # dwsimpy Simulation object
    streams: dict[str, Any] = field(default_factory=dict)
    unit_operations: dict[str, Any] = field(default_factory=dict)
    compounds: list[str] = field(default_factory=list)
    property_package: str = ""
    solved: bool = False
    name: str = ""


class SimulationExecutor:
    """Executor for DWSIM simulation operations."""

    def __init__(
        self,
        dwsim_path: str | None = None,
        max_concurrent: int = 4,
        upload_dir: str = "./data/uploads",
        export_dir: str = "./data/exports",
    ):
        """Initialize the simulation executor.

        Args:
            dwsim_path: Path to DWSIM installation (auto-detected if not provided)
            max_concurrent: Maximum concurrent simulations
            upload_dir: Directory for uploaded files
            export_dir: Directory for exported files
        """
        self.dwsim_path = dwsim_path
        self.max_concurrent = max_concurrent
        self.upload_dir = Path(upload_dir)
        self.export_dir = Path(export_dir)

        # Ensure directories exist
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.export_dir.mkdir(parents=True, exist_ok=True)

        # Session storage
        self._sessions: dict[str, SessionSimulation] = {}

        # Thread pool for blocking DWSIM operations
        self._executor = ThreadPoolExecutor(max_workers=max_concurrent)

        # Lazy-load dwsimpy
        self._dwsimpy = None
        self._dwsimpy_initialized = False
        self._compound_db = None

    def _get_dwsimpy(self):
        """Lazy load and initialize dwsimpy module."""
        if self._dwsimpy is None:
            try:
                import dwsimpy
                self._dwsimpy = dwsimpy
                logger.info("dwsimpy loaded successfully")
            except ImportError as e:
                logger.error(f"Failed to import dwsimpy: {e}")
                raise ImportError(
                    "dwsimpy is not installed. Please install it with: pip install dwsimpy"
                ) from e

        if not self._dwsimpy_initialized:
            try:
                if self.dwsim_path:
                    self._dwsimpy.init(self.dwsim_path)
                else:
                    self._dwsimpy.init()
                self._dwsimpy_initialized = True
                logger.info("DWSIM initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize DWSIM: {e}")
                raise

        return self._dwsimpy

    async def _run_in_executor(self, func, *args, **kwargs):
        """Run a blocking function in the thread pool."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            self._executor,
            lambda: func(*args, **kwargs),
        )

    def _find_similar_compounds(self, dwsimpy, query: str, limit: int = 10) -> list[str]:
        """Find compounds with names similar to the query.

        Handles common naming variations like:
        - Butane -> N-butane, Isobutane
        - Propane -> Propane
        - Ethanol -> Ethanol
        """
        try:
            # Search for compounds containing the query
            results = dwsimpy.search_compounds(query, limit=limit)
            if results:
                return results

            # Try common prefixes/variations
            variations = [
                f"N-{query.lower()}",
                f"n-{query}",
                f"Iso{query.lower()}",
                f"iso-{query.lower()}",
                query.lower(),
                query.upper(),
                query.capitalize(),
            ]

            for variation in variations:
                results = dwsimpy.search_compounds(variation, limit=5)
                if results:
                    return results

            # Try first 3-4 letters
            if len(query) >= 3:
                results = dwsimpy.search_compounds(query[:4], limit=limit)
                if results:
                    # Filter to those that start with similar letters
                    filtered = [r for r in results if r.lower().startswith(query[:3].lower())]
                    return filtered if filtered else results

            return []
        except Exception as e:
            logger.warning(f"Error searching for compounds: {e}")
            return []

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
            property_package: Thermodynamic property package name
            name: Optional simulation name

        Returns:
            Result dictionary with success status
        """
        def _create():
            dwsimpy = self._get_dwsimpy()

            # Map property package name
            pp_name = PROPERTY_PACKAGES.get(property_package, property_package)

            # Create simulation
            sim = dwsimpy.Simulation()

            # Set simulation name
            sim_name = name or f"Simulation_{session_id[:8]}"
            sim.name = sim_name

            # Add compounds with fuzzy matching for common names
            for compound in compounds:
                try:
                    sim.add_compound(compound)
                except Exception as e:
                    logger.warning(f"Failed to add compound {compound}: {e}")
                    # Try to find similar compound names
                    suggestions = self._find_similar_compounds(dwsimpy, compound)
                    if suggestions:
                        # Try the first suggestion
                        try:
                            sim.add_compound(suggestions[0])
                            logger.info(f"Used '{suggestions[0]}' instead of '{compound}'")
                            continue
                        except Exception:
                            pass
                        suggestion_str = ", ".join(suggestions[:5])
                        raise ValueError(
                            f"Compound '{compound}' not found. Did you mean: {suggestion_str}? "
                            f"Use search_compounds to find the exact name."
                        )
                    else:
                        raise ValueError(
                            f"Compound '{compound}' not found in database. "
                            f"Use search_compounds to find available compounds."
                        )

            # Set property package
            try:
                sim.set_property_package(pp_name)
            except Exception as e:
                logger.warning(f"Failed to set property package {pp_name}: {e}")
                raise ValueError(f"Property package '{property_package}' not available")

            return sim, sim_name

        try:
            sim, sim_name = await self._run_in_executor(_create)

            # Store session
            self._sessions[session_id] = SessionSimulation(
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
                "message": f"Created simulation '{sim_name}' with {len(compounds)} compounds using {property_package}",
            }
        except Exception as e:
            logger.exception(f"Failed to create simulation: {e}")
            return {"success": False, "error": str(e)}

    async def create_stream(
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
            temperature: Temperature in Kelvin
            pressure: Pressure in Pascal
            molar_flow: Molar flow rate in mol/s
            composition: Compound mole fractions

        Returns:
            Result dictionary
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

        def _create_stream():
            sim = session.simulation

            # Create material stream
            stream = sim.create_material_stream(name)

            # Set conditions using property assignment (dwsimpy API)
            stream.temperature = temperature
            stream.pressure = pressure
            stream.molar_flow = molar_flow

            # Set composition as dict
            stream.composition = composition

            return stream

        try:
            stream = await self._run_in_executor(_create_stream)
            session.streams[name] = stream
            session.solved = False

            return {
                "success": True,
                "name": name,
                "temperature_K": temperature,
                "pressure_Pa": pressure,
                "molar_flow_mol_s": molar_flow,
                "composition": composition,
                "message": f"Created stream '{name}' at {temperature:.2f} K, {pressure/1e5:.2f} bar",
            }
        except Exception as e:
            logger.exception(f"Failed to create stream: {e}")
            return {"success": False, "error": str(e)}

    async def add_unit_operation(
        self,
        session_id: str,
        unit_type: str,
        name: str,
        specifications: dict | None = None,
        inlet_stream: str | None = None,
        outlet_stream: str | None = None,
    ) -> dict:
        """Add a unit operation to the flowsheet.

        Args:
            session_id: Session identifier
            unit_type: Type of unit operation
            name: Unit operation name
            specifications: Unit-specific parameters
            inlet_stream: Name of inlet stream to connect
            outlet_stream: Name for outlet stream

        Returns:
            Result dictionary
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

        specifications = specifications or {}

        def _add_unit():
            sim = session.simulation

            # Create unit operation using specific add methods
            # Note: Only these unit types are currently supported by dwsimpy:
            # heater, cooler, pump, valve, mixer, splitter, flash
            if unit_type == "heater":
                unit = sim.add_heater(name)
            elif unit_type == "cooler":
                unit = sim.add_cooler(name)
            elif unit_type == "pump":
                unit = sim.add_pump(name)
            elif unit_type == "valve":
                unit = sim.add_valve(name)
            elif unit_type == "mixer":
                unit = sim.add_mixer(name)
            elif unit_type == "splitter":
                unit = sim.add_splitter(name)
            elif unit_type == "flash":
                unit = sim.add_flash(name)
            else:
                # These unit types are not yet implemented in dwsimpy:
                # compressor, expander, heat_exchanger, distillation_column,
                # absorption_column, cstr, pfr, equilibrium_reactor, conversion_reactor
                raise ValueError(
                    f"Unit type '{unit_type}' is not yet supported by dwsimpy. "
                    f"Supported types: heater, cooler, pump, valve, mixer, splitter, flash"
                )

            # Apply specifications based on unit type (using property assignment)
            if unit_type in ("heater", "cooler"):
                if "outlet_temperature" in specifications:
                    unit.outlet_temperature = specifications["outlet_temperature"]
                elif "heat_duty" in specifications:
                    unit.heat_duty = specifications["heat_duty"]

            elif unit_type == "pump":
                if "outlet_pressure" in specifications:
                    unit.outlet_pressure = specifications["outlet_pressure"]
                elif "pressure_increase" in specifications:
                    unit.pressure_increase = specifications["pressure_increase"]

            elif unit_type == "valve":
                if "outlet_pressure" in specifications:
                    unit.outlet_pressure = specifications["outlet_pressure"]

            elif unit_type == "flash":
                if "temperature" in specifications:
                    unit.temperature = specifications["temperature"]
                if "pressure" in specifications:
                    unit.pressure = specifications["pressure"]

            elif unit_type == "splitter":
                if "split_ratios" in specifications:
                    unit.split_ratios = specifications["split_ratios"]

            # Connect inlet stream if provided
            inlet_connected = False
            if inlet_stream:
                inlet = session.streams.get(inlet_stream)
                if inlet:
                    try:
                        unit.connect_inlet(inlet)
                        inlet_connected = True
                    except Exception as conn_err:
                        logger.warning(f"Failed to connect inlet stream '{inlet_stream}': {conn_err}")
                else:
                    logger.warning(f"Inlet stream '{inlet_stream}' not found. Available streams: {list(session.streams.keys())}")

            # Create and connect outlet stream if requested
            outlet = None
            outlet_connected = False
            if outlet_stream:
                try:
                    outlet = sim.create_material_stream(outlet_stream)
                    unit.connect_outlet(outlet)
                    session.streams[outlet_stream] = outlet
                    outlet_connected = True
                except Exception as conn_err:
                    logger.warning(f"Failed to create/connect outlet stream '{outlet_stream}': {conn_err}")

            return unit, outlet, inlet_connected, outlet_connected

        try:
            unit, outlet, inlet_connected, outlet_connected = await self._run_in_executor(_add_unit)
            session.unit_operations[name] = unit
            session.solved = False

            result = {
                "success": True,
                "name": name,
                "unit_type": unit_type,
                "specifications": specifications,
                "message": f"Added {unit_type} '{name}'",
            }

            # Report connection status
            warnings = []
            if inlet_stream:
                result["inlet_stream"] = inlet_stream
                if inlet_connected:
                    result["message"] += f" connected to inlet '{inlet_stream}'"
                else:
                    warnings.append(f"Could not connect inlet stream '{inlet_stream}' - stream not found or connection failed. Available streams: {list(session.streams.keys())}")

            if outlet_stream:
                result["outlet_stream"] = outlet_stream
                if outlet_connected:
                    result["message"] += f" with outlet stream '{outlet_stream}'"
                else:
                    warnings.append(f"Could not create/connect outlet stream '{outlet_stream}'")

            if warnings:
                result["warnings"] = warnings

            return result
        except Exception as e:
            logger.exception(f"Failed to add unit operation: {e}")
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
            unit_name: Unit operation name
            inlet_streams: Names of inlet streams
            outlet_streams: Names of outlet streams

        Returns:
            Result dictionary
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

        inlet_streams = inlet_streams or []
        outlet_streams = outlet_streams or []

        def _connect():
            unit = session.unit_operations.get(unit_name)
            if not unit:
                raise ValueError(f"Unit operation '{unit_name}' not found")

            connected_inlets = []
            connected_outlets = []

            for stream_name in inlet_streams:
                stream = session.streams.get(stream_name)
                if stream:
                    unit.connect_inlet(stream)
                    connected_inlets.append(stream_name)
                else:
                    logger.warning(f"Inlet stream '{stream_name}' not found")

            for stream_name in outlet_streams:
                stream = session.streams.get(stream_name)
                if stream:
                    unit.connect_outlet(stream)
                    connected_outlets.append(stream_name)
                else:
                    logger.warning(f"Outlet stream '{stream_name}' not found")

            return connected_inlets, connected_outlets

        try:
            inlets, outlets = await self._run_in_executor(_connect)
            session.solved = False

            return {
                "success": True,
                "unit_name": unit_name,
                "connected_inlets": inlets,
                "connected_outlets": outlets,
                "message": f"Connected streams to '{unit_name}'",
            }
        except Exception as e:
            logger.exception(f"Failed to connect streams: {e}")
            return {"success": False, "error": str(e)}

    async def solve(
        self,
        session_id: str,
        timeout: int = 120,
    ) -> dict:
        """Solve the simulation.

        Args:
            session_id: Session identifier
            timeout: Maximum solve time in seconds

        Returns:
            Result dictionary with stream results
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

        def _solve():
            sim = session.simulation

            # Solve with timeout - returns SolveResult object
            result = sim.solve(timeout=timeout)

            # Extract convergence status from SolveResult
            converged = result.success if hasattr(result, 'success') else bool(result)

            # Collect stream results using property access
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
                        "entropy_J_mol_K": stream.entropy,
                        "composition": stream.composition,
                    }
                except Exception as e:
                    logger.warning(f"Failed to get properties for stream {name}: {e}")
                    stream_results[name] = {"error": str(e)}

            return converged, stream_results

        try:
            converged, stream_results = await self._run_in_executor(_solve)
            session.solved = converged

            return {
                "success": True,
                "converged": converged,
                "streams": stream_results,
                "message": "Simulation converged successfully" if converged else "Simulation did not converge",
            }
        except asyncio.TimeoutError:
            return {"success": False, "error": f"Simulation timed out after {timeout} seconds"}
        except Exception as e:
            logger.exception(f"Failed to solve simulation: {e}")
            return {"success": False, "error": str(e)}

    async def get_stream_properties(
        self,
        session_id: str,
        stream_name: str,
    ) -> dict:
        """Get properties of a material stream.

        Args:
            session_id: Session identifier
            stream_name: Name of the stream

        Returns:
            Result dictionary with stream properties
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

        def _get_props():
            stream = session.streams.get(stream_name)
            if not stream:
                raise ValueError(f"Stream '{stream_name}' not found")

            # Use property access (dwsimpy API)
            props = {
                "temperature_K": stream.temperature,
                "pressure_Pa": stream.pressure,
                "molar_flow_mol_s": stream.molar_flow,
                "mass_flow_kg_s": stream.mass_flow,
                "vapor_fraction": stream.vapor_fraction,
                "liquid_fraction": stream.liquid_fraction,
                "molar_enthalpy_J_mol": stream.enthalpy,
                "molar_entropy_J_mol_K": stream.entropy,
                "density_kg_m3": stream.density,
                "composition": stream.composition,
            }

            # Try to get optional properties
            try:
                props["viscosity_Pa_s"] = stream.viscosity
            except:
                pass
            try:
                props["thermal_conductivity_W_m_K"] = stream.thermal_conductivity
            except:
                pass

            return props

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

    async def modify_stream(
        self,
        session_id: str,
        stream_name: str,
        temperature: float | None = None,
        pressure: float | None = None,
        molar_flow: float | None = None,
        composition: dict | None = None,
    ) -> dict:
        """Modify properties of an existing material stream.

        Args:
            session_id: Session identifier
            stream_name: Name of the stream to modify
            temperature: New temperature in K (optional)
            pressure: New pressure in Pa (optional)
            molar_flow: New molar flow in mol/s (optional)
            composition: New composition as {compound: mole_fraction} (optional)

        Returns:
            Result dictionary with updated stream properties
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

        def _modify():
            stream = session.streams.get(stream_name)
            if not stream:
                raise ValueError(f"Stream '{stream_name}' not found")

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
                modified.append(f"composition updated")

            # Return current properties after modification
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

    async def run_sensitivity(
        self,
        session_id: str,
        variable: dict,
        outputs: list[dict],
    ) -> dict:
        """Run sensitivity analysis.

        Args:
            session_id: Session identifier
            variable: Input variable specification
                - object_name: Name of stream or unit
                - property_name: Property to vary
                - min_value: Minimum value
                - max_value: Maximum value
                - steps: Number of steps
            outputs: List of output properties to track
                - object_name: Name of stream or unit
                - property_name: Property to track

        Returns:
            Result dictionary with sensitivity data
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

        def _run_sensitivity():
            import numpy as np

            obj_name = variable["object_name"]
            prop_name = variable["property_name"]
            min_val = variable["min_value"]
            max_val = variable["max_value"]
            steps = variable.get("steps", 10)

            # Get the object to vary
            obj = session.streams.get(obj_name) or session.unit_operations.get(obj_name)
            if not obj:
                raise ValueError(f"Object '{obj_name}' not found")

            # Property setter mapping
            setter_map = {
                "temperature": "set_temperature",
                "pressure": "set_pressure",
                "molar_flow": "set_molar_flow",
                "heat_duty": "set_heat_duty",
                "outlet_temperature": "set_outlet_temperature",
                "outlet_pressure": "set_outlet_pressure",
            }

            setter_name = setter_map.get(prop_name)
            if not setter_name or not hasattr(obj, setter_name):
                raise ValueError(f"Cannot vary property '{prop_name}' on '{obj_name}'")

            setter = getattr(obj, setter_name)

            # Generate sweep values
            sweep_values = np.linspace(min_val, max_val, steps)

            # Run sweep
            results = {
                "input": {
                    "object": obj_name,
                    "property": prop_name,
                    "values": sweep_values.tolist(),
                },
                "outputs": {f"{o['object_name']}.{o['property_name']}": [] for o in outputs},
            }

            sim = session.simulation

            for val in sweep_values:
                # Set input value
                setter(val)

                # Solve
                sim.solve(timeout=60)

                # Collect outputs
                for out_spec in outputs:
                    out_obj_name = out_spec["object_name"]
                    out_prop_name = out_spec["property_name"]

                    out_obj = session.streams.get(out_obj_name) or session.unit_operations.get(out_obj_name)
                    if out_obj:
                        # Use property access
                        prop_map = {
                            "temperature": "temperature",
                            "pressure": "pressure",
                            "molar_flow": "molar_flow",
                            "mass_flow": "mass_flow",
                            "vapor_fraction": "vapor_fraction",
                            "enthalpy": "enthalpy",
                            "entropy": "entropy",
                            "heat_duty": "heat_duty",
                        }

                        prop_name = prop_map.get(out_prop_name, out_prop_name)
                        if hasattr(out_obj, prop_name):
                            value = getattr(out_obj, prop_name)
                        else:
                            value = None
                    else:
                        value = None

                    key = f"{out_obj_name}.{out_prop_name}"
                    results["outputs"][key].append(value)

            return results

        try:
            results = await self._run_in_executor(_run_sensitivity)
            return {
                "success": True,
                "sensitivity_data": results,
                "message": f"Completed sensitivity analysis with {variable.get('steps', 10)} steps",
            }
        except Exception as e:
            logger.exception(f"Failed to run sensitivity analysis: {e}")
            return {"success": False, "error": str(e)}

    async def search_compounds(
        self,
        query: str,
        limit: int = 20,
    ) -> dict:
        """Search for compounds in the DWSIM database.

        Args:
            query: Search query (partial match)
            limit: Maximum results

        Returns:
            Result dictionary with matching compounds
        """
        def _search():
            dwsimpy = self._get_dwsimpy()
            from dwsimpy.thermo import search_compounds

            # Use dwsimpy's search_compounds function
            matches = search_compounds(query, limit)
            return matches

        try:
            matches = await self._run_in_executor(_search)
            return {
                "success": True,
                "query": query,
                "count": len(matches),
                "compounds": matches,
            }
        except Exception as e:
            logger.exception(f"Failed to search compounds: {e}")
            return {"success": False, "error": str(e)}

    async def load_file(
        self,
        session_id: str,
        file_id: str,
    ) -> dict:
        """Load a simulation from file.

        Args:
            session_id: Session identifier
            file_id: ID of the uploaded file

        Returns:
            Result dictionary
        """
        # Find file by ID - use resolved absolute path
        file_path = None
        upload_dir = self.upload_dir.resolve()  # Convert to absolute path
        for ext in [".dwxmz", ".dwxml", ".dwsim"]:
            candidate = upload_dir / f"{file_id}{ext}"
            if candidate.exists():
                file_path = candidate
                break

        if not file_path:
            return {"success": False, "error": f"File with ID '{file_id}' not found in {upload_dir}"}

        def _load():
            dwsimpy = self._get_dwsimpy()

            # Load simulation using Simulation class
            sim = dwsimpy.Simulation()
            sim.load(str(file_path))

            # Extract compounds using property
            compounds = sim.compounds

            # Note: Stream/unit enumeration not directly available in dwsimpy
            # User will need to reference streams by name
            streams = {}
            units = {}

            return sim, compounds, streams, units

        try:
            sim, compounds, streams, units = await self._run_in_executor(_load)

            self._sessions[session_id] = SessionSimulation(
                simulation=sim,
                streams=streams,
                unit_operations=units,
                compounds=compounds,
                property_package=sim.property_package if hasattr(sim, 'property_package') else "Unknown",
                name=sim.name if hasattr(sim, 'name') else file_path.stem,
            )

            return {
                "success": True,
                "file_id": file_id,
                "compounds": compounds,
                "streams": list(streams.keys()),
                "unit_operations": list(units.keys()),
                "message": f"Loaded simulation with {len(compounds)} compounds, {len(streams)} streams, {len(units)} unit operations",
            }
        except Exception as e:
            logger.exception(f"Failed to load simulation file: {e}")
            return {"success": False, "error": str(e)}

    async def save_simulation(
        self,
        session_id: str,
        filename: str,
        format: str = "dwxmz",
    ) -> dict:
        """Save the current simulation to file.

        Args:
            session_id: Session identifier
            filename: Output filename (without extension)
            format: File format (dwxmz or dwxml)

        Returns:
            Result dictionary with file path
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

        # Generate unique file ID
        file_id = str(uuid.uuid4())
        file_path = self.export_dir / f"{file_id}.{format}"

        def _save():
            sim = session.simulation
            sim.save(str(file_path))
            return file_path

        try:
            saved_path = await self._run_in_executor(_save)
            return {
                "success": True,
                "file_id": file_id,
                "filename": f"{filename}.{format}",
                "path": str(saved_path),
                "message": f"Saved simulation as '{filename}.{format}'",
            }
        except Exception as e:
            logger.exception(f"Failed to save simulation: {e}")
            return {"success": False, "error": str(e)}

    def get_state(self, session_id: str) -> dict | None:
        """Get the current simulation state for a session.

        Args:
            session_id: Session identifier

        Returns:
            Simulation state dictionary or None
        """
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
        }

    def clear_session(self, session_id: str) -> bool:
        """Clear a simulation session.

        Args:
            session_id: Session identifier

        Returns:
            True if session was cleared
        """
        if session_id in self._sessions:
            del self._sessions[session_id]
            return True
        return False

    def shutdown(self):
        """Shutdown the executor and release resources."""
        self._executor.shutdown(wait=True)
        self._sessions.clear()
