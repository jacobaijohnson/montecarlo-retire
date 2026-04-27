import { NextRequest, NextResponse } from "next/server";

/**
 * CSP Nonce Middleware
 *
 * Generates a cryptographically random nonce for every page request and
 * attaches a Content-Security-Policy header that uses it in place of
 * 'unsafe-inline' / 'unsafe-eval'.
 *
 * The nonce is forwarded to the Next.js renderer in TWO ways:
 *
 *   1. **Request header `content-security-policy`** — Next.js App Router
 *      reads this during SSR (in `app-render.js`) to extract the nonce via
 *      `getScriptNonceFromHeader()` and automatically inject it into all
 *      framework scripts, inline RSC payloads, and preload hints.
 *
 *   2. **Request header `x-nonce`** — Available to Server Components via
 *      `headers()` from `next/headers` for any custom `<Script nonce={…}>`
 *      usage in layouts or pages.
 *
 * The same CSP string is also set on the **response** so the browser
 * enforces the policy.
 *
 * API routes and static assets are excluded from nonce injection because
 * they don't execute inline scripts — the static fallback CSP in
 * next.config.js applies instead.
 *
 * Refs: Frontend review §Critical 3
 */

export function middleware(request: NextRequest) {
  // Generate a per-request nonce (128 bits of entropy, base64url-encoded)
  const nonce = Buffer.from(crypto.randomUUID()).toString("base64url");

  const csp = [
    "default-src 'self'",
    // No unsafe-eval, no unsafe-inline — only scripts with the per-request nonce.
    // 'strict-dynamic' allows nonce'd scripts to load additional scripts (e.g.
    // Next.js chunks loaded by the bootstrap script).
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'`,
    // unsafe-inline kept for Tailwind v4 inline styles (known relaxation)
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self' data:",
    `connect-src 'self' ${process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}`,
    "frame-ancestors 'none'",
    "base-uri 'self'",
    "object-src 'none'",
    "form-action 'self'",
  ].join("; ");

  // Forward nonce + CSP to the Next.js App Router via request headers.
  // Next.js reads `content-security-policy` from the *request* headers
  // during SSR to extract the nonce and inject it into all inline scripts.
  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  requestHeaders.set("content-security-policy", csp);

  const response = NextResponse.next({
    request: { headers: requestHeaders },
  });

  // Set the same nonce-bearing CSP on the response for browser enforcement
  response.headers.set("Content-Security-Policy", csp);

  return response;
}

export const config = {
  matcher: [
    /*
     * Match all request paths EXCEPT:
     * - _next/static  (static files)
     * - _next/image   (image optimisation)
     * - favicon.ico
     * - api routes (get the static fallback CSP from next.config.js)
     */
    "/((?!_next/static|_next/image|favicon\\.ico|api/).*)",
  ],
};
