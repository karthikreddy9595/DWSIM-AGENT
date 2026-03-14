"use client";

import { useEffect, useState } from "react";
import { useChatStore } from "@/stores/chatStore";
import { useChat } from "@/hooks/useChat";
import { ChatSidebar } from "@/components/chat/ChatSidebar";
import { ChatMessages } from "@/components/chat/ChatMessages";
import { ChatInput } from "@/components/chat/ChatInput";
import { SimulationPanel } from "@/components/simulation/SimulationPanel";
import { SettingsModal } from "@/components/settings";
import { cn, generateId } from "@/lib/utils";

export default function Home() {
  const { sessionId, setSessionId, sidebarOpen, simulationState, setSimulationState } = useChatStore();
  const [isHydrated, setIsHydrated] = useState(false);

  // Initialize sessionId on client-side only to avoid hydration mismatch
  useEffect(() => {
    if (!sessionId) {
      setSessionId(generateId());
    }
    setIsHydrated(true);
  }, [sessionId, setSessionId]);

  const {
    messages,
    isLoading,
    isConnected,
    currentToolCall,
    pendingToolResults,
    sendMessage,
    cancelRequest,
    clearMessages,
  } = useChat({
    sessionId,
    onSimulationUpdate: setSimulationState,
  });

  return (
    <div className="flex h-full w-full">
      {/* Sidebar */}
      <ChatSidebar />

      {/* Main chat area */}
      <div className="flex flex-1 flex-col">
        {/* Header */}
        <header className="flex h-14 items-center justify-between border-b px-4">
          <div className="flex items-center gap-2">
            <h1 className="text-lg font-semibold">DWSIM Simulation Agent</h1>
            <span
              className={cn(
                "h-2 w-2 rounded-full",
                isConnected ? "bg-green-500" : "bg-red-500"
              )}
              title={isConnected ? "Connected" : "Disconnected"}
            />
          </div>
          <div className="text-sm text-muted-foreground">
            Session: {isHydrated && sessionId ? `${sessionId.slice(0, 8)}...` : "..."}
          </div>
        </header>

        {/* Content area */}
        <div className="flex flex-1 overflow-hidden">
          {/* Chat panel */}
          <div className="flex flex-1 flex-col">
            <ChatMessages
              messages={messages}
              isLoading={isLoading}
              currentToolCall={currentToolCall}
              pendingToolResults={pendingToolResults}
            />
            <ChatInput
              onSend={sendMessage}
              onCancel={cancelRequest}
              isLoading={isLoading}
              disabled={!isConnected}
            />
          </div>

          {/* Simulation panel - show when simulation exists */}
          {simulationState && (
            <SimulationPanel
              state={simulationState}
              sessionId={sessionId}
            />
          )}
        </div>
      </div>

      {/* Settings modal */}
      <SettingsModal />
    </div>
  );
}
