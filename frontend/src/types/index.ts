// Chat Types
export interface ChatMessage {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  timestamp: Date;
  toolCalls?: ToolCall[];
  toolResults?: ToolResult[];
}

export interface ToolCall {
  id: string;
  name: string;
  arguments: Record<string, unknown>;
}

export interface ToolResult {
  tool: string;
  arguments: Record<string, unknown>;
  result: Record<string, unknown>;
}

// Simulation Types
export interface SimulationState {
  name: string;
  compounds: string[];
  propertyPackage: string;
  streams: string[];
  unitOperations: string[];
  solved: boolean;
}

export interface StreamProperties {
  temperature_K: number;
  pressure_Pa: number;
  molar_flow_mol_s: number;
  mass_flow_kg_s?: number;
  vapor_fraction?: number;
  liquid_fraction?: number;
  molar_enthalpy_J_mol?: number;
  composition?: Record<string, number>;
}

export interface SensitivityData {
  input: {
    object: string;
    property: string;
    values: number[];
  };
  outputs: Record<string, number[]>;
}

// Session Types
export interface Session {
  id: string;
  title?: string;
  createdAt: Date;
  messageCount: number;
}

// API Response Types
export interface ChatResponse {
  session_id: string;
  response: string;
  tool_results?: ToolResult[];
  simulation_state?: SimulationState;
  visualizations?: Visualization[];
  error?: string;
}

export interface Visualization {
  type: "sensitivity_plot" | "stream_table";
  data: Record<string, unknown>;
}

// WebSocket Types
export type WSMessageType =
  | "ping"
  | "pong"
  | "message"
  | "cancel"
  | "ack"
  | "tool_start"
  | "tool_result"
  | "content"
  | "complete"
  | "error"
  | "cancelled"
  | "state";

export interface WSMessage {
  type: WSMessageType;
  content?: string;
  message_id?: string;
  tool?: string;
  arguments?: Record<string, unknown>;
  result?: Record<string, unknown>;
  simulation_state?: SimulationState;
  message?: string;
}

// Property Package
export interface PropertyPackage {
  name: string;
  category: string;
  description: string;
}
