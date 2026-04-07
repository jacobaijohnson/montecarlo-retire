/**
 * @jest-environment node
 */

/**
 * Tests for security headers configuration (next.config.js)
 *
 * These tests verify that the Next.js config includes all required
 * enterprise-grade security headers. We test the config directly
 * rather than making HTTP requests, since the headers are declarative.
 */

describe("Security Headers Configuration", () => {
  let nextConfig: {
    headers: () => Promise<
      Array<{
        source: string;
        headers: Array<{ key: string; value: string }>;
      }>
    >;
    output: string;
    reactStrictMode: boolean;
  };

  beforeAll(() => {
    // Load the Next.js config
    nextConfig = require("../next.config.js");
  });

  it("exports an async headers function", () => {
    expect(typeof nextConfig.headers).toBe("function");
  });

  it("applies headers to all routes", async () => {
    const headerConfig = await nextConfig.headers();
    expect(headerConfig).toHaveLength(1);
    expect(headerConfig[0].source).toBe("/(.*)");
  });

  it("includes X-Frame-Options: DENY to prevent clickjacking", async () => {
    const headerConfig = await nextConfig.headers();
    const headers = headerConfig[0].headers;
    const xfo = headers.find(
      (h: { key: string }) => h.key === "X-Frame-Options"
    );
    expect(xfo).toBeDefined();
    expect(xfo!.value).toBe("DENY");
  });

  it("includes X-Content-Type-Options: nosniff to prevent MIME sniffing", async () => {
    const headerConfig = await nextConfig.headers();
    const headers = headerConfig[0].headers;
    const xcto = headers.find(
      (h: { key: string }) => h.key === "X-Content-Type-Options"
    );
    expect(xcto).toBeDefined();
    expect(xcto!.value).toBe("nosniff");
  });

  it("includes Referrer-Policy for privacy", async () => {
    const headerConfig = await nextConfig.headers();
    const headers = headerConfig[0].headers;
    const rp = headers.find(
      (h: { key: string }) => h.key === "Referrer-Policy"
    );
    expect(rp).toBeDefined();
    expect(rp!.value).toBe("strict-origin-when-cross-origin");
  });

  it("includes Permissions-Policy to restrict device APIs", async () => {
    const headerConfig = await nextConfig.headers();
    const headers = headerConfig[0].headers;
    const pp = headers.find(
      (h: { key: string }) => h.key === "Permissions-Policy"
    );
    expect(pp).toBeDefined();
    expect(pp!.value).toContain("camera=()");
    expect(pp!.value).toContain("microphone=()");
    expect(pp!.value).toContain("geolocation=()");
  });

  it("includes Content-Security-Policy with frame-ancestors none", async () => {
    const headerConfig = await nextConfig.headers();
    const headers = headerConfig[0].headers;
    const csp = headers.find(
      (h: { key: string }) => h.key === "Content-Security-Policy"
    );
    expect(csp).toBeDefined();
    expect(csp!.value).toContain("frame-ancestors 'none'");
    expect(csp!.value).toContain("default-src 'self'");
    expect(csp!.value).toContain("base-uri 'self'");
  });

  it("uses standalone output for Docker compatibility", () => {
    expect(nextConfig.output).toBe("standalone");
  });

  it("has React strict mode enabled", () => {
    expect(nextConfig.reactStrictMode).toBe(true);
  });
});
