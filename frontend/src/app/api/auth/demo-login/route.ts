import { NextRequest, NextResponse } from "next/server";

/**
 * POST /api/auth/demo-login
 *
 * Demo-mode login endpoint. Validates credentials against ADMIN_EMAIL
 * and ADMIN_PASSWORD env vars (the same ones used in Docker .env).
 * Sets a demo session cookie so the rest of the app works without
 * a PostgreSQL database.
 *
 * This endpoint is ONLY active when DEMO_MODE=true.
 */
export async function POST(req: NextRequest) {
  if (process.env.DEMO_MODE !== "true") {
    return NextResponse.json(
      { error: "Demo mode is not enabled" },
      { status: 404 }
    );
  }

  const body = await req.json();
  const { email, password } = body;

  const adminEmail = process.env.ADMIN_EMAIL || "";
  const adminPassword = process.env.ADMIN_PASSWORD || "";

  if (email === adminEmail && password === adminPassword) {
    const user = {
      id: "demo-admin-001",
      email: adminEmail,
      name: process.env.ADMIN_NAME || "Admin",
      role: "admin",
      emailVerified: true,
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
    };

    const response = NextResponse.json({
      user,
      session: {
        id: "demo-session-001",
        userId: user.id,
        token: "demo-token",
        expiresAt: new Date(Date.now() + 7 * 24 * 60 * 60 * 1000).toISOString(),
      },
    });

    // Set a demo session cookie
    response.cookies.set("demo-session", JSON.stringify(user), {
      httpOnly: false, // Needs to be readable by client for demo
      path: "/",
      maxAge: 7 * 24 * 60 * 60,
      sameSite: "lax",
    });

    return response;
  }

  return NextResponse.json(
    { error: "Invalid credentials" },
    { status: 401 }
  );
}
