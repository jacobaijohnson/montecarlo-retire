import { NextRequest, NextResponse } from "next/server";

/**
 * POST /api/setup/create-admin
 *
 * Proxies to the backend's /api/v1/auth/setup/create-admin endpoint.
 * Creates the initial admin account during first-boot setup.
 *
 * SECURITY: The backend guards this — only works when NO admin exists.
 *
 * This proxy approach works in both:
 * - LSIO single-container mode (backend uses SQLite)
 * - docker-compose mode (backend uses PostgreSQL)
 *
 * Body: { email: string, password: string, name?: string }
 */
const BACKEND_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export async function POST(req: NextRequest) {
  try {
    const body = await req.json();
    const { email, password, name } = body;

    // Basic client-side validation before forwarding
    if (!email || !password) {
      return NextResponse.json(
        { error: "Email and password are required." },
        { status: 400 }
      );
    }

    if (password.length < 8) {
      return NextResponse.json(
        { error: "Password must be at least 8 characters." },
        { status: 400 }
      );
    }

    // Forward to backend
    const res = await fetch(`${BACKEND_URL}/api/v1/auth/setup/create-admin`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password, name }),
    });

    const data = await res.json();

    if (!res.ok) {
      // Forward the backend's error response
      const errorMessage =
        data?.detail || data?.error || "Failed to create admin account.";
      console.error("[Setup] Backend create-admin failed:", errorMessage);
      return NextResponse.json({ error: errorMessage }, { status: res.status });
    }

    return NextResponse.json(data);
  } catch (err: unknown) {
    const message =
      err instanceof Error ? err.message : "Unknown error during setup.";
    console.error("[Setup] Create admin failed:", message);
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
