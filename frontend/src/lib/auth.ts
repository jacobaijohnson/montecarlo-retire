import { betterAuth } from "better-auth";
import { jwt, admin } from "better-auth/plugins";
import { getPool, ensureSettingsTable } from "./db";
import { sendEmail } from "./email";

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
 */

// --- Database (shared singleton pool) ---
const pool = getPool();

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

// --- Admin Bootstrap ---
let adminBootstrapped = false;

async function bootstrapAdmin() {
  if (adminBootstrapped || !ADMIN_EMAIL || !ADMIN_PASSWORD) return;
  adminBootstrapped = true;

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

// --- Better Auth Instance ---
export const auth = betterAuth({
  baseURL: process.env.BETTER_AUTH_URL || "http://localhost:3000",
  database: pool,
  secret: process.env.BETTER_AUTH_SECRET,

  emailAndPassword: {
    enabled: true,
    minPasswordLength: 8,
    autoSignIn: true,
    sendResetPassword: async ({ user, url }) => {
      void sendEmail({
        to: user.email,
        subject: "Reset your password — Monte Carlo Retire",
        text: `Hello ${user.name || "there"},\n\nYou requested a password reset. Click the link below to set a new password:\n\n${url}\n\nThis link will expire in 1 hour. If you did not request this, you can safely ignore this email.\n\n— Monte Carlo Retire`,
        html: `<p>Hello ${user.name || "there"},</p><p>You requested a password reset. Click the link below to set a new password:</p><p><a href="${url}" style="display:inline-block;padding:12px 24px;background:#2563eb;color:#fff;text-decoration:none;border-radius:6px;">Reset Password</a></p><p>Or copy this URL: <code>${url}</code></p><p>This link will expire in 1 hour. If you did not request this, you can safely ignore this email.</p><p>— Monte Carlo Retire</p>`,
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
          await bootstrapAdmin();

          const email = (user.email || "").toLowerCase();

          // Admin always passes all gates
          if (isAdminEmail(email)) {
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
  ],

  plugins: [
    jwt({ jwks: { jwksPath: "/.well-known/jwks.json" } }),
    admin(),
  ],
});

// --- Eager Admin Bootstrap ---
// Run immediately on module load so the admin account exists
// before any user interaction, matching Docker-first best practices.
// (Runs in background; auth instance is already defined above.)
void bootstrapAdmin();

export type Auth = typeof auth;
