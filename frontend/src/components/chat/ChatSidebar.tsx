"use client";

import { useEffect, useState } from "react";
import { useChatStore } from "@/stores/chatStore";
import { chatApi } from "@/lib/api";
import { cn } from "@/lib/utils";
import {
  MessageSquare,
  Plus,
  Trash2,
  ChevronLeft,
  ChevronRight,
  Settings,
} from "lucide-react";
import type { Session } from "@/types";

export function ChatSidebar() {
  const {
    sessionId,
    sessions,
    sidebarOpen,
    setSessionId,
    newSession,
    setSessions,
    toggleSidebar,
    toggleSettings,
  } = useChatStore();

  const [loading, setLoading] = useState(false);

  // Fetch sessions on mount
  useEffect(() => {
    async function fetchSessions() {
      try {
        setLoading(true);
        const response = await chatApi.listSessions();
        setSessions(
          response.map((s) => ({
            id: s.id,
            title: s.title,
            createdAt: new Date(s.created_at),
            messageCount: s.message_count,
          }))
        );
      } catch (error) {
        console.error("Failed to fetch sessions:", error);
      } finally {
        setLoading(false);
      }
    }

    fetchSessions();
  }, [setSessions]);

  const handleDelete = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await chatApi.deleteSession(id);
      setSessions(sessions.filter((s) => s.id !== id));
      if (sessionId === id) {
        newSession();
      }
    } catch (error) {
      console.error("Failed to delete session:", error);
    }
  };

  if (!sidebarOpen) {
    return (
      <div className="flex flex-col border-r bg-muted/30">
        <button
          onClick={toggleSidebar}
          className="p-3 hover:bg-muted"
          title="Expand sidebar"
        >
          <ChevronRight className="h-5 w-5" />
        </button>
      </div>
    );
  }

  return (
    <div className="flex w-64 flex-col border-r bg-muted/30">
      {/* Header */}
      <div className="flex h-14 items-center justify-between border-b px-3">
        <span className="font-semibold">Chat Sessions</span>
        <button
          onClick={toggleSidebar}
          className="rounded p-1 hover:bg-muted"
          title="Collapse sidebar"
        >
          <ChevronLeft className="h-4 w-4" />
        </button>
      </div>

      {/* New chat button */}
      <div className="p-2">
        <button
          onClick={newSession}
          className="flex w-full items-center gap-2 rounded-lg border border-dashed border-muted-foreground/30 p-3 text-sm text-muted-foreground hover:border-primary hover:text-primary"
        >
          <Plus className="h-4 w-4" />
          New Chat
        </button>
      </div>

      {/* Session list */}
      <div className="flex-1 overflow-y-auto p-2">
        {loading ? (
          <div className="flex items-center justify-center py-8 text-muted-foreground">
            Loading...
          </div>
        ) : sessions.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-8 text-center text-sm text-muted-foreground">
            <MessageSquare className="mb-2 h-8 w-8 opacity-50" />
            <p>No sessions yet</p>
            <p className="text-xs">Start a new chat to begin</p>
          </div>
        ) : (
          <div className="space-y-1">
            {sessions.map((session) => (
              <div
                key={session.id}
                onClick={() => setSessionId(session.id)}
                className={cn(
                  "group flex cursor-pointer items-center justify-between rounded-lg p-2 text-sm hover:bg-muted",
                  sessionId === session.id && "bg-muted"
                )}
              >
                <div className="flex min-w-0 flex-1 items-center gap-2">
                  <MessageSquare className="h-4 w-4 flex-shrink-0 text-muted-foreground" />
                  <span className="truncate">
                    {session.title || `Session ${session.id.slice(0, 8)}`}
                  </span>
                </div>
                <button
                  onClick={(e) => handleDelete(session.id, e)}
                  className="hidden rounded p-1 text-muted-foreground hover:bg-destructive/20 hover:text-destructive group-hover:block"
                  title="Delete session"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Footer */}
      <div className="border-t p-2">
        <button
          onClick={toggleSettings}
          className="flex w-full items-center gap-2 rounded-lg p-2 text-sm text-muted-foreground hover:bg-muted hover:text-foreground"
        >
          <Settings className="h-4 w-4" />
          Settings
        </button>
      </div>
    </div>
  );
}
