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

// Short CRUD timeout — fail fast on network hiccups.
const CRUD_TIMEOUT = 15000;
// Long-running inference/simulation calls — no timeout limit.
const LONG_TIMEOUT = 0;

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
      timeout: CRUD_TIMEOUT,
    }),

  get: (id: string) =>
    apiClient.get<ScenarioDetail>(`/scenarios/${id}`, {
      timeout: CRUD_TIMEOUT,
    }),

  create: (data: ScenarioCreate) =>
    apiClient.post<ScenarioSummary>("/scenarios", data, {
      timeout: CRUD_TIMEOUT,
    }),

  update: (id: string, data: Partial<ScenarioCreate>) =>
    apiClient.put<ScenarioSummary>(`/scenarios/${id}`, data, {
      timeout: CRUD_TIMEOUT,
    }),

  delete: (id: string) =>
    apiClient.delete(`/scenarios/${id}`, { timeout: CRUD_TIMEOUT }),

  clone: (id: string, name?: string) =>
    apiClient.post<ScenarioSummary>(
      `/scenarios/${id}/clone`,
      { name },
      { timeout: CRUD_TIMEOUT }
    ),

  quickUpdate: (id: string, data: Record<string, unknown>) =>
    apiClient.patch(`/scenarios/${id}/quick-update`, data, {
      timeout: CRUD_TIMEOUT,
    }),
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
  /** Long-running simulation — no timeout. */
  run: (scenarioId: string, data?: SimulationRequest) =>
    apiClient.post<SimulationResult>(
      `/simulations/${scenarioId}/run`,
      data || {},
      { timeout: LONG_TIMEOUT }
    ),

  latest: (scenarioId: string) =>
    apiClient.get<SimulationResult>(`/simulations/${scenarioId}/latest`, {
      timeout: CRUD_TIMEOUT,
    }),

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
    apiClient.get(`/simulations/${scenarioId}/tax-optimization`, {
      timeout: CRUD_TIMEOUT,
    }),

  sensitivityAnalysis: (scenarioId: string) =>
    apiClient.get(`/simulations/${scenarioId}/sensitivity-analysis`, {
      timeout: CRUD_TIMEOUT,
    }),

  simulationOptions: (scenarioId: string) =>
    apiClient.get(`/simulations/${scenarioId}/simulation-options`, {
      timeout: CRUD_TIMEOUT,
    }),

  whatIfScenarios: (scenarioId: string) =>
    apiClient.get(`/simulations/${scenarioId}/what-if-scenarios`, {
      timeout: CRUD_TIMEOUT,
    }),

  whatIfCompare: (scenarioId: string, names: string[]) =>
    apiClient.post(
      `/simulations/${scenarioId}/what-if-scenarios/compare`,
      { scenario_names: names },
      { timeout: CRUD_TIMEOUT }
    ),

  guardrailsConfig: (scenarioId: string) =>
    apiClient.get(`/simulations/${scenarioId}/guardrails-config`, {
      timeout: CRUD_TIMEOUT,
    }),

  guardrailsSimulate: (scenarioId: string, config?: Record<string, unknown>) =>
    apiClient.post(
      `/simulations/${scenarioId}/guardrails-simulate`,
      config,
      { timeout: LONG_TIMEOUT }
    ),
};

// ============================================================================
// Comparisons
// ============================================================================
export const comparisons = {
  compare: (scenarioIds: string[]) =>
    apiClient.get<ComparisonResult>("/compare", {
      params: { scenario_ids: scenarioIds.join(",") },
      timeout: CRUD_TIMEOUT,
    }),

  metrics: () => apiClient.get("/compare/metrics", { timeout: CRUD_TIMEOUT }),

  batchRun: (data: BatchRunRequest) =>
    apiClient.post("/compare/batch-run", data, { timeout: LONG_TIMEOUT }),
};

// ============================================================================
// Advisor
// ============================================================================
export const advisor = {
  status: () =>
    apiClient.get<AdvisorStatus>("/advisor/status", { timeout: CRUD_TIMEOUT }),

  models: () =>
    apiClient.get("/advisor/models", { timeout: CRUD_TIMEOUT }),

  /** Long-running LLM inference — no timeout. */
  analyze: (scenarioId: string) =>
    apiClient.post<AnalysisResponse>(
      `/advisor/analyze/${scenarioId}`,
      {},
      { timeout: LONG_TIMEOUT }
    ),

  question: (scenarioId: string, question: string) =>
    apiClient.post<QuestionResponse>(
      `/advisor/question/${scenarioId}`,
      { question },
      { timeout: LONG_TIMEOUT }
    ),

  explain: (scenarioId: string, topic: string) =>
    apiClient.post(
      `/advisor/explain/${scenarioId}`,
      { topic },
      { timeout: LONG_TIMEOUT }
    ),

  pullModel: (modelName: string) =>
    apiClient.post(`/advisor/models/${modelName}/pull`, {}, {
      timeout: LONG_TIMEOUT,
    }),
};

// ============================================================================
// Health
// ============================================================================
export const health = {
  check: () =>
    apiClient.get<HealthStatus>("/health", {
      baseURL: process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000",
      timeout: CRUD_TIMEOUT,
    }),
};
