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
import { Save, Loader2, AlertTriangle } from "lucide-react";
import { useState, useEffect } from "react";
import { cn } from "@/lib/utils";
import { useUnsavedChangesWarning } from "@/lib/hooks/useUnsavedChangesWarning";
import type { ScenarioDetail } from "@/types";

type Tab = "people" | "money" | "assumptions";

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
        <CardTitle className="text-base">{title}</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-4 md:grid-cols-2">
        <div className="space-y-1.5">
          <label className="text-sm font-medium">Name</label>
          <Input
            value={person.name}
            onChange={(e) => onChange({ ...person, name: e.target.value })}
          />
        </div>
        <div className="space-y-1.5">
          <label className="text-sm font-medium">Birth Date</label>
          <Input
            type="date"
            value={person.birth_date}
            onChange={(e) =>
              onChange({ ...person, birth_date: e.target.value })
            }
          />
        </div>
        <div className="space-y-1.5">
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
        <div className="space-y-1.5">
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
        <div className="space-y-1.5">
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
        <div className="space-y-1.5">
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

export default function ScenarioInputsPage() {
  const params = useParams();
  const router = useRouter();
  const id = params.id as string;
  const { data: scenario, isLoading } = useScenario(id);
  const updateMutation = useUpdateScenario(id);

  const [formData, setFormData] = useState<Partial<ScenarioDetail> | null>(
    null
  );
  const [isDirty, setIsDirty] = useState(false);
  const [activeTab, setActiveTab] = useState<Tab>("people");

  useUnsavedChangesWarning(isDirty);

  useEffect(() => {
    if (scenario && !formData) {
      setFormData(scenario);
    }
  }, [scenario, formData]);

  const handleChange = (update: Partial<ScenarioDetail>) => {
    setFormData((prev) => prev && { ...prev, ...update });
    setIsDirty(true);
  };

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
      setIsDirty(false);
    } catch {
      // Error handled by mutation
    }
  };

  const TABS: { id: Tab; label: string }[] = [
    { id: "people", label: "People" },
    { id: "money", label: "Money (Accounts)" },
    { id: "assumptions", label: "Assumptions" },
  ];

  return (
    <div className="space-y-5">
      {/* Header row */}
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">Inputs</h1>
          <p className="text-muted-foreground text-sm">{formData.name}</p>
        </div>
        <div className="flex items-center gap-3">
          {isDirty && (
            <div className="flex items-center gap-1.5 text-sm text-yellow-600">
              <AlertTriangle className="h-4 w-4" />
              <span>Unsaved — re-run simulation after saving</span>
            </div>
          )}
          <Button
            onClick={handleSave}
            disabled={updateMutation.isPending || !isDirty}
          >
            {updateMutation.isPending ? (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            ) : (
              <Save className="mr-2 h-4 w-4" />
            )}
            Save Changes
          </Button>
        </div>
      </div>

      {/* Sub-tabs */}
      <div className="flex gap-0 border-b">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={cn(
              "px-4 py-2 text-sm font-medium border-b-2 transition-colors",
              activeTab === tab.id
                ? "border-primary text-primary"
                : "border-transparent text-muted-foreground hover:text-foreground hover:border-border"
            )}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* People tab */}
      {activeTab === "people" && (
        <div className="space-y-4">
          {/* Scenario name / description */}
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Scenario Info</CardTitle>
              <CardDescription>Name and description</CardDescription>
            </CardHeader>
            <CardContent className="grid gap-4 md:grid-cols-2">
              <div className="space-y-1.5">
                <label className="text-sm font-medium">Scenario Name</label>
                <Input
                  value={formData.name || ""}
                  onChange={(e) => handleChange({ name: e.target.value })}
                />
              </div>
              <div className="space-y-1.5">
                <label className="text-sm font-medium">Description</label>
                <Input
                  value={formData.description || ""}
                  onChange={(e) =>
                    handleChange({ description: e.target.value })
                  }
                />
              </div>
            </CardContent>
          </Card>

          {formData.primary && (
            <PersonForm
              title="Primary Person"
              person={formData.primary}
              onChange={(p) => handleChange({ primary: p })}
            />
          )}
          {formData.spouse && (
            <PersonForm
              title="Spouse"
              person={formData.spouse}
              onChange={(p) => handleChange({ spouse: p })}
            />
          )}
        </div>
      )}

      {/* Money tab */}
      {activeTab === "money" && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Accounts</CardTitle>
            <CardDescription>
              Account balances and contributions
            </CardDescription>
          </CardHeader>
          <CardContent>
            {formData.accounts && formData.accounts.length > 0 ? (
              <div className="space-y-3">
                {formData.accounts.map((acct, i) => (
                  <div
                    key={i}
                    className="grid gap-3 rounded-lg border p-4 md:grid-cols-3"
                  >
                    <div className="space-y-1.5">
                      <label className="text-sm font-medium">Name</label>
                      <Input
                        value={acct.name}
                        onChange={(e) => {
                          const updated = [...(formData.accounts ?? [])];
                          updated[i] = { ...acct, name: e.target.value };
                          handleChange({ accounts: updated });
                        }}
                      />
                    </div>
                    <div className="space-y-1.5">
                      <label className="text-sm font-medium">Balance</label>
                      <Input
                        type="number"
                        value={acct.balance}
                        onChange={(e) => {
                          const updated = [...(formData.accounts ?? [])];
                          updated[i] = {
                            ...acct,
                            balance: parseFloat(e.target.value) || 0,
                          };
                          handleChange({ accounts: updated });
                        }}
                      />
                    </div>
                    <div className="space-y-1.5">
                      <label className="text-sm font-medium">
                        Annual Contribution
                      </label>
                      <Input
                        type="number"
                        value={acct.annual_contribution}
                        onChange={(e) => {
                          const updated = [...(formData.accounts ?? [])];
                          updated[i] = {
                            ...acct,
                            annual_contribution:
                              parseFloat(e.target.value) || 0,
                          };
                          handleChange({ accounts: updated });
                        }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">
                No accounts configured yet.
              </p>
            )}
          </CardContent>
        </Card>
      )}

      {/* Assumptions tab */}
      {activeTab === "assumptions" && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">
              Financial Assumptions
            </CardTitle>
            <CardDescription>
              Return rates, inflation, and withdrawal strategy
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-4 md:grid-cols-3">
            <div className="space-y-1.5">
              <label className="text-sm font-medium">Expected Return</label>
              <Input
                type="number"
                step="0.01"
                value={formData.expected_return ?? 0.07}
                onChange={(e) =>
                  handleChange({
                    expected_return: parseFloat(e.target.value),
                  })
                }
              />
            </div>
            <div className="space-y-1.5">
              <label className="text-sm font-medium">Return Std Dev</label>
              <Input
                type="number"
                step="0.01"
                value={formData.return_std_dev ?? 0.15}
                onChange={(e) =>
                  handleChange({
                    return_std_dev: parseFloat(e.target.value),
                  })
                }
              />
            </div>
            <div className="space-y-1.5">
              <label className="text-sm font-medium">Inflation Rate</label>
              <Input
                type="number"
                step="0.01"
                value={formData.inflation_rate ?? 0.03}
                onChange={(e) =>
                  handleChange({
                    inflation_rate: parseFloat(e.target.value),
                  })
                }
              />
            </div>
            <div className="space-y-1.5">
              <label className="text-sm font-medium">Withdrawal Rate</label>
              <Input
                type="number"
                step="0.01"
                value={formData.withdrawal_rate ?? 0.04}
                onChange={(e) =>
                  handleChange({
                    withdrawal_rate: parseFloat(e.target.value),
                  })
                }
              />
            </div>
            <div className="space-y-1.5">
              <label className="text-sm font-medium">Annual Expenses</label>
              <Input
                type="number"
                value={formData.annual_expenses ?? 80000}
                onChange={(e) =>
                  handleChange({
                    annual_expenses: parseFloat(e.target.value),
                  })
                }
              />
            </div>
            <div className="space-y-1.5">
              <label className="text-sm font-medium">
                Roth Conversion Limit
              </label>
              <Input
                type="number"
                value={formData.roth_conversion_limit ?? 50000}
                onChange={(e) =>
                  handleChange({
                    roth_conversion_limit: parseFloat(e.target.value),
                  })
                }
              />
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
