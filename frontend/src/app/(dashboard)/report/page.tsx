"use client";

import { useState } from "react";
import { useScenarios } from "@/lib/hooks/use-scenarios";
import { useLatestSimulation } from "@/lib/hooks/use-simulations";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { formatCurrency, formatPercent } from "@/lib/utils";
import { Printer, FileText } from "lucide-react";

function ReportContent({ scenarioId }: { scenarioId: string }) {
  const { data: result } = useLatestSimulation(scenarioId);

  if (!result) {
    return (
      <p className="text-muted-foreground">
        No simulation results available. Run a simulation first.
      </p>
    );
  }

  return (
    <div className="space-y-6 print:text-black">
      <div className="rounded-lg border p-6">
        <h3 className="mb-4 text-xl font-bold">Simulation Results Summary</h3>
        <div className="grid gap-4 md:grid-cols-3">
          <div>
            <p className="text-sm text-muted-foreground">Success Rate</p>
            <p className="text-2xl font-bold">
              {formatPercent(result.success_rate, 1)}
            </p>
          </div>
          <div>
            <p className="text-sm text-muted-foreground">
              Median Final Balance
            </p>
            <p className="text-2xl font-bold">
              {formatCurrency(result.median_final_balance)}
            </p>
          </div>
          <div>
            <p className="text-sm text-muted-foreground">
              Mean Final Balance
            </p>
            <p className="text-2xl font-bold">
              {formatCurrency(result.mean_final_balance)}
            </p>
          </div>
        </div>
      </div>

      <div className="rounded-lg border p-6">
        <h3 className="mb-4 text-xl font-bold">Distribution Analysis</h3>
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b">
              <th className="pb-2 text-left">Percentile</th>
              <th className="pb-2 text-right">Final Balance</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            <tr>
              <td className="py-2">5th (Worst Case)</td>
              <td className="py-2 text-right">
                {formatCurrency(result.percentile_5)}
              </td>
            </tr>
            <tr>
              <td className="py-2">25th</td>
              <td className="py-2 text-right">
                {formatCurrency(result.percentile_25)}
              </td>
            </tr>
            <tr>
              <td className="py-2">50th (Median)</td>
              <td className="py-2 text-right font-semibold">
                {formatCurrency(result.median_final_balance)}
              </td>
            </tr>
            <tr>
              <td className="py-2">75th</td>
              <td className="py-2 text-right">
                {formatCurrency(result.percentile_75)}
              </td>
            </tr>
            <tr>
              <td className="py-2">95th (Best Case)</td>
              <td className="py-2 text-right">
                {formatCurrency(result.percentile_95)}
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      {/* Disclaimer */}
      <div className="rounded-lg border border-yellow-500/30 bg-yellow-500/5 p-4 text-xs text-muted-foreground">
        <p className="mb-2 font-semibold">Important Disclaimer</p>
        <p>
          This report is for educational and informational purposes only and
          does not constitute financial, investment, tax, or legal advice. The
          projections shown are based on Monte Carlo simulations using
          historical data and assumptions that may not reflect future market
          conditions. Past performance does not guarantee future results. Consult
          a qualified financial advisor before making retirement planning
          decisions.
        </p>
      </div>
    </div>
  );
}

export default function ReportPage() {
  const { data: scenariosList } = useScenarios();
  const [selectedId, setSelectedId] = useState<string | null>(null);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold">Retirement Report</h1>
          <p className="text-muted-foreground">
            Generate a printable retirement planning report
          </p>
        </div>
        <Button
          variant="outline"
          onClick={() => window.print()}
          className="print:hidden"
        >
          <Printer className="mr-2 h-4 w-4" />
          Print Report
        </Button>
      </div>

      {/* Scenario Selector */}
      <Card className="print:hidden">
        <CardHeader>
          <CardTitle>Select Scenario</CardTitle>
          <CardDescription>
            Choose a scenario to generate the report
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid gap-2 md:grid-cols-3">
            {scenariosList?.map((s) => (
              <button
                key={s.id}
                onClick={() => setSelectedId(s.id)}
                className={`rounded-lg border p-3 text-left transition-colors ${
                  selectedId === s.id
                    ? "border-primary bg-primary/10"
                    : "border-border hover:border-primary/50"
                }`}
              >
                <p className="font-medium">{s.name}</p>
                <p className="text-sm text-muted-foreground">
                  {formatCurrency(s.total_balance)}
                </p>
              </button>
            ))}
          </div>
        </CardContent>
      </Card>

      {selectedId ? (
        <ReportContent scenarioId={selectedId} />
      ) : (
        <Card className="flex flex-col items-center justify-center p-12 text-center">
          <FileText className="mb-4 h-12 w-12 text-muted-foreground" />
          <CardTitle className="mb-2">Select a scenario</CardTitle>
          <CardDescription>
            Choose a scenario above to generate your retirement report.
          </CardDescription>
        </Card>
      )}
    </div>
  );
}
