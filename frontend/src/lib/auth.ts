import { betterAuth } from "better-auth";
import { jwt, admin } from "better-auth/plugins";
import { getPool, getBetterAuthDb, isSqliteMode, ensureSettingsTable } from "./db";
import { sendEmail } from "./email";
import { resetPasswordText, resetPasswordHtml } from "./email-templates";

/**
 * Better Auth server-side configuration with Dynamic Access Control.
 *
 * DEFAULT: CLOSED. Only the admin account (from ADMIN_EMAIL / ADMIN_PASSWORD
 * env vars) can log in. The admin then opens registration from the Settings
 * panel in the UI, choosing which gates to enable.
 *
 * Registration policy is stored in the `app_settings` DB table so changes
 * take effect immediately without restarting Docker.
 *
 * ENTRY GATES (OR logic — user passes if they satisfy AT LEAST ONE):
 *   - allowlist : Email matches allowed_emails or allowed_domains
 *   - invite    : User provides a valid, unused, non-expired invite code
 *
 * POST-ENTRY GATE (applied on top if enabled):
 *   - approval  : Account created but held pending until admin approves
 *
 * Admin always bypasses all gates.
 *
 * Refs: Frontend review §Critical 1, §Critical 4, §High 10
 */

// ---------------------------------------------------------------------------
// E) Fail-loud on missing / weak BETTER_AUTH_SECRET
//
// We skip the check during Next.js production builds (when the runtime env
// vars are not injected) and during tests. In all other contexts — local dev
// and production runtime — a missing or too-short secret is a fatal error.
// ---------------------------------------------------------------------------
const _isBuildPhase = process.env.NEXT_PHASE === "phase-production-build";
const _isTest = process.env.NODE_ENV === "test";

if (!_isBuildPhase && !_isTest) {
  const secret = process.env.BETTER_AUTH_SECRET;
  if (!secret || secret.length < 32) {
    throw new Error(
      "[Auth] BETTER_AUTH_SECRET must be set to a random string of at least " +
        "32 characters. Generate one with: openssl rand -base64 32"
    );
  }
}

// ---------------------------------------------------------------------------
// E) Lazy pool — imported lazily inside functions so module load never
// creates a DB connection (avoids side effects at import time).
// ---------------------------------------------------------------------------

// --- Admin env vars (only thing in .env for auth) ---
const ADMIN_EMAIL = process.env.ADMIN_EMAIL || "";
const ADMIN_PASSWORD = process.env.ADMIN_PASSWORD || "";
const ADMIN_NAME = process.env.ADMIN_NAME || "Admin";

// --- Dynamic settings reader ---
const DEFAULTS: Record<string, string> = {
  registration_mode: "closed",
  gates_allowlist: "false",
  gates_invite: "false",
  gates_approval: "false",
  allowed_emails: "",
  allowed_domains: "",
  invite_expiry_hours: "72",
};

async function getSettings(): Promise<Record<string, string>> {
  const pool = getPool();
  try {
    await ensureSettingsTable();
    const result = await pool.query("SELECT key, value FROM app_settings");
    const dbSettings: Record<string, string> = {};
    for (const row of result.rows) {
      dbSettings[row.key] = row.value;
    }
    return { ...DEFAULTS, ...dbSettings };
  } catch {
    // DB not ready yet (e.g., during build) — return defaults
    return { ...DEFAULTS };
  }
}

// --- Helpers ---
function isAdminEmail(email: string): boolean {
  return (
    ADMIN_EMAIL !== "" &&
    email.toLowerCase() === ADMIN_EMAIL.toLowerCase()
  );
}

function isEmailOnAllowlist(
  email: string,
  allowedEmails: string[],
  allowedDomains: string[]
): boolean {
  const lower = email.toLowerCase();
  if (allowedEmails.includes(lower)) return true;
  const domain = "@" + lower.split("@")[1];
  return allowedDomains.includes(domain);
}

async function validateAndConsumeInvite(
  inviteCode: string,
  email: string
): Promise<boolean> {
  const pool = getPool();
  try {
    const result = await pool.query(
      `SELECT id FROM invite_codes
       WHERE code = $1
         AND used = false
         AND (expires_at IS NULL OR expires_at > NOW())`,
      [inviteCode]
    );
    if (result.rows.length === 0) return false;

    // Single-use: burn it immediately
    await pool.query(
      `UPDATE invite_codes
       SET used = true, used_by = $1, used_at = NOW()
       WHERE code = $2`,
      [email, inviteCode]
    );
    return true;
  } catch {
    return false;
  }
}

// ---------------------------------------------------------------------------
// E) Admin Bootstrap — deferred to first request
//
// Instead of running eagerly at module load (which fires a DB query before
// the server is fully initialised), bootstrapAdmin() is memoised and only
// executed on the first call that comes from a live request context.
// ---------------------------------------------------------------------------
let _bootstrapPromise: Promise<void> | null = null;

async function _doBootstrap(): Promise<void> {
  // Run Better Auth migrations to ensure tables exist (user, session, account, etc.)
  // This is idempotent — it only creates missing tables/columns.
  try {
    const { getMigrations } = await import("better-auth/db/migration");
    const { toBeCreated, runMigrations } = await getMigrations(auth.options);
    if (toBeCreated.length > 0) {
      console.log(`[Auth] Creating Better Auth tables: ${toBeCreated.map(t => t.table).join(", ")}`);
      await runMigrations();
      console.log("[Auth] Better Auth migrations complete.");
    }
  } catch (e) {
    console.error("[Auth] Migration failed:", e);
  }

  if (!ADMIN_EMAIL || !ADMIN_PASSWORD) return;
  const pool = getPool();

  try {
    const result = await pool.query(
      'SELECT id FROM "user" WHERE email = $1',
      [ADMIN_EMAIL.toLowerCase()]
    );
    if (result.rows.length === 0) {
      console.log(`[Auth] Bootstrapping admin account for ${ADMIN_EMAIL}...`);
      try {
        const response = await auth.api.signUpEmail({
          body: {
            email: ADMIN_EMAIL,
            password: ADMIN_PASSWORD,
            name: ADMIN_NAME,
          },
        });
        if (response?.user?.id) {
          await pool.query(
            'UPDATE "user" SET role = $1, banned = $2, "banReason" = NULL WHERE id = $3',
            ["admin", false, response.user.id]
          );
          console.log(`[Auth] Admin account created: ${ADMIN_EMAIL}`);
        }
      } catch (e) {
        console.error("[Auth] Failed to bootstrap admin:", e);
      }
    } else {
      console.log(`[Auth] Admin account already exists: ${ADMIN_EMAIL}`);
    }
  } catch (e) {
    console.error("[Auth] Admin bootstrap check failed:", e);
  }
}

/**
 * Call once per server lifetime (memoised).
 * Invoke from the first live request handler — e.g. the Better Auth
 * catch-all route — rather than at module load time.
 */
export function ensureBootstrapped(): Promise<void> {
  if (!_bootstrapPromise) {
    _bootstrapPromise = _doBootstrap();
  }
  return _bootstrapPromise;
}

// --- Better Auth Instance ---
export const auth = betterAuth({
  baseURL: process.env.BETTER_AUTH_URL || "http://localhost:3000",
  database: isSqliteMode() ? getBetterAuthDb() : getPool(),
  secret: process.env.BETTER_AUTH_SECRET,

  emailAndPassword: {
    enabled: true,
    minPasswordLength: 8,
    autoSignIn: true,
    sendResetPassword: async ({ user, url }) => {
      // D) Escape user.name before injecting into HTML; encode URL params
      void sendEmail({
        to: user.email,
        subject: "Reset your password — Monte Carlo Retire",
        text: resetPasswordText({ name: user.name, url }),
        html: resetPasswordHtml({ name: user.name, url }),
      });
    },
  },

  session: {
    expiresIn: 60 * 60 * 24 * 7,
    updateAge: 60 * 60 * 24,
    cookieCache: { enabled: true, maxAge: 60 * 5 },
  },

  user: {
    additionalFields: {
      role: {
        type: "string",
        defaultValue: "user",
        required: false,
      },
      display_name: {
        type: "string",
        required: false,
      },
      invite_code: {
        type: "string",
        required: false,
      },
    },
  },

  // ============================================================
  // Dynamic Registration Gate Enforcement
  //
  // Reads policy from the database on EVERY registration attempt,
  // so admin changes in the UI take effect immediately.
  //
  // Default: CLOSED (only admin bootstrap allowed)
  //
  // Logic:
  //   1. Admin email always passes
  //   2. If mode is "closed" → reject
  //   3. If mode is "gated" → check entry gates (OR logic)
  //   4. If approval gate is on → set pending
  // ============================================================
  databaseHooks: {
    user: {
      create: {
        before: async (user) => {
          // NOTE: ensureBootstrapped() is NOT called here to avoid deadlock.
          // It is already triggered by the catch-all route module on first
          // request (see src/app/api/auth/[...all]/route.ts line 26).

          const email = (user.email || "").toLowerCase();

          // Admin always passes all gates
          if (isAdminEmail(email)) {
            return { data: user };
          }

          // First-user bypass: allow sign-up when no users exist yet.
          // This supports the setup wizard flow where ADMIN_EMAIL is not set.
          try {
            const pool = getPool();
            const countResult = await pool.query('SELECT COUNT(*) as cnt FROM "user"');
            const userCount = Number(countResult.rows[0]?.cnt ?? 0);
            if (userCount === 0) {
              return { data: user };
            }
          } catch {
            // Table might not exist yet during migration — allow through
            return { data: user };
          }

          // Read current policy from database
          const settings = await getSettings();
          const mode = settings.registration_mode; // "closed" or "gated"
          const gateAllowlist = settings.gates_allowlist === "true";
          const gateInvite = settings.gates_invite === "true";
          const gateApproval = settings.gates_approval === "true";

          // --- CLOSED ---
          if (mode === "closed") {
            throw new Error(
              "Registration is currently closed. Contact your administrator."
            );
          }

          // --- GATED: check entry gates (OR logic) ---
          const entryGates: string[] = [];
          if (gateAllowlist) entryGates.push("allowlist");
          if (gateInvite) entryGates.push("invite");

          if (entryGates.length > 0) {
            let passedAnyGate = false;

            // Allowlist check
            if (gateAllowlist) {
              const allowedEmails = settings.allowed_emails
                .split(",")
                .map((e) => e.trim().toLowerCase())
                .filter(Boolean);
              const allowedDomains = settings.allowed_domains
                .split(",")
                .map((d) => d.trim().toLowerCase())
                .filter(Boolean);

              if (isEmailOnAllowlist(email, allowedEmails, allowedDomains)) {
                passedAnyGate = true;
              }
            }

            // Invite check (only if allowlist didn't already pass)
            if (!passedAnyGate && gateInvite) {
              const inviteCode = (user as Record<string, unknown>)
                .invite_code as string | undefined;
              if (inviteCode) {
                const valid = await validateAndConsumeInvite(
                  inviteCode,
                  email
                );
                if (valid) passedAnyGate = true;
              }
            }

            if (!passedAnyGate) {
              const hints: string[] = [];
              if (gateAllowlist) hints.push("be on the allowed list");
              if (gateInvite) hints.push("have a valid invite code");
              throw new Error(
                `Registration requires you to ${hints.join(" or ")}. Contact your administrator.`
              );
            }
          }
          // If no entry gates but mode is "gated" → open registration
          // (admin chose gated mode but only enabled approval)

          // --- APPROVAL (post-entry, always on top) ---
          if (gateApproval) {
            return {
              data: {
                ...user,
                banned: true,
                banReason: "pending_approval",
              },
            };
          }

          return { data: user };
        },
      },
    },
  },

  trustedOrigins: [
    process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000",
    process.env.BETTER_AUTH_URL || "http://localhost:4010",
    // Allow any origin — in LSIO mode the container may be accessed via
    // reverse proxy, custom domain, or arbitrary port mapping.
    "http://*",
    "https://*",
  ],

  plugins: [
    jwt({ jwks: { jwksPath: "/.well-known/jwks.json" } }),
    admin(),
  ],
});

// E) bootstrapAdmin is now deferred — see ensureBootstrapped() above.
// The auth catch-all route (src/app/api/auth/[...all]/route.ts) calls it
// on the first live request.

export type Auth = typeof auth;
