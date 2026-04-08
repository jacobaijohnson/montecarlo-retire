import { NextResponse } from "next/server";

/**
 * GET /api/setup/status
 *
 * Proxies to the backend's /api/v1/auth/setup/status endpoint.
 * Returns { setupRequired: boolean, hasAdmin: boolean }
 *
 * This proxy approach works in both:
 * - LSIO single-container mode (backend uses SQLite)
 * - docker-compose mode (backend uses PostgreSQL)
 */
const BACKEND_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export async function GET() {
  try {
    const res = await fetch(`${BACKEND_URL}/api/v1/auth/setup/status`, {
      cache: "no-store",
    });

    if (!res.ok) {
      console.error("[Setup] Backend status check failed:", res.status);
      // If backend is unreachable, assume setup is needed
      return NextResponse.json({ setupRequired: true, hasAdmin: false });
    }

    const data = await res.json();
    return NextResponse.json(data);
  } catch (err) {
    console.error("[Setup] Backend unreachable:", err);
    // If backend is down, assume setup is needed (will fail gracefully on create)
    return NextResponse.json({ setupRequired: true, hasAdmin: false });
  }
}
