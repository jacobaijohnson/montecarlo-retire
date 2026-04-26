"use client";

import { useParams } from "next/navigation";
import { useScenario } from "@/lib/hooks/use-scenarios";
import { useLatestSimulation } from "@/lib/hooks/use-simulations";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardTitle,
  CardDescription,
} from "@/components/ui/card";
import { formatCurrency, formatPercent } from "@/lib/utils";
import { Printer, FileText, Play } from "lucide-react";

export default function ScenarioReportPage() {
  const params = useParams();
  const id = params.id as string;
  const { data: scenario } = useScenario(id);
  const { data: result } = useLatestSimulation(id);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">Retirement Report</h1>
          <p className="text-muted-foreground text-sm">
            {scenario?.name ?? "Loading..."}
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

      {result ? (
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

          <div className="rounded-lg border border-yellow-500/30 bg-yellow-500/5 p-4 text-xs text-muted-foreground">
            <p className="mb-2 font-semibold">Important Disclaimer</p>
            <p>
              This report is for educational and informational purposes only and
              does not constitute financial, investment, tax, or legal advice.
              The projections shown are based on Monte Carlo simulations using
              historical data and assumptions that may not reflect future market
              conditions. Past performance does not guarantee future results.
              Consult a qualified financial advisor before making retirement
              planning decisions.
            </p>
          </div>
        </div>
      ) : (
      <Card className="flex flex-col items-center justify-center p-12 text-center">
          <FileText className="mb-4 h-12 w-12 text-muted-foreground" />
          <CardTitle className="mb-2">No simulation results yet</CardTitle>
          <CardDescription className="mb-6">
            Run a simulation first to generate your retirement report.
          </CardDescription>
          <Button onClick={() => (window.location.href = `/scenarios/${id}/simulate`)}>
            <Play className="mr-2 h-4 w-4" />
            Run Simulation
          </Button>
        </Card>
      )}
    </div>
  );
}
