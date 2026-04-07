"use client";

import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from "recharts";
import { formatCurrency } from "@/lib/utils";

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

export function BalanceFanChart({ bands }: BalanceFanChartProps) {
  if (!bands || !bands.years || bands.years.length === 0) {
    return (
      <div className="flex h-64 items-center justify-center text-muted-foreground">
        No data available
      </div>
    );
  }

  const data = bands.years.map((year, i) => ({
    year,
    p5: bands.p5[i],
    p25: bands.p25[i],
    p50: bands.p50[i],
    p75: bands.p75[i],
    p95: bands.p95[i],
  }));

  return (
    <ResponsiveContainer width="100%" height={350}>
      <AreaChart data={data} margin={{ top: 10, right: 30, left: 20, bottom: 0 }}>
        <defs>
          <linearGradient id="outerBand" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="hsl(217, 91%, 60%)" stopOpacity={0.15} />
            <stop offset="95%" stopColor="hsl(217, 91%, 60%)" stopOpacity={0.05} />
          </linearGradient>
          <linearGradient id="innerBand" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="hsl(217, 91%, 60%)" stopOpacity={0.3} />
            <stop offset="95%" stopColor="hsl(217, 91%, 60%)" stopOpacity={0.1} />
          </linearGradient>
        </defs>
        <CartesianGrid strokeDasharray="3 3" className="stroke-border" />
        <XAxis
          dataKey="year"
          label={{ value: "Year", position: "insideBottom", offset: -5 }}
          className="text-xs"
        />
        <YAxis
          tickFormatter={(v) => `$${(v / 1000000).toFixed(1)}M`}
          className="text-xs"
        />
        <Tooltip
          formatter={(value) => formatCurrency(Number(value))}
          labelFormatter={(label) => `Year ${label}`}
          contentStyle={{
            backgroundColor: "hsl(var(--card))",
            border: "1px solid hsl(var(--border))",
            borderRadius: "0.5rem",
          }}
        />
        <Legend />
        {/* 5th-95th percentile band */}
        <Area
          type="monotone"
          dataKey="p95"
          stroke="none"
          fill="url(#outerBand)"
          name="95th Percentile"
        />
        <Area
          type="monotone"
          dataKey="p5"
          stroke="none"
          fill="hsl(var(--background))"
          name="5th Percentile"
        />
        {/* 25th-75th percentile band */}
        <Area
          type="monotone"
          dataKey="p75"
          stroke="none"
          fill="url(#innerBand)"
          name="75th Percentile"
        />
        <Area
          type="monotone"
          dataKey="p25"
          stroke="none"
          fill="hsl(var(--background))"
          name="25th Percentile"
        />
        {/* Median line */}
        <Area
          type="monotone"
          dataKey="p50"
          stroke="hsl(217, 91%, 60%)"
          strokeWidth={2}
          fill="none"
          name="Median"
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}
