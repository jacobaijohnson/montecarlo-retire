import { NextRequest, NextResponse } from "next/server";
import { getPool, requireAuth } from "@/lib/db";

/**
 * User Profile API (All Roles)
 *
 * GET  /api/profile  — Get current user's profile
 * PATCH /api/profile — Update display name
 *
 * Supports demo mode (DEMO_MODE=true) for testing without PostgreSQL.
 */

// --- Demo mode helpers ---
function getDemoUser(req: NextRequest) {
  const cookie = req.cookies.get("demo-session");
  if (!cookie?.value) return null;
  try {
    return JSON.parse(cookie.value);
  } catch {
    return null;
  }
}

export async function GET(req: NextRequest) {
  // Demo mode
  if (process.env.DEMO_MODE === "true") {
    const user = getDemoUser(req);
    if (!user) {
      return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
    }
    return NextResponse.json({
      profile: {
        id: user.id,
        name: user.name,
        email: user.email,
        role: user.role || "admin",
        createdAt: user.createdAt || new Date().toISOString(),
      },
    });
  }

  // Production
  let user: { userId: string };
  try {
    user = await requireAuth();
  } catch {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  const pool = getPool();
  const result = await pool.query(
    'SELECT id, name, email, role, "createdAt" FROM "user" WHERE id = $1',
    [user.userId]
  );

  if (result.rows.length === 0) {
    return NextResponse.json({ error: "User not found" }, { status: 404 });
  }

  const row = result.rows[0];
  return NextResponse.json({
    profile: {
      id: row.id,
      name: row.name,
      email: row.email,
      role: row.role || "user",
      createdAt: row.createdAt,
    },
  });
}

export async function PATCH(req: NextRequest) {
  // Demo mode — acknowledge update
  if (process.env.DEMO_MODE === "true") {
    const body = await req.json();
    return NextResponse.json({
      profile: {
        id: "demo-admin-001",
        name: body.name || "Admin",
        email: process.env.ADMIN_EMAIL || "admin",
        role: "admin",
        createdAt: new Date().toISOString(),
      },
      success: true,
    });
  }

  // Production
  let user: { userId: string };
  try {
    user = await requireAuth();
  } catch {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  const body = await req.json();
  const updates: string[] = [];
  const values: (string | null)[] = [];
  let paramIndex = 1;

  if (body.name !== undefined) {
    updates.push(`name = $${paramIndex++}`);
    values.push(String(body.name).slice(0, 255)); // Length limit
  }
  if (body.display_name !== undefined) {
    updates.push(`display_name = $${paramIndex++}`);
    values.push(String(body.display_name).slice(0, 255)); // Length limit
  }

  if (updates.length === 0) {
    return NextResponse.json({ error: "No fields to update" }, { status: 400 });
  }

  const pool = getPool();
  values.push(user.userId);
  await pool.query(
    `UPDATE "user" SET ${updates.join(", ")} WHERE id = $${paramIndex}`,
    values
  );

  return NextResponse.json({ success: true });
}
