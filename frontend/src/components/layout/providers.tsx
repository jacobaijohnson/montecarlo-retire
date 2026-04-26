"use client";

import { QueryClientProvider } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useRouter, usePathname } from "next/navigation";
import { Toaster } from "sonner";
import { queryClient } from "@/lib/query-client";
import { useAuthStore } from "@/lib/store/auth-store";

/**
 * AuthInitializer checks for an existing Better Auth session on mount.
 *
 * Better Auth uses secure httpOnly cookies for session management,
 * so we call fetchUser() which internally calls authClient.getSession()
 * to check if the user has an active session. No localStorage needed.
 *
 * Also installs a listener for the `auth:expired` CustomEvent that the
 * Axios response interceptor dispatches on 401 responses. The handler
 * uses Next's router.replace so the redirect is soft and avoids a full
 * page reload. It is suppressed when already on /login.
 *
 * Refs: Frontend review §High 13
 */
function AuthInitializer({ children }: { children: React.ReactNode }) {
  const fetchUser = useAuthStore((s) => s.fetchUser);
  const isLoading = useAuthStore((s) => s.isLoading);
  const [initialized, setInitialized] = useState(false);
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    fetchUser().finally(() => setInitialized(true));
  }, [fetchUser]);

  // F) Listen for auth:expired events dispatched by the Axios interceptor.
  useEffect(() => {
    function handleAuthExpired() {
      // Suppress redirect when already on /login to avoid redirect loops
      if (pathname !== "/login") {
        router.replace("/login");
      }
    }

    window.addEventListener("auth:expired", handleAuthExpired);
    return () => {
      window.removeEventListener("auth:expired", handleAuthExpired);
    };
  }, [router, pathname]);

  if (!initialized || isLoading) {
    return (
      <div className="flex h-screen items-center justify-center bg-gray-950">
        <div className="flex flex-col items-center gap-4">
          <div className="h-8 w-8 animate-spin rounded-full border-2 border-emerald-500 border-t-transparent" />
          <p className="text-sm text-gray-400">Loading...</p>
        </div>
      </div>
    );
  }

  return <>{children}</>;
}

export function Providers({ children }: { children: React.ReactNode }) {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthInitializer>{children}</AuthInitializer>
      <Toaster richColors position="bottom-right" />
    </QueryClientProvider>
  );
}
