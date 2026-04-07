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
 * Supports demo mode with mock user data.
 */

const demoUsers = [
  {
    id: "demo-admin-001",
    name: "Admin",
    email: "admin",
    role: "admin",
    banned: false,
    banReason: null,
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
    status: "active",
  },
  {
    id: "demo-user-002",
    name: "Jane Smith",
    email: "jane@example.com",
    role: "trusted",
    banned: false,
    banReason: null,
    createdAt: new Date(Date.now() - 7 * 86400000).toISOString(),
    updatedAt: new Date(Date.now() - 7 * 86400000).toISOString(),
    status: "active",
  },
  {
    id: "demo-user-003",
    name: "Bob Johnson",
    email: "bob@example.com",
    role: "user",
    banned: false,
    banReason: null,
    createdAt: new Date(Date.now() - 14 * 86400000).toISOString(),
    updatedAt: new Date(Date.now() - 14 * 86400000).toISOString(),
    status: "active",
  },
  {
    id: "demo-user-004",
    name: "Alice Pending",
    email: "alice@example.com",
    role: "user",
    banned: true,
    banReason: "pending_approval",
    createdAt: new Date(Date.now() - 1 * 86400000).toISOString(),
    updatedAt: new Date(Date.now() - 1 * 86400000).toISOString(),
    status: "pending",
  },
];

export async function GET(req: NextRequest) {
  // Demo mode
  if (process.env.DEMO_MODE === "true") {
    const status = req.nextUrl.searchParams.get("status");
    let filtered = demoUsers;
    if (status && status !== "all") {
      filtered = demoUsers.filter((u) => u.status === status);
    }
    return NextResponse.json({ users: filtered });
  }

  // Production — verify admin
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
