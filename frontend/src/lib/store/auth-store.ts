import { create } from "zustand";
import { queryClient } from "@/lib/query-client";

/**
 * Auth store with Demo Mode support.
 *
 * In production (Docker): Uses Better Auth via authClient for full
 * email/password auth with PostgreSQL sessions.
 *
 * In demo mode (DEMO_MODE=true): Uses lightweight /api/auth/demo-*
 * endpoints that validate against ADMIN_EMAIL/ADMIN_PASSWORD env vars
 * and store session in a cookie. No database needed.
 *
 * The store auto-detects which mode to use based on whether the demo
 * endpoints respond.
 */

interface AuthUser {
  id: string;
  email: string;
  name: string;
  emailVerified: boolean;
  role?: string;
  image?: string | null;
  createdAt: Date | string;
  updatedAt: Date | string;
}

interface AuthState {
  user: AuthUser | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  error: string | null;

  login: (email: string, password: string) => Promise<void>;
  register: (
    email: string,
    name: string,
    password: string,
    inviteCode?: string
  ) => Promise<void>;
  logout: () => Promise<void>;
  fetchUser: () => Promise<void>;
  clearError: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  isAuthenticated: false,
  isLoading: false,
  error: null,

  login: async (email: string, password: string) => {
    set({ isLoading: true, error: null });
    try {
      // Try demo login first
      const demoRes = await fetch("/api/auth/demo-login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });

      if (demoRes.ok) {
        const data = await demoRes.json();
        if (data.user) {
          set({
            user: data.user as AuthUser,
            isAuthenticated: true,
            isLoading: false,
          });
          return;
        }
      }

      if (demoRes.status === 401) {
        throw new Error("Invalid email or password");
      }

      // Demo mode not active — fall back to Better Auth
      const { authClient } = await import("@/lib/auth-client");
      const { data, error } = await authClient.signIn.email({
        email,
        password,
      });

      if (error) {
        throw new Error(error.message || "Login failed");
      }

      if (data?.user) {
        set({
          user: data.user as AuthUser,
          isAuthenticated: true,
          isLoading: false,
        });
      }
    } catch (err: unknown) {
      const message =
        err instanceof Error ? err.message : "Login failed";
      set({ error: message, isLoading: false });
      throw err;
    }
  },

  register: async (
    email: string,
    name: string,
    password: string,
    inviteCode?: string
  ) => {
    set({ isLoading: true, error: null });
    try {
      const { authClient } = await import("@/lib/auth-client");
      const signUpBody: Record<string, string> = { email, password, name };
      if (inviteCode) signUpBody.invite_code = inviteCode;
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const { data, error } = await (authClient.signUp.email as any)(signUpBody);

      if (error) {
        throw new Error(error.message || "Registration failed");
      }

      if (data?.user) {
        set({
          user: data.user as AuthUser,
          isAuthenticated: true,
          isLoading: false,
        });
      }
    } catch (err: unknown) {
      const message =
        err instanceof Error ? err.message : "Registration failed";
      set({ error: message, isLoading: false });
      throw err;
    }
  },

  logout: async () => {
    try {
      // Clear demo cookie
      document.cookie = "demo-session=; path=/; max-age=0";
      // Also try Better Auth signout
      const { authClient } = await import("@/lib/auth-client");
      await authClient.signOut();
    } catch {
      // Ignore logout errors
    }
    // Purge all per-user React Query cache so stale data is never shown
    // to the next user who logs in on the same browser session.
    queryClient.clear();
    set({ user: null, isAuthenticated: false });
  },

  fetchUser: async () => {
    set({ isLoading: true });
    try {
      // Try demo session first
      const demoRes = await fetch("/api/auth/demo-session");
      if (demoRes.ok) {
        const data = await demoRes.json();
        if (data.user) {
          set({
            user: data.user as AuthUser,
            isAuthenticated: true,
            isLoading: false,
          });
          return;
        }
      }

      // Fall back to Better Auth session
      const { authClient } = await import("@/lib/auth-client");
      const { data } = await authClient.getSession();
      if (data?.user) {
        set({
          user: data.user as AuthUser,
          isAuthenticated: true,
          isLoading: false,
        });
      } else {
        set({
          user: null,
          isAuthenticated: false,
          isLoading: false,
        });
      }
    } catch {
      set({
        user: null,
        isAuthenticated: false,
        isLoading: false,
      });
    }
  },

  clearError: () => set({ error: null }),
}));
