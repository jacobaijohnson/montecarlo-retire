import { QueryClient } from "@tanstack/react-query";

/**
 * Module-level QueryClient singleton.
 *
 * Shared between the React Query provider (providers.tsx) and the auth store
 * (auth-store.ts) so that logout can call queryClient.clear() to purge all
 * per-user cached data without passing the client through props or context.
 */
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60 * 1000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});
