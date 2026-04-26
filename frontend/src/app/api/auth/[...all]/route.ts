import { auth, ensureBootstrapped } from "@/lib/auth";
import { toNextJsHandler } from "better-auth/next-js";

/**
 * Next.js API route handler for Better Auth.
 *
 * This catch-all route handles all authentication endpoints:
 * - POST /api/auth/sign-up/email    → Register with email/password
 * - POST /api/auth/sign-in/email    → Sign in with email/password
 * - POST /api/auth/sign-out         → Sign out
 * - GET  /api/auth/get-session      → Get current session
 * - GET  /api/auth/token            → Get JWT for FastAPI
 * - GET  /api/auth/.well-known/jwks.json → JWKS public keys
 *
 * ensureBootstrapped() is called once on the first live request (deferred
 * from module load) so the admin account is lazily created in the background.
 * In Next.js App Router, route modules are evaluated on first request, so
 * calling it here (not at module load) is the correct deferral point.
 *
 * Refs: Frontend review §High 10
 */

// Kick off bootstrap on first import of this route module (first request).
// The returned promise is intentionally not awaited — bootstrap runs in the
// background and the auth handler proceeds immediately.
ensureBootstrapped().catch((err) =>
  console.error("[Auth] Bootstrap failed:", err)
);

export const { GET, POST } = toNextJsHandler(auth);
