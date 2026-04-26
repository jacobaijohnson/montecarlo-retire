"use client";

import {
  ComposedChart,
  Area,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from "recharts";
import { formatCurrency, formatCurrencyCompact } from "@/lib/utils";

interface PercentileBands {
  years: number[];
  p5: number[];
  p25: number[];
  p50: number[];
  p75: number[];
  p95: number[];
}

interface BalanceFanChartProps {
  bands: PercentileBands;
}

interface ChartRow {
  year: number;
  /** [p5, p25] — outer lower band */
  outerLow: [number, number];
  /** [p25, p75] — inner band */
  inner: [number, number];
  /** [p75, p95] — outer upper band */
  outerHigh: [number, number];
  p50: number;
}

const BLUE = "hsl(217, 91%, 60%)";

function CustomLegend() {
  return (
    <div className="flex flex-wrap items-center justify-center gap-4 text-xs text-muted-foreground mt-2">
      <span className="flex items-center gap-1">
        <span
          className="inline-block h-3 w-8 rounded"
          style={{ background: BLUE, opacity: 0.15 }}
        />
        Outer band (90% of outcomes)
      </span>
      <span className="flex items-center gap-1">
        <span
          className="inline-block h-3 w-8 rounded"
          style={{ background: BLUE, opacity: 0.35 }}
        />
        Inner band (50% of outcomes)
      </span>
      <span className="flex items-center gap-1">
        <span
          className="inline-block h-0.5 w-8"
          style={{ background: BLUE }}
        />
        Median
      </span>
    </div>
  );
}

export function BalanceFanChart({ bands }: BalanceFanChartProps) {
  if (!bands || !bands.years || bands.years.length === 0) {
    return (
      <div className="flex h-64 items-center justify-center text-muted-foreground">
        No data available
      </div>
    );
  }

  const data: ChartRow[] = bands.years.map((year, i) => ({
    year,
    outerLow: [bands.p5[i], bands.p25[i]],
    inner: [bands.p25[i], bands.p75[i]],
    outerHigh: [bands.p75[i], bands.p95[i]],
    p50: bands.p50[i],
  }));

  // Build a screen-reader table id
  const tableId = "fan-chart-data-table";

  return (
    <div>
      <ResponsiveContainer
        width="100%"
        height={350}
        aria-describedby={tableId}
      >
        <ComposedChart
          data={data}
          margin={{ top: 10, right: 30, left: 20, bottom: 20 }}
        >
          <defs>
            <linearGradient id="outerGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor={BLUE} stopOpacity={0.15} />
              <stop offset="95%" stopColor={BLUE} stopOpacity={0.05} />
            </linearGradient>
            <linearGradient id="innerGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor={BLUE} stopOpacity={0.4} />
              <stop offset="95%" stopColor={BLUE} stopOpacity={0.2} />
            </linearGradient>
          </defs>

          <CartesianGrid strokeDasharray="3 3" className="stroke-border" />
          <XAxis
            dataKey="year"
            label={{ value: "Year", position: "insideBottom", offset: -5 }}
            className="text-xs"
          />
          <YAxis
            tickFormatter={(v: number) => formatCurrencyCompact(v)}
            className="text-xs"
            width={70}
          />
          <Tooltip
            formatter={(value: unknown) => {
              if (Array.isArray(value)) {
                const range = value as [number, number];
                return [`${formatCurrency(range[0])} – ${formatCurrency(range[1])}`];
              }
              if (typeof value === "number") return [formatCurrency(value)];
              return [""];
            }}
            labelFormatter={(label: unknown) => `Year ${label}`}
            contentStyle={{
              backgroundColor: "hsl(var(--card))",
              border: "1px solid hsl(var(--border))",
              borderRadius: "0.5rem",
            }}
          />

          {/* Outer lower band: p5–p25 */}
          <Area
            type="monotone"
            dataKey="outerLow"
            stroke="none"
            fill="url(#outerGrad)"
            legendType="none"
            tooltipType="none"
            activeDot={false}
            isAnimationActive={false}
          />
          {/* Outer upper band: p75–p95 */}
          <Area
            type="monotone"
            dataKey="outerHigh"
            stroke="none"
            fill="url(#outerGrad)"
            legendType="none"
            tooltipType="none"
            activeDot={false}
            isAnimationActive={false}
          />
          {/* Inner band: p25–p75 */}
          <Area
            type="monotone"
            dataKey="inner"
            stroke="none"
            fill="url(#innerGrad)"
            legendType="none"
            tooltipType="none"
            activeDot={false}
            isAnimationActive={false}
          />
          {/* Median line */}
          <Line
            type="monotone"
            dataKey="p50"
            stroke={BLUE}
            strokeWidth={2}
            dot={false}
            name="Median"
            legendType="none"
          />
        </ComposedChart>
      </ResponsiveContainer>

      <CustomLegend />

      {/* Accessible data fallback for screen readers */}
      <table
        id={tableId}
        className="sr-only"
        aria-label="Portfolio balance percentile data"
        summary="Percentile bands for portfolio balance projections across retirement years"
      >
        <caption>
          Portfolio balance projections: outer band covers 90% of outcomes
          (5th–95th percentile), inner band covers 50% (25th–75th percentile),
          center line is the median.
        </caption>
        <thead>
          <tr>
            <th scope="col">Year</th>
            <th scope="col">5th Percentile</th>
            <th scope="col">25th Percentile</th>
            <th scope="col">Median (50th)</th>
            <th scope="col">75th Percentile</th>
            <th scope="col">95th Percentile</th>
          </tr>
        </thead>
        <tbody>
          {bands.years.map((year, i) => (
            <tr key={year}>
              <td>{year}</td>
              <td>{formatCurrency(bands.p5[i])}</td>
              <td>{formatCurrency(bands.p25[i])}</td>
              <td>{formatCurrency(bands.p50[i])}</td>
              <td>{formatCurrency(bands.p75[i])}</td>
              <td>{formatCurrency(bands.p95[i])}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
