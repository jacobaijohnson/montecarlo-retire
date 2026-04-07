// ============================================================================
// TypeScript types for the Monte Carlo Retire
// ============================================================================

// --- Auth (Better Auth) ---
// Better Auth manages its own User/Session types internally.
// These types represent the user data as exposed to the app.
export interface User {
  id: string;
  email: string;
  name: string;
  role: string;
  image?: string | null;
  createdAt: Date;
  updatedAt: Date;
}

export interface Session {
  id: string;
  userId: string;
  expiresAt: Date;
  token: string;
}

// --- Scenarios ---
export interface Person {
  name: string;
  birth_date: string;
  retirement_age: number;
  life_expectancy: number;
  ss_claiming_age: number;
  estimated_ss_benefit?: number;
  state_of_residence: string;
}

export type AccountType =
  | "traditional_401k"
  | "roth_401k"
  | "traditional_ira"
  | "roth_ira"
  | "taxable_brokerage"
  | "hsa";

export interface Account {
  name: string;
  account_type: AccountType;
  owner: "primary" | "spouse";
  balance: number;
  cost_basis: number;
  annual_contribution: number;
  contribution_start_age?: number;
  contribution_end_age?: number;
  employer_match_percent: number;
  employer_match_limit: number;
  expense_ratio: number;
}

export type ReturnModel =
  | "monte_carlo"
  | "historical_bootstrap"
  | "regime_switching"
  | "fat_tailed"
  | "mean_reverting"
  | "block_bootstrap"
  | "filtered_historical";

export type WithdrawalStrategy =
  | "fixed_percentage"
  | "variable_percentage"
  | "guardrails"
  | "cape_adjusted"
  | "floor_ceiling";

export interface ScenarioCreate {
  name: string;
  description?: string;
  primary: Person;
  spouse?: Person | null;
  accounts: Account[];
  return_model: ReturnModel;
  expected_return: number;
  return_std_dev: number;
  inflation_rate: number;
  withdrawal_strategy: WithdrawalStrategy;
  withdrawal_rate: number;
  annual_expenses: number;
  filing_status: string;
  include_state_tax: boolean;
  roth_conversion_strategy: boolean;
  roth_conversion_limit: number;
}

export interface ScenarioSummary {
  id: string;
  name: string;
  description: string;
  created_at: string;
  updated_at: string;
  total_balance: number;
  success_rate: number | null;
}

export interface ScenarioDetail extends ScenarioCreate {
  id: string;
}

// --- Simulations ---
export interface SimulationRequest {
  num_simulations?: number;
  return_model?: ReturnModel;
  use_antithetic?: boolean;
}

export interface SimulationResult {
  scenario_id: string;
  success_rate: number;
  median_final_balance: number;
  mean_final_balance: number;
  percentile_5: number;
  percentile_25: number;
  percentile_75: number;
  percentile_95: number;
  median_failure_year: number | null;
  sample_runs: number[][];
  percentile_bands: {
    years: number[];
    p5: number[];
    p25: number[];
    p50: number[];
    p75: number[];
    p95: number[];
  };
  risk_metrics?: Record<string, number>;
  created_at: string;
}

// --- Comparisons ---
export interface ComparisonResult {
  scenarios: ScenarioSummary[];
  results: SimulationResult[];
}

export interface BatchRunRequest {
  scenario_ids: string[];
  num_simulations?: number;
}

// --- Advisor ---
export interface AdvisorStatus {
  available: boolean;
  model: string | null;
  models: string[];
}

export interface AnalysisResponse {
  analysis: string;
  recommendations: string[];
  risk_level: string;
}

export interface QuestionResponse {
  answer: string;
  sources: string[];
}

// --- Health ---
export interface HealthStatus {
  status: "healthy" | "degraded";
  database: "connected" | "unavailable";
  version: string;
}
