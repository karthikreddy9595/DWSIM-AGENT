"use client";

import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { cn } from "@/lib/utils";
import type { ChatMessage, ToolResult, SensitivityData } from "@/types";
import {
  User,
  Bot,
  Wrench,
  Loader2,
  ChevronDown,
  ChevronUp,
  LineChart,
  Table,
  Beaker,
  Thermometer,
  Gauge,
  FlaskConical,
  Database,
  Cog,
  Play,
  Search,
  FileText,
  Zap,
  CheckCircle2,
  XCircle,
} from "lucide-react";
import { SensitivityPlot } from "@/components/visualization/SensitivityPlot";
import { StreamTable } from "@/components/visualization/StreamTable";

// Tool status mapping for human-readable display
const TOOL_DISPLAY_MAP: Record<string, { verb: string; icon: React.ElementType; color: string }> = {
  // Simulation management
  create_simulation: { verb: "Creating simulation", icon: FlaskConical, color: "text-purple-500" },
  load_simulation: { verb: "Loading simulation", icon: FileText, color: "text-blue-500" },
  load_simulation_file: { verb: "Loading file", icon: FileText, color: "text-blue-500" },
  save_simulation: { verb: "Saving simulation", icon: FileText, color: "text-blue-500" },
  solve_simulation: { verb: "Solving flowsheet", icon: Play, color: "text-green-500" },
  get_simulation_state: { verb: "Getting state", icon: Database, color: "text-gray-500" },

  // Compound operations
  search_compounds: { verb: "Searching compounds", icon: Search, color: "text-yellow-500" },
  get_compound_info: { verb: "Getting compound info", icon: Database, color: "text-cyan-500" },

  // Stream operations
  create_material_stream: { verb: "Creating stream", icon: Beaker, color: "text-blue-500" },
  modify_stream: { verb: "Modifying stream", icon: Beaker, color: "text-blue-500" },
  get_stream_properties: { verb: "Reading properties", icon: Thermometer, color: "text-orange-500" },

  // Unit operations
  add_unit_operation: { verb: "Adding unit", icon: Cog, color: "text-gray-500" },
  add_heater: { verb: "Adding heater", icon: Thermometer, color: "text-red-500" },
  add_cooler: { verb: "Adding cooler", icon: Thermometer, color: "text-blue-500" },
  add_pump: { verb: "Adding pump", icon: Gauge, color: "text-green-500" },
  add_valve: { verb: "Adding valve", icon: Gauge, color: "text-yellow-500" },
  add_mixer: { verb: "Adding mixer", icon: FlaskConical, color: "text-purple-500" },
  add_splitter: { verb: "Adding splitter", icon: FlaskConical, color: "text-purple-500" },
  add_flash: { verb: "Adding flash drum", icon: FlaskConical, color: "text-cyan-500" },
  connect_streams: { verb: "Connecting streams", icon: Zap, color: "text-yellow-500" },

  // Sensitivity
  run_sensitivity_analysis: { verb: "Running sensitivity", icon: LineChart, color: "text-indigo-500" },

  // MCP DWSIM tools (with mcp__dwsim__ prefix)
  "mcp__dwsim__dwsim_search_compounds": { verb: "Searching compounds", icon: Search, color: "text-yellow-500" },
  "mcp__dwsim__dwsim_get_compound_info": { verb: "Getting compound info", icon: Database, color: "text-cyan-500" },
  "mcp__dwsim__dwsim_create_simulation": { verb: "Creating simulation", icon: FlaskConical, color: "text-purple-500" },
  "mcp__dwsim__dwsim_load_simulation": { verb: "Loading simulation", icon: FileText, color: "text-blue-500" },
  "mcp__dwsim__dwsim_save_simulation": { verb: "Saving simulation", icon: FileText, color: "text-blue-500" },
  "mcp__dwsim__dwsim_create_stream": { verb: "Creating stream", icon: Beaker, color: "text-blue-500" },
  "mcp__dwsim__dwsim_modify_stream": { verb: "Modifying stream", icon: Beaker, color: "text-blue-500" },
  "mcp__dwsim__dwsim_get_stream_properties": { verb: "Reading properties", icon: Thermometer, color: "text-orange-500" },
  "mcp__dwsim__dwsim_add_heater": { verb: "Adding heater", icon: Thermometer, color: "text-red-500" },
  "mcp__dwsim__dwsim_add_cooler": { verb: "Adding cooler", icon: Thermometer, color: "text-blue-500" },
  "mcp__dwsim__dwsim_add_pump": { verb: "Adding pump", icon: Gauge, color: "text-green-500" },
  "mcp__dwsim__dwsim_add_valve": { verb: "Adding valve", icon: Gauge, color: "text-yellow-500" },
  "mcp__dwsim__dwsim_add_mixer": { verb: "Adding mixer", icon: FlaskConical, color: "text-purple-500" },
  "mcp__dwsim__dwsim_add_splitter": { verb: "Adding splitter", icon: FlaskConical, color: "text-purple-500" },
  "mcp__dwsim__dwsim_add_flash": { verb: "Adding flash drum", icon: FlaskConical, color: "text-cyan-500" },
  "mcp__dwsim__dwsim_connect_streams": { verb: "Connecting streams", icon: Zap, color: "text-yellow-500" },
  "mcp__dwsim__dwsim_solve": { verb: "Solving flowsheet", icon: Play, color: "text-green-500" },
  "mcp__dwsim__dwsim_get_state": { verb: "Getting state", icon: Database, color: "text-gray-500" },
};

function getToolDisplay(toolName: string): { verb: string; icon: React.ElementType; color: string } {
  // Direct lookup
  if (TOOL_DISPLAY_MAP[toolName]) {
    return TOOL_DISPLAY_MAP[toolName];
  }

  // Handle prefixed tool names (mcp__dwsim__*, dwsim_*)
  let cleanName = toolName;
  if (cleanName.startsWith("mcp__")) {
    const parts = cleanName.split("__");
    cleanName = parts[parts.length - 1];
  }
  if (cleanName.startsWith("dwsim_")) {
    cleanName = cleanName.replace("dwsim_", "");
  }

  // Try lookup with cleaned name
  if (TOOL_DISPLAY_MAP[cleanName]) {
    return TOOL_DISPLAY_MAP[cleanName];
  }

  // Parse unknown tool names
  const words = cleanName.split("_");
  const verb = words
    .map((w, i) => (i === 0 ? w.charAt(0).toUpperCase() + w.slice(1) : w))
    .join(" ");

  return { verb: verb + "...", icon: Cog, color: "text-gray-500" };
}

function formatToolArgs(tool: string, args: Record<string, unknown>): string {
  // Extract the most relevant argument for display
  if (args.name) return String(args.name);
  if (args.stream_name) return String(args.stream_name);
  if (args.unit_name) return String(args.unit_name);
  if (args.query) return `"${String(args.query)}"`;
  if (args.compounds && Array.isArray(args.compounds)) {
    return args.compounds.slice(0, 2).join(", ") + (args.compounds.length > 2 ? "..." : "");
  }
  if (args.property_package) return String(args.property_package);
  return "";
}

interface ChatMessagesProps {
  messages: ChatMessage[];
  isLoading: boolean;
  currentToolCall: { tool: string; arguments: Record<string, unknown> } | null;
  pendingToolResults?: ToolResult[];
}

export function ChatMessages({
  messages,
  isLoading,
  currentToolCall,
  pendingToolResults = [],
}: ChatMessagesProps) {
  const messagesEndRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom on new messages
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isLoading]);

  if (messages.length === 0 && !isLoading) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center p-8 text-center">
        <Bot className="mb-4 h-16 w-16 text-muted-foreground/50" />
        <h2 className="mb-2 text-xl font-semibold">DWSIM Simulation Agent</h2>
        <p className="max-w-md text-muted-foreground">
          I can help you build and analyze chemical process simulations. Try
          asking me to:
        </p>
        <ul className="mt-4 space-y-2 text-left text-sm text-muted-foreground">
          <li>• Create a simulation with water and ethanol using NRTL</li>
          <li>• Add a heater to heat a stream to 80°C</li>
          <li>• Run a sensitivity analysis on feed temperature</li>
          <li>• Search for compounds in the database</li>
        </ul>
      </div>
    );
  }

  return (
    <div className="flex-1 overflow-y-auto p-4">
      <div className="mx-auto max-w-3xl space-y-6">
        {messages.map((message) => (
          <MessageBubble key={message.id} message={message} />
        ))}

        {/* Loading indicator with tool call info - Claude Code style */}
        {isLoading && (
          <div className="flex gap-3">
            <div className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full bg-muted">
              <Bot className="h-4 w-4 text-foreground" />
            </div>
            <div className="flex flex-col gap-2 min-w-0 flex-1">
              {/* Show completed tools as badges */}
              {pendingToolResults.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {pendingToolResults.map((result, index) => (
                    <ToolResultBadge key={index} result={result} />
                  ))}
                </div>
              )}

              {/* Current tool execution or thinking indicator */}
              {currentToolCall ? (
                <ToolExecutionIndicator
                  tool={currentToolCall.tool}
                  arguments={currentToolCall.arguments}
                />
              ) : (
                <div className="flex items-center gap-2 rounded-lg bg-muted/50 border border-border/50 px-3 py-2">
                  <Loader2 className="h-4 w-4 animate-spin text-primary" />
                  <span className="text-sm text-muted-foreground">Thinking...</span>
                </div>
              )}
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>
    </div>
  );
}

function MessageBubble({ message }: { message: ChatMessage }) {
  const isUser = message.role === "user";

  return (
    <div className={cn("flex gap-3", isUser && "flex-row-reverse")}>
      {/* Avatar */}
      <div
        className={cn(
          "flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full",
          isUser ? "bg-primary" : "bg-muted"
        )}
      >
        {isUser ? (
          <User className="h-4 w-4 text-primary-foreground" />
        ) : (
          <Bot className="h-4 w-4 text-foreground" />
        )}
      </div>

      {/* Message content */}
      <div
        className={cn(
          "flex max-w-[80%] flex-col gap-2",
          isUser && "items-end"
        )}
      >
        <div
          className={cn(
            "rounded-lg p-4",
            isUser ? "bg-primary text-primary-foreground" : "bg-muted"
          )}
        >
          {isUser ? (
            <p className="whitespace-pre-wrap">{message.content}</p>
          ) : (
            <div className="prose prose-sm dark:prose-invert max-w-none">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>
                {message.content}
              </ReactMarkdown>
            </div>
          )}
        </div>

        {/* Tool results - shown as compact badges with expandable details */}
        {message.toolResults && message.toolResults.length > 0 && (
          <div className="w-full space-y-2">
            {/* Compact badges row */}
            <div className="flex flex-wrap gap-1.5">
              {message.toolResults.map((result, index) => (
                <ToolResultBadge key={index} result={result} />
              ))}
            </div>
            {/* Detailed cards for special results (sensitivity, solve) */}
            {message.toolResults
              .filter(
                (r) =>
                  r.tool === "run_sensitivity_analysis" ||
                  (r.tool === "solve_simulation" && r.result?.streams)
              )
              .map((result, index) => (
                <ToolResultCard key={`detail-${index}`} result={result} />
              ))}
          </div>
        )}

        {/* Timestamp */}
        <span className="text-xs text-muted-foreground">
          {message.timestamp.toLocaleTimeString()}
        </span>
      </div>
    </div>
  );
}

// Inline tool execution indicator - Claude Code style
function ToolExecutionIndicator({
  tool,
  arguments: args,
}: {
  tool: string;
  arguments: Record<string, unknown>;
}) {
  const { verb, icon: Icon, color } = getToolDisplay(tool);
  const argInfo = formatToolArgs(tool, args);

  return (
    <div className="flex items-center gap-2 rounded-lg border border-border/50 bg-muted/50 px-3 py-2">
      <div className="flex items-center gap-2">
        <div className="relative">
          <Icon className={cn("h-4 w-4", color)} />
          <Loader2 className="absolute -right-1 -top-1 h-3 w-3 animate-spin text-primary" />
        </div>
        <span className="text-sm font-medium">{verb}</span>
        {argInfo && (
          <span className="text-sm text-muted-foreground">
            {argInfo}
          </span>
        )}
      </div>
      <div className="ml-auto flex items-center gap-1">
        <span className="inline-block h-1.5 w-1.5 animate-pulse rounded-full bg-primary" />
      </div>
    </div>
  );
}

// Compact tool result badge for completed tools
function ToolResultBadge({ result }: { result: ToolResult }) {
  const success = result.result?.success !== false;
  const { verb, icon: Icon, color } = getToolDisplay(result.tool);
  const message = result.result?.message || result.result?.name || "";

  return (
    <div
      className={cn(
        "inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-xs",
        success
          ? "bg-green-500/10 text-green-700 dark:text-green-400"
          : "bg-red-500/10 text-red-700 dark:text-red-400"
      )}
    >
      {success ? (
        <CheckCircle2 className="h-3 w-3" />
      ) : (
        <XCircle className="h-3 w-3" />
      )}
      <Icon className={cn("h-3 w-3", success ? "" : "text-red-500")} />
      <span>{verb.replace("...", "")}</span>
      {message && typeof message === "string" && message.length < 30 && (
        <span className="text-muted-foreground">· {message}</span>
      )}
    </div>
  );
}

function ToolResultCard({ result }: { result: ToolResult }) {
  const [expanded, setExpanded] = useState(false);
  const success = result.result?.success !== false;
  const isSensitivity = result.tool === "run_sensitivity_analysis";
  const isSolve = result.tool === "solve_simulation";
  const hasSensitivityData = isSensitivity && result.result?.sensitivity_data;
  const hasStreamData = isSolve && success && result.result?.streams;

  // Transform sensitivity data for plotting
  const sensitivityData: SensitivityData | null = hasSensitivityData
    ? {
        input: result.result.sensitivity_data.input as SensitivityData["input"],
        outputs: result.result.sensitivity_data.outputs as Record<string, number[]>,
      }
    : null;

  return (
    <div
      className={cn(
        "rounded-lg border p-3 text-sm",
        success ? "border-green-500/30 bg-green-500/5" : "border-red-500/30 bg-red-500/5"
      )}
    >
      <div className="mb-2 flex items-center justify-between">
        <div className="flex items-center gap-2">
          {isSensitivity && hasSensitivityData ? (
            <LineChart className="h-3 w-3" />
          ) : hasStreamData ? (
            <Table className="h-3 w-3" />
          ) : (
            <Wrench className="h-3 w-3" />
          )}
          <span className="font-medium">{result.tool.replace(/_/g, " ")}</span>
          {success ? (
            <span className="text-xs text-green-600">Success</span>
          ) : (
            <span className="text-xs text-red-600">Failed</span>
          )}
        </div>
        <button
          onClick={() => setExpanded(!expanded)}
          className="rounded p-1 hover:bg-muted"
        >
          {expanded ? (
            <ChevronUp className="h-4 w-4" />
          ) : (
            <ChevronDown className="h-4 w-4" />
          )}
        </button>
      </div>

      {/* Sensitivity Analysis Plot */}
      {sensitivityData && (
        <div className="mt-3">
          <SensitivityPlot
            data={sensitivityData}
            title={`Sensitivity: ${sensitivityData.input.object} ${sensitivityData.input.property}`}
          />
        </div>
      )}

      {/* Stream Results Table */}
      {hasStreamData && (
        <div className="mt-3">
          <StreamTable
            streams={result.result.streams as Record<string, Record<string, unknown>>}
            title={result.result.converged ? "Stream Results (Converged)" : "Stream Results (Not Converged)"}
          />
        </div>
      )}

      {/* Message summary */}
      {result.result?.message && (
        <p className="mt-2 text-sm text-muted-foreground">
          {String(result.result.message)}
        </p>
      )}

      {/* Expandable raw result */}
      {expanded && result.result && (
        <pre className="mt-3 overflow-x-auto whitespace-pre-wrap text-xs text-muted-foreground border-t pt-2">
          {JSON.stringify(result.result, null, 2)}
        </pre>
      )}
    </div>
  );
}
