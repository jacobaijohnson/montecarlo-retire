import { createAuthClient } from "better-auth/react";
import { jwtClient } from "better-auth/client/plugins";
import { adminClient } from "better-auth/client/plugins";

/**
 * Better Auth client-side configuration.
 *
 * Provides React hooks for authentication:
 *   - useSession(): Get current session and user data
 *   - signIn.email(): Sign in with email/password
 *   - signUp.email(): Register with email/password
 *   - signOut(): Sign out and clear session
 *   - token(): Get a JWT for FastAPI backend calls
 *   - admin.*: Admin user management (if user has admin role)
 */
export const authClient = createAuthClient({
  // When NEXT_PUBLIC_APP_URL is unset/empty, omit baseURL so Better Auth
  // falls back to window.location.origin (works for any deployment URL).
  ...(process.env.NEXT_PUBLIC_APP_URL ? { baseURL: process.env.NEXT_PUBLIC_APP_URL } : {}),

  plugins: [
    jwtClient({
      jwks: { jwksPath: "/.well-known/jwks.json" },
    }),
    adminClient(),
  ],
});

export const {
  useSession,
  signIn,
  signUp,
  signOut,
} = authClient;
