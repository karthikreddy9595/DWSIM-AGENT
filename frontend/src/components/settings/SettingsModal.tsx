"use client";

import { useState, useEffect } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import * as Select from "@radix-ui/react-select";
import * as Tabs from "@radix-ui/react-tabs";
import { X, ChevronDown, Check, Eye, EyeOff, Monitor, Server } from "lucide-react";
import { useChatStore, type ApiProvider, type ExecutionMode, PROVIDER_MODELS, DEFAULT_MODELS } from "@/stores/chatStore";
import { cn } from "@/lib/utils";

const API_PROVIDERS: { value: ApiProvider; label: string; description: string }[] = [
  { value: "claude", label: "Claude (Anthropic)", description: "Anthropic's Claude models" },
  { value: "openai", label: "OpenAI", description: "GPT-4 and other OpenAI models" },
  { value: "azure", label: "Azure OpenAI", description: "Microsoft Azure hosted OpenAI" },
  { value: "ollama", label: "Ollama", description: "Local models via Ollama" },
];

const EXECUTION_MODES: { value: ExecutionMode; label: string; description: string; icon: typeof Monitor }[] = [
  { value: "headless", label: "Headless", description: "Run simulations in background (faster)", icon: Server },
  { value: "visible", label: "Visible", description: "Show DWSIM application window", icon: Monitor },
];

export function SettingsModal() {
  const {
    settingsOpen,
    toggleSettings,
    apiSettings,
    setApiSettings,
    simulationSettings,
    setSimulationSettings,
  } = useChatStore();
  const [provider, setProvider] = useState<ApiProvider>(apiSettings.provider);
  const [model, setModel] = useState(apiSettings.model);
  const [apiKey, setApiKey] = useState(apiSettings.apiKey);
  const [showApiKey, setShowApiKey] = useState(false);
  const [executionMode, setExecutionMode] = useState<ExecutionMode>(simulationSettings.executionMode);

  // Get available models for current provider
  const availableModels = PROVIDER_MODELS[provider] || [];

  // Sync local state with store when modal opens
  useEffect(() => {
    if (settingsOpen) {
      setProvider(apiSettings.provider);
      setModel(apiSettings.model);
      setApiKey(apiSettings.apiKey);
      setExecutionMode(simulationSettings.executionMode);
    }
  }, [settingsOpen, apiSettings, simulationSettings]);

  // Update model when provider changes
  const handleProviderChange = (newProvider: ApiProvider) => {
    setProvider(newProvider);
    setModel(DEFAULT_MODELS[newProvider]);
  };

  const handleSave = () => {
    setApiSettings({ provider, model, apiKey });
    setSimulationSettings({ executionMode });
    toggleSettings();
  };

  const handleCancel = () => {
    setProvider(apiSettings.provider);
    setModel(apiSettings.model);
    setApiKey(apiSettings.apiKey);
    setExecutionMode(simulationSettings.executionMode);
    toggleSettings();
  };

  return (
    <Dialog.Root open={settingsOpen} onOpenChange={toggleSettings}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 bg-black/50 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0" />
        <Dialog.Content className="fixed left-1/2 top-1/2 w-full max-w-md -translate-x-1/2 -translate-y-1/2 rounded-lg border bg-background p-6 shadow-lg data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95 data-[state=closed]:slide-out-to-left-1/2 data-[state=closed]:slide-out-to-top-[48%] data-[state=open]:slide-in-from-left-1/2 data-[state=open]:slide-in-from-top-[48%]">
          <Dialog.Title className="text-lg font-semibold">Settings</Dialog.Title>
          <Dialog.Description className="mt-2 text-sm text-muted-foreground">
            Configure your API and simulation settings.
          </Dialog.Description>

          <Tabs.Root defaultValue="api" className="mt-4">
            <Tabs.List className="flex border-b">
              <Tabs.Trigger
                value="api"
                className="px-4 py-2 text-sm font-medium text-muted-foreground data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:text-foreground"
              >
                API Settings
              </Tabs.Trigger>
              <Tabs.Trigger
                value="simulation"
                className="px-4 py-2 text-sm font-medium text-muted-foreground data-[state=active]:border-b-2 data-[state=active]:border-primary data-[state=active]:text-foreground"
              >
                Simulation
              </Tabs.Trigger>
            </Tabs.List>

            <Tabs.Content value="api" className="mt-4 space-y-4">
              {/* API Provider Select */}
              <div className="space-y-2">
                <label className="text-sm font-medium">API Provider</label>
                <Select.Root value={provider} onValueChange={(value) => handleProviderChange(value as ApiProvider)}>
                  <Select.Trigger className="flex w-full items-center justify-between rounded-md border bg-background px-3 py-2 text-sm ring-offset-background placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2">
                    <Select.Value placeholder="Select a provider" />
                    <Select.Icon>
                      <ChevronDown className="h-4 w-4 opacity-50" />
                    </Select.Icon>
                  </Select.Trigger>
                  <Select.Portal>
                    <Select.Content className="overflow-hidden rounded-md border bg-background shadow-md">
                      <Select.Viewport className="p-1">
                        {API_PROVIDERS.map((p) => (
                          <Select.Item
                            key={p.value}
                            value={p.value}
                            className={cn(
                              "relative flex cursor-pointer select-none items-center rounded-sm px-8 py-2 text-sm outline-none",
                              "focus:bg-accent focus:text-accent-foreground",
                              "data-[disabled]:pointer-events-none data-[disabled]:opacity-50"
                            )}
                          >
                            <Select.ItemIndicator className="absolute left-2 flex h-4 w-4 items-center justify-center">
                              <Check className="h-4 w-4" />
                            </Select.ItemIndicator>
                            <div>
                              <Select.ItemText>{p.label}</Select.ItemText>
                              <p className="text-xs text-muted-foreground">{p.description}</p>
                            </div>
                          </Select.Item>
                        ))}
                      </Select.Viewport>
                    </Select.Content>
                  </Select.Portal>
                </Select.Root>
              </div>

              {/* Model Select */}
              <div className="space-y-2">
                <label className="text-sm font-medium">Model</label>
                <Select.Root value={model} onValueChange={setModel}>
                  <Select.Trigger className="flex w-full items-center justify-between rounded-md border bg-background px-3 py-2 text-sm ring-offset-background placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2">
                    <Select.Value placeholder="Select a model" />
                    <Select.Icon>
                      <ChevronDown className="h-4 w-4 opacity-50" />
                    </Select.Icon>
                  </Select.Trigger>
                  <Select.Portal>
                    <Select.Content className="overflow-hidden rounded-md border bg-background shadow-md">
                      <Select.Viewport className="p-1">
                        {availableModels.map((m) => (
                          <Select.Item
                            key={m.value}
                            value={m.value}
                            className={cn(
                              "relative flex cursor-pointer select-none items-center rounded-sm px-8 py-2 text-sm outline-none",
                              "focus:bg-accent focus:text-accent-foreground",
                              "data-[disabled]:pointer-events-none data-[disabled]:opacity-50"
                            )}
                          >
                            <Select.ItemIndicator className="absolute left-2 flex h-4 w-4 items-center justify-center">
                              <Check className="h-4 w-4" />
                            </Select.ItemIndicator>
                            <Select.ItemText>{m.label}</Select.ItemText>
                          </Select.Item>
                        ))}
                      </Select.Viewport>
                    </Select.Content>
                  </Select.Portal>
                </Select.Root>
              </div>

              {/* API Key Input */}
              <div className="space-y-2">
                <label className="text-sm font-medium">API Key</label>
                <div className="relative">
                  <input
                    type={showApiKey ? "text" : "password"}
                    value={apiKey}
                    onChange={(e) => setApiKey(e.target.value)}
                    placeholder={provider === "ollama" ? "Not required for Ollama" : "Enter your API key"}
                    className="w-full rounded-md border bg-background px-3 py-2 pr-10 text-sm ring-offset-background placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2"
                  />
                  <button
                    type="button"
                    onClick={() => setShowApiKey(!showApiKey)}
                    className="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-muted-foreground hover:text-foreground"
                  >
                    {showApiKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
                <p className="text-xs text-muted-foreground">
                  Your API key is stored locally in your browser.
                </p>
              </div>
            </Tabs.Content>

            <Tabs.Content value="simulation" className="mt-4 space-y-4">
              {/* Execution Mode */}
              <div className="space-y-2">
                <label className="text-sm font-medium">Execution Mode</label>
                <div className="grid grid-cols-2 gap-3">
                  {EXECUTION_MODES.map((mode) => {
                    const Icon = mode.icon;
                    return (
                      <button
                        key={mode.value}
                        type="button"
                        onClick={() => setExecutionMode(mode.value)}
                        className={cn(
                          "flex flex-col items-center gap-2 rounded-lg border p-4 text-sm transition-colors",
                          executionMode === mode.value
                            ? "border-primary bg-primary/5 text-primary"
                            : "border-muted hover:border-muted-foreground/50"
                        )}
                      >
                        <Icon className="h-6 w-6" />
                        <span className="font-medium">{mode.label}</span>
                        <span className="text-xs text-muted-foreground text-center">
                          {mode.description}
                        </span>
                      </button>
                    );
                  })}
                </div>
                <p className="text-xs text-muted-foreground mt-2">
                  {executionMode === "visible"
                    ? "DWSIM will open and you can watch the simulation being built."
                    : "Simulations run in the background for faster execution."}
                </p>
              </div>
            </Tabs.Content>
          </Tabs.Root>

          {/* Actions */}
          <div className="mt-6 flex justify-end gap-3">
            <button
              onClick={handleCancel}
              className="rounded-md border px-4 py-2 text-sm font-medium hover:bg-muted"
            >
              Cancel
            </button>
            <button
              onClick={handleSave}
              className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90"
            >
              Save
            </button>
          </div>

          <Dialog.Close asChild>
            <button
              className="absolute right-4 top-4 rounded-sm opacity-70 ring-offset-background transition-opacity hover:opacity-100 focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2"
              aria-label="Close"
            >
              <X className="h-4 w-4" />
            </button>
          </Dialog.Close>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
