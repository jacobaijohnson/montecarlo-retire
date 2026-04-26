import { NextRequest, NextResponse } from "next/server";
import { timingSafeEqual } from "crypto";
import { buildDemoCookieValue } from "../_helpers";

/**
 * POST /api/demo/auth/login
 *
 * Demo-mode login endpoint, isolated to the /demo route subtree.
 * Only active when NEXT_PUBLIC_DEMO_MODE=true is set at build time.
 *
 * The demo session cookie is:
 *   - HMAC-signed (sha256 keyed with BETTER_AUTH_SECRET or DEMO_COOKIE_SECRET)
 *   - httpOnly: true  (not readable by JS)
 *   - secure: true    (HTTPS only in production)
 *   - sameSite: strict
 *
 * Refs: Frontend review §Critical 1
 */

export async function POST(req: NextRequest) {
  if (process.env.NEXT_PUBLIC_DEMO_MODE !== "true") {
    return NextResponse.json({ error: "Not found" }, { status: 404 });
  }

  const body = await req.json();
  const { email, password } = body;

  const adminEmail = process.env.ADMIN_EMAIL || "";
  const adminPassword = process.env.ADMIN_PASSWORD || "";

  if (!adminEmail || !adminPassword) {
    return NextResponse.json(
      { error: "Demo mode is not configured" },
      { status: 503 }
    );
  }

  // Constant-time comparison to prevent timing attacks on credentials
  const emailBuf = Buffer.from(String(email));
  const adminEmailBuf = Buffer.from(adminEmail);
  const passwordBuf = Buffer.from(String(password));
  const adminPasswordBuf = Buffer.from(adminPassword);

  const emailMatch =
    emailBuf.length === adminEmailBuf.length &&
    timingSafeEqual(emailBuf, adminEmailBuf);
  const passwordMatch =
    passwordBuf.length === adminPasswordBuf.length &&
    timingSafeEqual(passwordBuf, adminPasswordBuf);

  if (emailMatch && passwordMatch) {
    const user = {
      id: "demo-admin-001",
      email: adminEmail,
      name: process.env.ADMIN_NAME || "Admin",
      role: "admin",
      emailVerified: true,
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
    };

    const cookieValue = buildDemoCookieValue(user);

    const response = NextResponse.json({ user });

    response.cookies.set("__demo_session", cookieValue, {
      httpOnly: true,
      secure: process.env.NODE_ENV === "production",
      sameSite: "strict",
      path: "/",
      maxAge: 7 * 24 * 60 * 60,
    });

    return response;
  }

  return NextResponse.json({ error: "Invalid credentials" }, { status: 401 });
}
