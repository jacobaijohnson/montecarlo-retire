"use client";

import { useParams, useRouter } from "next/navigation";
import { useScenario, useUpdateScenario } from "@/lib/hooks/use-scenarios";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { MoneyInput } from "@/components/ui/inputs/MoneyInput";
import { PercentInput } from "@/components/ui/inputs/PercentInput";
import { AgeInput } from "@/components/ui/inputs/AgeInput";
import { DateInput } from "@/components/ui/inputs/DateInput";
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
  const birthDate = person.birth_date ? new Date(person.birth_date) : undefined;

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
        <DateInput
          label="Birth Date"
          value={birthDate}
          onChange={(d) =>
            onChange({
              ...person,
              birth_date: d
                ? d.toISOString().split("T")[0]
                : person.birth_date,
            })
          }
          minYear={1900}
          maxYear={new Date().getFullYear() - 18}
        />
        <AgeInput
          label="Retirement Age"
          value={person.retirement_age}
          onChange={(v) => onChange({ ...person, retirement_age: v ?? 65 })}
          min={50}
          max={80}
          marks={[55, 60, 62, 65, 67, 70]}
        />
        <AgeInput
          label="Life Expectancy"
          value={person.life_expectancy}
          onChange={(v) => onChange({ ...person, life_expectancy: v ?? 95 })}
          min={65}
          max={105}
          marks={[75, 85, 90, 95, 100]}
        />
        <AgeInput
          label="SS Claiming Age"
          value={person.ss_claiming_age}
          onChange={(v) => onChange({ ...person, ss_claiming_age: v ?? 67 })}
          min={62}
          max={70}
          marks={[62, 65, 67, 70]}
        />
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
          <PercentInput
            label="Expected Return"
            value={formData.expected_return ?? 0.07}
            onChange={(v) =>
              setFormData({ ...formData, expected_return: v ?? 0.07 })
            }
            min={0}
            max={0.30}
            step={0.001}
            displayDecimals={1}
            showSlider
          />
          <PercentInput
            label="Return Std Dev"
            value={formData.return_std_dev ?? 0.15}
            onChange={(v) =>
              setFormData({ ...formData, return_std_dev: v ?? 0.15 })
            }
            min={0}
            max={0.40}
            step={0.001}
            displayDecimals={1}
            showSlider
          />
          <PercentInput
            label="Inflation Rate"
            value={formData.inflation_rate ?? 0.03}
            onChange={(v) =>
              setFormData({ ...formData, inflation_rate: v ?? 0.03 })
            }
            min={0}
            max={0.10}
            step={0.001}
            displayDecimals={1}
            showSlider
          />
          <PercentInput
            label="Withdrawal Rate"
            value={formData.withdrawal_rate ?? 0.04}
            onChange={(v) =>
              setFormData({ ...formData, withdrawal_rate: v ?? 0.04 })
            }
            min={0}
            max={0.20}
            step={0.001}
            displayDecimals={1}
            showSlider
          />
          <MoneyInput
            label="Annual Expenses"
            value={formData.annual_expenses ?? 80000}
            onChange={(v) =>
              setFormData({ ...formData, annual_expenses: v ?? 80000 })
            }
            min={0}
          />
          <MoneyInput
            label="Roth Conversion Limit"
            value={formData.roth_conversion_limit ?? 50000}
            onChange={(v) =>
              setFormData({ ...formData, roth_conversion_limit: v ?? 50000 })
            }
            min={0}
          />
        </CardContent>
      </Card>
    </div>
  );
}
