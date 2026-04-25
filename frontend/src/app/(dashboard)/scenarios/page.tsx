"use client";

import { useState } from "react";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { MetricCard } from "@/components/ui/metric-card";
import { formatCurrency, formatCurrencyCompact, formatPercent, formatDate } from "@/lib/utils";
import {
  Plus,
  Play,
  Edit,
  Copy,
  Trash2,
  TrendingUp,
  DollarSign,
  Target,
} from "lucide-react";
import type { ScenarioSummary } from "@/types";

// Demo mock data
const MOCK_SCENARIOS: ScenarioSummary[] = [
  {
    id: "1",
    name: "Conservative Base Case",
    description: "60/40 portfolio, 4% withdrawal, retire at 65",
    created_at: "2026-03-15T10:00:00Z",
    updated_at: "2026-04-05T14:30:00Z",
    total_balance: 1250000,
    success_rate: 0.87,
  },
  {
    id: "2",
    name: "Aggressive Growth",
    description: "80/20 portfolio, 3.5% withdrawal, retire at 62",
    created_at: "2026-03-20T08:00:00Z",
    updated_at: "2026-04-04T09:15:00Z",
    total_balance: 1850000,
    success_rate: 0.72,
  },
  {
    id: "3",
    name: "Early Retirement",
    description: "FIRE strategy, retire at 55, lean expenses",
    created_at: "2026-04-01T12:00:00Z",
    updated_at: "2026-04-06T11:00:00Z",
    total_balance: 2100000,
    success_rate: 0.64,
  },
  {
    id: "4",
    name: "With Spouse - Joint Plan",
    description: "Dual income, joint SS benefits, retire at 67",
    created_at: "2026-04-02T15:00:00Z",
    updated_at: "2026-04-06T08:45:00Z",
    total_balance: 3200000,
    success_rate: 0.93,
  },
  {
    id: "5",
    name: "Roth Conversion Ladder",
    description: "Tax optimization with Roth conversions pre-retirement",
    created_at: "2026-04-03T09:00:00Z",
    updated_at: "2026-04-05T16:20:00Z",
    total_balance: 1750000,
    success_rate: null,
  },
];

function ScenarioCard({ scenario }: { scenario: ScenarioSummary }) {
  const [showConfirmDelete, setShowConfirmDelete] = useState(false);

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
      <CardHeader className="pb-3">
        <div className="flex items-start justify-between">
          <div>
            <CardTitle className="text-lg">{scenario.name}</CardTitle>
            <CardDescription className="mt-1">
              {scenario.description || "No description"}
            </CardDescription>
          </div>
          <div className={`text-2xl font-bold ${successColor}`}>
            {scenario.success_rate !== null
              ? formatPercent(scenario.success_rate, 0)
              : "--"}
          </div>
        </div>
      </CardHeader>
      <CardContent className="pb-3">
        <div className="grid grid-cols-2 gap-4 text-sm">
          <div>
            <p className="text-muted-foreground">Total Balance</p>
          <p className="font-semibold" title={formatCurrency(scenario.total_balance)}>
              {formatCurrencyCompact(scenario.total_balance)}
            </p>
          </div>
          <div>
            <p className="text-muted-foreground">Last Updated</p>
            <p className="font-semibold">{formatDate(scenario.updated_at)}</p>
          </div>
        </div>
      </CardContent>
      <CardFooter className="flex gap-2 border-t pt-4">
        <Link href={`/scenarios/${scenario.id}/simulate`} className="flex-1">
          <Button variant="default" size="sm" className="w-full">
            <Play className="mr-1 h-3 w-3" />
            Simulate
          </Button>
        </Link>
        <Link href={`/scenarios/${scenario.id}/edit`}>
          <Button variant="outline" size="sm">
            <Edit className="h-3 w-3" />
          </Button>
        </Link>
        <Button variant="outline" size="sm">
          <Copy className="h-3 w-3" />
        </Button>
        {showConfirmDelete ? (
          <Button
            variant="destructive"
            size="sm"
            onClick={() => setShowConfirmDelete(false)}
          >
            Confirm
          </Button>
        ) : (
          <Button
            variant="outline"
            size="sm"
            onClick={() => setShowConfirmDelete(true)}
          >
            <Trash2 className="h-3 w-3" />
          </Button>
        )}
      </CardFooter>
    </Card>
  );
}

export default function ScenariosPage() {
  const scenariosList = MOCK_SCENARIOS;

  const totalBalance = scenariosList.reduce(
    (sum, s) => sum + s.total_balance,
    0
  );
  const avgSuccess =
    scenariosList.filter((s) => s.success_rate !== null).length
      ? scenariosList
          .filter((s) => s.success_rate !== null)
          .reduce((sum, s) => sum + (s.success_rate ?? 0), 0) /
        scenariosList.filter((s) => s.success_rate !== null).length
      : null;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold">Retirement Scenarios</h1>
          <p className="text-muted-foreground">
            Manage and compare your retirement plans
          </p>
        </div>
        <Link href="/scenarios/new">
          <Button>
            <Plus className="mr-2 h-4 w-4" />
            New Scenario
          </Button>
        </Link>
      </div>

      {/* Summary Metrics */}
      <div className="grid gap-4 md:grid-cols-3">
        <MetricCard
          title="Total Scenarios"
          value={String(scenariosList.length)}
          icon={Target}
        />
        <MetricCard
          title="Combined Balance"
          value={formatCurrencyCompact(totalBalance)}
          icon={DollarSign}
        />
        <MetricCard
          title="Average Success Rate"
          value={avgSuccess !== null ? formatPercent(avgSuccess, 0) : "N/A"}
          icon={TrendingUp}
        />
      </div>

      {/* Scenario Grid */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {scenariosList.map((scenario) => (
          <ScenarioCard key={scenario.id} scenario={scenario} />
        ))}
      </div>
    </div>
  );
}
