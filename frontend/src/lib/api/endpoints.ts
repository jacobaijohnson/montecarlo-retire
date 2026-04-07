import apiClient from "./client";
import type {
  ScenarioSummary,
  ScenarioDetail,
  ScenarioCreate,
  SimulationRequest,
  SimulationResult,
  BatchRunRequest,
  ComparisonResult,
  AdvisorStatus,
  AnalysisResponse,
  QuestionResponse,
  HealthStatus,
} from "@/types";

// ============================================================================
// Auth — Now handled by Better Auth (see /api/auth/[...all]/route.ts)
//
// The old auth endpoints are no longer needed here because:
// - Registration: Better Auth POST /api/auth/sign-up/email
// - Login: Better Auth POST /api/auth/sign-in/email
// - Logout: Better Auth POST /api/auth/sign-out
// - Session: Better Auth GET /api/auth/get-session
// - JWT for FastAPI: Better Auth GET /api/auth/token
//
// The API client interceptor automatically fetches a JWT from Better Auth
// and attaches it as a Bearer token for every request to FastAPI.
// ============================================================================

// ============================================================================
// Scenarios
// ============================================================================
export const scenarios = {
  list: (sort?: string, order?: string) =>
    apiClient.get<ScenarioSummary[]>("/scenarios", {
      params: { sort, order },
    }),

  get: (id: string) =>
    apiClient.get<ScenarioDetail>(`/scenarios/${id}`),

  create: (data: ScenarioCreate) =>
    apiClient.post<ScenarioSummary>("/scenarios", data),

  update: (id: string, data: Partial<ScenarioCreate>) =>
    apiClient.put<ScenarioSummary>(`/scenarios/${id}`, data),

  delete: (id: string) =>
    apiClient.delete(`/scenarios/${id}`),

  clone: (id: string, name?: string) =>
    apiClient.post<ScenarioSummary>(`/scenarios/${id}/clone`, { name }),

  quickUpdate: (id: string, data: Record<string, unknown>) =>
    apiClient.patch(`/scenarios/${id}/quick-update`, data),
};

// ============================================================================
// Simulations
// ============================================================================
export const simulations = {
  run: (scenarioId: string, data?: SimulationRequest) =>
    apiClient.post<SimulationResult>(
      `/simulations/${scenarioId}/run`,
      data || {}
    ),

  latest: (scenarioId: string) =>
    apiClient.get<SimulationResult>(`/simulations/${scenarioId}/latest`),

  /** Server-Sent Events stream for real-time progress */
  runStream: (scenarioId: string): EventSource => {
    const baseUrl =
      process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
    return new EventSource(
      `${baseUrl}/api/v1/simulations/${scenarioId}/run-stream`
    );
  },

  taxOptimization: (scenarioId: string) =>
    apiClient.get(`/simulations/${scenarioId}/tax-optimization`),

  sensitivityAnalysis: (scenarioId: string) =>
    apiClient.get(`/simulations/${scenarioId}/sensitivity-analysis`),

  simulationOptions: (scenarioId: string) =>
    apiClient.get(`/simulations/${scenarioId}/simulation-options`),

  whatIfScenarios: (scenarioId: string) =>
    apiClient.get(`/simulations/${scenarioId}/what-if-scenarios`),

  whatIfCompare: (scenarioId: string, names: string[]) =>
    apiClient.post(`/simulations/${scenarioId}/what-if-scenarios/compare`, {
      scenario_names: names,
    }),

  guardrailsConfig: (scenarioId: string) =>
    apiClient.get(`/simulations/${scenarioId}/guardrails-config`),

  guardrailsSimulate: (scenarioId: string, config?: Record<string, unknown>) =>
    apiClient.post(`/simulations/${scenarioId}/guardrails-simulate`, config),
};

// ============================================================================
// Comparisons
// ============================================================================
export const comparisons = {
  compare: (scenarioIds: string[]) =>
    apiClient.get<ComparisonResult>("/compare", {
      params: { scenario_ids: scenarioIds.join(",") },
    }),

  metrics: () => apiClient.get("/compare/metrics"),

  batchRun: (data: BatchRunRequest) =>
    apiClient.post("/compare/batch-run", data),
};

// ============================================================================
// Advisor
// ============================================================================
export const advisor = {
  status: () => apiClient.get<AdvisorStatus>("/advisor/status"),

  models: () => apiClient.get("/advisor/models"),

  analyze: (scenarioId: string) =>
    apiClient.post<AnalysisResponse>(`/advisor/analyze/${scenarioId}`),

  question: (scenarioId: string, question: string) =>
    apiClient.post<QuestionResponse>(`/advisor/question/${scenarioId}`, {
      question,
    }),

  explain: (scenarioId: string, topic: string) =>
    apiClient.post(`/advisor/explain/${scenarioId}`, { topic }),

  pullModel: (modelName: string) =>
    apiClient.post(`/advisor/models/${modelName}/pull`),
};

// ============================================================================
// Health
// ============================================================================
export const health = {
  check: () =>
    apiClient.get<HealthStatus>("/health", {
      baseURL: process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000",
    }),
};
