import { auth } from "@/lib/auth";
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
 */
export const { GET, POST } = toNextJsHandler(auth);
