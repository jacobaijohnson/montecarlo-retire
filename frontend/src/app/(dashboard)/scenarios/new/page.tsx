"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useCreateScenario } from "@/lib/hooks/use-scenarios";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { ArrowLeft, ArrowRight, Save, Loader2 } from "lucide-react";
import type { ScenarioCreate, Person, Account } from "@/types";

const STEPS = [
  "Basic Info",
  "Primary Person",
  "Spouse (Optional)",
  "Accounts",
  "Financial Parameters",
  "Review",
];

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

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

/**
 * Update a raw string display map and, when the raw value parses to a finite
 * number, call the setter to update the actual form state.
 * The display value (rawValues) is always updated so the input stays
 * controlled even while the user is mid-edit (e.g. "0.", "-", "").
 */
function handleNumber(
  key: string,
  raw: string,
  setRaw: React.Dispatch<React.SetStateAction<Record<string, string>>>,
  setter: (n: number) => void
) {
  setRaw((prev) => ({ ...prev, [key]: raw }));
  if (raw === "" || raw === "-" || raw === ".") return;
  const n = parseFloat(raw);
  if (Number.isFinite(n)) setter(n);
}

/**
 * Same as handleNumber but uses parseInt for whole-number (age) fields.
 * Does NOT fall back to a magic constant — validates at submit instead.
 */
function handleAge(
  key: string,
  raw: string,
  setRaw: React.Dispatch<React.SetStateAction<Record<string, string>>>,
  setter: (n: number) => void
) {
  setRaw((prev) => ({ ...prev, [key]: raw }));
  if (raw === "") return;
  const n = parseInt(raw, 10);
  if (Number.isFinite(n) && n > 0) setter(n);
}

export default function NewScenarioPage() {
  const router = useRouter();
  const createMutation = useCreateScenario();
  const [step, setStep] = useState(0);
  const [includeSpouse, setIncludeSpouse] = useState(false);
  const [submitError, setSubmitError] = useState("");

  const [formData, setFormData] = useState<ScenarioCreate>({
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
  });

  // Raw string display values — keeps inputs controlled while the user types
  // intermediate states like "0." or "" without corrupting formData with NaN.
  const [rawValues, setRawValues] = useState<Record<string, string>>({
    expected_return: "0.07",
    return_std_dev: "0.15",
    inflation_rate: "0.03",
    withdrawal_rate: "0.04",
    annual_expenses: "80000",
    roth_conversion_limit: "50000",
    primary_retirement_age: "65",
    primary_life_expectancy: "95",
    primary_ss_claiming_age: "67",
    spouse_retirement_age: "65",
    spouse_life_expectancy: "95",
    spouse_ss_claiming_age: "67",
    account_balance: "0",
    account_contribution: "0",
  });

  const [newAccount, setNewAccount] = useState<Account>({ ...DEFAULT_ACCOUNT });

  const addAccount = () => {
    if (!newAccount.name || newAccount.balance <= 0) return;
    setFormData({
      ...formData,
      accounts: [...formData.accounts, { ...newAccount }],
    });
    setNewAccount({ ...DEFAULT_ACCOUNT });
    setRawValues((prev) => ({ ...prev, account_balance: "0", account_contribution: "0" }));
  };

  const removeAccount = (index: number) => {
    setFormData({
      ...formData,
      accounts: formData.accounts.filter((_, i) => i !== index),
    });
  };

  const handleSubmit = async () => {
    setSubmitError("");
    // Validate required person fields were not left empty
    const p = formData.primary;
    if (!p.retirement_age || !p.life_expectancy || !p.ss_claiming_age) {
      setSubmitError("Please fill in all age fields for the primary person.");
      return;
    }
    if (!formData.expected_return || !formData.withdrawal_rate) {
      setSubmitError("Expected return and withdrawal rate are required.");
      return;
    }

    const payload: ScenarioCreate = {
      ...formData,
      spouse: includeSpouse ? formData.spouse : null,
    };
    try {
      await createMutation.mutateAsync(payload);
      router.push("/scenarios");
    } catch {
      // Error handled by mutation
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      {/* Header */}
      <div className="flex items-center gap-4">
        <Button variant="ghost" size="icon" onClick={() => router.back()}>
          <ArrowLeft className="h-4 w-4" />
        </Button>
        <div>
          <h1 className="text-3xl font-bold">Create Scenario</h1>
          <p className="text-muted-foreground">
            Step {step + 1} of {STEPS.length}: {STEPS[step]}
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
            <CardTitle>Basic Information</CardTitle>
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
                value={rawValues.primary_retirement_age}
                onChange={(e) =>
                  handleAge(
                    "primary_retirement_age",
                    e.target.value,
                    setRawValues,
                    (n) =>
                      setFormData({
                        ...formData,
                        primary: { ...formData.primary, retirement_age: n },
                      })
                  )
                }
              />
            </div>
            <div className="space-y-2">
              <label className="text-sm font-medium">Life Expectancy</label>
              <Input
                type="number"
                value={rawValues.primary_life_expectancy}
                onChange={(e) =>
                  handleAge(
                    "primary_life_expectancy",
                    e.target.value,
                    setRawValues,
                    (n) =>
                      setFormData({
                        ...formData,
                        primary: { ...formData.primary, life_expectancy: n },
                      })
                  )
                }
              />
            </div>
            <div className="space-y-2">
              <label className="text-sm font-medium">SS Claiming Age</label>
              <Input
                type="number"
                value={rawValues.primary_ss_claiming_age}
                onChange={(e) =>
                  handleAge(
                    "primary_ss_claiming_age",
                    e.target.value,
                    setRawValues,
                    (n) =>
                      setFormData({
                        ...formData,
                        primary: { ...formData.primary, ss_claiming_age: n },
                      })
                  )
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
                    value={rawValues.spouse_retirement_age}
                    onChange={(e) =>
                      handleAge(
                        "spouse_retirement_age",
                        e.target.value,
                        setRawValues,
                        (n) =>
                          setFormData({
                            ...formData,
                            spouse: {
                              ...formData.spouse!,
                              retirement_age: n,
                            },
                          })
                      )
                    }
                  />
                </div>
                <div className="space-y-2">
                  <label className="text-sm font-medium">Life Expectancy</label>
                  <Input
                    type="number"
                    value={rawValues.spouse_life_expectancy}
                    onChange={(e) =>
                      handleAge(
                        "spouse_life_expectancy",
                        e.target.value,
                        setRawValues,
                        (n) =>
                          setFormData({
                            ...formData,
                            spouse: {
                              ...formData.spouse!,
                              life_expectancy: n,
                            },
                          })
                      )
                    }
                  />
                </div>
                <div className="space-y-2">
                  <label className="text-sm font-medium">SS Claiming Age</label>
                  <Input
                    type="number"
                    value={rawValues.spouse_ss_claiming_age}
                    onChange={(e) =>
                      handleAge(
                        "spouse_ss_claiming_age",
                        e.target.value,
                        setRawValues,
                        (n) =>
                          setFormData({
                            ...formData,
                            spouse: {
                              ...formData.spouse!,
                              ss_claiming_age: n,
                            },
                          })
                      )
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
                  value={rawValues.account_balance}
                  onChange={(e) =>
                    handleNumber(
                      "account_balance",
                      e.target.value,
                      setRawValues,
                      (n) => setNewAccount({ ...newAccount, balance: n })
                    )
                  }
                />
                <Input
                  type="number"
                  placeholder="Annual contribution"
                  value={rawValues.account_contribution}
                  onChange={(e) =>
                    handleNumber(
                      "account_contribution",
                      e.target.value,
                      setRawValues,
                      (n) =>
                        setNewAccount({ ...newAccount, annual_contribution: n })
                    )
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
                value={rawValues.expected_return}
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
                value={rawValues.return_std_dev}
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
                value={rawValues.inflation_rate}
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
                value={rawValues.withdrawal_rate}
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
                value={rawValues.annual_expenses}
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
              <label className="text-sm font-medium">
                Roth Conversion Limit
              </label>
              <Input
                type="number"
                value={rawValues.roth_conversion_limit}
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
            {submitError && (
              <div className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
                {submitError}
              </div>
            )}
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
