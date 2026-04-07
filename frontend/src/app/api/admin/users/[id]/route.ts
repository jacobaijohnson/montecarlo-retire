import { NextRequest, NextResponse } from "next/server";
import { getPool, requireAdmin } from "@/lib/db";

/**
 * Admin User Actions
 *
 * PATCH /api/admin/users/[id]
 *   Body: { action: "approve" | "reject" | "ban" | "unban" | "set_role", role?: string }
 *
 * DELETE /api/admin/users/[id]
 *   Remove a user entirely
 *
 * Supports demo mode.
 */

export async function PATCH(
  req: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  const body = await req.json();
  const action = body.action as string;

  // Demo mode — acknowledge all actions
  if (process.env.DEMO_MODE === "true") {
    return NextResponse.json({
      success: true,
      action,
      userId: id,
      role: body.role || undefined,
      demo: true,
    });
  }

  // Production — verify admin
  try {
    await requireAdmin();
  } catch {
    return NextResponse.json({ error: "Unauthorized" }, { status: 403 });
  }

  const pool = getPool();

  switch (action) {
    case "approve": {
      await pool.query(
        'UPDATE "user" SET banned = false, "banReason" = NULL WHERE id = $1',
        [id]
      );
      return NextResponse.json({ success: true, action: "approved" });
    }
    case "reject": {
      await pool.query('DELETE FROM "session" WHERE "userId" = $1', [id]);
      await pool.query('DELETE FROM "account" WHERE "userId" = $1', [id]);
      await pool.query('DELETE FROM "user" WHERE id = $1', [id]);
      return NextResponse.json({ success: true, action: "rejected" });
    }
    case "ban": {
      const reason = body.reason || "Banned by admin";
      await pool.query(
        'UPDATE "user" SET banned = true, "banReason" = $1 WHERE id = $2',
        [reason, id]
      );
      return NextResponse.json({ success: true, action: "banned" });
    }
    case "unban": {
      await pool.query(
        'UPDATE "user" SET banned = false, "banReason" = NULL WHERE id = $1',
        [id]
      );
      return NextResponse.json({ success: true, action: "unbanned" });
    }
    case "set_role": {
      const role = body.role as string;
      if (!role || !["admin", "trusted", "user"].includes(role)) {
        return NextResponse.json(
          { error: "Invalid role. Must be 'admin', 'trusted', or 'user'." },
          { status: 400 }
        );
      }
      await pool.query('UPDATE "user" SET role = $1 WHERE id = $2', [role, id]);
      return NextResponse.json({ success: true, action: "role_updated", role });
    }
    default:
      return NextResponse.json(
        { error: "Unknown action" },
        { status: 400 }
      );
  }
}

export async function DELETE(
  req: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;

  if (process.env.DEMO_MODE === "true") {
    return NextResponse.json({ deleted: true, userId: id, demo: true });
  }

  // Production — verify admin
  try {
    await requireAdmin();
  } catch {
    return NextResponse.json({ error: "Unauthorized" }, { status: 403 });
  }

  const pool = getPool();
  await pool.query('DELETE FROM "session" WHERE "userId" = $1', [id]);
  await pool.query('DELETE FROM "account" WHERE "userId" = $1', [id]);
  await pool.query('DELETE FROM "user" WHERE id = $1', [id]);

  return NextResponse.json({ deleted: true });
}
