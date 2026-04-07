import { NextRequest, NextResponse } from "next/server";
import { getPool, requireAdmin } from "@/lib/db";

/**
 * DELETE /api/admin/invites/[code]
 *
 * Revoke (delete) an invite code. Works on active or expired codes.
 * Used codes are kept for audit trail but can also be deleted.
 */

export async function DELETE(
  req: NextRequest,
  { params }: { params: Promise<{ code: string }> }
) {
  try {
    await requireAdmin();
  } catch {
    return NextResponse.json({ error: "Unauthorized" }, { status: 403 });
  }

  const { code } = await params;
  const pool = getPool();

  const result = await pool.query(
    "DELETE FROM invite_codes WHERE code = $1 RETURNING id",
    [code]
  );

  if (result.rowCount === 0) {
    return NextResponse.json(
      { error: "Invite code not found" },
      { status: 404 }
    );
  }

  return NextResponse.json({ deleted: true });
}
