import { NextRequest, NextResponse } from "next/server";
import { randomBytes } from "crypto";
import { getPool, requireAdmin } from "@/lib/db";

/**
 * Admin Invite Code Management
 *
 * Invite codes are:
 *   - Single-use: burned immediately when a user registers with it
 *   - Time-limited: expires after INVITE_CODE_EXPIRY_HOURS (default 72h)
 *   - Whichever comes first
 *
 * GET  /api/admin/invites  — List all invite codes (with status)
 * POST /api/admin/invites  — Generate a new invite code
 */

const INVITE_CODE_EXPIRY_HOURS = parseInt(
  process.env.INVITE_CODE_EXPIRY_HOURS || "72",
  10
);

/** Generate a short, human-friendly invite code (e.g., "RTR-A3F8-K9M2") */
function generateInviteCode(): string {
  const bytes = randomBytes(6);
  const hex = bytes.toString("hex").toUpperCase();
  return `RTR-${hex.slice(0, 4)}-${hex.slice(4, 8)}`;
}

// --- Ensure invite_codes table exists (lazy singleton) ---
let _tableReady = false;
async function ensureTable() {
  if (_tableReady) return;
  const pool = getPool();
  await pool.query(`
    CREATE TABLE IF NOT EXISTS invite_codes (
      id            SERIAL PRIMARY KEY,
      code          VARCHAR(64) UNIQUE NOT NULL,
      created_by    VARCHAR(255) NOT NULL,
      created_at    TIMESTAMP DEFAULT NOW(),
      expires_at    TIMESTAMP,
      used          BOOLEAN DEFAULT FALSE,
      used_by       VARCHAR(255),
      used_at       TIMESTAMP,
      label         VARCHAR(255)
    )
  `);
  _tableReady = true;
}

// GET: List all invite codes
export async function GET() {
  try {
    await requireAdmin();
  } catch {
    return NextResponse.json({ error: "Unauthorized" }, { status: 403 });
  }

  const pool = getPool();
  await ensureTable();

  const result = await pool.query(
    `SELECT
      id, code, created_by, created_at, expires_at,
      used, used_by, used_at, label,
      CASE
        WHEN used = true THEN 'used'
        WHEN expires_at IS NOT NULL AND expires_at < NOW() THEN 'expired'
        ELSE 'active'
      END as status
    FROM invite_codes
    ORDER BY created_at DESC`
  );

  return NextResponse.json({ invites: result.rows });
}

// POST: Generate a new invite code
export async function POST(req: NextRequest) {
  let adminEmail: string;
  try {
    const admin = await requireAdmin();
    // Get admin email for created_by field
    const { auth } = await import("@/lib/auth");
    const { headers } = await import("next/headers");
    const session = await auth.api.getSession({ headers: await headers() });
    adminEmail = session?.user?.email || admin.userId;
  } catch {
    return NextResponse.json({ error: "Unauthorized" }, { status: 403 });
  }

  const pool = getPool();
  await ensureTable();

  let label: string | null = null;
  let expiryHours = INVITE_CODE_EXPIRY_HOURS;

  try {
    const body = await req.json();
    label = body.label || null;
    if (body.expiryHours && typeof body.expiryHours === "number") {
      expiryHours = body.expiryHours;
    }
  } catch {
    // No body or invalid JSON — use defaults
  }

  const code = generateInviteCode();
  const expiresAt = new Date(Date.now() + expiryHours * 60 * 60 * 1000);

  await pool.query(
    `INSERT INTO invite_codes (code, created_by, expires_at, label)
     VALUES ($1, $2, $3, $4)`,
    [code, adminEmail, expiresAt, label]
  );

  return NextResponse.json({
    invite: {
      code,
      createdBy: adminEmail,
      expiresAt: expiresAt.toISOString(),
      expiryHours,
      label,
      status: "active",
    },
  });
}
