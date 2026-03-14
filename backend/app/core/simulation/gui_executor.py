"""GUI-based simulation executor that opens DWSIM application.

This executor creates simulation files and opens them in the DWSIM GUI,
allowing users to watch the simulation being built and modified.
"""

import asyncio
import logging
import os
import subprocess
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Property package mapping for DWSIM XML format
PROPERTY_PACKAGES = {
    "NRTL": "NRTL",
    "UNIQUAC": "UNIQUAC",
    "Wilson": "Wilson",
    "UNIFAC": "UNIFAC",
    "Peng-Robinson": "Peng-Robinson (PR)",
    "SRK": "Soave-Redlich-Kwong (SRK)",
    "Steam Tables": "Steam Tables IAPWS-IF97",
    "CoolProp": "CoolProp",
}


@dataclass
class GUISessionSimulation:
    """Container for a GUI session's simulation state."""
    file_path: Path | None = None
    compounds: list[str] = field(default_factory=list)
    property_package: str = ""
    streams: dict[str, dict] = field(default_factory=dict)
    unit_operations: dict[str, dict] = field(default_factory=dict)
    solved: bool = False
    name: str = ""
    process: subprocess.Popen | None = None


class DWSIMGUIExecutor:
    """Executor for DWSIM operations that opens the GUI application."""

    def __init__(
        self,
        dwsim_path: str | None = None,
        max_concurrent: int = 1,
        upload_dir: str = "./data/uploads",
        export_dir: str = "./data/exports",
    ):
        """Initialize the GUI executor.

        Args:
            dwsim_path: Path to DWSIM installation
            max_concurrent: Maximum concurrent simulations
            upload_dir: Directory for uploaded files
            export_dir: Directory for exported files
        """
        self.dwsim_path = dwsim_path or self._find_dwsim_path()
        self.max_concurrent = max_concurrent

        # Use same directories as headless executor (relative paths)
        # These will be resolved to absolute paths when opening files in DWSIM
        self.upload_dir = Path(upload_dir)
        self.export_dir = Path(export_dir)

        # Ensure directories exist
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.export_dir.mkdir(parents=True, exist_ok=True)

        logger.info(f"GUI Executor upload directory: {self.upload_dir.resolve()}")
        logger.info(f"GUI Executor export directory: {self.export_dir.resolve()}")

        # Session storage
        self._sessions: dict[str, GUISessionSimulation] = {}

        # Thread pool
        self._executor = ThreadPoolExecutor(max_workers=max_concurrent)

        # Find DWSIM executable
        self.dwsim_exe = self._find_dwsim_exe()

    def _find_dwsim_path(self) -> str:
        """Find DWSIM installation path."""
        username = os.environ.get("USERNAME", os.environ.get("USER", ""))

        # Check environment variable first
        env_path = os.environ.get("DWSIM_PATH", "")
        if env_path and os.path.exists(env_path):
            logger.info(f"Found DWSIM at DWSIM_PATH: {env_path}")
            return env_path

        # Common installation paths
        common_paths = [
            r"D:\Program Files\DWSIM",
            r"C:\Program Files\DWSIM",
            r"C:\Program Files (x86)\DWSIM",
            rf"C:\Users\{username}\AppData\Local\DWSIM",
            r"D:\DWSIM",
            r"C:\DWSIM",
        ]

        for path in common_paths:
            if path and os.path.exists(path):
                logger.info(f"Found DWSIM at: {path}")
                return path

        logger.warning("DWSIM installation not found")
        return ""

    def _find_dwsim_exe(self) -> str | None:
        """Find the DWSIM executable."""
        if not self.dwsim_path:
            return None

        # Common executable names
        exe_names = ["DWSIM.exe", "dwsim.exe", "DWSIM.Desktop.exe"]

        for exe_name in exe_names:
            exe_path = os.path.join(self.dwsim_path, exe_name)
            if os.path.exists(exe_path):
                logger.info(f"Found DWSIM executable: {exe_path}")
                return exe_path

        logger.warning(f"DWSIM executable not found in {self.dwsim_path}")
        return None

    async def _run_in_executor(self, func, *args, **kwargs):
        """Run a blocking function in the thread pool."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            self._executor,
            lambda: func(*args, **kwargs),
        )

    async def create_simulation(
        self,
        session_id: str,
        compounds: list[str],
        property_package: str,
        name: str | None = None,
    ) -> dict:
        """Create a new DWSIM simulation and open in GUI.

        Opens DWSIM application and provides instructions for the user to
        set up the simulation manually.

        Args:
            session_id: Session identifier
            compounds: List of compound names
            property_package: Thermodynamic property package name
            name: Optional simulation name

        Returns:
            Result dictionary with success status
        """
        sim_name = name or f"Simulation_{session_id[:8]}"

        def _create():
            # Just open DWSIM without a file - user will create new simulation
            process = self._open_dwsim_new()

            # Wait for DWSIM to start
            time.sleep(3)

            return process

        try:
            process = await self._run_in_executor(_create)

            # Store session
            self._sessions[session_id] = GUISessionSimulation(
                file_path=None,
                compounds=compounds,
                property_package=property_package,
                name=sim_name,
                process=process,
            )

            # Build instructions for the user
            compounds_list = ", ".join(compounds)
            instructions = f"""DWSIM has been opened. Please follow these steps to create your simulation:

1. **Create New Simulation**: File → New → Experiment or press Ctrl+N

2. **Add Compounds**:
   - Go to Setup → Experiment → Compounds
   - Search and add: {compounds_list}
   - Click 'Add' for each compound

3. **Set Property Package**:
   - Go to Setup → Experiment → Thermodynamics
   - Select: {property_package}
   - Click 'Add'

4. **Save the simulation**: File → Save As → Choose location and name '{sim_name}'

The simulation '{sim_name}' setup is ready for you to complete in DWSIM."""

            return {
                "success": True,
                "name": sim_name,
                "compounds": compounds,
                "property_package": property_package,
                "message": instructions,
                "mode": "visible",
            }
        except Exception as e:
            logger.exception(f"Failed to create GUI simulation: {e}")
            return {"success": False, "error": str(e)}

    def _open_dwsim_new(self) -> subprocess.Popen | None:
        """Open DWSIM application (without a file).

        Returns:
            Subprocess handle or None
        """
        if not self.dwsim_exe:
            logger.error("DWSIM executable not found")
            return None

        try:
            logger.info(f"Opening DWSIM: {self.dwsim_exe}")

            # Open DWSIM without any file
            process = subprocess.Popen(
                [self.dwsim_exe],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            logger.info(f"DWSIM process started with PID: {process.pid}")

            return process
        except Exception as e:
            logger.error(f"Failed to open DWSIM: {e}")
            return None

    async def create_stream(
        self,
        session_id: str,
        name: str,
        temperature: float,
        pressure: float,
        molar_flow: float,
        composition: dict[str, float],
    ) -> dict:
        """Provide instructions for creating a stream in DWSIM GUI.

        Args:
            session_id: Session identifier
            name: Stream name
            temperature: Temperature in Kelvin
            pressure: Pressure in Pascal
            molar_flow: Molar flow rate in mol/s
            composition: Compound mole fractions

        Returns:
            Result dictionary with instructions
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

        # Store stream data for reference
        session.streams[name] = {
            "temperature": temperature,
            "pressure": pressure,
            "molar_flow": molar_flow,
            "composition": composition,
        }

        # Convert units for display
        temp_c = temperature - 273.15
        pressure_bar = pressure / 1e5

        # Build composition string
        comp_str = ", ".join([f"{comp}: {frac*100:.1f}%" for comp, frac in composition.items()])

        instructions = f"""Please create the stream '{name}' in DWSIM:

1. **Add Material Stream**:
   - From Object Palette, drag 'Material Stream' to flowsheet
   - Or: Insert → Material Stream

2. **Configure Stream** (double-click on stream):
   - Name: {name}
   - Temperature: {temp_c:.2f} °C ({temperature:.2f} K)
   - Pressure: {pressure_bar:.2f} bar ({pressure:.0f} Pa)
   - Molar Flow: {molar_flow:.4f} mol/s

3. **Set Composition**:
   - {comp_str}
   - Make sure fractions sum to 1.0

4. Click 'Accept' to save the stream settings."""

        return {
            "success": True,
            "name": name,
            "temperature_K": temperature,
            "pressure_Pa": pressure,
            "molar_flow_mol_s": molar_flow,
            "composition": composition,
            "message": instructions,
            "mode": "visible",
        }

    async def solve(
        self,
        session_id: str,
        timeout: int = 120,
    ) -> dict:
        """Request the user to solve in DWSIM GUI.

        In visible mode, the user controls solving from the GUI.

        Args:
            session_id: Session identifier
            timeout: Ignored in GUI mode

        Returns:
            Result dictionary
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

        instructions = """To solve the simulation in DWSIM:

1. **Calculate All**: Click the 'Calculate All' button in the toolbar
   - Or press F5
   - Or go to Experiment → Calculate All

2. **Check Results**: After calculation:
   - Green indicators = converged
   - Red indicators = errors (check object properties)

3. **View Stream Results**: Double-click any stream to see calculated properties"""

        return {
            "success": True,
            "message": instructions,
            "mode": "visible",
        }

    async def save_simulation(
        self,
        session_id: str,
        filename: str,
        format: str = "dwxmz",
    ) -> dict:
        """Provide instructions for saving the simulation in DWSIM.

        Args:
            session_id: Session identifier
            filename: Desired filename
            format: File format

        Returns:
            Result dictionary with instructions
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

        # Suggested save path - use absolute path for DWSIM
        export_dir_abs = self.export_dir.resolve()
        save_path = export_dir_abs / f"{filename}.{format}"

        instructions = f"""To save the simulation in DWSIM:

1. Go to File → Save As (or press Ctrl+Shift+S)

2. **Recommended location**: {export_dir_abs}

3. **Filename**: {filename}

4. **Format**:
   - .dwxmz (compressed, recommended)
   - .dwxml (uncompressed XML)

5. Click 'Save'

Suggested full path: {save_path}"""

        return {
            "success": True,
            "filename": f"{filename}.{format}",
            "suggested_path": str(save_path),
            "message": instructions,
            "mode": "visible",
        }

    async def add_unit_operation(
        self,
        session_id: str,
        unit_type: str,
        name: str,
        specifications: dict | None = None,
        inlet_stream: str | None = None,
        outlet_stream: str | None = None,
    ) -> dict:
        """Add unit operation - in GUI mode, user adds this in DWSIM.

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

        # Store for reference
        session.unit_operations[name] = {
            "type": unit_type,
            "specifications": specifications,
            "inlet_stream": inlet_stream,
            "outlet_stream": outlet_stream,
        }

        return {
            "success": True,
            "name": name,
            "unit_type": unit_type,
            "message": f"Please add a {unit_type} named '{name}' in DWSIM. "
                       f"In visible mode, unit operations should be added directly in the DWSIM interface.",
            "mode": "visible",
        }

    async def connect_streams(
        self,
        session_id: str,
        unit_name: str,
        inlet_streams: list[str] | None = None,
        outlet_streams: list[str] | None = None,
    ) -> dict:
        """Connect streams - in GUI mode, user connects in DWSIM.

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

        return {
            "success": True,
            "unit_name": unit_name,
            "message": f"Please connect streams to '{unit_name}' in DWSIM. "
                       f"In visible mode, stream connections should be made directly in the DWSIM interface.",
            "mode": "visible",
        }

    async def get_stream_properties(
        self,
        session_id: str,
        stream_name: str,
    ) -> dict:
        """Get stream properties - in GUI mode, view in DWSIM.

        Args:
            session_id: Session identifier
            stream_name: Name of the stream

        Returns:
            Result dictionary
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

        return {
            "success": True,
            "stream_name": stream_name,
            "message": f"Please view properties of stream '{stream_name}' in DWSIM. "
                       f"Click on the stream in the flowsheet to see its properties.",
            "mode": "visible",
        }

    async def modify_stream(
        self,
        session_id: str,
        stream_name: str,
        temperature: float | None = None,
        pressure: float | None = None,
        molar_flow: float | None = None,
        composition: dict | None = None,
    ) -> dict:
        """Provide instructions for modifying a stream in DWSIM GUI.

        Args:
            session_id: Session identifier
            stream_name: Name of the stream to modify
            temperature: New temperature in K (optional)
            pressure: New pressure in Pa (optional)
            molar_flow: New molar flow in mol/s (optional)
            composition: New composition as {compound: mole_fraction} (optional)

        Returns:
            Result dictionary with instructions
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

        # Build modification instructions
        modifications = []
        if temperature is not None:
            temp_c = temperature - 273.15
            modifications.append(f"- Temperature: {temp_c:.2f} °C ({temperature:.2f} K)")

        if pressure is not None:
            pressure_bar = pressure / 1e5
            modifications.append(f"- Pressure: {pressure_bar:.2f} bar ({pressure:.0f} Pa)")

        if molar_flow is not None:
            modifications.append(f"- Molar Flow: {molar_flow:.4f} mol/s")

        if composition is not None:
            comp_str = ", ".join([f"{comp}: {frac*100:.1f}%" for comp, frac in composition.items()])
            modifications.append(f"- Composition: {comp_str}")

        if not modifications:
            return {
                "success": False,
                "error": "No modifications specified. Provide at least one of: temperature, pressure, molar_flow, composition.",
            }

        mod_list = "\n".join(modifications)
        instructions = f"""Please modify stream '{stream_name}' in DWSIM:

1. **Find the stream**: Locate '{stream_name}' in the flowsheet

2. **Open properties**: Double-click on the stream

3. **Update the following values**:
{mod_list}

4. **Apply changes**: Click 'Accept' or 'OK'

5. **Recalculate**: Press F5 or click 'Calculate All' to update results"""

        # Update stored stream data
        if stream_name in session.streams:
            if temperature is not None:
                session.streams[stream_name]["temperature"] = temperature
            if pressure is not None:
                session.streams[stream_name]["pressure"] = pressure
            if molar_flow is not None:
                session.streams[stream_name]["molar_flow"] = molar_flow
            if composition is not None:
                session.streams[stream_name]["composition"] = composition

        return {
            "success": True,
            "stream_name": stream_name,
            "modifications": modifications,
            "message": instructions,
            "mode": "visible",
        }

    async def run_sensitivity(
        self,
        session_id: str,
        variable: dict,
        outputs: list[dict],
    ) -> dict:
        """Run sensitivity analysis - in GUI mode, provide detailed instructions.

        Args:
            session_id: Session identifier
            variable: Input variable specification
            outputs: List of output properties to track

        Returns:
            Result dictionary with instructions
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists. Create one first."}

        obj_name = variable.get("object_name", "")
        prop_name = variable.get("property_name", "")
        min_val = variable.get("min_value", 0)
        max_val = variable.get("max_value", 100)
        steps = variable.get("steps", 10)

        output_specs = []
        for out in outputs:
            output_specs.append(f"   - {out.get('object_name', '')}.{out.get('property_name', '')}")

        outputs_str = "\n".join(output_specs) if output_specs else "   - (No outputs specified)"

        instructions = f"""To run sensitivity analysis in DWSIM:

1. **Open Sensitivity Analysis**: Tools → Sensitivity Analysis (or Analysis → Sensitivity)

2. **Configure Input Variable**:
   - Object: {obj_name}
   - Property: {prop_name}
   - Minimum: {min_val}
   - Maximum: {max_val}
   - Steps: {steps}

3. **Add Output Variables to track**:
{outputs_str}

4. **Run Analysis**: Click 'Run' or 'Calculate'

5. **View Results**: The results will be displayed in a table and can be plotted

6. **Export if needed**: Results can be exported to CSV for further analysis"""

        return {
            "success": True,
            "variable": variable,
            "outputs": outputs,
            "message": instructions,
            "mode": "visible",
        }

    async def search_compounds(
        self,
        query: str,
        limit: int = 20,
    ) -> dict:
        """Search for compounds - provide common compound names.

        Args:
            query: Search query
            limit: Maximum results

        Returns:
            Result dictionary with common compounds
        """
        # Common compounds that DWSIM supports
        common_compounds = [
            "Water", "Ethanol", "Methanol", "Propanol", "Butanol",
            "Acetone", "Benzene", "Toluene", "Xylene",
            "Methane", "Ethane", "Propane", "Butane", "Pentane", "Hexane",
            "Nitrogen", "Oxygen", "Carbon dioxide", "Hydrogen",
            "Ammonia", "Acetic acid", "Ethylene", "Propylene",
        ]

        query_lower = query.lower()
        matches = [c for c in common_compounds if query_lower in c.lower()][:limit]

        return {
            "success": True,
            "query": query,
            "count": len(matches),
            "compounds": matches,
            "message": "Note: In visible mode, you can browse all compounds in DWSIM's compound database.",
        }

    async def load_file(
        self,
        session_id: str,
        file_id: str,
    ) -> dict:
        """Load a simulation file and open in DWSIM.

        Args:
            session_id: Session identifier
            file_id: ID of the uploaded file

        Returns:
            Result dictionary
        """
        # Find file by ID - check upload directory with absolute path resolution
        file_path = None
        search_dirs = [
            Path("./data/uploads").resolve(),  # Default upload directory (absolute)
            self.upload_dir.resolve() if self.upload_dir else None,
        ]

        for search_dir in search_dirs:
            if search_dir is None:
                continue
            for ext in [".dwxmz", ".dwxml", ".dwsim"]:
                candidate = search_dir / f"{file_id}{ext}"
                if candidate.exists():
                    file_path = candidate.resolve()  # Ensure absolute path
                    break
            if file_path:
                break

        if not file_path:
            return {"success": False, "error": f"File with ID '{file_id}' not found"}

        def _open_file():
            if not self.dwsim_exe:
                raise RuntimeError("DWSIM executable not found")

            try:
                logger.info(f"Opening DWSIM with file: {file_path}")

                # Open DWSIM with the file
                process = subprocess.Popen(
                    [self.dwsim_exe, str(file_path)],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
                logger.info(f"DWSIM process started with PID: {process.pid}")
                return process
            except Exception as e:
                logger.error(f"Failed to open DWSIM: {e}")
                raise

        try:
            process = await self._run_in_executor(_open_file)

            # Create session
            self._sessions[session_id] = GUISessionSimulation(
                file_path=file_path,
                process=process,
                name=file_path.stem,
            )

            return {
                "success": True,
                "file_id": file_id,
                "file_path": str(file_path),
                "message": f"DWSIM has been opened with the file '{file_path.name}'. "
                           f"You can now view and modify the simulation.",
                "mode": "visible",
            }
        except Exception as e:
            logger.exception(f"Failed to load file: {e}")
            return {"success": False, "error": str(e)}

    async def close_simulation(self, session_id: str) -> dict:
        """Close the DWSIM window if possible.

        Args:
            session_id: Session identifier

        Returns:
            Result dictionary
        """
        session = self._sessions.get(session_id)
        if not session:
            return {"success": False, "error": "No simulation exists."}

        def _close():
            if session.process:
                try:
                    session.process.terminate()
                    session.process.wait(timeout=5)
                except Exception:
                    try:
                        session.process.kill()
                    except Exception:
                        pass

        try:
            await self._run_in_executor(_close)
            del self._sessions[session_id]
            return {
                "success": True,
                "message": "DWSIM window closed. Remember to save your work in DWSIM before closing.",
            }
        except Exception as e:
            logger.exception(f"Failed to close simulation: {e}")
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
            "file_path": str(session.file_path) if session.file_path else None,
            "mode": "visible",
        }

    def clear_session(self, session_id: str) -> bool:
        """Clear a simulation session.

        Args:
            session_id: Session identifier

        Returns:
            True if session was cleared
        """
        if session_id in self._sessions:
            session = self._sessions[session_id]
            if session.process:
                try:
                    session.process.terminate()
                except Exception:
                    pass
            del self._sessions[session_id]
            return True
        return False

    def shutdown(self):
        """Shutdown the executor and release resources."""
        self._executor.shutdown(wait=True)

        # Close all open DWSIM processes
        for session_id in list(self._sessions.keys()):
            self.clear_session(session_id)

        self._sessions.clear()
