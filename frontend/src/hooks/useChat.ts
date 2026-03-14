"use client";

import { useCallback, useState, useRef } from "react";
import { useWebSocket } from "./useWebSocket";
import { useChatStore } from "@/stores/chatStore";
import type { ChatMessage, SimulationState, ToolResult, WSMessage } from "@/types";
import { generateId } from "@/lib/utils";

interface UseChatOptions {
  sessionId: string;
  onSimulationUpdate?: (state: SimulationState) => void;
}

interface UseChatReturn {
  messages: ChatMessage[];
  isLoading: boolean;
  isConnected: boolean;
  currentToolCall: { tool: string; arguments: Record<string, unknown> } | null;
  pendingToolResults: ToolResult[];
  simulationState: SimulationState | null;
  sendMessage: (content: string, fileIds?: string[]) => void;
  cancelRequest: () => void;
  clearMessages: () => void;
}

export function useChat({
  sessionId,
  onSimulationUpdate,
}: UseChatOptions): UseChatReturn {
  const { apiSettings, simulationSettings } = useChatStore();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [currentToolCall, setCurrentToolCall] = useState<{
    tool: string;
    arguments: Record<string, unknown>;
  } | null>(null);
  const [simulationState, setSimulationState] = useState<SimulationState | null>(
    null
  );
  const [streamingContent, setStreamingContent] = useState<string>("");
  const [pendingToolResults, setPendingToolResults] = useState<ToolResult[]>([]);

  // Use refs to track latest values for the complete handler (avoids closure issues)
  const streamingContentRef = useRef<string>("");
  const pendingToolResultsRef = useRef<ToolResult[]>([]);

  const handleMessage = useCallback(
    (message: WSMessage) => {
      switch (message.type) {
        case "ack":
          // Message acknowledged, we're now loading
          setIsLoading(true);
          setStreamingContent("");
          streamingContentRef.current = "";
          setPendingToolResults([]);
          pendingToolResultsRef.current = [];
          break;

        case "tool_start":
          setCurrentToolCall({
            tool: message.tool || "unknown",
            arguments: message.arguments || {},
          });
          break;

        case "tool_result":
          setCurrentToolCall(null);
          if (message.tool && message.result) {
            const newResult = {
              tool: message.tool!,
              arguments: {},
              result: message.result as Record<string, unknown>,
            };
            setPendingToolResults((prev) => [...prev, newResult]);
            pendingToolResultsRef.current = [...pendingToolResultsRef.current, newResult];
          }
          break;

        case "content":
          if (message.content) {
            setStreamingContent((prev) => prev + message.content);
            streamingContentRef.current += message.content;
          }
          break;

        case "complete":
          setIsLoading(false);
          setCurrentToolCall(null);

          // Use refs to get the latest values (avoids closure issues)
          const currentContent = streamingContentRef.current;
          const currentToolResults = pendingToolResultsRef.current;

          // Finalize the assistant message - include tool summaries if no LLM content
          let finalContent = currentContent;
          if (!finalContent && currentToolResults.length > 0) {
            // Generate a summary from tool results
            const toolSummaries = currentToolResults.map((r) => {
              const success = r.result?.success !== false;
              const toolName = r.tool.replace(/_/g, " ");
              if (success) {
                const msg = r.result?.message || r.result?.name || "";
                return `✓ ${toolName}${msg ? `: ${msg}` : ""}`;
              } else {
                return `✗ ${toolName}: ${r.result?.error || "failed"}`;
              }
            });
            finalContent = toolSummaries.join("\n");
          } else if (!finalContent) {
            finalContent = "Task completed.";
          }

          setMessages((prev) => [
            ...prev,
            {
              id: generateId(),
              role: "assistant",
              content: finalContent,
              timestamp: new Date(),
              toolResults: currentToolResults.length > 0 ? currentToolResults : undefined,
            },
          ]);

          setStreamingContent("");
          streamingContentRef.current = "";
          setPendingToolResults([]);
          pendingToolResultsRef.current = [];

          // Update simulation state if provided
          if (message.simulation_state) {
            const state = message.simulation_state as SimulationState;
            setSimulationState(state);
            onSimulationUpdate?.(state);
          }
          break;

        case "error":
          setIsLoading(false);
          setCurrentToolCall(null);

          setMessages((prev) => [
            ...prev,
            {
              id: generateId(),
              role: "assistant",
              content: `Error: ${message.message || "An error occurred"}`,
              timestamp: new Date(),
            },
          ]);

          setStreamingContent("");
          streamingContentRef.current = "";
          setPendingToolResults([]);
          pendingToolResultsRef.current = [];
          break;

        case "cancelled":
          setIsLoading(false);
          setCurrentToolCall(null);
          setStreamingContent("");
          streamingContentRef.current = "";
          setPendingToolResults([]);
          pendingToolResultsRef.current = [];
          break;

        case "state":
          if (message.simulation_state) {
            const state = message.simulation_state as SimulationState;
            setSimulationState(state);
            onSimulationUpdate?.(state);
          }
          break;
      }
    },
    [onSimulationUpdate]
  );

  const {
    isConnected,
    sendMessage: wsSendMessage,
    cancel,
    getState,
  } = useWebSocket({
    sessionId,
    apiSettings,
    simulationSettings,
    onMessage: handleMessage,
    onConnect: () => {
      // Fetch initial state
      getState();
    },
  });

  const sendMessage = useCallback(
    (content: string, fileIds?: string[]) => {
      // Add user message immediately
      const messageContent = fileIds && fileIds.length > 0
        ? `${content}\n\n[Attached files: ${fileIds.length} simulation file(s)]`
        : content;

      setMessages((prev) => [
        ...prev,
        {
          id: generateId(),
          role: "user",
          content: messageContent,
          timestamp: new Date(),
        },
      ]);

      // Send via WebSocket with file IDs
      wsSendMessage(content, fileIds);
    },
    [wsSendMessage]
  );

  const cancelRequest = useCallback(() => {
    cancel();
  }, [cancel]);

  const clearMessages = useCallback(() => {
    setMessages([]);
    setSimulationState(null);
  }, []);

  // Include streaming content as a temporary message
  const displayMessages = [...messages];
  if (streamingContent || currentToolCall) {
    displayMessages.push({
      id: "streaming",
      role: "assistant",
      content: streamingContent || (currentToolCall ? `Executing ${currentToolCall.tool}...` : ""),
      timestamp: new Date(),
    });
  }

  return {
    messages: displayMessages,
    isLoading,
    isConnected,
    currentToolCall,
    pendingToolResults,
    simulationState,
    sendMessage,
    cancelRequest,
    clearMessages,
  };
}
