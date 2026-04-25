import { NextResponse } from "next/server";

/**
 * /api/auth/demo-session has been removed.
 *
 * Demo authentication has been moved to the isolated /demo route subtree.
 * See /api/demo/auth/session instead.
 *
 * Refs: Frontend review §Critical 1
 */
export async function GET() {
  return NextResponse.json({ user: null }, { status: 410 });
}
