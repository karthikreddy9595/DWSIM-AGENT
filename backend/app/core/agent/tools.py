"""Tool definitions for the DWSIM simulation agent."""

from dataclasses import dataclass
from typing import Any, Callable

from ..llm.base import ToolDefinition


class SimulationTools:
    """Tool definitions for DWSIM simulation operations."""

    @staticmethod
    def create_simulation() -> ToolDefinition:
        """Tool to create a new simulation."""
        return ToolDefinition(
            name="create_simulation",
            description="Create a new DWSIM simulation with specified compounds and property package. "
            "Use this as the first step when building a new simulation.",
            parameters={
                "type": "object",
                "properties": {
                    "compounds": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of compound names (e.g., ['Water', 'Ethanol', 'Methanol']). "
                        "Use exact compound names from DWSIM database.",
                    },
                    "property_package": {
                        "type": "string",
                        "enum": [
                            "NRTL", "UNIQUAC", "Wilson", "UNIFAC",
                            "Peng-Robinson", "SRK", "Steam Tables", "CoolProp",
                        ],
                        "description": "Thermodynamic property package. Use NRTL/UNIQUAC for polar mixtures, "
                        "Peng-Robinson/SRK for hydrocarbons, Steam Tables for pure water/steam.",
                    },
                    "name": {
                        "type": "string",
                        "description": "Optional name for the simulation",
                    },
                },
                "required": ["compounds", "property_package"],
            },
        )

    @staticmethod
    def create_material_stream() -> ToolDefinition:
        """Tool to create a material stream."""
        return ToolDefinition(
            name="create_material_stream",
            description="Create a material stream with specified thermodynamic conditions. "
            "ALL parameters are REQUIRED including composition. "
            "For pure components, use composition like {'Benzene': 1.0}. "
            "For mixtures, mole fractions must sum to 1.0 like {'Water': 0.5, 'Ethanol': 0.5}. "
            "All values use SI units (K, Pa, mol/s).",
            parameters={
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Stream name/identifier (e.g., 'FEED', 'S1', 'Product')",
                    },
                    "temperature": {
                        "type": "number",
                        "description": "Temperature in Kelvin (e.g., 298.15 for 25C, 373.15 for 100C)",
                    },
                    "pressure": {
                        "type": "number",
                        "description": "Pressure in Pascal (e.g., 101325 for 1 atm, 200000 for 2 bar)",
                    },
                    "molar_flow": {
                        "type": "number",
                        "description": "Total molar flow rate in mol/s (use 100 as default)",
                    },
                    "composition": {
                        "type": "object",
                        "additionalProperties": {"type": "number"},
                        "description": "REQUIRED: Mole fractions as {compound: fraction}. "
                        "For pure component: {'Benzene': 1.0}. "
                        "For mixture: {'Water': 0.5, 'Ethanol': 0.5}. Must sum to 1.0.",
                    },
                },
                "required": ["name", "temperature", "pressure", "molar_flow", "composition"],
            },
        )

    @staticmethod
    def add_unit_operation() -> ToolDefinition:
        """Tool to add a unit operation."""
        return ToolDefinition(
            name="add_unit_operation",
            description="Add a unit operation to the simulation. ONLY these 7 types are supported: "
            "heater, cooler, pump, valve, flash, mixer, splitter. "
            "Distillation columns, reactors, compressors, and heat exchangers are NOT available.",
            parameters={
                "type": "object",
                "properties": {
                    "unit_type": {
                        "type": "string",
                        "enum": [
                            "heater", "cooler", "pump", "valve",
                            "flash", "mixer", "splitter",
                        ],
                        "description": "ONLY these types are supported: "
                        "heater, cooler, pump, valve, flash, mixer, splitter. "
                        "Do NOT use: distillation_column, reactor, compressor, heat_exchanger - they are NOT supported.",
                    },
                    "name": {
                        "type": "string",
                        "description": "Unit operation name (e.g., 'E-101', 'P-101', 'V-101')",
                    },
                    "specifications": {
                        "type": "object",
                        "description": "Unit-specific specifications. For heater/cooler: outlet_temperature (K) "
                        "or heat_duty (W). For pump: outlet_pressure (Pa) or pressure_increase (Pa). "
                        "For flash: temperature (K) and pressure (Pa). For valve: outlet_pressure (Pa).",
                    },
                    "inlet_stream": {
                        "type": "string",
                        "description": "Name of inlet stream to connect",
                    },
                    "outlet_stream": {
                        "type": "string",
                        "description": "Name for outlet stream (will be created)",
                    },
                },
                "required": ["unit_type", "name"],
            },
        )

    @staticmethod
    def connect_streams() -> ToolDefinition:
        """Tool to connect streams to unit operations."""
        return ToolDefinition(
            name="connect_streams",
            description="Connect streams to unit operation inlets/outlets.",
            parameters={
                "type": "object",
                "properties": {
                    "unit_name": {
                        "type": "string",
                        "description": "Name of the unit operation",
                    },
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
        )

    @staticmethod
    def solve_simulation() -> ToolDefinition:
        """Tool to solve the simulation."""
        return ToolDefinition(
            name="solve_simulation",
            description="Solve the current simulation flowsheet. Returns convergence status and stream results.",
            parameters={
                "type": "object",
                "properties": {
                    "timeout": {
                        "type": "integer",
                        "description": "Maximum solve time in seconds (default 120)",
                        "default": 120,
                    },
                },
            },
        )

    @staticmethod
    def get_stream_properties() -> ToolDefinition:
        """Tool to get stream properties."""
        return ToolDefinition(
            name="get_stream_properties",
            description="Get thermodynamic properties of a material stream (temperature, pressure, "
            "composition, enthalpy, phase fractions, etc.).",
            parameters={
                "type": "object",
                "properties": {
                    "stream_name": {
                        "type": "string",
                        "description": "Name of the stream to query",
                    },
                },
                "required": ["stream_name"],
            },
        )

    @staticmethod
    def run_sensitivity_analysis() -> ToolDefinition:
        """Tool for sensitivity analysis."""
        return ToolDefinition(
            name="run_sensitivity_analysis",
            description="Run sensitivity analysis by varying a parameter and observing effects on outputs. "
            "Useful for optimization and understanding process behavior.",
            parameters={
                "type": "object",
                "properties": {
                    "variable": {
                        "type": "object",
                        "properties": {
                            "object_name": {
                                "type": "string",
                                "description": "Name of stream or unit operation",
                            },
                            "property_name": {
                                "type": "string",
                                "description": "Property to vary (e.g., 'temperature', 'pressure', 'molar_flow')",
                            },
                            "min_value": {
                                "type": "number",
                                "description": "Minimum value for the sweep",
                            },
                            "max_value": {
                                "type": "number",
                                "description": "Maximum value for the sweep",
                            },
                            "steps": {
                                "type": "integer",
                                "description": "Number of steps in the sweep (default 10)",
                                "default": 10,
                            },
                        },
                        "required": ["object_name", "property_name", "min_value", "max_value"],
                    },
                    "outputs": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "object_name": {"type": "string"},
                                "property_name": {"type": "string"},
                            },
                        },
                        "description": "Properties to track during the sweep",
                    },
                },
                "required": ["variable", "outputs"],
            },
        )

    @staticmethod
    def search_compounds() -> ToolDefinition:
        """Tool to search compound database."""
        return ToolDefinition(
            name="search_compounds",
            description="Search for compounds in the DWSIM database by partial name match. "
            "Use this to find correct compound names before adding them to a simulation.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query (partial name, e.g., 'eth' matches Ethanol, Ethane, etc.)",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum results to return (default 20)",
                        "default": 20,
                    },
                },
                "required": ["query"],
            },
        )

    @staticmethod
    def query_knowledge_base() -> ToolDefinition:
        """Tool to query RAG knowledge base."""
        return ToolDefinition(
            name="query_knowledge_base",
            description="Search DWSIM documentation, examples, and compound data for relevant information. "
            "Use this to answer questions about DWSIM concepts, best practices, or compound properties.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Natural language query about DWSIM concepts, unit operations, "
                        "thermodynamics, or best practices",
                    },
                    "filter_type": {
                        "type": "string",
                        "enum": ["documentation", "examples", "compounds", "all"],
                        "description": "Filter results by document type (default: all)",
                        "default": "all",
                    },
                    "top_k": {
                        "type": "integer",
                        "description": "Number of results to return (default 5)",
                        "default": 5,
                    },
                },
                "required": ["query"],
            },
        )

    @staticmethod
    def load_simulation_file() -> ToolDefinition:
        """Tool to load simulation from file."""
        return ToolDefinition(
            name="load_simulation_file",
            description="Load an existing DWSIM simulation file (.dwxmz, .dwxml, .dwsim). "
            "Use the file_id from a previously uploaded file.",
            parameters={
                "type": "object",
                "properties": {
                    "file_id": {
                        "type": "string",
                        "description": "ID of the uploaded simulation file",
                    },
                },
                "required": ["file_id"],
            },
        )

    @staticmethod
    def save_simulation() -> ToolDefinition:
        """Tool to save simulation to file."""
        return ToolDefinition(
            name="save_simulation",
            description="Save the current simulation to a file.",
            parameters={
                "type": "object",
                "properties": {
                    "filename": {
                        "type": "string",
                        "description": "Name for the saved file (without extension)",
                    },
                    "format": {
                        "type": "string",
                        "enum": ["dwxmz", "dwxml"],
                        "description": "File format (dwxmz is compressed, recommended)",
                        "default": "dwxmz",
                    },
                },
                "required": ["filename"],
            },
        )

    @staticmethod
    def close_simulation() -> ToolDefinition:
        """Tool to close the simulation."""
        return ToolDefinition(
            name="close_simulation",
            description="Close the current simulation and DWSIM window. "
            "Use this after saving when running in visible mode to clean up.",
            parameters={
                "type": "object",
                "properties": {},
            },
        )

    @staticmethod
    def modify_stream() -> ToolDefinition:
        """Tool to modify stream properties."""
        return ToolDefinition(
            name="modify_stream",
            description="Modify properties of an existing material stream (temperature, pressure, "
            "molar flow, or composition). Use this to update stream conditions.",
            parameters={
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
                        "description": "New total molar flow rate in mol/s (optional)",
                    },
                    "composition": {
                        "type": "object",
                        "additionalProperties": {"type": "number"},
                        "description": "New mole fractions as {compound: fraction} (optional)",
                    },
                },
                "required": ["stream_name"],
            },
        )

    @staticmethod
    def calculate_properties() -> ToolDefinition:
        """Tool to calculate thermodynamic properties at specified conditions."""
        return ToolDefinition(
            name="calculate_properties",
            description="Calculate thermodynamic properties of a compound or mixture at specified temperature and pressure. "
            "This is a simplified tool for quick property calculations. "
            "Use this when user asks 'what are the properties of X at Y temperature and Z pressure'.",
            parameters={
                "type": "object",
                "properties": {
                    "compounds": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of compound names (e.g., ['Benzene'] or ['Water', 'Ethanol'])",
                    },
                    "temperature": {
                        "type": "number",
                        "description": "Temperature in Kelvin (e.g., 373.15 for 100°C)",
                    },
                    "pressure": {
                        "type": "number",
                        "description": "Pressure in Pascal (e.g., 200000 for 2 bar)",
                    },
                    "composition": {
                        "type": "object",
                        "additionalProperties": {"type": "number"},
                        "description": "Mole fractions. For pure component: {'Benzene': 1.0}. "
                        "For mixture: {'Water': 0.5, 'Ethanol': 0.5}",
                    },
                    "property_package": {
                        "type": "string",
                        "enum": ["Peng-Robinson", "SRK", "NRTL", "UNIQUAC", "Steam Tables"],
                        "description": "Property package. Use Peng-Robinson for hydrocarbons, NRTL for polar mixtures, Steam Tables for water.",
                    },
                },
                "required": ["compounds", "temperature", "pressure", "composition", "property_package"],
            },
        )

    @classmethod
    def get_all_tools(cls) -> list[ToolDefinition]:
        """Get all available tool definitions."""
        return [
            cls.calculate_properties(),
            cls.create_simulation(),
            cls.create_material_stream(),
            cls.add_unit_operation(),
            cls.connect_streams(),
            cls.solve_simulation(),
            cls.get_stream_properties(),
            cls.modify_stream(),
            cls.run_sensitivity_analysis(),
            cls.search_compounds(),
            cls.query_knowledge_base(),
            cls.load_simulation_file(),
            cls.save_simulation(),
            cls.close_simulation(),
        ]
