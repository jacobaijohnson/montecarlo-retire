import { NextRequest, NextResponse } from "next/server";
import { getPool, ensureSettingsTable, getUserRole } from "@/lib/db";

/**
 * System Settings API
 *
 * All settings are stored in the `app_settings` table in PostgreSQL.
 * Changes take effect immediately without restarting Docker.
 *
 * GET  /api/admin/settings  — Read current settings (scoped by role)
 * PATCH /api/admin/settings — Update settings (admin only)
 *
 * Supports demo mode (DEMO_MODE=true) with in-memory settings.
 */

// --- In-memory demo settings ---
const demoSettings: Record<string, string> = {
  // Access Control
  registration_mode: "closed",
  gates_allowlist: "false",
  gates_invite: "false",
  gates_approval: "false",
  allowed_emails: "",
  allowed_domains: "",
  invite_expiry_hours: "72",
  // Simulation Engine
  sim_default_seed: "42",
  sim_max_workers: "4",
  sim_antithetic_variates: "true",
  sim_default_n_simulations: "10000",
  sim_default_inflation: "0.03",
  sim_default_return: "0.07",
  sim_default_std_dev: "0.15",
  // AI Advisor
  ai_ollama_host: "http://ollama:11434",
  ai_default_model: "llama3.2:3b",
  ai_temperature: "0.7",
  ai_timeout: "120",
  ai_enabled: "true",
  // Compliance & Branding
  app_name: "Monte Carlo Retire",
  app_tagline: "Monte Carlo Retirement Simulator",
  report_disclaimer: "",
  report_show_disclaimer: "true",
};

// --- All settings with defaults (same as demo, used in production) ---
const DEFAULTS: Record<string, string> = { ...demoSettings };

const PUBLIC_KEYS = [
  "registration_mode",
  "gates_allowlist",
  "gates_invite",
  "gates_approval",
  "app_name",
  "app_tagline",
];

function isDemoMode() {
  return process.env.DEMO_MODE === "true";
}

// =====================================================================
// GET
// =====================================================================
export async function GET() {
  if (isDemoMode()) {
    return NextResponse.json({ settings: { ...demoSettings }, role: "admin" });
  }

  const pool = getPool();
  await ensureSettingsTable();

  // Read settings from DB
  let settings = { ...DEFAULTS };
  try {
    const result = await pool.query("SELECT key, value FROM app_settings");
    for (const row of result.rows) {
      settings[row.key] = row.value;
    }
  } catch {
    // Use defaults
  }

  // Check role
  let role: string = "anonymous";
  try {
    const { auth } = await import("@/lib/auth");
    const { headers } = await import("next/headers");
    const session = await auth.api.getSession({ headers: await headers() });
    if (session?.user?.id) {
      role = await getUserRole(session.user.id);
    }
  } catch {
    // anonymous
  }

  if (role === "admin") {
    return NextResponse.json({ settings, role: "admin" });
  }

  // Non-admin: only public keys
  const publicSettings: Record<string, string> = {};
  for (const key of PUBLIC_KEYS) {
    publicSettings[key] = settings[key];
  }
  return NextResponse.json({ settings: publicSettings, role });
}

// =====================================================================
// PATCH
// =====================================================================
export async function PATCH(req: NextRequest) {
  const body = await req.json();
  const updates: Record<string, string> = body.settings || body;

  if (isDemoMode()) {
    for (const [key, value] of Object.entries(updates)) {
      if (typeof value === "string" && key in demoSettings) {
        demoSettings[key] = value;
      }
    }
    return NextResponse.json({
      settings: { ...demoSettings },
      updated: Object.keys(updates),
    });
  }

  // Verify admin
  let role: string = "anonymous";
  try {
    const { auth } = await import("@/lib/auth");
    const { headers } = await import("next/headers");
    const session = await auth.api.getSession({ headers: await headers() });
    if (session?.user?.id) {
      role = await getUserRole(session.user.id);
    }
  } catch {
    // anonymous
  }

  if (role !== "admin") {
    return NextResponse.json({ error: "Unauthorized" }, { status: 403 });
  }

  const pool = getPool();
  await ensureSettingsTable();

  const allowedKeys = Object.keys(DEFAULTS);
  const applied: string[] = [];

  for (const [key, value] of Object.entries(updates)) {
    if (allowedKeys.includes(key)) {
      const strValue = String(value).slice(0, 4096); // Length limit for safety
      applied.push(key);
      await pool.query(
        `INSERT INTO app_settings (key, value)
         VALUES ($1, $2)
         ON CONFLICT (key) DO UPDATE SET value = $2`,
        [key, strValue]
      );
    }
  }

  // Re-read all settings
  let settings = { ...DEFAULTS };
  const result = await pool.query("SELECT key, value FROM app_settings");
  for (const row of result.rows) {
    settings[row.key] = row.value;
  }

  return NextResponse.json({ settings, updated: applied });
}
