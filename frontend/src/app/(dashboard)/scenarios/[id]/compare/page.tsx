"use client";

import { useParams } from "next/navigation";
import { useState } from "react";
import { useScenario } from "@/lib/hooks/use-scenarios";
import { useScenarios } from "@/lib/hooks/use-scenarios";
import { comparisons } from "@/lib/api/endpoints";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { formatCurrency, formatPercent } from "@/lib/utils";
import { GitCompare, Loader2, BarChart3 } from "lucide-react";
import type { SimulationResult } from "@/types";

export default function ScenarioComparePage() {
  const params = useParams();
  const id = params.id as string;
  const { data: scenario } = useScenario(id);
  const { data: scenariosList } = useScenarios();
  // Always include the current scenario; user selects additional ones
  const [extraIds, setExtraIds] = useState<string[]>([]);
  const [results, setResults] = useState<SimulationResult[] | null>(null);
  const [loading, setLoading] = useState(false);

  const toggleExtra = (sid: string) => {
    setExtraIds((prev) =>
      prev.includes(sid) ? prev.filter((i) => i !== sid) : [...prev, sid]
    );
  };

  const selectedIds = [id, ...extraIds.filter((i) => i !== id)];

  const handleCompare = async () => {
    if (selectedIds.length < 2) return;
    setLoading(true);
    try {
      const { data } = await comparisons.batchRun({
        scenario_ids: selectedIds,
        num_simulations: 5000,
      });
      setResults(data.results || []);
    } catch {
      // Handle error
    }
    setLoading(false);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Compare</h1>
        <p className="text-muted-foreground text-sm">
          Compare <span className="font-medium">{scenario?.name ?? "this plan"}</span> against
          other scenarios
        </p>
      </div>

      {/* Scenario selection */}
      <Card>
        <CardHeader>
          <CardTitle>Select Additional Scenarios</CardTitle>
          <CardDescription>
            This scenario is always included. Add more to compare.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid gap-2 md:grid-cols-2 lg:grid-cols-3">
            {scenariosList
              ?.filter((s) => s.id !== id)
              .map((s) => (
                <button
                  key={s.id}
                  onClick={() => toggleExtra(s.id)}
                  className={`rounded-lg border p-3 text-left transition-colors ${
                    extraIds.includes(s.id)
                      ? "border-primary bg-primary/10"
                      : "border-border hover:border-primary/50"
                  }`}
                >
                  <p className="font-medium">{s.name}</p>
                  <p className="text-sm text-muted-foreground">
                    {formatCurrency(s.total_balance)}
                    {s.success_rate !== null &&
                      ` | ${formatPercent(s.success_rate, 0)}`}
                  </p>
                </button>
              ))}
          </div>
          <Button
            onClick={handleCompare}
            disabled={extraIds.length < 1 || loading}
            className="mt-4"
          >
            {loading ? (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            ) : (
              <GitCompare className="mr-2 h-4 w-4" />
            )}
            Compare ({selectedIds.length} selected)
          </Button>
        </CardContent>
      </Card>

      {/* Results */}
      {results && results.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Comparison Results</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b">
                    <th className="pb-3 text-left font-medium">Metric</th>
                    {results.map((r, i) => (
                      <th key={i} className="pb-3 text-right font-medium">
                        {scenariosList?.find((s) => s.id === r.scenario_id)
                          ?.name || `Scenario ${i + 1}`}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y">
                  <tr>
                    <td className="py-3">Success Rate</td>
                    {results.map((r, i) => (
                      <td key={i} className="py-3 text-right font-semibold">
                        {formatPercent(r.success_rate, 1)}
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="py-3">Median Final Balance</td>
                    {results.map((r, i) => (
                      <td key={i} className="py-3 text-right">
                        {formatCurrency(r.median_final_balance)}
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="py-3">5th Percentile</td>
                    {results.map((r, i) => (
                      <td key={i} className="py-3 text-right">
                        {formatCurrency(r.percentile_5)}
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="py-3">95th Percentile</td>
                    {results.map((r, i) => (
                      <td key={i} className="py-3 text-right">
                        {formatCurrency(r.percentile_95)}
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="py-3">Median Failure Year</td>
                    {results.map((r, i) => (
                      <td key={i} className="py-3 text-right">
                        {r.median_failure_year
                          ? `Year ${r.median_failure_year}`
                          : "Never"}
                      </td>
                    ))}
                  </tr>
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      {!results && (
        <Card className="flex flex-col items-center justify-center p-12 text-center">
          <BarChart3 className="mb-4 h-12 w-12 text-muted-foreground" />
          <CardTitle className="mb-2">No comparison yet</CardTitle>
          <CardDescription>
            Select at least one additional scenario above and click Compare.
          </CardDescription>
        </Card>
      )}
    </div>
  );
}
