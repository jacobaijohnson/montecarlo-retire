"use client";

import { useParams, useRouter } from "next/navigation";
import { useScenario, useUpdateScenario } from "@/lib/hooks/use-scenarios";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { ArrowLeft, Save, Loader2 } from "lucide-react";
import { useState, useEffect } from "react";
import type { ScenarioDetail } from "@/types";

function PersonForm({
  title,
  person,
  onChange,
}: {
  title: string;
  person: ScenarioDetail["primary"];
  onChange: (p: ScenarioDetail["primary"]) => void;
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-lg">{title}</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-4 md:grid-cols-2">
        <div className="space-y-2">
          <label className="text-sm font-medium">Name</label>
          <Input
            value={person.name}
            onChange={(e) => onChange({ ...person, name: e.target.value })}
          />
        </div>
        <div className="space-y-2">
          <label className="text-sm font-medium">Birth Date</label>
          <Input
            type="date"
            value={person.birth_date}
            onChange={(e) =>
              onChange({ ...person, birth_date: e.target.value })
            }
          />
        </div>
        <div className="space-y-2">
          <label className="text-sm font-medium">Retirement Age</label>
          <Input
            type="number"
            value={person.retirement_age}
            onChange={(e) =>
              onChange({
                ...person,
                retirement_age: parseInt(e.target.value) || 65,
              })
            }
          />
        </div>
        <div className="space-y-2">
          <label className="text-sm font-medium">Life Expectancy</label>
          <Input
            type="number"
            value={person.life_expectancy}
            onChange={(e) =>
              onChange({
                ...person,
                life_expectancy: parseInt(e.target.value) || 95,
              })
            }
          />
        </div>
        <div className="space-y-2">
          <label className="text-sm font-medium">SS Claiming Age</label>
          <Input
            type="number"
            value={person.ss_claiming_age}
            onChange={(e) =>
              onChange({
                ...person,
                ss_claiming_age: parseInt(e.target.value) || 67,
              })
            }
          />
        </div>
        <div className="space-y-2">
          <label className="text-sm font-medium">State of Residence</label>
          <Input
            value={person.state_of_residence}
            onChange={(e) =>
              onChange({ ...person, state_of_residence: e.target.value })
            }
          />
        </div>
      </CardContent>
    </Card>
  );
}

export default function ScenarioEditPage() {
  const params = useParams();
  const router = useRouter();
  const id = params.id as string;
  const { data: scenario, isLoading } = useScenario(id);
  const updateMutation = useUpdateScenario(id);

  const [formData, setFormData] = useState<Partial<ScenarioDetail> | null>(
    null
  );

  useEffect(() => {
    if (scenario && !formData) {
      setFormData(scenario);
    }
  }, [scenario, formData]);

  if (isLoading || !formData) {
    return (
      <div className="flex h-64 items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" />
      </div>
    );
  }

  const handleSave = async () => {
    if (!formData) return;
    try {
      await updateMutation.mutateAsync(formData);
      router.push("/scenarios");
    } catch {
      // Error handled by mutation
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-4">
          <Button variant="ghost" size="icon" onClick={() => router.back()}>
            <ArrowLeft className="h-4 w-4" />
          </Button>
          <div>
            <h1 className="text-3xl font-bold">Edit Scenario</h1>
            <p className="text-muted-foreground">{formData.name}</p>
          </div>
        </div>
        <Button onClick={handleSave} disabled={updateMutation.isPending}>
          {updateMutation.isPending ? (
            <Loader2 className="mr-2 h-4 w-4 animate-spin" />
          ) : (
            <Save className="mr-2 h-4 w-4" />
          )}
          Save Changes
        </Button>
      </div>

      {/* Basic Info */}
      <Card>
        <CardHeader>
          <CardTitle>Basic Information</CardTitle>
          <CardDescription>
            Name and description for this scenario
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 md:grid-cols-2">
          <div className="space-y-2">
            <label className="text-sm font-medium">Scenario Name</label>
            <Input
              value={formData.name || ""}
              onChange={(e) =>
                setFormData({ ...formData, name: e.target.value })
              }
            />
          </div>
          <div className="space-y-2">
            <label className="text-sm font-medium">Description</label>
            <Input
              value={formData.description || ""}
              onChange={(e) =>
                setFormData({ ...formData, description: e.target.value })
              }
            />
          </div>
        </CardContent>
      </Card>

      {/* Primary Person */}
      {formData.primary && (
        <PersonForm
          title="Primary Person"
          person={formData.primary}
          onChange={(p) => setFormData({ ...formData, primary: p })}
        />
      )}

      {/* Spouse (if exists) */}
      {formData.spouse && (
        <PersonForm
          title="Spouse"
          person={formData.spouse}
          onChange={(p) => setFormData({ ...formData, spouse: p })}
        />
      )}

      {/* Financial Parameters */}
      <Card>
        <CardHeader>
          <CardTitle>Financial Parameters</CardTitle>
          <CardDescription>
            Investment returns, withdrawal strategy, and expenses
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 md:grid-cols-3">
          <div className="space-y-2">
            <label className="text-sm font-medium">Expected Return</label>
            <Input
              type="number"
              step="0.01"
              value={formData.expected_return || 0.07}
              onChange={(e) =>
                setFormData({
                  ...formData,
                  expected_return: parseFloat(e.target.value),
                })
              }
            />
          </div>
          <div className="space-y-2">
            <label className="text-sm font-medium">Return Std Dev</label>
            <Input
              type="number"
              step="0.01"
              value={formData.return_std_dev || 0.15}
              onChange={(e) =>
                setFormData({
                  ...formData,
                  return_std_dev: parseFloat(e.target.value),
                })
              }
            />
          </div>
          <div className="space-y-2">
            <label className="text-sm font-medium">Inflation Rate</label>
            <Input
              type="number"
              step="0.01"
              value={formData.inflation_rate || 0.03}
              onChange={(e) =>
                setFormData({
                  ...formData,
                  inflation_rate: parseFloat(e.target.value),
                })
              }
            />
          </div>
          <div className="space-y-2">
            <label className="text-sm font-medium">Withdrawal Rate</label>
            <Input
              type="number"
              step="0.01"
              value={formData.withdrawal_rate || 0.04}
              onChange={(e) =>
                setFormData({
                  ...formData,
                  withdrawal_rate: parseFloat(e.target.value),
                })
              }
            />
          </div>
          <div className="space-y-2">
            <label className="text-sm font-medium">Annual Expenses</label>
            <Input
              type="number"
              value={formData.annual_expenses || 80000}
              onChange={(e) =>
                setFormData({
                  ...formData,
                  annual_expenses: parseFloat(e.target.value),
                })
              }
            />
          </div>
          <div className="space-y-2">
            <label className="text-sm font-medium">Roth Conversion Limit</label>
            <Input
              type="number"
              value={formData.roth_conversion_limit || 50000}
              onChange={(e) =>
                setFormData({
                  ...formData,
                  roth_conversion_limit: parseFloat(e.target.value),
                })
              }
            />
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
