/**
 * Tests for the API client layer.
 * Validates Better Auth integration, interceptors, and endpoint wrappers.
 *
 * With Better Auth, the API client no longer manages tokens in localStorage.
 * Instead, it fetches JWTs on-demand from Better Auth's /token endpoint
 * and attaches them as Bearer tokens to FastAPI requests.
 */

import apiClient, { setTokens, getAccessToken, clearTokens } from "@/lib/api/client";

describe("API Client - Better Auth Integration", () => {
  test("apiClient is configured with correct base URL", () => {
    expect(apiClient.defaults.baseURL).toContain("/api/v1");
  });

  test("apiClient has Content-Type JSON header", () => {
    expect(apiClient.defaults.headers["Content-Type"]).toBe("application/json");
  });

  test("apiClient has no global timeout (per-endpoint overrides used instead)", () => {
    // Global timeout is 0 (disabled); individual endpoints set their own via
    // the timeout option (15 s for CRUD, 0 for long-running LLM/simulation).
    expect(apiClient.defaults.timeout).toBe(0);
  });

  test("request interceptor is registered", () => {
    // Axios stores interceptors internally
    const interceptors = (apiClient.interceptors.request as any).handlers;
    expect(interceptors.length).toBeGreaterThan(0);
  });

  test("response interceptor is registered", () => {
    const interceptors = (apiClient.interceptors.response as any).handlers;
    expect(interceptors.length).toBeGreaterThan(0);
  });
});

describe("API Client - Legacy Token Functions (No-ops)", () => {
  test("setTokens is a no-op (Better Auth manages tokens)", () => {
    // Should not throw
    expect(() => setTokens("test-access", "test-refresh")).not.toThrow();
  });

  test("getAccessToken returns null (tokens fetched on-demand)", () => {
    expect(getAccessToken()).toBeNull();
  });

  test("clearTokens is a no-op (Better Auth handles signOut)", () => {
    expect(() => clearTokens()).not.toThrow();
  });

  test("localStorage is NOT used for token storage", () => {
    const spy = jest.spyOn(Storage.prototype, "setItem");
    setTokens("test", "test");
    expect(spy).not.toHaveBeenCalled();
    spy.mockRestore();
  });
});
