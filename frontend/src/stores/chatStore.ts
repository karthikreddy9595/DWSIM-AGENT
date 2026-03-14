"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { ChatMessage, SimulationState, Session } from "@/types";
import { generateId } from "@/lib/utils";

export type ApiProvider = "claude" | "openai" | "azure" | "ollama";
export type ExecutionMode = "headless" | "visible";

// Model options per provider
export const PROVIDER_MODELS: Record<ApiProvider, { value: string; label: string }[]> = {
  claude: [
    { value: "claude-sonnet-4-20250514", label: "Claude Sonnet 4" },
    { value: "claude-opus-4-20250514", label: "Claude Opus 4" },
    { value: "claude-3-5-sonnet-20241022", label: "Claude 3.5 Sonnet" },
    { value: "claude-3-5-haiku-20241022", label: "Claude 3.5 Haiku" },
  ],
  openai: [
    { value: "gpt-4o-mini", label: "GPT-4o Mini (Recommended)" },
    { value: "gpt-4o", label: "GPT-4o" },
    { value: "gpt-4-turbo", label: "GPT-4 Turbo" },
    { value: "gpt-4", label: "GPT-4" },
    { value: "gpt-3.5-turbo", label: "GPT-3.5 Turbo" },
  ],
  azure: [
    { value: "gpt-4o-mini", label: "GPT-4o Mini" },
    { value: "gpt-4o", label: "GPT-4o" },
    { value: "gpt-4", label: "GPT-4" },
  ],
  ollama: [
    { value: "llama3:70b", label: "Llama 3 70B" },
    { value: "llama3:8b", label: "Llama 3 8B" },
    { value: "mistral", label: "Mistral" },
    { value: "codellama", label: "Code Llama" },
  ],
};

// Default models per provider
export const DEFAULT_MODELS: Record<ApiProvider, string> = {
  claude: "claude-sonnet-4-20250514",
  openai: "gpt-4o-mini",
  azure: "gpt-4o-mini",
  ollama: "llama3:8b",
};

interface ApiSettings {
  provider: ApiProvider;
  apiKey: string;
  model: string;
}

interface SimulationSettings {
  executionMode: ExecutionMode;
}

interface ChatStore {
  // Session state
  sessionId: string;
  sessions: Session[];

  // UI state
  sidebarOpen: boolean;
  settingsOpen: boolean;

  // API settings
  apiSettings: ApiSettings;

  // Simulation settings
  simulationSettings: SimulationSettings;

  // Simulation state
  simulationState: SimulationState | null;

  // Actions
  setSessionId: (id: string) => void;
  newSession: () => void;
  setSessions: (sessions: Session[]) => void;
  setSimulationState: (state: SimulationState | null) => void;
  toggleSidebar: () => void;
  toggleSettings: () => void;
  setApiSettings: (settings: ApiSettings) => void;
  setApiProvider: (provider: ApiProvider) => void;
  setApiKey: (key: string) => void;
  setModel: (model: string) => void;
  setSimulationSettings: (settings: SimulationSettings) => void;
  setExecutionMode: (mode: ExecutionMode) => void;
}

export const useChatStore = create<ChatStore>()(
  persist(
    (set, get) => ({
      sessionId: "", // Initialize empty to avoid hydration mismatch, set client-side
      sessions: [],
      sidebarOpen: true,
      settingsOpen: false,
      apiSettings: {
        provider: "claude",
        apiKey: "",
        model: DEFAULT_MODELS.claude,
      },
      simulationSettings: {
        executionMode: "headless",
      },
      simulationState: null,

      setSessionId: (id) => set({ sessionId: id }),

      newSession: () => {
        const newId = generateId();
        set({ sessionId: newId, simulationState: null });
      },

      setSessions: (sessions) => set({ sessions }),

      setSimulationState: (state) => set({ simulationState: state }),

      toggleSidebar: () => set((state) => ({ sidebarOpen: !state.sidebarOpen })),

      toggleSettings: () => set((state) => ({ settingsOpen: !state.settingsOpen })),

      setApiSettings: (settings) => set({ apiSettings: settings }),

      setApiProvider: (provider) =>
        set((state) => ({
          apiSettings: {
            ...state.apiSettings,
            provider,
            model: DEFAULT_MODELS[provider], // Reset to default model for new provider
          },
        })),

      setApiKey: (key) =>
        set((state) => ({
          apiSettings: { ...state.apiSettings, apiKey: key },
        })),

      setModel: (model) =>
        set((state) => ({
          apiSettings: { ...state.apiSettings, model },
        })),

      setSimulationSettings: (settings) => set({ simulationSettings: settings }),

      setExecutionMode: (mode) =>
        set((state) => ({
          simulationSettings: { ...state.simulationSettings, executionMode: mode },
        })),
    }),
    {
      name: "dwsim-agent-settings",
      partialize: (state) => ({
        apiSettings: state.apiSettings,
        simulationSettings: state.simulationSettings,
        sidebarOpen: state.sidebarOpen,
      }),
    }
  )
);
