"use client";

import { useParams, useRouter } from "next/navigation";
import { useScenario } from "@/lib/hooks/use-scenarios";
import { useLatestSimulation } from "@/lib/hooks/use-simulations";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { formatCurrency, formatCurrencyCompact, formatPercent } from "@/lib/utils";
import {
  Play,
  Edit,
  AlertTriangle,
  GitCompare,
  BarChart3,
  TrendingUp,
  DollarSign,
} from "lucide-react";

export default function ScenarioOverviewPage() {
  const params = useParams();
  const router = useRouter();
  const id = params.id as string;

  const { data: scenario, isLoading: loadingScenario } = useScenario(id);
  const { data: result, isLoading: loadingResult } = useLatestSimulation(id);

  if (loadingScenario || loadingResult) {
    return (
      <div className="space-y-6">
        <div className="rounded-lg border-2 p-8 space-y-4">
          <div className="h-4 w-24 animate-pulse rounded bg-muted" />
          <div className="h-8 w-64 animate-pulse rounded bg-muted" />
          <div className="grid gap-6 md:grid-cols-2">
            <div className="h-10 w-40 animate-pulse rounded bg-muted" />
            <div className="h-10 w-40 animate-pulse rounded bg-muted" />
          </div>
        </div>
      </div>
    );
  }

  if (!result) {
    return (
      <div className="space-y-6">
        <Card className="flex flex-col items-center justify-center p-16 text-center">
          <BarChart3 className="mb-4 h-14 w-14 text-muted-foreground" />
          <CardTitle className="mb-2 text-xl">No simulation yet</CardTitle>
          <CardDescription className="mb-6 max-w-sm">
            Run your first simulation to see how your plan performs across
            thousands of market scenarios.
          </CardDescription>
          <Button onClick={() => router.push(`/scenarios/${id}/simulate`)}>
            <Play className="mr-2 h-4 w-4" />
            Run First Simulation
          </Button>
        </Card>
      </div>
    );
  }

  const successRate = result.success_rate;
  const successColor =
    successRate >= 0.8
      ? "text-green-500"
      : successRate >= 0.6
      ? "text-yellow-500"
      : "text-red-500";

  return (
    <div className="space-y-6">
      {/* Headline answer card */}
      <Card className="border-2">
        <CardContent className="p-8">
          <p className="mb-2 text-sm font-medium text-muted-foreground uppercase tracking-wide">
            Plan summary
          </p>
          <div className="flex items-baseline gap-3 mb-2">
            <span className={`text-5xl font-bold ${successColor}`}>
              {formatPercent(successRate, 0)}
            </span>
            <span className="text-sm text-muted-foreground font-medium">success rate</span>
          </div>
          <p className="text-xl font-semibold leading-snug text-muted-foreground">
            of simulations end with money remaining.
          </p>
          <div className="mt-4 grid gap-6 md:grid-cols-2">
            <div>
              <p className="text-sm text-muted-foreground">
                Median balance at life expectancy
              </p>
              <p className="text-3xl font-bold">
                {formatCurrencyCompact(result.median_final_balance)}
              </p>
            </div>
            <div>
              <p className="text-sm text-muted-foreground">
                Worst-case (5th percentile)
              </p>
              <p className="text-3xl font-bold text-red-500">
                {formatCurrencyCompact(result.percentile_5)}
              </p>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Quick metrics row */}
      <div className="grid gap-4 md:grid-cols-3">
        <Card>
          <CardContent className="flex items-center gap-4 p-5">
            <div className="rounded-lg bg-green-500/10 p-2.5">
              <TrendingUp className="h-5 w-5 text-green-500" />
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Success rate</p>
              <p className={`text-2xl font-bold ${successColor}`}>
                {formatPercent(successRate, 1)}
              </p>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="flex items-center gap-4 p-5">
            <div className="rounded-lg bg-primary/10 p-2.5">
              <DollarSign className="h-5 w-5 text-primary" />
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Median final</p>
              <p className="text-2xl font-bold">
                {formatCurrencyCompact(result.median_final_balance)}
              </p>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="flex items-center gap-4 p-5">
            <div className="rounded-lg bg-red-500/10 p-2.5">
              <BarChart3 className="h-5 w-5 text-red-500" />
            </div>
            <div>
              <p className="text-xs text-muted-foreground">5th percentile</p>
              <p className="text-2xl font-bold text-red-500">
                {formatCurrencyCompact(result.percentile_5)}
              </p>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Quick actions */}
      <div>
        <h2 className="mb-3 text-sm font-semibold text-muted-foreground uppercase tracking-wide">
          Quick actions
        </h2>
        <div className="flex flex-wrap gap-3">
          <Button
            variant="default"
            onClick={() => router.push(`/scenarios/${id}/simulate`)}
          >
            <Play className="mr-2 h-4 w-4" />
            Re-run simulation
          </Button>
          <Button
            variant="outline"
            onClick={() => router.push(`/scenarios/${id}/inputs`)}
          >
            <Edit className="mr-2 h-4 w-4" />
            Edit inputs
          </Button>
          <Button
            variant="outline"
            onClick={() => router.push(`/scenarios/${id}/stress-test`)}
          >
            <AlertTriangle className="mr-2 h-4 w-4" />
            Stress test
          </Button>
          <Button
            variant="outline"
            onClick={() => router.push(`/scenarios/${id}/compare`)}
          >
            <GitCompare className="mr-2 h-4 w-4" />
            Compare to...
          </Button>
        </div>
      </div>
    </div>
  );
}
