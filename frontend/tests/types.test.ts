/**
 * Tests for TypeScript type contracts.
 * Ensures our frontend types match what the FastAPI backend returns.
 */

import type {
  ScenarioSummary,
  ScenarioDetail,
  SimulationResult,
  Person,
  Account,
  User,
  Token,
} from "@/types";

describe("Type Contracts - Scenario", () => {
  test("ScenarioSummary matches API response shape", () => {
    const scenario: ScenarioSummary = {
      id: "550e8400-e29b-41d4-a716-446655440000",
      name: "Base Case",
      description: "My base retirement scenario",
      created_at: "2025-01-01T00:00:00Z",
      updated_at: "2025-01-01T00:00:00Z",
      total_balance: 1500000,
      success_rate: 0.85,
    };
    expect(scenario.id).toBeDefined();
    expect(scenario.total_balance).toBeGreaterThan(0);
    expect(scenario.success_rate).toBeLessThanOrEqual(1);
  });

  test("ScenarioSummary allows null success_rate for unrun scenarios", () => {
    const scenario: ScenarioSummary = {
      id: "test-id",
      name: "New Scenario",
      description: "",
      created_at: "2025-01-01T00:00:00Z",
      updated_at: "2025-01-01T00:00:00Z",
      total_balance: 500000,
      success_rate: null,
    };
    expect(scenario.success_rate).toBeNull();
  });

  test("Person has all required fields for scenario creation", () => {
    const person: Person = {
      name: "John Doe",
      birth_date: "1970-01-15",
      retirement_age: 65,
      life_expectancy: 95,
      ss_claiming_age: 67,
      state_of_residence: "CA",
    };
    expect(person.retirement_age).toBeGreaterThan(0);
    expect(person.life_expectancy).toBeGreaterThan(person.retirement_age);
  });

  test("Account supports all account types", () => {
    const accountTypes = [
      "traditional_401k",
      "roth_401k",
      "traditional_ira",
      "roth_ira",
      "taxable_brokerage",
      "hsa",
    ] as const;

    accountTypes.forEach((type) => {
      const account: Account = {
        name: `Test ${type}`,
        account_type: type,
        owner: "primary",
        balance: 100000,
        cost_basis: 0,
        annual_contribution: 0,
        employer_match_percent: 0,
        employer_match_limit: 0,
        expense_ratio: 0.001,
      };
      expect(account.account_type).toBe(type);
    });
  });
});

describe("Type Contracts - Simulation", () => {
  test("SimulationResult contains all required fields", () => {
    const result: SimulationResult = {
      scenario_id: "test-id",
      success_rate: 0.87,
      median_final_balance: 1200000,
      mean_final_balance: 1350000,
      percentile_5: 200000,
      percentile_25: 800000,
      percentile_75: 1800000,
      percentile_95: 2500000,
      median_failure_year: null,
      sample_runs: [[1000000, 1050000, 1100000]],
      percentile_bands: {
        years: [0, 1, 2],
        p5: [1000000, 900000, 800000],
        p25: [1000000, 1000000, 1000000],
        p50: [1000000, 1050000, 1100000],
        p75: [1000000, 1100000, 1200000],
        p95: [1000000, 1200000, 1400000],
      },
      created_at: "2025-01-01T00:00:00Z",
    };
    expect(result.success_rate).toBeGreaterThanOrEqual(0);
    expect(result.success_rate).toBeLessThanOrEqual(1);
    expect(result.percentile_bands.years.length).toBeGreaterThan(0);
  });

  test("SimulationResult allows null median_failure_year for successful scenarios", () => {
    const result: SimulationResult = {
      scenario_id: "test-id",
      success_rate: 1.0,
      median_final_balance: 2000000,
      mean_final_balance: 2100000,
      percentile_5: 1500000,
      percentile_25: 1800000,
      percentile_75: 2300000,
      percentile_95: 2800000,
      median_failure_year: null,
      sample_runs: [],
      percentile_bands: {
        years: [],
        p5: [],
        p25: [],
        p50: [],
        p75: [],
        p95: [],
      },
      created_at: "2025-01-01T00:00:00Z",
    };
    expect(result.median_failure_year).toBeNull();
  });
});

describe("Type Contracts - Auth", () => {
  test("User has required identity fields", () => {
    const user: User = {
      id: "user-123",
      email: "test@example.com",
      username: "testuser",
      role: "user",
      is_active: true,
      created_at: "2025-01-01T00:00:00Z",
    };
    expect(user.role).toBe("user");
    expect(user.is_active).toBe(true);
  });

  test("Token has bearer type", () => {
    const token: Token = {
      access_token: "eyJ...",
      refresh_token: "eyJ...",
      token_type: "bearer",
    };
    expect(token.token_type).toBe("bearer");
  });
});
