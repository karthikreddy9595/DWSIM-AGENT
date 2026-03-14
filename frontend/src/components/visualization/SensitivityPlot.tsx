"use client";

import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import type { SensitivityData } from "@/types";

interface SensitivityPlotProps {
  data: SensitivityData;
  title?: string;
}

// Color palette for multiple output lines
const COLORS = [
  "#2563eb", // blue
  "#dc2626", // red
  "#16a34a", // green
  "#9333ea", // purple
  "#ea580c", // orange
  "#0891b2", // cyan
];

export function SensitivityPlot({ data, title }: SensitivityPlotProps) {
  // Transform data for Recharts
  const chartData = data.input.values.map((inputValue, index) => {
    const point: Record<string, number> = {
      [data.input.property]: inputValue,
    };

    Object.entries(data.outputs).forEach(([outputKey, outputValues]) => {
      point[outputKey] = outputValues[index];
    });

    return point;
  });

  const outputKeys = Object.keys(data.outputs);

  return (
    <div className="rounded-lg border bg-card p-4">
      {title && <h3 className="mb-4 text-sm font-medium">{title}</h3>}

      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart
            data={chartData}
            margin={{ top: 5, right: 30, left: 20, bottom: 5 }}
          >
            <CartesianGrid strokeDasharray="3 3" className="stroke-muted" />
            <XAxis
              dataKey={data.input.property}
              tick={{ fontSize: 12 }}
              label={{
                value: `${data.input.object} - ${data.input.property}`,
                position: "bottom",
                offset: -5,
                fontSize: 12,
              }}
            />
            <YAxis tick={{ fontSize: 12 }} />
            <Tooltip
              contentStyle={{
                backgroundColor: "hsl(var(--card))",
                border: "1px solid hsl(var(--border))",
                borderRadius: "var(--radius)",
              }}
              labelStyle={{ color: "hsl(var(--foreground))" }}
            />
            <Legend wrapperStyle={{ fontSize: 12 }} />

            {outputKeys.map((key, index) => (
              <Line
                key={key}
                type="monotone"
                dataKey={key}
                stroke={COLORS[index % COLORS.length]}
                strokeWidth={2}
                dot={{ r: 3 }}
                activeDot={{ r: 5 }}
                name={key}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
