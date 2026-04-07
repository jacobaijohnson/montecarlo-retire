"use client";

import { useState } from "react";
import { useScenarios } from "@/lib/hooks/use-scenarios";
import {
  useSensitivityAnalysis,
  useTaxOptimization,
  useWhatIfScenarios,
} from "@/lib/hooks/use-simulations";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { BarChart3, TrendingUp, DollarSign, Sliders } from "lucide-react";

function SensitivityPanel({ scenarioId }: { scenarioId: string }) {
  const { data, isLoading } = useSensitivityAnalysis(scenarioId);

  if (isLoading) {
    return (
      <div className="flex h-32 items-center justify-center">
        <div className="h-6 w-6 animate-spin rounded-full border-4 border-primary border-t-transparent" />
      </div>
    );
  }

  if (!data) {
    return <p className="text-muted-foreground">No sensitivity data available.</p>;
  }

  return (
    <pre className="max-h-64 overflow-auto rounded-lg bg-muted p-4 text-xs">
      {JSON.stringify(data, null, 2)}
    </pre>
  );
}

function TaxPanel({ scenarioId }: { scenarioId: string }) {
  const { data, isLoading } = useTaxOptimization(scenarioId);

  if (isLoading) {
    return (
      <div className="flex h-32 items-center justify-center">
        <div className="h-6 w-6 animate-spin rounded-full border-4 border-primary border-t-transparent" />
      </div>
    );
  }

  if (!data) {
    return <p className="text-muted-foreground">No tax optimization data available.</p>;
  }

  return (
    <pre className="max-h-64 overflow-auto rounded-lg bg-muted p-4 text-xs">
      {JSON.stringify(data, null, 2)}
    </pre>
  );
}

function WhatIfPanel({ scenarioId }: { scenarioId: string }) {
  const { data, isLoading } = useWhatIfScenarios(scenarioId);

  if (isLoading) {
    return (
      <div className="flex h-32 items-center justify-center">
        <div className="h-6 w-6 animate-spin rounded-full border-4 border-primary border-t-transparent" />
      </div>
    );
  }

  if (!data) {
    return <p className="text-muted-foreground">No what-if data available.</p>;
  }

  return (
    <pre className="max-h-64 overflow-auto rounded-lg bg-muted p-4 text-xs">
      {JSON.stringify(data, null, 2)}
    </pre>
  );
}

export default function AnalyticsPage() {
  const { data: scenariosList } = useScenarios();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<
    "sensitivity" | "tax" | "whatif"
  >("sensitivity");

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold">Advanced Analytics</h1>
        <p className="text-muted-foreground">
          Deep analysis of your retirement scenarios
        </p>
      </div>

      {/* Scenario Selector */}
      <Card>
        <CardHeader>
          <CardTitle>Select Scenario</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="flex flex-wrap gap-2">
            {scenariosList?.map((s) => (
              <button
                key={s.id}
                onClick={() => setSelectedId(s.id)}
                className={`rounded-full border px-3 py-1 text-sm transition-colors ${
                  selectedId === s.id
                    ? "border-primary bg-primary/10 text-primary"
                    : "border-border hover:border-primary/50"
                }`}
              >
                {s.name}
              </button>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Tab Navigation */}
      <div className="flex gap-2 border-b pb-2">
        {[
          { id: "sensitivity" as const, label: "Sensitivity Analysis", icon: Sliders },
          { id: "tax" as const, label: "Tax Optimization", icon: DollarSign },
          { id: "whatif" as const, label: "What-If Scenarios", icon: TrendingUp },
        ].map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`flex items-center gap-2 rounded-t-lg px-4 py-2 text-sm font-medium transition-colors ${
              activeTab === tab.id
                ? "border-b-2 border-primary text-primary"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            <tab.icon className="h-4 w-4" />
            {tab.label}
          </button>
        ))}
      </div>

      {/* Tab Content */}
      {selectedId ? (
        <Card>
          <CardHeader>
            <CardTitle>
              {activeTab === "sensitivity" && "Sensitivity Analysis"}
              {activeTab === "tax" && "Tax Optimization"}
              {activeTab === "whatif" && "What-If Scenarios"}
            </CardTitle>
            <CardDescription>
              {activeTab === "sensitivity" &&
                "How changes in key parameters affect your success rate"}
              {activeTab === "tax" &&
                "Roth conversion and tax-efficient withdrawal strategies"}
              {activeTab === "whatif" &&
                "Compare alternative retirement strategies"}
            </CardDescription>
          </CardHeader>
          <CardContent>
            {activeTab === "sensitivity" && (
              <SensitivityPanel scenarioId={selectedId} />
            )}
            {activeTab === "tax" && <TaxPanel scenarioId={selectedId} />}
            {activeTab === "whatif" && (
              <WhatIfPanel scenarioId={selectedId} />
            )}
          </CardContent>
        </Card>
      ) : (
        <Card className="flex flex-col items-center justify-center p-12 text-center">
          <BarChart3 className="mb-4 h-12 w-12 text-muted-foreground" />
          <CardTitle className="mb-2">Select a scenario</CardTitle>
          <CardDescription>
            Choose a scenario above to view advanced analytics.
          </CardDescription>
        </Card>
      )}
    </div>
  );
}
