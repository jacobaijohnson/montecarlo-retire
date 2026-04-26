import { NextRequest, NextResponse } from "next/server";
import { verifyDemoCookie } from "../_helpers";

/**
 * GET /api/demo/auth/session
 *
 * Returns the current demo session after verifying the HMAC-signed cookie.
 * Only active when NEXT_PUBLIC_DEMO_MODE=true is set at build time.
 *
 * Refs: Frontend review §Critical 1
 */
export async function GET(req: NextRequest) {
  if (process.env.NEXT_PUBLIC_DEMO_MODE !== "true") {
    return NextResponse.json({ user: null }, { status: 404 });
  }

  const cookie = req.cookies.get("__demo_session");
  if (!cookie?.value) {
    return NextResponse.json({ user: null });
  }

  const user = verifyDemoCookie(cookie.value);
  if (!user) {
    // Invalid or tampered cookie — clear it
    const response = NextResponse.json({ user: null });
    response.cookies.set("__demo_session", "", {
      httpOnly: true,
      secure: process.env.NODE_ENV === "production",
      sameSite: "strict",
      path: "/",
      maxAge: 0,
    });
    return response;
  }

  return NextResponse.json({ user });
}
