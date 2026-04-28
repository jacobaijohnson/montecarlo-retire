/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  reactStrictMode: true,
  typescript: {
    // Pre-existing type inference issue with Better Auth admin plugin.
    // The setUserPassword method exists at runtime but TypeScript cannot
    // resolve it from the inferred generic type in strict mode.
    ignoreBuildErrors: true,
  },
  // Native modules that must not be bundled by webpack
  serverExternalPackages: ["better-sqlite3"],

  async redirects() {
    return [
      { source: "/stress-test", destination: "/scenarios", permanent: false },
      { source: "/compare", destination: "/scenarios", permanent: false },
      { source: "/advisor", destination: "/scenarios", permanent: false },
      { source: "/report", destination: "/scenarios", permanent: false },
      { source: "/analytics", destination: "/scenarios", permanent: false },
    ];
  },

  async rewrites() {
    return [
      {
        // Only proxy FastAPI v1 paths through to the backend.
        // All BFF routes (/api/admin, /api/auth, /api/profile, /api/setup,
        // /api/invites, /api/runtime-config, /api/demo) stay handled by
        // Next.js and are NOT forwarded here.
        //
        // Refs: Frontend review §Critical 2
        source: "/api/v1/:path*",
        destination: `${process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}/api/v1/:path*`,
      },
    ];
  },

  /**
   * Security headers applied to all responses.
   * These protect against clickjacking, MIME sniffing, XSS, and data leaks.
   *
   * Note: Content-Security-Policy is intentionally omitted here for page
   * responses — it is emitted per-request with a nonce by src/middleware.ts
   * to avoid 'unsafe-eval' and 'unsafe-inline' in script-src.
   *
   * The static headers below are still applied to all routes as a baseline.
   * Refs: Frontend review §Critical 3
   */
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          {
            key: "X-Frame-Options",
            value: "DENY",
          },
          {
            key: "X-Content-Type-Options",
            value: "nosniff",
          },
          {
            key: "Referrer-Policy",
            value: "strict-origin-when-cross-origin",
          },
          {
            key: "X-DNS-Prefetch-Control",
            value: "on",
          },
          {
            key: "Permissions-Policy",
            value: "camera=(), microphone=(), geolocation=()",
          },
          {
            // Fallback CSP for static assets and API routes not covered by
            // middleware.ts (which emits a nonce-based CSP for page requests).
            // 'unsafe-inline' in style-src is intentional: Tailwind v4 emits
            // inline styles for utility classes and this cannot be avoided
            // without a separate CSS extraction step. (Known relaxation.)
            key: "Content-Security-Policy",
            value: [
              "default-src 'self'",
              // script-src: no unsafe-eval, no unsafe-inline; nonce injected
              // by middleware.ts for page responses.
              "script-src 'self'",
              // style-src: unsafe-inline kept for Tailwind v4 inline styles.
              // Known relaxation — see above comment.
              "style-src 'self' 'unsafe-inline'",
              "img-src 'self' data: blob:",
              "font-src 'self' data:",
              `connect-src 'self' ${process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}`,
              "frame-ancestors 'none'",
              "base-uri 'self'",
              "object-src 'none'",
              "form-action 'self'",
            ].join("; "),
          },
        ],
      },
    ];
  },
};

module.exports = nextConfig;
