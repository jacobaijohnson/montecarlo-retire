"use client";

import { useParams } from "next/navigation";
import { useState } from "react";
import { useScenario } from "@/lib/hooks/use-scenarios";
import { simulations } from "@/lib/api/endpoints";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { formatPercent } from "@/lib/utils";
import { AlertTriangle, Loader2, Play, Shield } from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
} from "recharts";

const HISTORICAL_CRISES = [
  {
    name: "Great Depression (1929-1932)",
    description: "Worst market crash in US history, ~86% decline",
    returns: [-0.086, -0.249, -0.434, -0.085],
  },
  {
    name: "1970s Stagflation",
    description: "High inflation + stagnant growth",
    returns: [0.039, 0.143, -0.148, -0.265, 0.372],
  },
  {
    name: "Dot-Com Crash (2000-2002)",
    description: "Tech bubble burst, ~49% decline",
    returns: [-0.091, -0.119, -0.221],
  },
  {
    name: "Great Recession (2007-2009)",
    description: "Housing crisis and financial meltdown",
    returns: [0.055, -0.37, 0.265],
  },
  {
    name: "COVID Crash (2020)",
    description: "Pandemic-driven rapid decline and recovery",
    returns: [-0.34, 0.68],
  },
  {
    name: "2022 Bear Market",
    description: "Inflation-driven downturn affecting stocks and bonds",
    returns: [-0.195],
  },
  {
    name: "Lost Decade (2000-2009)",
    description: "Decade of near-zero equity returns",
    returns: [-0.091, -0.119, -0.221, 0.287, 0.109, 0.049, 0.158, 0.055, -0.37, 0.265],
  },
] as const;

interface CrisisResult {
  success_rate?: number;
  failure_age?: number | null;
  [key: string]: unknown;
}

function CrisisCard({
  crisis,
  scenarioId,
}: {
  crisis: (typeof HISTORICAL_CRISES)[number];
  scenarioId: string;
}) {
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<CrisisResult | null>(null);
  const [error, setError] = useState(false);

  const totalReturn = crisis.returns.reduce((acc, r) => acc * (1 + r), 1);
  const cumulativeReturn = totalReturn - 1;

  const handleRun = async () => {
    setRunning(true);
    setError(false);
    try {
      const { data } = await simulations.guardrailsSimulate(scenarioId, {
        stress_returns: crisis.returns,
        crisis_name: crisis.name,
      });
      setResult(data as CrisisResult);
    } catch {
      setError(true);
    }
    setRunning(false);
  };

  const successRate = result?.success_rate ?? null;
  const failureAge = result?.failure_age ?? null;

  const verdictColor =
    successRate == null
      ? "text-muted-foreground"
      : successRate >= 0.8
        ? "text-green-500"
        : successRate >= 0.5
          ? "text-yellow-500"
          : "text-red-500";

  // Mini bar chart data: one bar per year of returns
  const chartData = crisis.returns.map((r, i) => ({
    year: `Y${i + 1}`,
    return: +(r * 100).toFixed(1),
  }));

  return (
    <Card>
      <CardHeader className="pb-3">
        <div className="flex items-start gap-2">
          <AlertTriangle
            className={`mt-0.5 h-4 w-4 shrink-0 ${
              cumulativeReturn < -0.3
                ? "text-red-500"
                : cumulativeReturn < 0
                  ? "text-yellow-500"
                  : "text-green-500"
            }`}
          />
          <div>
            <CardTitle className="text-base">{crisis.name}</CardTitle>
            <CardDescription className="mt-1">
              {crisis.description}
            </CardDescription>
          </div>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="grid grid-cols-2 gap-2 text-sm">
          <div>
            <p className="text-muted-foreground">Duration</p>
            <p className="font-medium">
              {crisis.returns.length} year
              {crisis.returns.length > 1 ? "s" : ""}
            </p>
          </div>
          <div>
            <p className="text-muted-foreground">Cumulative Return</p>
            <p
              className={`font-medium ${
                cumulativeReturn < 0 ? "text-red-500" : "text-green-500"
              }`}
            >
              {formatPercent(cumulativeReturn, 1)}
            </p>
          </div>
        </div>

        {/* Mini chart of yearly returns */}
        <div className="h-16">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 0, right: 0, left: -30, bottom: 0 }}>
              <XAxis dataKey="year" tick={{ fontSize: 9 }} />
              <YAxis tick={{ fontSize: 9 }} />
              <Tooltip
                formatter={(v, name) => [
                  typeof v === "number" ? `${v}%` : String(v),
                  String(name) === "return" ? "Return" : String(name),
                ]}
                contentStyle={{ fontSize: 11 }}
              />
              <Bar
                dataKey="return"
                fill="currentColor"
                className="fill-primary"
                radius={[2, 2, 0, 0]}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>

        <Button
          size="sm"
          variant="outline"
          className="w-full"
          onClick={handleRun}
          disabled={running}
        >
          {running ? (
            <Loader2 className="mr-2 h-3.5 w-3.5 animate-spin" />
          ) : (
            <Play className="mr-2 h-3.5 w-3.5" />
          )}
          {running ? "Running..." : "Run stress test"}
        </Button>

        {error && (
          <p className="text-xs text-red-500">
            Failed to run stress test. Please try again.
          </p>
        )}

        {result && (
          <div className="rounded-lg border bg-muted/30 p-3 text-sm space-y-1">
            {failureAge != null ? (
              <p className="text-muted-foreground">
                Your plan would have run out at age{" "}
                <span className="font-semibold text-red-500">{failureAge}</span>{" "}
                in this scenario.
              </p>
            ) : (
              <p className="text-muted-foreground">
                Your plan survived through life expectancy in this scenario.
              </p>
            )}
            {successRate != null && (
              <p>
                Plan survives?{" "}
                <span className={`font-semibold ${verdictColor}`}>
                  {successRate >= 0.5 ? "Yes" : "No"} (
                  {formatPercent(successRate, 0)})
                </span>
              </p>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export default function ScenarioStressTestPage() {
  const params = useParams();
  const id = params.id as string;
  const { data: scenario } = useScenario(id);
  const [loading, setLoading] = useState(false);
  const [guardrailsResult, setGuardrailsResult] = useState<Record<string, unknown> | null>(null);

  const handleGuardrailsTest = async () => {
    setLoading(true);
    try {
      const { data } = await simulations.guardrailsSimulate(id);
      setGuardrailsResult(data as Record<string, unknown>);
    } catch {
      // Handle error
    }
    setLoading(false);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Stress Testing</h1>
        <p className="text-muted-foreground text-sm">
          Test{" "}
          <span className="font-medium">{scenario?.name ?? "this plan"}</span>{" "}
          against historical market crises
        </p>
      </div>

      {/* Historical Crises */}
      <div>
        <h2 className="mb-4 text-base font-semibold">
          Historical Crisis Scenarios
        </h2>
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {HISTORICAL_CRISES.map((crisis) => (
            <CrisisCard key={crisis.name} crisis={crisis} scenarioId={id} />
          ))}
        </div>
      </div>

      {/* Guardrails Test */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Shield className="h-5 w-5" />
            Guardrails Simulation
          </CardTitle>
          <CardDescription>
            Test dynamic withdrawal guardrails against this scenario
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Button onClick={handleGuardrailsTest} disabled={loading}>
            {loading ? (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            ) : (
              <Shield className="mr-2 h-4 w-4" />
            )}
            Run Guardrails Test
          </Button>
          {guardrailsResult && (
            <pre className="mt-4 max-h-64 overflow-auto rounded-lg bg-muted p-4 text-xs">
              {JSON.stringify(guardrailsResult, null, 2)}
            </pre>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
