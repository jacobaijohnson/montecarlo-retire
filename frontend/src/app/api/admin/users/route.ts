import { NextRequest, NextResponse } from "next/server";
import { getPool, requireAdmin } from "@/lib/db";

/**
 * Admin User Management
 *
 * GET /api/admin/users — List all users with their status
 *   Query params:
 *     ?status=pending  — only show pending approval users
 *     ?status=active   — only show active users
 *     ?status=banned   — only show banned users
 *
 * Refs: Frontend review §Critical 1
 */

export async function GET(req: NextRequest) {
  // Verify admin on every request — no demo short-circuit
  try {
    await requireAdmin();
  } catch {
    return NextResponse.json({ error: "Unauthorized" }, { status: 403 });
  }

  const pool = getPool();
  const { searchParams } = new URL(req.url);
  const statusFilter = searchParams.get("status");

  let query = `
    SELECT
      id, name, email, role, banned, "banReason",
      "createdAt", "updatedAt",
      CASE
        WHEN banned = true AND "banReason" = 'pending_approval' THEN 'pending'
        WHEN banned = true THEN 'banned'
        ELSE 'active'
      END as status
    FROM "user"
  `;

  const conditions: string[] = [];
  const params: string[] = [];

  if (statusFilter === "pending") {
    conditions.push(`banned = true AND "banReason" = 'pending_approval'`);
  } else if (statusFilter === "active") {
    conditions.push(`(banned = false OR banned IS NULL)`);
  } else if (statusFilter === "banned") {
    conditions.push(
      `banned = true AND ("banReason" IS NULL OR "banReason" != 'pending_approval')`
    );
  }

  if (conditions.length > 0) {
    query += ` WHERE ${conditions.join(" AND ")}`;
  }

  query += ` ORDER BY "createdAt" DESC`;

  const result = await pool.query(query, params);
  return NextResponse.json({ users: result.rows });
}
