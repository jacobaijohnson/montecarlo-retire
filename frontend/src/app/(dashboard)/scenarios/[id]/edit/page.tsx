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

// ---------------------------------------------------------------------------
// Helpers — keep inputs controlled while user types intermediate states.
// ---------------------------------------------------------------------------

type RawSetter = React.Dispatch<React.SetStateAction<Record<string, string>>>;

function handleNumber(
  key: string,
  raw: string,
  setRaw: RawSetter,
  setter: (n: number) => void
) {
  setRaw((prev) => ({ ...prev, [key]: raw }));
  if (raw === "" || raw === "-" || raw === ".") return;
  const n = parseFloat(raw);
  if (Number.isFinite(n)) setter(n);
}

function handleAge(
  key: string,
  raw: string,
  setRaw: RawSetter,
  setter: (n: number) => void
) {
  setRaw((prev) => ({ ...prev, [key]: raw }));
  if (raw === "") return;
  const n = parseInt(raw, 10);
  if (Number.isFinite(n) && n > 0) setter(n);
}

// ---------------------------------------------------------------------------
// PersonForm
// ---------------------------------------------------------------------------

function PersonForm({
  prefix,
  title,
  person,
  onChange,
}: {
  prefix: string;
  title: string;
  person: ScenarioDetail["primary"];
  onChange: (p: ScenarioDetail["primary"]) => void;
}) {
  // Raw display strings for integer age fields — prevent NaN from being stored
  // when the user clears a field mid-edit.
  const [rawAges, setRawAges] = useState<Record<string, string>>({
    [`${prefix}_retirement_age`]: String(person.retirement_age),
    [`${prefix}_life_expectancy`]: String(person.life_expectancy),
    [`${prefix}_ss_claiming_age`]: String(person.ss_claiming_age),
  });

  // Sync display strings when the parent passes a new person object (e.g.
  // when the scenario loads for the first time).
  useEffect(() => {
    setRawAges({
      [`${prefix}_retirement_age`]: String(person.retirement_age),
      [`${prefix}_life_expectancy`]: String(person.life_expectancy),
      [`${prefix}_ss_claiming_age`]: String(person.ss_claiming_age),
    });
    // Only re-sync on prefix change — not every parent re-render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prefix]);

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
            value={rawAges[`${prefix}_retirement_age`]}
            onChange={(e) =>
              handleAge(
                `${prefix}_retirement_age`,
                e.target.value,
                setRawAges,
                (n) => onChange({ ...person, retirement_age: n })
              )
            }
          />
        </div>
        <div className="space-y-2">
          <label className="text-sm font-medium">Life Expectancy</label>
          <Input
            type="number"
            value={rawAges[`${prefix}_life_expectancy`]}
            onChange={(e) =>
              handleAge(
                `${prefix}_life_expectancy`,
                e.target.value,
                setRawAges,
                (n) => onChange({ ...person, life_expectancy: n })
              )
            }
          />
        </div>
        <div className="space-y-2">
          <label className="text-sm font-medium">SS Claiming Age</label>
          <Input
            type="number"
            value={rawAges[`${prefix}_ss_claiming_age`]}
            onChange={(e) =>
              handleAge(
                `${prefix}_ss_claiming_age`,
                e.target.value,
                setRawAges,
                (n) => onChange({ ...person, ss_claiming_age: n })
              )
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

// ---------------------------------------------------------------------------
// Page
// ---------------------------------------------------------------------------

export default function ScenarioEditPage() {
  const params = useParams();
  const router = useRouter();
  const id = params.id as string;
  const { data: scenario, isLoading } = useScenario(id);
  const updateMutation = useUpdateScenario(id);

  const [formData, setFormData] = useState<Partial<ScenarioDetail> | null>(
    null
  );

  // Raw display strings for financial-parameter rate/amount inputs.
  const [rawValues, setRawValues] = useState<Record<string, string>>({});

  useEffect(() => {
    if (scenario && !formData) {
      setFormData(scenario);
      setRawValues({
        expected_return: String(scenario.expected_return ?? 0.07),
        return_std_dev: String(scenario.return_std_dev ?? 0.15),
        inflation_rate: String(scenario.inflation_rate ?? 0.03),
        withdrawal_rate: String(scenario.withdrawal_rate ?? 0.04),
        annual_expenses: String(scenario.annual_expenses ?? 80000),
        roth_conversion_limit: String(scenario.roth_conversion_limit ?? 50000),
      });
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
          prefix="primary"
          title="Primary Person"
          person={formData.primary}
          onChange={(p) => setFormData({ ...formData, primary: p })}
        />
      )}

      {/* Spouse (if exists) */}
      {formData.spouse && (
        <PersonForm
          prefix="spouse"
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
              value={rawValues.expected_return ?? ""}
              onChange={(e) =>
                handleNumber(
                  "expected_return",
                  e.target.value,
                  setRawValues,
                  (n) => setFormData({ ...formData, expected_return: n })
                )
              }
            />
          </div>
          <div className="space-y-2">
            <label className="text-sm font-medium">Return Std Dev</label>
            <Input
              type="number"
              step="0.01"
              value={rawValues.return_std_dev ?? ""}
              onChange={(e) =>
                handleNumber(
                  "return_std_dev",
                  e.target.value,
                  setRawValues,
                  (n) => setFormData({ ...formData, return_std_dev: n })
                )
              }
            />
          </div>
          <div className="space-y-2">
            <label className="text-sm font-medium">Inflation Rate</label>
            <Input
              type="number"
              step="0.01"
              value={rawValues.inflation_rate ?? ""}
              onChange={(e) =>
                handleNumber(
                  "inflation_rate",
                  e.target.value,
                  setRawValues,
                  (n) => setFormData({ ...formData, inflation_rate: n })
                )
              }
            />
          </div>
          <div className="space-y-2">
            <label className="text-sm font-medium">Withdrawal Rate</label>
            <Input
              type="number"
              step="0.01"
              value={rawValues.withdrawal_rate ?? ""}
              onChange={(e) =>
                handleNumber(
                  "withdrawal_rate",
                  e.target.value,
                  setRawValues,
                  (n) => setFormData({ ...formData, withdrawal_rate: n })
                )
              }
            />
          </div>
          <div className="space-y-2">
            <label className="text-sm font-medium">Annual Expenses</label>
            <Input
              type="number"
              value={rawValues.annual_expenses ?? ""}
              onChange={(e) =>
                handleNumber(
                  "annual_expenses",
                  e.target.value,
                  setRawValues,
                  (n) => setFormData({ ...formData, annual_expenses: n })
                )
              }
            />
          </div>
          <div className="space-y-2">
            <label className="text-sm font-medium">Roth Conversion Limit</label>
            <Input
              type="number"
              value={rawValues.roth_conversion_limit ?? ""}
              onChange={(e) =>
                handleNumber(
                  "roth_conversion_limit",
                  e.target.value,
                  setRawValues,
                  (n) =>
                    setFormData({ ...formData, roth_conversion_limit: n })
                )
              }
            />
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
