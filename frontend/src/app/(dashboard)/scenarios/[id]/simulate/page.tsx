"use client";

import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { useScenario } from "@/lib/hooks/use-scenarios";
import {
  useLatestSimulation,
  useRunSimulation,
} from "@/lib/hooks/use-simulations";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { MetricCard } from "@/components/ui/metric-card";
import { SuccessGauge } from "@/components/charts/success-gauge";
import { BalanceFanChart } from "@/components/charts/balance-fan-chart";
import { formatCurrency, formatPercent } from "@/lib/utils";
import {
  ArrowLeft,
  Play,
  Loader2,
  TrendingUp,
  DollarSign,
  Calendar,
  BarChart3,
} from "lucide-react";
import type { ReturnModel } from "@/types";

const RETURN_MODELS: { value: ReturnModel; label: string }[] = [
  { value: "monte_carlo", label: "Monte Carlo (Log-Normal)" },
  { value: "historical_bootstrap", label: "Historical Bootstrap" },
  { value: "regime_switching", label: "Regime Switching" },
  { value: "fat_tailed", label: "Fat-Tailed" },
  { value: "mean_reverting", label: "Mean Reverting" },
  { value: "block_bootstrap", label: "Block Bootstrap" },
  { value: "filtered_historical", label: "Filtered Historical" },
];

export default function SimulatePage() {
  const params = useParams();
  const router = useRouter();
  const id = params.id as string;

  const { data: scenario } = useScenario(id);
  const { data: latestResult, isLoading: loadingResult } =
    useLatestSimulation(id);
  const runMutation = useRunSimulation(id);

  const [numSimulations, setNumSimulations] = useState(10000);
  const [returnModel, setReturnModel] = useState<ReturnModel>("monte_carlo");
  const [useAntithetic, setUseAntithetic] = useState(true);

  const handleRun = () => {
    runMutation.mutate({
      num_simulations: numSimulations,
      return_model: returnModel,
      use_antithetic: useAntithetic,
    });
  };

  const result = runMutation.data || latestResult;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center gap-4">
        <Button variant="ghost" size="icon" onClick={() => router.back()}>
          <ArrowLeft className="h-4 w-4" />
        </Button>
        <div>
          <h1 className="text-3xl font-bold">Simulation</h1>
          <p className="text-muted-foreground">
            {scenario?.name || "Loading..."}
          </p>
        </div>
      </div>

      {/* Configuration */}
      <Card>
        <CardHeader>
          <CardTitle>Simulation Configuration</CardTitle>
          <CardDescription>
            Configure and run Monte Carlo simulations
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid gap-4 md:grid-cols-4">
            <div className="space-y-2">
              <label className="text-sm font-medium">Iterations</label>
              <Input
                type="number"
                value={numSimulations}
                onChange={(e) =>
                  setNumSimulations(parseInt(e.target.value) || 10000)
                }
                min={100}
                max={100000}
              />
            </div>
            <div className="space-y-2">
              <label className="text-sm font-medium">Return Model</label>
              <select
                className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                value={returnModel}
                onChange={(e) =>
                  setReturnModel(e.target.value as ReturnModel)
                }
              >
                {RETURN_MODELS.map((m) => (
                  <option key={m.value} value={m.value}>
                    {m.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-end space-y-2">
              <label className="flex items-center gap-2 text-sm font-medium">
                <input
                  type="checkbox"
                  checked={useAntithetic}
                  onChange={(e) => setUseAntithetic(e.target.checked)}
                  className="rounded"
                />
                Antithetic Variates
              </label>
            </div>
            <div className="flex items-end">
              <Button
                onClick={handleRun}
                disabled={runMutation.isPending}
                className="w-full"
              >
                {runMutation.isPending ? (
                  <>
                    <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                    Running...
                  </>
                ) : (
                  <>
                    <Play className="mr-2 h-4 w-4" />
                    Run Simulation
                  </>
                )}
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Results */}
      {loadingResult && !result ? (
        <div className="flex h-32 items-center justify-center">
          <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" />
        </div>
      ) : result ? (
        <>
          {/* Key Metrics */}
          <div className="grid gap-4 md:grid-cols-4">
            <MetricCard
              title="Success Rate"
              value={formatPercent(result.success_rate, 1)}
              icon={TrendingUp}
              className={
                result.success_rate >= 0.8
                  ? "border-green-500/30"
                  : result.success_rate >= 0.6
                  ? "border-yellow-500/30"
                  : "border-red-500/30"
              }
            />
            <MetricCard
              title="Median Final Balance"
              value={formatCurrency(result.median_final_balance)}
              icon={DollarSign}
            />
            <MetricCard
              title="5th Percentile"
              value={formatCurrency(result.percentile_5)}
              icon={BarChart3}
              description="Worst-case scenario"
            />
            <MetricCard
              title="Median Failure Year"
              value={
                result.median_failure_year
                  ? `Year ${result.median_failure_year}`
                  : "Never"
              }
              icon={Calendar}
            />
          </div>

          {/* Charts Row */}
          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-1">
              <CardHeader>
                <CardTitle>Success Probability</CardTitle>
              </CardHeader>
              <CardContent className="flex items-center justify-center">
                <SuccessGauge rate={result.success_rate} />
              </CardContent>
            </Card>
            <Card className="lg:col-span-2">
              <CardHeader>
                <CardTitle>Portfolio Balance Projection</CardTitle>
                <CardDescription>
                  Percentile bands across retirement years
                </CardDescription>
              </CardHeader>
              <CardContent>
                <BalanceFanChart bands={result.percentile_bands} />
              </CardContent>
            </Card>
          </div>

          {/* Detailed Percentiles */}
          <Card>
            <CardHeader>
              <CardTitle>Distribution Summary</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="grid gap-4 md:grid-cols-5">
                {[
                  { label: "5th Percentile", value: result.percentile_5 },
                  { label: "25th Percentile", value: result.percentile_25 },
                  {
                    label: "Median (50th)",
                    value: result.median_final_balance,
                  },
                  { label: "75th Percentile", value: result.percentile_75 },
                  { label: "95th Percentile", value: result.percentile_95 },
                ].map((item) => (
                  <div key={item.label} className="text-center">
                    <p className="text-sm text-muted-foreground">
                      {item.label}
                    </p>
                    <p className="text-lg font-bold">
                      {formatCurrency(item.value)}
                    </p>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        </>
      ) : (
        <Card className="flex flex-col items-center justify-center p-12 text-center">
          <BarChart3 className="mb-4 h-12 w-12 text-muted-foreground" />
          <CardTitle className="mb-2">No simulation results yet</CardTitle>
          <CardDescription>
            Configure the parameters above and run a simulation to see results.
          </CardDescription>
        </Card>
      )}
    </div>
  );
}
