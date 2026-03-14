"use client";

import { useState, useEffect } from "react";
import { simulationApi } from "@/lib/api";
import { cn, formatTemperature, formatPressure, formatFlow } from "@/lib/utils";
import type { SimulationState, StreamProperties } from "@/types";
import {
  Beaker,
  Droplets,
  Box,
  CheckCircle,
  XCircle,
  ChevronDown,
  ChevronRight,
  RefreshCw,
} from "lucide-react";

interface SimulationPanelProps {
  state: SimulationState;
  sessionId: string;
}

export function SimulationPanel({ state, sessionId }: SimulationPanelProps) {
  const [expanded, setExpanded] = useState({
    compounds: true,
    streams: true,
    units: true,
  });
  const [selectedStream, setSelectedStream] = useState<string | null>(null);
  const [streamProps, setStreamProps] = useState<StreamProperties | null>(null);
  const [loadingProps, setLoadingProps] = useState(false);

  // Fetch stream properties when selected
  useEffect(() => {
    if (!selectedStream) {
      setStreamProps(null);
      return;
    }

    async function fetchProps() {
      setLoadingProps(true);
      try {
        const result = await simulationApi.getStreamProperties(sessionId, selectedStream!);
        if (result.success && result.properties) {
          setStreamProps(result.properties as StreamProperties);
        }
      } catch (error) {
        console.error("Failed to fetch stream properties:", error);
      } finally {
        setLoadingProps(false);
      }
    }

    fetchProps();
  }, [sessionId, selectedStream]);

  const toggle = (section: keyof typeof expanded) => {
    setExpanded((prev) => ({ ...prev, [section]: !prev[section] }));
  };

  return (
    <div className="w-80 flex-shrink-0 border-l bg-muted/30">
      {/* Header */}
      <div className="flex h-14 items-center justify-between border-b px-4">
        <div className="flex items-center gap-2">
          <Beaker className="h-4 w-4 text-primary" />
          <span className="font-semibold">Simulation</span>
        </div>
        <div className="flex items-center gap-2">
          {state.solved ? (
            <span className="flex items-center gap-1 text-xs text-green-600">
              <CheckCircle className="h-3 w-3" /> Solved
            </span>
          ) : (
            <span className="flex items-center gap-1 text-xs text-yellow-600">
              <XCircle className="h-3 w-3" /> Not solved
            </span>
          )}
        </div>
      </div>

      {/* Content */}
      <div className="overflow-y-auto p-4">
        {/* Name and Property Package */}
        <div className="mb-4">
          <h3 className="text-sm font-medium">{state.name || "Unnamed"}</h3>
          <p className="text-xs text-muted-foreground">{state.propertyPackage}</p>
        </div>

        {/* Compounds Section */}
        <Section
          title="Compounds"
          icon={<Beaker className="h-4 w-4" />}
          count={state.compounds?.length ?? 0}
          expanded={expanded.compounds}
          onToggle={() => toggle("compounds")}
        >
          <ul className="space-y-1">
            {(state.compounds ?? []).map((compound) => (
              <li
                key={compound}
                className="rounded px-2 py-1 text-sm hover:bg-muted"
              >
                {compound}
              </li>
            ))}
          </ul>
        </Section>

        {/* Streams Section */}
        <Section
          title="Streams"
          icon={<Droplets className="h-4 w-4" />}
          count={state.streams?.length ?? 0}
          expanded={expanded.streams}
          onToggle={() => toggle("streams")}
        >
          <ul className="space-y-1">
            {(state.streams ?? []).map((stream) => (
              <li
                key={stream}
                onClick={() =>
                  setSelectedStream(selectedStream === stream ? null : stream)
                }
                className={cn(
                  "cursor-pointer rounded px-2 py-1 text-sm hover:bg-muted",
                  selectedStream === stream && "bg-primary/10 text-primary"
                )}
              >
                {stream}
              </li>
            ))}
          </ul>

          {/* Stream Properties */}
          {selectedStream && (
            <div className="mt-3 rounded border bg-background p-3">
              <div className="mb-2 flex items-center justify-between">
                <span className="text-sm font-medium">{selectedStream}</span>
                {loadingProps && (
                  <RefreshCw className="h-3 w-3 animate-spin text-muted-foreground" />
                )}
              </div>
              {streamProps ? (
                <div className="space-y-1 text-xs">
                  <PropertyRow
                    label="Temperature"
                    value={formatTemperature(streamProps.temperature_K)}
                  />
                  <PropertyRow
                    label="Pressure"
                    value={formatPressure(streamProps.pressure_Pa)}
                  />
                  <PropertyRow
                    label="Molar Flow"
                    value={formatFlow(streamProps.molar_flow_mol_s)}
                  />
                  {streamProps.vapor_fraction !== undefined && (
                    <PropertyRow
                      label="Vapor Fraction"
                      value={`${(streamProps.vapor_fraction * 100).toFixed(1)}%`}
                    />
                  )}
                </div>
              ) : loadingProps ? (
                <p className="text-xs text-muted-foreground">Loading...</p>
              ) : (
                <p className="text-xs text-muted-foreground">
                  Solve simulation to see properties
                </p>
              )}
            </div>
          )}
        </Section>

        {/* Unit Operations Section */}
        <Section
          title="Unit Operations"
          icon={<Box className="h-4 w-4" />}
          count={state.unitOperations?.length ?? 0}
          expanded={expanded.units}
          onToggle={() => toggle("units")}
        >
          {(state.unitOperations?.length ?? 0) === 0 ? (
            <p className="text-xs text-muted-foreground">No unit operations</p>
          ) : (
            <ul className="space-y-1">
              {(state.unitOperations ?? []).map((unit) => (
                <li
                  key={unit}
                  className="rounded px-2 py-1 text-sm hover:bg-muted"
                >
                  {unit}
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>
    </div>
  );
}

interface SectionProps {
  title: string;
  icon: React.ReactNode;
  count: number;
  expanded: boolean;
  onToggle: () => void;
  children: React.ReactNode;
}

function Section({
  title,
  icon,
  count,
  expanded,
  onToggle,
  children,
}: SectionProps) {
  return (
    <div className="mb-4">
      <button
        onClick={onToggle}
        className="flex w-full items-center gap-2 rounded-lg p-2 text-left hover:bg-muted"
      >
        {expanded ? (
          <ChevronDown className="h-4 w-4 text-muted-foreground" />
        ) : (
          <ChevronRight className="h-4 w-4 text-muted-foreground" />
        )}
        {icon}
        <span className="flex-1 text-sm font-medium">{title}</span>
        <span className="rounded bg-muted px-2 py-0.5 text-xs">{count}</span>
      </button>
      {expanded && <div className="ml-6 mt-2">{children}</div>}
    </div>
  );
}

function PropertyRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between">
      <span className="text-muted-foreground">{label}</span>
      <span className="font-mono">{value}</span>
    </div>
  );
}
