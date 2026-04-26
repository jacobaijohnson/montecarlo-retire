import axios, { AxiosError, InternalAxiosRequestConfig } from "axios";
import { authClient } from "@/lib/auth-client";

/**
 * Axios API client for FastAPI backend requests.
 *
 * B) Base URL: same-origin /api/v1 so cookies attach automatically.
 *    next.config.js rewrites /api/v1/* → FastAPI backend.
 *
 * G) JWT caching: tokens are cached in memory keyed by their exp claim with
 *    a 60-second skew window. Only refetches on cache miss, 401, or when
 *    within the skew window.
 *
 * F) 401 handling: dispatches a `auth:expired` CustomEvent instead of
 *    doing a hard redirect. A listener in providers.tsx handles routing.
 *
 * Refs: Frontend review §Critical 2; §High 8, 13
 */

// B) Same-origin base URL — Next.js rewrites /api/v1/* to FastAPI.
//    Cookies attach automatically (no cross-origin CORS preflight needed).
const apiClient = axios.create({
  baseURL: "/api/v1",
  headers: {
    "Content-Type": "application/json",
  },
  // No global timeout — individual endpoints set their own via { timeout }.
  // Long-running calls (simulations.run, advisor.analyze) use timeout: 0.
  // Short CRUD calls use timeout: 15000.
  timeout: 0,
});

// ---------------------------------------------------------------------------
// G) JWT in-memory cache
// ---------------------------------------------------------------------------
interface TokenCacheEntry {
  token: string;
  /** Unix epoch seconds from the JWT `exp` claim */
  expiresAt: number;
}

let _tokenCache: TokenCacheEntry | null = null;

/** Parse `exp` from a JWT without verifying the signature. */
function parseJwtExp(token: string): number | null {
  try {
    const parts = token.split(".");
    if (parts.length !== 3) return null;
    // base64url → base64 → JSON
    const padded = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const payload = JSON.parse(atob(padded));
    return typeof payload.exp === "number" ? payload.exp : null;
  } catch {
    return null;
  }
}

const SKEW_SECONDS = 60;

function isCacheValid(): boolean {
  if (!_tokenCache) return false;
  const nowSeconds = Date.now() / 1000;
  return _tokenCache.expiresAt - nowSeconds > SKEW_SECONDS;
}

function invalidateTokenCache() {
  _tokenCache = null;
}

async function fetchToken(): Promise<string | null> {
  try {
    const { data, error } = await authClient.token();
    if (error || !data?.token) return null;

    const exp = parseJwtExp(data.token);
    if (exp !== null) {
      _tokenCache = { token: data.token, expiresAt: exp };
    }
    return data.token;
  } catch {
    return null;
  }
}

// ---------------------------------------------------------------------------
// Request interceptor: attach cached (or freshly fetched) JWT
// ---------------------------------------------------------------------------
apiClient.interceptors.request.use(
  async (config: InternalAxiosRequestConfig) => {
    let token: string | null = null;

    if (isCacheValid()) {
      token = _tokenCache!.token;
    } else {
      // G) Cache miss or within skew window — refetch
      token = await fetchToken();
    }

    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }

    return config;
  },
  (error) => Promise.reject(error)
);

// ---------------------------------------------------------------------------
// Response interceptor: on 401 dispatch auth:expired; invalidate cache
// ---------------------------------------------------------------------------
apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    if (error.response?.status === 401) {
      // G) Invalidate the JWT cache so the next request fetches a fresh token
      invalidateTokenCache();

      // F) Dispatch event instead of hard-redirecting.
      //    A listener in providers.tsx calls router.replace("/login").
      if (typeof window !== "undefined") {
        window.dispatchEvent(new CustomEvent("auth:expired"));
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
  invalidateTokenCache();
}
