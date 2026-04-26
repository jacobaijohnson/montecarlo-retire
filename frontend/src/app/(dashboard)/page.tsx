"use client";

import Link from "next/link";
import { useScenarios } from "@/lib/hooks/use-scenarios";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  CardFooter,
} from "@/components/ui/card";
import { MetricCard } from "@/components/ui/metric-card";
import { formatCurrency, formatCurrencyCompact, formatPercent, formatDate } from "@/lib/utils";
import { Plus, Play, TrendingUp, DollarSign, Target, Clock } from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";
import type { ScenarioSummary } from "@/types";

function ScenarioMiniCard({ scenario }: { scenario: ScenarioSummary }) {
  const successColor =
    scenario.success_rate === null
      ? "text-muted-foreground"
      : scenario.success_rate >= 0.8
      ? "text-green-500"
      : scenario.success_rate >= 0.6
      ? "text-yellow-500"
      : "text-red-500";

  return (
    <Card className="transition-shadow hover:shadow-md">
      <CardHeader className="pb-2">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <CardTitle className="text-base truncate">{scenario.name}</CardTitle>
            <CardDescription className="mt-0.5 truncate">
              {scenario.description || "No description"}
            </CardDescription>
          </div>
          <span className={`shrink-0 text-xl font-bold ${successColor}`}>
            {scenario.success_rate !== null
              ? formatPercent(scenario.success_rate, 0)
              : "--"}
          </span>
        </div>
      </CardHeader>
      <CardContent className="pb-2">
        <div className="flex items-center gap-4 text-sm">
          <div>
            <p className="text-muted-foreground">Balance</p>
            <p className="font-semibold">{formatCurrencyCompact(scenario.total_balance)}</p>
          </div>
          <div>
            <p className="text-muted-foreground">Updated</p>
            <p className="font-semibold">{formatDate(scenario.updated_at)}</p>
          </div>
        </div>
      </CardContent>
      <CardFooter className="border-t pt-3 flex gap-2">
        <Link href={`/scenarios/${scenario.id}/overview`} className="flex-1">
          <Button variant="default" size="sm" className="w-full">
            <Play className="mr-1 h-3 w-3" />
            Open
          </Button>
        </Link>
        <Link href={`/scenarios/${scenario.id}/simulate`}>
          <Button variant="outline" size="sm">
            Simulate
          </Button>
        </Link>
      </CardFooter>
    </Card>
  );
}

export default function HomePage() {
  const { data: scenariosList, isLoading } = useScenarios();

  const scenarios = scenariosList ?? [];
  const hasScenarios = scenarios.length > 0;

  const totalBalance = scenarios.reduce((sum, s) => sum + s.total_balance, 0);
  const ranScenarios = scenarios.filter((s) => s.success_rate !== null);
  const avgSuccess = ranScenarios.length
    ? ranScenarios.reduce((sum, s) => sum + (s.success_rate ?? 0), 0) /
      ranScenarios.length
    : null;

  // Sort by updated_at desc for "last activity"
  const recent = [...scenarios]
    .sort(
      (a, b) =>
        new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()
    )
    .slice(0, 6);

  if (isLoading) {
    return (
      <div className="space-y-8">
        <div className="flex items-center justify-between">
          <div className="space-y-2">
            <Skeleton className="h-9 w-40" />
            <Skeleton className="h-4 w-56" />
          </div>
          <Skeleton className="h-9 w-32" />
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <div key={i} className="rounded-lg border p-5 space-y-3">
              <Skeleton className="h-4 w-28" />
              <Skeleton className="h-8 w-20" />
            </div>
          ))}
        </div>
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <div key={i} className="rounded-lg border p-4 space-y-3">
              <Skeleton className="h-5 w-36" />
              <Skeleton className="h-4 w-48" />
              <Skeleton className="h-8 w-full" />
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (!hasScenarios) {
    return (
      <div className="flex flex-col items-center justify-center h-[60vh] gap-6 text-center">
        <div className="rounded-full bg-primary/10 p-6">
          <TrendingUp className="h-12 w-12 text-primary" />
        </div>
        <div>
          <h1 className="text-3xl font-bold">Welcome to RetirePlan</h1>
          <p className="mt-2 text-muted-foreground max-w-md">
            Create your first retirement scenario and run a Monte Carlo simulation
            to see how your plan holds up.
          </p>
        </div>
        <Link href="/scenarios/new">
          <Button size="lg">
            <Plus className="mr-2 h-5 w-5" />
            Create your first scenario
          </Button>
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold">Dashboard</h1>
          <p className="text-muted-foreground">
            Overview of all your retirement scenarios
          </p>
        </div>
        <Link href="/scenarios/new">
          <Button>
            <Plus className="mr-2 h-4 w-4" />
            New Scenario
          </Button>
        </Link>
      </div>

      {/* Summary metrics */}
      <div className="grid gap-4 md:grid-cols-3">
        <MetricCard
          title="Total Scenarios"
          value={String(scenarios.length)}
          icon={Target}
        />
        <MetricCard
          title="Combined Balance"
          value={formatCurrencyCompact(totalBalance)}
          icon={DollarSign}
        />
        <MetricCard
          title="Avg Success Rate"
          value={avgSuccess !== null ? formatPercent(avgSuccess, 0) : "N/A"}
          icon={TrendingUp}
        />
      </div>

      {/* Last activity feed */}
      <div>
        <div className="flex items-center gap-2 mb-4">
          <Clock className="h-4 w-4 text-muted-foreground" />
          <h2 className="text-lg font-semibold">Recent Activity</h2>
        </div>
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {recent.map((scenario: ScenarioSummary) => (
            <ScenarioMiniCard key={scenario.id} scenario={scenario} />
          ))}
        </div>
      </div>

      {scenarios.length > 6 && (
        <div className="text-center">
          <Link href="/scenarios">
            <Button variant="outline">
              View all {scenarios.length} scenarios
            </Button>
          </Link>
        </div>
      )}
    </div>
  );
}
