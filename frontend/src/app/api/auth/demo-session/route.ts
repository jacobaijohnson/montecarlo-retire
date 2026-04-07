import { NextRequest, NextResponse } from "next/server";

/**
 * GET /api/auth/demo-session
 *
 * Returns the current demo session from the cookie.
 * Only active when DEMO_MODE=true.
 */
export async function GET(req: NextRequest) {
  if (process.env.DEMO_MODE !== "true") {
    return NextResponse.json({ user: null }, { status: 404 });
  }

  const cookie = req.cookies.get("demo-session");
  if (!cookie?.value) {
    return NextResponse.json({ user: null });
  }

  try {
    const user = JSON.parse(cookie.value);
    return NextResponse.json({
      user,
      session: {
        id: "demo-session-001",
        userId: user.id,
        token: "demo-token",
        expiresAt: new Date(Date.now() + 7 * 24 * 60 * 60 * 1000).toISOString(),
      },
    });
  } catch {
    return NextResponse.json({ user: null });
  }
}
