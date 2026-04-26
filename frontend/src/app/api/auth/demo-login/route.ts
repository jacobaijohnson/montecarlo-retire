import { NextResponse } from "next/server";

/**
 * /api/auth/demo-login has been removed.
 *
 * Demo authentication has been moved to the isolated /demo route subtree.
 * See /api/demo/auth/login instead.
 *
 * Refs: Frontend review §Critical 1
 */
export async function POST() {
  return NextResponse.json({ error: "Gone" }, { status: 410 });
}
