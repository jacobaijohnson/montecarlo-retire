import apiClient from "./client";
import { authClient } from "@/lib/auth-client";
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

/**
 * SSE stream handle returned by simulations.runStream().
 * Callers subscribe via onmessage / onerror and call close() to abort.
 *
 * H) Implemented with fetch + ReadableStream instead of native EventSource
 *    so that the Authorization: Bearer header can be attached.
 *    Native EventSource does not support custom request headers.
 *
 * Refs: Frontend review §High 9
 */
export interface SSEHandle {
  onmessage: ((event: { data: string }) => void) | null;
  onerror: ((event: { error: unknown }) => void) | null;
  close: () => void;
}

/**
 * Create an authenticated SSE stream for simulation progress.
 *
 * The handle exposes the same onmessage / onerror / close surface as
 * EventSource so callers do not need to change.
 */
async function createAuthenticatedSSE(url: string): Promise<SSEHandle> {
  const controller = new AbortController();

  const handle: SSEHandle = {
    onmessage: null,
    onerror: null,
    close() {
      controller.abort();
    },
  };

  // Start the fetch in the background; callers attach handlers synchronously.
  (async () => {
    try {
      const { data: tokenData } = await authClient.token();
      const token = tokenData?.token || "";

      const response = await fetch(url, {
        headers: {
          Authorization: token ? `Bearer ${token}` : "",
          Accept: "text/event-stream",
          "Cache-Control": "no-cache",
        },
        signal: controller.signal,
      });

      if (!response.ok || !response.body) {
        handle.onerror?.({ error: new Error(`SSE fetch failed: ${response.status}`) });
        return;
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() ?? ""; // keep incomplete last line

        for (const line of lines) {
          if (line.startsWith("data:")) {
            handle.onmessage?.({ data: line.slice(5).trim() });
          }
        }
      }
    } catch (err) {
      if ((err as { name?: string }).name !== "AbortError") {
        handle.onerror?.({ error: err });
      }
    }
  })();

  return handle;
}

export const simulations = {
  run: (scenarioId: string, data?: SimulationRequest) =>
    apiClient.post<SimulationResult>(
      `/simulations/${scenarioId}/run`,
      data || {}
    ),

  latest: (scenarioId: string) =>
    apiClient.get<SimulationResult>(`/simulations/${scenarioId}/latest`),

  /**
   * Server-Sent Events stream for real-time progress.
   *
   * H) Uses fetch + ReadableStream with Authorization header instead of
   *    native EventSource (which cannot send auth headers).
   *
   * Returns a Promise<SSEHandle> — callers that previously used the
   * synchronous EventSource return value must await this instead.
   */
  runStream: (scenarioId: string): Promise<SSEHandle> =>
    createAuthenticatedSSE(`/api/v1/simulations/${scenarioId}/run-stream`),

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
