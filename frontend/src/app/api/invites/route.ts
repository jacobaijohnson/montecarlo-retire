import { NextRequest, NextResponse } from "next/server";
import { randomBytes } from "crypto";
import { getPool, requireAuth } from "@/lib/db";

/**
 * Invite Code Management (for Admin and Trusted users)
 *
 * GET  /api/invites  — List invite codes
 * POST /api/invites  — Generate a new invite code
 *
 * Supports demo mode with in-memory invite storage.
 */

function generateInviteCode(): string {
  const bytes = randomBytes(6);
  const hex = bytes.toString("hex").toUpperCase();
  return `RTR-${hex.slice(0, 4)}-${hex.slice(4, 8)}`;
}

// In-memory demo invites
const demoInvites: Array<{
  id: number;
  code: string;
  created_by: string;
  created_at: string;
  expires_at: string;
  used: boolean;
  used_by: string | null;
  used_at: string | null;
  label: string | null;
  status: string;
}> = [
  {
    id: 1,
    code: "RTR-A1B2-C3D4",
    created_by: "admin",
    created_at: new Date(Date.now() - 2 * 86400000).toISOString(),
    expires_at: new Date(Date.now() + 1 * 86400000).toISOString(),
    used: false,
    used_by: null,
    used_at: null,
    label: "For team member",
    status: "active",
  },
  {
    id: 2,
    code: "RTR-E5F6-G7H8",
    created_by: "admin",
    created_at: new Date(Date.now() - 10 * 86400000).toISOString(),
    expires_at: new Date(Date.now() - 7 * 86400000).toISOString(),
    used: true,
    used_by: "jane@example.com",
    used_at: new Date(Date.now() - 7 * 86400000).toISOString(),
    label: "Jane's invite",
    status: "used",
  },
];
let demoIdCounter = 3;

// --- Ensure invite_codes table exists (lazy singleton) ---
let _tableReady = false;
async function ensureInviteTable() {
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

// GET: List invite codes
export async function GET() {
  if (process.env.DEMO_MODE === "true") {
    return NextResponse.json({ invites: demoInvites });
  }

  // Production — require admin or trusted role
  let user: { userId: string; email: string; role: string };
  try {
    user = await requireAuth();
  } catch {
    return NextResponse.json({ error: "Unauthorized" }, { status: 403 });
  }

  if (user.role === "user") {
    return NextResponse.json({ error: "Unauthorized" }, { status: 403 });
  }

  const pool = getPool();
  await ensureInviteTable();

  let query: string;
  let params: string[];

  if (user.role === "admin") {
    query = `
      SELECT id, code, created_by, created_at, expires_at,
             used, used_by, used_at, label,
             CASE
               WHEN used = true THEN 'used'
               WHEN expires_at IS NOT NULL AND expires_at < NOW() THEN 'expired'
               ELSE 'active'
             END as status
      FROM invite_codes ORDER BY created_at DESC
    `;
    params = [];
  } else {
    query = `
      SELECT id, code, created_by, created_at, expires_at,
             used, used_by, used_at, label,
             CASE
               WHEN used = true THEN 'used'
               WHEN expires_at IS NOT NULL AND expires_at < NOW() THEN 'expired'
               ELSE 'active'
             END as status
      FROM invite_codes WHERE created_by = $1 ORDER BY created_at DESC
    `;
    params = [user.email];
  }

  const result = await pool.query(query, params);
  return NextResponse.json({ invites: result.rows });
}

// POST: Generate a new invite code
export async function POST(req: NextRequest) {
  if (process.env.DEMO_MODE === "true") {
    let label: string | null = null;
    let expiryHours = 72;
    try {
      const body = await req.json();
      label = body.label || null;
      if (body.expiryHours) expiryHours = body.expiryHours;
    } catch {
      // no body
    }

    const code = generateInviteCode();
    const expiresAt = new Date(Date.now() + expiryHours * 60 * 60 * 1000);
    const invite = {
      id: demoIdCounter++,
      code,
      created_by: "admin",
      created_at: new Date().toISOString(),
      expires_at: expiresAt.toISOString(),
      used: false,
      used_by: null,
      used_at: null,
      label,
      status: "active",
    };
    demoInvites.unshift(invite);
    return NextResponse.json({ invite });
  }

  // Production — require admin or trusted role
  let user: { userId: string; email: string; role: string };
  try {
    user = await requireAuth();
  } catch {
    return NextResponse.json({ error: "Unauthorized" }, { status: 403 });
  }

  if (user.role === "user") {
    return NextResponse.json({ error: "Unauthorized" }, { status: 403 });
  }

  const pool = getPool();
  await ensureInviteTable();

  let label: string | null = null;
  let expiryHoursOverride: number | null = null;
  try {
    const body = await req.json();
    label = body.label || null;
    if (body.expiryHours && typeof body.expiryHours === "number") {
      expiryHoursOverride = body.expiryHours;
    }
  } catch {
    // no body
  }

  let configuredExpiry = 72;
  try {
    const result = await pool.query(
      "SELECT value FROM app_settings WHERE key = 'invite_expiry_hours'"
    );
    if (result.rows.length > 0) {
      configuredExpiry = parseInt(result.rows[0].value, 10) || 72;
    }
  } catch {
    // default
  }
  const expiryHours = expiryHoursOverride ?? configuredExpiry;

  const code = generateInviteCode();
  const expiresAt = new Date(Date.now() + expiryHours * 60 * 60 * 1000);

  await pool.query(
    `INSERT INTO invite_codes (code, created_by, expires_at, label)
     VALUES ($1, $2, $3, $4)`,
    [code, user.email, expiresAt, label]
  );

  return NextResponse.json({
    invite: {
      code,
      createdBy: user.email,
      expiresAt: expiresAt.toISOString(),
      expiryHours,
      label,
      status: "active",
    },
  });
}
