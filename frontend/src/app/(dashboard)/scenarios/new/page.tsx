"use client";

import { useState, useEffect, useRef, useCallback } from "react";
import { useRouter } from "next/navigation";
import { useCreateScenario } from "@/lib/hooks/use-scenarios";
import { useUnsavedChangesWarning } from "@/lib/hooks/useUnsavedChangesWarning";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { ArrowLeft, ArrowRight, Save, Loader2, RotateCcw, FileText } from "lucide-react";
import type { ScenarioCreate, Person, Account } from "@/types";

const STEPS = [
  "Basic Info",
  "Primary Person",
  "Spouse (Optional)",
  "Accounts",
  "Financial Parameters",
  "Review",
];

const DRAFT_KEY = "draft:scenario:new";
const DRAFT_TTL_MS = 7 * 24 * 60 * 60 * 1000; // 7 days

const DEFAULT_PERSON: Person = {
  name: "",
  birth_date: "1970-01-01",
  retirement_age: 65,
  life_expectancy: 95,
  ss_claiming_age: 67,
  state_of_residence: "CA",
};

const DEFAULT_ACCOUNT: Account = {
  name: "",
  account_type: "traditional_401k",
  owner: "primary",
  balance: 0,
  cost_basis: 0,
  annual_contribution: 0,
  employer_match_percent: 0,
  employer_match_limit: 0,
  expense_ratio: 0.001,
};

const INITIAL_FORM: ScenarioCreate = {
  name: "",
  description: "",
  primary: { ...DEFAULT_PERSON },
  spouse: null,
  accounts: [],
  return_model: "monte_carlo",
  expected_return: 0.07,
  return_std_dev: 0.15,
  inflation_rate: 0.03,
  withdrawal_strategy: "fixed_percentage",
  withdrawal_rate: 0.04,
  annual_expenses: 80000,
  filing_status: "married_filing_jointly",
  include_state_tax: true,
  roth_conversion_strategy: true,
  roth_conversion_limit: 50000,
};

interface DraftPayload {
  formData: ScenarioCreate;
  includeSpouse: boolean;
  step: number;
  savedAt: number;
}

function getRelativeTime(ms: number): string {
  const diff = Date.now() - ms;
  const mins = Math.round(diff / 60_000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins} minute${mins === 1 ? "" : "s"} ago`;
  const hrs = Math.round(mins / 60);
  if (hrs < 24) return `${hrs} hour${hrs === 1 ? "" : "s"} ago`;
  const days = Math.round(hrs / 24);
  return `${days} day${days === 1 ? "" : "s"} ago`;
}

function loadDraft(): DraftPayload | null {
  try {
    const raw = localStorage.getItem(DRAFT_KEY);
    if (!raw) return null;
    const payload: DraftPayload = JSON.parse(raw);
    if (Date.now() - payload.savedAt > DRAFT_TTL_MS) {
      localStorage.removeItem(DRAFT_KEY);
      return null;
    }
    return payload;
  } catch {
    return null;
  }
}

function saveDraft(payload: DraftPayload) {
  try {
    localStorage.setItem(DRAFT_KEY, JSON.stringify(payload));
  } catch {
    // Storage unavailable — ignore
  }
}

function clearDraft() {
  try {
    localStorage.removeItem(DRAFT_KEY);
  } catch {
    // ignore
  }
}

export default function NewScenarioPage() {
  const router = useRouter();
  const createMutation = useCreateScenario();
  const [step, setStep] = useState(0);
  const [includeSpouse, setIncludeSpouse] = useState(false);
  const [formData, setFormData] = useState<ScenarioCreate>(INITIAL_FORM);
  const [newAccount, setNewAccount] = useState<Account>({ ...DEFAULT_ACCOUNT });

  // Draft resume banner state
  const [pendingDraft, setPendingDraft] = useState<DraftPayload | null>(null);
  const [bannerDismissed, setBannerDismissed] = useState(false);

  // Track whether form is "dirty" (differs from initial blank state)
  const isDirty = formData.name !== "" || formData.description !== "";
  useUnsavedChangesWarning(isDirty);

  // Check for stored draft on mount
  useEffect(() => {
    const draft = loadDraft();
    if (draft) {
      setPendingDraft(draft);
    }
  }, []);

  const resumeDraft = () => {
    if (!pendingDraft) return;
    setFormData(pendingDraft.formData);
    setIncludeSpouse(pendingDraft.includeSpouse);
    setStep(pendingDraft.step);
    setPendingDraft(null);
    setBannerDismissed(true);
  };

  const discardDraft = () => {
    clearDraft();
    setPendingDraft(null);
    setBannerDismissed(true);
  };

  // Debounced autosave
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const persistDraft = useCallback(
    (data: ScenarioCreate, spouse: boolean, currentStep: number) => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
      debounceRef.current = setTimeout(() => {
        saveDraft({ formData: data, includeSpouse: spouse, step: currentStep, savedAt: Date.now() });
      }, 500);
    },
    []
  );

  // Save on every formData / step change
  useEffect(() => {
    if (!bannerDismissed && pendingDraft) return; // don't overwrite until user decides
    persistDraft(formData, includeSpouse, step);
  }, [formData, includeSpouse, step, bannerDismissed, pendingDraft, persistDraft]);

  const addAccount = () => {
    if (!newAccount.name || newAccount.balance <= 0) return;
    setFormData({
      ...formData,
      accounts: [...formData.accounts, { ...newAccount }],
    });
    setNewAccount({ ...DEFAULT_ACCOUNT });
  };

  const removeAccount = (index: number) => {
    setFormData({
      ...formData,
      accounts: formData.accounts.filter((_, i) => i !== index),
    });
  };

  const handleSubmit = async () => {
    const payload = {
      ...formData,
      spouse: includeSpouse ? formData.spouse : null,
    };
    try {
      await createMutation.mutateAsync(payload);
      clearDraft();
      router.push("/scenarios");
    } catch {
      // Error handled by mutation
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      {/* Resume draft banner */}
      {pendingDraft && !bannerDismissed && (
        <div className="flex items-center justify-between rounded-lg border border-yellow-500/40 bg-yellow-500/10 px-4 py-3">
          <div className="flex items-center gap-2 text-sm">
            <FileText className="h-4 w-4 text-yellow-600" />
            <span>
              Resume draft from{" "}
              <strong>{getRelativeTime(pendingDraft.savedAt)}</strong>?
            </span>
          </div>
          <div className="flex gap-2">
            <Button size="sm" onClick={resumeDraft}>
              Resume
            </Button>
            <Button size="sm" variant="ghost" onClick={discardDraft}>
              Start fresh
            </Button>
          </div>
        </div>
      )}

      {/* Header */}
      <div className="flex items-center gap-4">
        <Button variant="ghost" size="icon" onClick={() => router.back()}>
          <ArrowLeft className="h-4 w-4" />
        </Button>
        <div>
          <h1 className="text-3xl font-bold">Create Scenario</h1>
          <p className="text-muted-foreground">
            {step + 1} / {STEPS.length} — {STEPS[step]}
          </p>
        </div>
      </div>

      {/* Progress Bar */}
      <div className="flex gap-1">
        {STEPS.map((_, i) => (
          <div
            key={i}
            className={`h-2 flex-1 rounded-full transition-colors ${
              i <= step ? "bg-primary" : "bg-muted"
            }`}
          />
        ))}
      </div>

      {/* Step 0: Basic Info */}
      {step === 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Name your plan</CardTitle>
            <CardDescription>Name and describe your scenario</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <label className="text-sm font-medium">Scenario Name *</label>
              <Input
                value={formData.name}
                onChange={(e) =>
                  setFormData({ ...formData, name: e.target.value })
                }
                placeholder="e.g., Conservative Base Case"
              />
            </div>
            <div className="space-y-2">
              <label className="text-sm font-medium">Description</label>
              <Input
                value={formData.description}
                onChange={(e) =>
                  setFormData({ ...formData, description: e.target.value })
                }
                placeholder="Brief description of this scenario"
              />
            </div>
          </CardContent>
        </Card>
      )}

      {/* Step 1: Primary Person */}
      {step === 1 && (
        <Card>
          <CardHeader>
            <CardTitle>Primary Person</CardTitle>
            <CardDescription>Your personal details</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-4 md:grid-cols-2">
            <div className="space-y-2">
              <label className="text-sm font-medium">Name</label>
              <Input
                value={formData.primary.name}
                onChange={(e) =>
                  setFormData({
                    ...formData,
                    primary: { ...formData.primary, name: e.target.value },
                  })
                }
              />
            </div>
            <div className="space-y-2">
              <label className="text-sm font-medium">Birth Date</label>
              <Input
                type="date"
                value={formData.primary.birth_date}
                onChange={(e) =>
                  setFormData({
                    ...formData,
                    primary: {
                      ...formData.primary,
                      birth_date: e.target.value,
                    },
                  })
                }
              />
            </div>
            <div className="space-y-2">
              <label className="text-sm font-medium">Retirement Age</label>
              <Input
                type="number"
                value={formData.primary.retirement_age}
                onChange={(e) =>
                  setFormData({
                    ...formData,
                    primary: {
                      ...formData.primary,
                      retirement_age: parseInt(e.target.value) || 65,
                    },
                  })
                }
              />
            </div>
            <div className="space-y-2">
              <label className="text-sm font-medium">Life Expectancy</label>
              <Input
                type="number"
                value={formData.primary.life_expectancy}
                onChange={(e) =>
                  setFormData({
                    ...formData,
                    primary: {
                      ...formData.primary,
                      life_expectancy: parseInt(e.target.value) || 95,
                    },
                  })
                }
              />
            </div>
            <div className="space-y-2">
              <label className="text-sm font-medium">SS Claiming Age</label>
              <Input
                type="number"
                value={formData.primary.ss_claiming_age}
                onChange={(e) =>
                  setFormData({
                    ...formData,
                    primary: {
                      ...formData.primary,
                      ss_claiming_age: parseInt(e.target.value) || 67,
                    },
                  })
                }
              />
            </div>
            <div className="space-y-2">
              <label className="text-sm font-medium">State</label>
              <Input
                value={formData.primary.state_of_residence}
                onChange={(e) =>
                  setFormData({
                    ...formData,
                    primary: {
                      ...formData.primary,
                      state_of_residence: e.target.value,
                    },
                  })
                }
              />
            </div>
          </CardContent>
        </Card>
      )}

      {/* Step 2: Spouse */}
      {step === 2 && (
        <Card>
          <CardHeader>
            <CardTitle>Spouse</CardTitle>
            <CardDescription>
              Include a spouse in your retirement plan
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={includeSpouse}
                onChange={(e) => {
                  setIncludeSpouse(e.target.checked);
                  if (e.target.checked && !formData.spouse) {
                    setFormData({
                      ...formData,
                      spouse: { ...DEFAULT_PERSON, name: "Spouse" },
                    });
                  }
                }}
                className="rounded"
              />
              <span className="text-sm font-medium">Include spouse</span>
            </label>
            {includeSpouse && formData.spouse && (
              <div className="grid gap-4 md:grid-cols-2">
                <div className="space-y-2">
                  <label className="text-sm font-medium">Name</label>
                  <Input
                    value={formData.spouse.name}
                    onChange={(e) =>
                      setFormData({
                        ...formData,
                        spouse: { ...formData.spouse!, name: e.target.value },
                      })
                    }
                  />
                </div>
                <div className="space-y-2">
                  <label className="text-sm font-medium">Birth Date</label>
                  <Input
                    type="date"
                    value={formData.spouse.birth_date}
                    onChange={(e) =>
                      setFormData({
                        ...formData,
                        spouse: {
                          ...formData.spouse!,
                          birth_date: e.target.value,
                        },
                      })
                    }
                  />
                </div>
                <div className="space-y-2">
                  <label className="text-sm font-medium">Retirement Age</label>
                  <Input
                    type="number"
                    value={formData.spouse.retirement_age}
                    onChange={(e) =>
                      setFormData({
                        ...formData,
                        spouse: {
                          ...formData.spouse!,
                          retirement_age: parseInt(e.target.value) || 65,
                        },
                      })
                    }
                  />
                </div>
                <div className="space-y-2">
                  <label className="text-sm font-medium">
                    Life Expectancy
                  </label>
                  <Input
                    type="number"
                    value={formData.spouse.life_expectancy}
                    onChange={(e) =>
                      setFormData({
                        ...formData,
                        spouse: {
                          ...formData.spouse!,
                          life_expectancy: parseInt(e.target.value) || 95,
                        },
                      })
                    }
                  />
                </div>
                <div className="space-y-2">
                  <label className="text-sm font-medium">
                    SS Claiming Age
                  </label>
                  <Input
                    type="number"
                    value={formData.spouse.ss_claiming_age}
                    onChange={(e) =>
                      setFormData({
                        ...formData,
                        spouse: {
                          ...formData.spouse!,
                          ss_claiming_age: parseInt(e.target.value) || 67,
                        },
                      })
                    }
                  />
                </div>
                <div className="space-y-2">
                  <label className="text-sm font-medium">State</label>
                  <Input
                    value={formData.spouse.state_of_residence}
                    onChange={(e) =>
                      setFormData({
                        ...formData,
                        spouse: {
                          ...formData.spouse!,
                          state_of_residence: e.target.value,
                        },
                      })
                    }
                  />
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Step 3: Accounts */}
      {step === 3 && (
        <Card>
          <CardHeader>
            <CardTitle>Investment Accounts</CardTitle>
            <CardDescription>
              Add your retirement and investment accounts
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {/* Existing accounts */}
            {formData.accounts.length > 0 && (
              <div className="space-y-2">
                {formData.accounts.map((acc, i) => (
                  <div
                    key={i}
                    className="flex items-center justify-between rounded-lg border p-3"
                  >
                    <div>
                      <p className="font-medium">{acc.name}</p>
                      <p className="text-sm text-muted-foreground">
                        {acc.account_type.replace(/_/g, " ")} |{" "}
                        ${acc.balance.toLocaleString()}
                      </p>
                    </div>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => removeAccount(i)}
                    >
                      Remove
                    </Button>
                  </div>
                ))}
              </div>
            )}

            {/* Add new account */}
            <div className="rounded-lg border border-dashed p-4 space-y-3">
              <p className="text-sm font-medium">Add Account</p>
              <div className="grid gap-3 md:grid-cols-2">
                <Input
                  placeholder="Account name"
                  value={newAccount.name}
                  onChange={(e) =>
                    setNewAccount({ ...newAccount, name: e.target.value })
                  }
                />
                <select
                  className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                  value={newAccount.account_type}
                  onChange={(e) =>
                    setNewAccount({
                      ...newAccount,
                      account_type: e.target.value as Account["account_type"],
                    })
                  }
                >
                  <option value="traditional_401k">Traditional 401(k)</option>
                  <option value="roth_401k">Roth 401(k)</option>
                  <option value="traditional_ira">Traditional IRA</option>
                  <option value="roth_ira">Roth IRA</option>
                  <option value="taxable_brokerage">Taxable Brokerage</option>
                  <option value="hsa">HSA</option>
                </select>
                <Input
                  type="number"
                  placeholder="Balance"
                  value={newAccount.balance || ""}
                  onChange={(e) =>
                    setNewAccount({
                      ...newAccount,
                      balance: parseFloat(e.target.value) || 0,
                    })
                  }
                />
                <Input
                  type="number"
                  placeholder="Annual contribution"
                  value={newAccount.annual_contribution || ""}
                  onChange={(e) =>
                    setNewAccount({
                      ...newAccount,
                      annual_contribution: parseFloat(e.target.value) || 0,
                    })
                  }
                />
              </div>
              <Button variant="outline" size="sm" onClick={addAccount}>
                Add Account
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Step 4: Financial Parameters */}
      {step === 4 && (
        <Card>
          <CardHeader>
            <CardTitle>Financial Parameters</CardTitle>
            <CardDescription>
              Set your investment and withdrawal assumptions
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-4 md:grid-cols-2">
            <div className="space-y-2">
              <label className="text-sm font-medium">
                Expected Return (e.g., 0.07 = 7%)
              </label>
              <Input
                type="number"
                step="0.01"
                value={formData.expected_return}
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
                value={formData.return_std_dev}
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
                value={formData.inflation_rate}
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
                value={formData.withdrawal_rate}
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
                value={formData.annual_expenses}
                onChange={(e) =>
                  setFormData({
                    ...formData,
                    annual_expenses: parseFloat(e.target.value),
                  })
                }
              />
            </div>
            <div className="space-y-2">
              <label className="text-sm font-medium">
                Roth Conversion Limit
              </label>
              <Input
                type="number"
                value={formData.roth_conversion_limit}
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
      )}

      {/* Step 5: Review */}
      {step === 5 && (
        <Card>
          <CardHeader>
            <CardTitle>Review Your Scenario</CardTitle>
            <CardDescription>
              Confirm the details before creating
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <p className="text-sm text-muted-foreground">Name</p>
                <p className="font-medium">{formData.name || "Unnamed"}</p>
              </div>
              <div>
                <p className="text-sm text-muted-foreground">Primary</p>
                <p className="font-medium">
                  {formData.primary.name}, Age{" "}
                  {formData.primary.retirement_age} retirement
                </p>
              </div>
              <div>
                <p className="text-sm text-muted-foreground">Accounts</p>
                <p className="font-medium">
                  {formData.accounts.length} account(s)
                </p>
              </div>
              <div>
                <p className="text-sm text-muted-foreground">
                  Expected Return
                </p>
                <p className="font-medium">
                  {(formData.expected_return * 100).toFixed(1)}%
                </p>
              </div>
              <div>
                <p className="text-sm text-muted-foreground">
                  Withdrawal Rate
                </p>
                <p className="font-medium">
                  {(formData.withdrawal_rate * 100).toFixed(1)}%
                </p>
              </div>
              <div>
                <p className="text-sm text-muted-foreground">
                  Annual Expenses
                </p>
                <p className="font-medium">
                  ${formData.annual_expenses.toLocaleString()}
                </p>
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Navigation */}
      <div className="flex justify-between">
        <Button
          variant="outline"
          onClick={() => setStep(Math.max(0, step - 1))}
          disabled={step === 0}
        >
          <ArrowLeft className="mr-2 h-4 w-4" />
          Previous
        </Button>
        {step < STEPS.length - 1 ? (
          <Button onClick={() => setStep(step + 1)}>
            Next
            <ArrowRight className="ml-2 h-4 w-4" />
          </Button>
        ) : (
          <Button
            onClick={handleSubmit}
            disabled={createMutation.isPending || !formData.name}
          >
            {createMutation.isPending ? (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            ) : (
              <Save className="mr-2 h-4 w-4" />
            )}
            Create Scenario
          </Button>
        )}
      </div>
    </div>
  );
}
