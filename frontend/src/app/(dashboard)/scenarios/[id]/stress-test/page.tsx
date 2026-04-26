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
import { AlertTriangle, Loader2, Shield } from "lucide-react";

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
];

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
      setGuardrailsResult(data);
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
          Test <span className="font-medium">{scenario?.name ?? "this plan"}</span> against
          historical market crises
        </p>
      </div>

      {/* Historical Crises */}
      <div>
        <h2 className="mb-4 text-base font-semibold">Historical Crisis Scenarios</h2>
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {HISTORICAL_CRISES.map((crisis) => {
            const totalReturn = crisis.returns.reduce(
              (acc, r) => acc * (1 + r),
              1
            );
            const cumulativeReturn = totalReturn - 1;

            return (
              <Card key={crisis.name}>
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
                <CardContent>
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
                          cumulativeReturn < 0
                            ? "text-red-500"
                            : "text-green-500"
                        }`}
                      >
                        {formatPercent(cumulativeReturn, 1)}
                      </p>
                    </div>
                  </div>
                </CardContent>
              </Card>
            );
          })}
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
