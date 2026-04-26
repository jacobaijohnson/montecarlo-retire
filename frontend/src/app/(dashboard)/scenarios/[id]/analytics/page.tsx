"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { simulations } from "@/lib/api/endpoints";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { formatCurrency } from "@/lib/utils";
import { BarChart3, Loader2 } from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from "recharts";

// ---------------------------------------------------------------------------
// Types from API responses (may differ; backend TODO noted where needed)
// ---------------------------------------------------------------------------
interface SensitivityEntry {
  parameter: string;
  low_impact: number;
  high_impact: number;
}

interface TaxOptimizationEntry {
  strategy: string;
  estimated_savings: number;
  description: string;
}

interface WhatIfEntry {
  name: string;
  success_rate: number;
  median_final_balance: number;
}

// ---------------------------------------------------------------------------
// Sub-panels
// ---------------------------------------------------------------------------

function SensitivityPanel({ scenarioId }: { scenarioId: string }) {
  const [data, setData] = useState<SensitivityEntry[] | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    simulations
      .sensitivityAnalysis(scenarioId)
      .then(({ data: d }) => {
        // Backend returns { sensitivities: [...] } or raw array
        const raw = (d as Record<string, unknown>);
        const rows = Array.isArray(raw)
          ? (raw as SensitivityEntry[])
          : Array.isArray(raw.sensitivities)
            ? (raw.sensitivities as SensitivityEntry[])
            : null;
        setData(rows);
      })
      .catch(() => setData(null))
      .finally(() => setLoading(false));
  }, [scenarioId]);

  if (loading) {
    return (
      <div className="flex items-center gap-2 text-muted-foreground py-8 justify-center">
        <Loader2 className="h-4 w-4 animate-spin" />
        <span className="text-sm">Analysis in progress...</span>
      </div>
    );
  }

  if (!data || data.length === 0) {
    return (
      <p className="py-8 text-center text-sm text-muted-foreground">
        Analysis in progress — run a simulation first.
      </p>
    );
  }

  // Build chart data: each parameter has +impact and -impact bars
  const chartData = data.map((row) => ({
    name: row.parameter,
    positive: row.high_impact > 0 ? row.high_impact : 0,
    negative: row.low_impact < 0 ? row.low_impact : 0,
  }));

  return (
    <ResponsiveContainer width="100%" height={data.length * 40 + 40}>
      <BarChart
        layout="vertical"
        data={chartData}
        margin={{ top: 4, right: 16, left: 100, bottom: 4 }}
      >
        <XAxis
          type="number"
          tickFormatter={(v: number) => `${(v * 100).toFixed(0)}%`}
          domain={["auto", "auto"]}
          tick={{ fontSize: 11 }}
        />
        <YAxis
          type="category"
          dataKey="name"
          width={96}
          tick={{ fontSize: 11 }}
        />
        <Tooltip
          formatter={(v, name) => [
            typeof v === "number" ? `${(v * 100).toFixed(1)}%` : String(v),
            name === "positive" ? "Upside impact" : "Downside impact",
          ]}
        />
        <Bar dataKey="positive" stackId="impact" radius={[0, 2, 2, 0]}>
          {chartData.map((_, i) => (
            <Cell key={i} fill="hsl(var(--color-success, 142 76% 36%))" />
          ))}
        </Bar>
        <Bar dataKey="negative" stackId="impact" radius={[0, 2, 2, 0]}>
          {chartData.map((_, i) => (
            <Cell key={i} fill="hsl(var(--color-destructive, 0 72% 51%))" />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

function TaxOptimizationPanel({ scenarioId }: { scenarioId: string }) {
  const [data, setData] = useState<TaxOptimizationEntry[] | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    simulations
      .taxOptimization(scenarioId)
      .then(({ data: d }) => {
        const raw = d as Record<string, unknown>;
        const rows = Array.isArray(raw)
          ? (raw as TaxOptimizationEntry[])
          : Array.isArray(raw.strategies)
            ? (raw.strategies as TaxOptimizationEntry[])
            : null;
        setData(rows);
      })
      .catch(() => setData(null))
      .finally(() => setLoading(false));
  }, [scenarioId]);

  if (loading) {
    return (
      <div className="flex items-center gap-2 text-muted-foreground py-8 justify-center">
        <Loader2 className="h-4 w-4 animate-spin" />
        <span className="text-sm">Analysis in progress...</span>
      </div>
    );
  }

  if (!data || data.length === 0) {
    return (
      <p className="py-8 text-center text-sm text-muted-foreground">
        Analysis in progress — run a simulation first.
      </p>
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b">
            <th className="pb-2 text-left font-medium text-muted-foreground">
              Strategy
            </th>
            <th className="pb-2 text-right font-medium text-muted-foreground">
              Est. Lifetime Savings
            </th>
            <th className="pb-2 text-left font-medium text-muted-foreground pl-4">
              Notes
            </th>
          </tr>
        </thead>
        <tbody>
          {data.map((row, i) => (
            <tr key={i} className="border-b last:border-0">
              <td className="py-2 font-medium">{row.strategy}</td>
              <td className="py-2 text-right text-green-600 dark:text-green-400 font-medium">
                {row.estimated_savings > 0
                  ? `saves ~${formatCurrency(row.estimated_savings)}`
                  : formatCurrency(row.estimated_savings)}
              </td>
              <td className="py-2 text-muted-foreground pl-4 text-xs">
                {row.description}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function WhatIfPanel({ scenarioId }: { scenarioId: string }) {
  const [data, setData] = useState<WhatIfEntry[] | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    simulations
      .whatIfScenarios(scenarioId)
      .then(({ data: d }) => {
        const raw = d as Record<string, unknown>;
        const rows = Array.isArray(raw)
          ? (raw as WhatIfEntry[])
          : Array.isArray(raw.scenarios)
            ? (raw.scenarios as WhatIfEntry[])
            : null;
        setData(rows);
      })
      .catch(() => setData(null))
      .finally(() => setLoading(false));
  }, [scenarioId]);

  if (loading) {
    return (
      <div className="flex items-center gap-2 text-muted-foreground py-8 justify-center">
        <Loader2 className="h-4 w-4 animate-spin" />
        <span className="text-sm">Analysis in progress...</span>
      </div>
    );
  }

  if (!data || data.length === 0) {
    return (
      <p className="py-8 text-center text-sm text-muted-foreground">
        Analysis in progress — run a simulation first.
      </p>
    );
  }

  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {data.map((entry, i) => {
        const color =
          entry.success_rate >= 0.8
            ? "text-green-500"
            : entry.success_rate >= 0.6
              ? "text-yellow-500"
              : "text-red-500";
        return (
          <div key={i} className="rounded-lg border bg-muted/20 p-4 space-y-1">
            <p className="text-sm font-semibold">{entry.name}</p>
            <p className={`text-2xl font-bold ${color}`}>
              {(entry.success_rate * 100).toFixed(0)}%
            </p>
            <p className="text-xs text-muted-foreground">
              Median final:{" "}
              {entry.median_final_balance != null
                ? formatCurrency(entry.median_final_balance)
                : "—"}
            </p>
          </div>
        );
      })}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Page
// ---------------------------------------------------------------------------
export default function ScenarioAnalyticsPage() {
  const params = useParams();
  const id = params.id as string;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Analytics</h1>
        <p className="text-muted-foreground text-sm">
          Deep analysis of your retirement scenario
        </p>
      </div>

      {/* Sensitivity (tornado chart) */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <BarChart3 className="h-4 w-4" />
            Sensitivity Analysis
          </CardTitle>
          <CardDescription>
            Which inputs have the biggest impact on plan success
          </CardDescription>
        </CardHeader>
        <CardContent>
          <SensitivityPanel scenarioId={id} />
        </CardContent>
      </Card>

      {/* Tax Optimization */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Tax Optimization</CardTitle>
          <CardDescription>
            Strategies to reduce lifetime tax burden
          </CardDescription>
        </CardHeader>
        <CardContent>
          <TaxOptimizationPanel scenarioId={id} />
        </CardContent>
      </Card>

      {/* What-If */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">What-If Scenarios</CardTitle>
          <CardDescription>
            How plan outcomes shift under alternative assumptions
          </CardDescription>
        </CardHeader>
        <CardContent>
          <WhatIfPanel scenarioId={id} />
        </CardContent>
      </Card>
    </div>
  );
}
