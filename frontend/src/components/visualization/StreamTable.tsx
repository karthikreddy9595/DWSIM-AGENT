"use client";

import { cn } from "@/lib/utils";

interface StreamData {
  [streamName: string]: {
    temperature_K?: number;
    pressure_Pa?: number;
    molar_flow_mol_s?: number;
    mass_flow_kg_s?: number;
    vapor_fraction?: number;
    liquid_fraction?: number;
    enthalpy_J_mol?: number;
    entropy_J_mol_K?: number;
    composition?: Record<string, number>;
    error?: string;
  };
}

interface StreamTableProps {
  streams: StreamData;
  title?: string;
}

function formatValue(value: number | undefined, decimals: number = 2): string {
  if (value === undefined || value === null) return "-";
  if (Math.abs(value) < 0.001 || Math.abs(value) > 1e6) {
    return value.toExponential(decimals);
  }
  return value.toFixed(decimals);
}

function formatTemperature(kelvin: number | undefined): string {
  if (kelvin === undefined) return "-";
  const celsius = kelvin - 273.15;
  return `${celsius.toFixed(1)} °C`;
}

function formatPressure(pascal: number | undefined): string {
  if (pascal === undefined) return "-";
  const bar = pascal / 1e5;
  return `${bar.toFixed(2)} bar`;
}

export function StreamTable({ streams, title }: StreamTableProps) {
  const streamNames = Object.keys(streams);

  if (streamNames.length === 0) {
    return null;
  }

  return (
    <div className="rounded-lg border bg-card overflow-hidden">
      {title && (
        <div className="border-b bg-muted/30 px-4 py-2">
          <h3 className="text-sm font-medium">{title}</h3>
        </div>
      )}

      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b bg-muted/20">
              <th className="px-4 py-2 text-left font-medium">Property</th>
              {streamNames.map((name) => (
                <th key={name} className="px-4 py-2 text-left font-medium">
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr className="border-b">
              <td className="px-4 py-2 text-muted-foreground">Temperature</td>
              {streamNames.map((name) => (
                <td key={name} className="px-4 py-2">
                  {streams[name].error ? (
                    <span className="text-destructive">{streams[name].error}</span>
                  ) : (
                    formatTemperature(streams[name].temperature_K)
                  )}
                </td>
              ))}
            </tr>
            <tr className="border-b">
              <td className="px-4 py-2 text-muted-foreground">Pressure</td>
              {streamNames.map((name) => (
                <td key={name} className="px-4 py-2">
                  {formatPressure(streams[name].pressure_Pa)}
                </td>
              ))}
            </tr>
            <tr className="border-b">
              <td className="px-4 py-2 text-muted-foreground">Molar Flow (mol/s)</td>
              {streamNames.map((name) => (
                <td key={name} className="px-4 py-2">
                  {formatValue(streams[name].molar_flow_mol_s, 4)}
                </td>
              ))}
            </tr>
            <tr className="border-b">
              <td className="px-4 py-2 text-muted-foreground">Mass Flow (kg/s)</td>
              {streamNames.map((name) => (
                <td key={name} className="px-4 py-2">
                  {formatValue(streams[name].mass_flow_kg_s, 4)}
                </td>
              ))}
            </tr>
            <tr className="border-b">
              <td className="px-4 py-2 text-muted-foreground">Vapor Fraction</td>
              {streamNames.map((name) => (
                <td key={name} className="px-4 py-2">
                  {formatValue(streams[name].vapor_fraction, 3)}
                </td>
              ))}
            </tr>
            <tr>
              <td className="px-4 py-2 text-muted-foreground">Liquid Fraction</td>
              {streamNames.map((name) => (
                <td key={name} className="px-4 py-2">
                  {formatValue(streams[name].liquid_fraction, 3)}
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>

      {/* Composition section */}
      {streamNames.some((name) => streams[name].composition) && (
        <div className="border-t">
          <div className="border-b bg-muted/20 px-4 py-2">
            <h4 className="text-xs font-medium text-muted-foreground">Composition (mole fraction)</h4>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <tbody>
                {/* Get all unique compounds */}
                {(() => {
                  const allCompounds = new Set<string>();
                  streamNames.forEach((name) => {
                    if (streams[name].composition) {
                      Object.keys(streams[name].composition!).forEach((c) =>
                        allCompounds.add(c)
                      );
                    }
                  });
                  return Array.from(allCompounds).map((compound, idx) => (
                    <tr
                      key={compound}
                      className={cn(idx < allCompounds.size - 1 && "border-b")}
                    >
                      <td className="px-4 py-2 text-muted-foreground">{compound}</td>
                      {streamNames.map((name) => (
                        <td key={name} className="px-4 py-2">
                          {formatValue(streams[name].composition?.[compound], 4)}
                        </td>
                      ))}
                    </tr>
                  ));
                })()}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
