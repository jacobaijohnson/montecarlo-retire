import { NextRequest, NextResponse } from "next/server";

/**
 * CSP Nonce Middleware
 *
 * Generates a cryptographically random nonce for every page request and
 * attaches a Content-Security-Policy header that uses it in place of
 * 'unsafe-inline' / 'unsafe-eval'.
 *
 * The nonce is stored on the incoming request via the `x-nonce` header so
 * that the root layout (src/app/layout.tsx) can read it with
 * `headers()` from `next/headers` and pass it to <Script nonce={nonce}>.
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
    // No unsafe-eval, no unsafe-inline — only scripts with the per-request nonce
    `script-src 'self' 'nonce-${nonce}'`,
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

  // Forward the nonce to the Next.js App Router via request headers
  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);

  const response = NextResponse.next({
    request: { headers: requestHeaders },
  });

  // Set the nonce-bearing CSP on the response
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
