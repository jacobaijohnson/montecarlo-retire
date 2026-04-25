import axios, { AxiosError, InternalAxiosRequestConfig } from "axios";
import { authClient } from "@/lib/auth-client";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

const apiClient = axios.create({
  baseURL: `${API_BASE_URL}/api/v1`,
  headers: {
    "Content-Type": "application/json",
  },
  // No global timeout — individual endpoints set their own via { timeout }.
  // Long-running calls (simulations.run, advisor.analyze) use timeout: 0.
  // Short CRUD calls use timeout: 15000.
  timeout: 0,
});

/**
 * Request interceptor: fetch a JWT from Better Auth and attach it
 * as a Bearer token for every request to the FastAPI backend.
 *
 * Better Auth manages sessions via secure httpOnly cookies on the
 * Next.js domain. When the frontend needs to call FastAPI, it
 * requests a short-lived JWT from Better Auth's /token endpoint.
 * FastAPI then verifies this JWT using the JWKS public key.
 */
apiClient.interceptors.request.use(
  async (config: InternalAxiosRequestConfig) => {
    try {
      // Request a JWT from Better Auth for the current session
      const { data, error } = await authClient.token();
      if (!error && data?.token) {
        config.headers.Authorization = `Bearer ${data.token}`;
      }
    } catch {
      // If token fetch fails, proceed without auth header
      // The backend will return 401 and the UI will redirect to login
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Response interceptor: handle 401 by redirecting to login
apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    if (error.response?.status === 401) {
      // Session expired or invalid — redirect to login
      if (typeof window !== "undefined") {
        window.location.href = "/login";
      }
    }
    return Promise.reject(error);
  }
);

export default apiClient;

// Legacy exports for backward compatibility during migration
// These are no longer used but prevent import errors in existing code
export function setTokens(_access: string, _refresh: string) {
  // No-op: Better Auth manages tokens via session cookies
}

export function getAccessToken(): string | null {
  // No-op: tokens are fetched on-demand via authClient.token()
  return null;
}

export function clearTokens() {
  // No-op: Better Auth handles session cleanup via signOut()
}
