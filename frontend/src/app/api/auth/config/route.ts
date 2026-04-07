import { NextResponse } from "next/server";
import { getPool } from "@/lib/db";

/**
 * GET /api/auth/config
 *
 * Returns the current registration policy so the frontend can adapt.
 * In demo mode, returns a gated config so you can see all the UI states.
 * In production, reads from the database.
 *
 * This is a public endpoint — no auth required.
 */

export async function GET() {
  // Demo mode — return a realistic config without touching the DB
  if (process.env.DEMO_MODE === "true") {
    return NextResponse.json({
      registration_open: true,
      gates: ["invite", "allowlist"],
      requires_approval: true,
    });
  }

  // Production — read from database
  try {
    const pool = getPool();

    const DEFAULTS: Record<string, string> = {
      registration_mode: "closed",
      gates_allowlist: "false",
      gates_invite: "false",
      gates_approval: "false",
    };

    let settings = { ...DEFAULTS };
    try {
      const result = await pool.query(
        "SELECT key, value FROM app_settings WHERE key = ANY($1)",
        [Object.keys(DEFAULTS)]
      );
      for (const row of result.rows) {
        settings[row.key] = row.value;
      }
    } catch {
      // DB not ready — use defaults
    }

    const isClosed = settings.registration_mode === "closed";
    const gateAllowlist = settings.gates_allowlist === "true";
    const gateInvite = settings.gates_invite === "true";
    const gateApproval = settings.gates_approval === "true";

    const gates: string[] = [];
    if (gateAllowlist) gates.push("allowlist");
    if (gateInvite) gates.push("invite");

    return NextResponse.json({
      registration_open: !isClosed,
      gates,
      requires_approval: gateApproval,
    });
  } catch {
    return NextResponse.json({
      registration_open: false,
      gates: [],
      requires_approval: false,
    });
  }
}
