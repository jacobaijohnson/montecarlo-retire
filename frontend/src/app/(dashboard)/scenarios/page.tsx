"use client";

import { useState } from "react";
import Link from "next/link";
import { toast } from "sonner";
import * as AlertDialog from "@radix-ui/react-alert-dialog";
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
  Loader2,
} from "lucide-react";
import {
  useScenarios,
  useDeleteScenario,
  useCloneScenario,
} from "@/lib/hooks/use-scenarios";
import type { ScenarioSummary } from "@/types";

function ScenarioCard({
  scenario,
  onDelete,
  onClone,
}: {
  scenario: ScenarioSummary;
  onDelete: (id: string, name: string) => void;
  onClone: (id: string, name: string) => void;
}) {
  const [deleteOpen, setDeleteOpen] = useState(false);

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
        <Button
          variant="outline"
          size="sm"
          onClick={() => onClone(scenario.id, scenario.name)}
        >
          <Copy className="h-3 w-3" />
        </Button>

        {/* Delete with AlertDialog confirmation + 5-second undo toast */}
        <AlertDialog.Root open={deleteOpen} onOpenChange={setDeleteOpen}>
          <AlertDialog.Trigger asChild>
            <Button variant="outline" size="sm">
              <Trash2 className="h-3 w-3" />
            </Button>
          </AlertDialog.Trigger>
          <AlertDialog.Portal>
            <AlertDialog.Overlay className="fixed inset-0 z-50 bg-black/50 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0" />
            <AlertDialog.Content className="fixed left-1/2 top-1/2 z-50 w-full max-w-md -translate-x-1/2 -translate-y-1/2 rounded-lg border bg-card p-6 shadow-lg data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95">
              <AlertDialog.Title className="text-lg font-semibold">
                Delete scenario?
              </AlertDialog.Title>
              <AlertDialog.Description className="mt-2 text-sm text-muted-foreground">
                <strong>&ldquo;{scenario.name}&rdquo;</strong> will be deleted.
                You will have 5 seconds to undo after confirming.
              </AlertDialog.Description>
              <div className="mt-6 flex justify-end gap-3">
                <AlertDialog.Cancel asChild>
                  <Button variant="outline">Cancel</Button>
                </AlertDialog.Cancel>
                <AlertDialog.Action asChild>
                  <Button
                    variant="destructive"
                    onClick={() => {
                      setDeleteOpen(false);
                      onDelete(scenario.id, scenario.name);
                    }}
                  >
                    Delete
                  </Button>
                </AlertDialog.Action>
              </div>
            </AlertDialog.Content>
          </AlertDialog.Portal>
        </AlertDialog.Root>
      </CardFooter>
    </Card>
  );
}

export default function ScenariosPage() {
  const { data: scenariosList = [], isLoading } = useScenarios();
  const deleteMutation = useDeleteScenario();
  const cloneMutation = useCloneScenario();

  const handleDelete = (id: string, name: string) => {
    let cancelled = false;
    const timer = setTimeout(() => {
      if (!cancelled) {
        deleteMutation.mutate(id, {
          onError: () =>
            toast.error(`Failed to delete "${name}"`),
        });
      }
    }, 5000);

    toast(`Deleting "${name}"`, {
      duration: 5000,
      action: {
        label: "Undo",
        onClick: () => {
          cancelled = true;
          clearTimeout(timer);
          toast.success("Deletion cancelled");
        },
      },
    });
  };

  const handleClone = (id: string, name: string) => {
    cloneMutation.mutate(
      { id, name: `Copy of ${name}` },
      {
        onSuccess: () => toast.success(`Cloned "${name}"`),
        onError: () => toast.error(`Failed to clone "${name}"`),
      }
    );
  };

  const totalBalance = scenariosList.reduce(
    (sum, s) => sum + s.total_balance,
    0
  );
  const successScenarios = scenariosList.filter(
    (s) => s.success_rate !== null
  );
  const avgSuccess =
    successScenarios.length > 0
      ? successScenarios.reduce((sum, s) => sum + (s.success_rate ?? 0), 0) /
        successScenarios.length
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

      {/* Loading state */}
      {isLoading && (
        <div className="flex items-center justify-center py-12">
          <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
        </div>
      )}

      {/* Empty state */}
      {!isLoading && scenariosList.length === 0 && (
        <div className="flex flex-col items-center justify-center rounded-lg border border-dashed py-16 text-center">
          <Target className="mb-4 h-12 w-12 text-muted-foreground" />
          <h2 className="mb-2 text-xl font-semibold">No scenarios yet</h2>
          <p className="mb-6 max-w-sm text-sm text-muted-foreground">
            Create your first scenario to start modeling your retirement
            projections with Monte Carlo simulations.
          </p>
          <Link href="/scenarios/new">
            <Button>
              <Plus className="mr-2 h-4 w-4" />
              Create your first scenario
            </Button>
          </Link>
        </div>
      )}

      {/* Scenario Grid */}
      {!isLoading && scenariosList.length > 0 && (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {scenariosList.map((scenario) => (
            <ScenarioCard
              key={scenario.id}
              scenario={scenario}
              onDelete={handleDelete}
              onClone={handleClone}
            />
          ))}
        </div>
      )}
    </div>
  );
}
