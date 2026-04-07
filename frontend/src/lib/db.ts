import { Pool } from "pg";

/**
 * Shared PostgreSQL connection pool singleton.
 *
 * All API routes MUST import `getPool()` instead of creating `new Pool()`.
 * This prevents connection leaks under load — a single pool is reused
 * across all requests within the same Node.js process.
 *
 * The pool is lazily initialized on first access and cached for the
 * lifetime of the process. In development with hot-reload, the pool is
 * stored on `globalThis` to survive module re-evaluation.
 */

const POOL_KEY = "__retire_pg_pool" as const;

declare global {
  // eslint-disable-next-line no-var
  var __retire_pg_pool: Pool | undefined;
}

function createPool(): Pool {
  return new Pool({
    connectionString:
      process.env.BETTER_AUTH_DATABASE_URL || process.env.DATABASE_URL,
    // Sensible defaults for a self-hosted app
    max: 10, // Maximum connections in the pool
    idleTimeoutMillis: 30_000, // Close idle connections after 30s
    connectionTimeoutMillis: 5_000, // Fail fast if DB is unreachable
  });
}

/**
 * Returns the shared PostgreSQL pool instance.
 * Safe to call from any API route — always returns the same pool.
 */
export function getPool(): Pool {
  if (!globalThis[POOL_KEY]) {
    globalThis[POOL_KEY] = createPool();
  }
  return globalThis[POOL_KEY];
}

/**
 * Initialize the app_settings table if it doesn't exist.
 * Called once lazily, not on every request.
 */
let _settingsTableReady = false;

export async function ensureSettingsTable(): Promise<void> {
  if (_settingsTableReady) return;
  const pool = getPool();
  await pool.query(`
    CREATE TABLE IF NOT EXISTS app_settings (
      key   VARCHAR(128) PRIMARY KEY,
      value TEXT NOT NULL
    )
  `);
  _settingsTableReady = true;
}

/**
 * Verify the current user's role from the database.
 * Returns the role string ("admin", "user", "trusted") or "anonymous".
 */
export async function getUserRole(userId: string | undefined): Promise<string> {
  if (!userId) return "anonymous";
  try {
    const pool = getPool();
    const result = await pool.query(
      'SELECT role FROM "user" WHERE id = $1',
      [userId]
    );
    return result.rows[0]?.role || "user";
  } catch {
    return "anonymous";
  }
}

/**
 * Get the current session and verify admin role.
 * Returns { session, role, isAdmin } or throws 403.
 */
export async function requireAdmin(): Promise<{
  userId: string;
  role: string;
}> {
  const { auth } = await import("@/lib/auth");
  const { headers } = await import("next/headers");

  const session = await auth.api.getSession({ headers: await headers() });
  if (!session?.user?.id) {
    throw new Error("Unauthorized");
  }

  const role = await getUserRole(session.user.id);
  if (role !== "admin") {
    throw new Error("Unauthorized");
  }

  return { userId: session.user.id, role };
}

/**
 * Get the current session user (any authenticated user).
 * Returns userId and email, or throws if not authenticated.
 */
export async function requireAuth(): Promise<{
  userId: string;
  email: string;
  role: string;
}> {
  const { auth } = await import("@/lib/auth");
  const { headers } = await import("next/headers");

  const session = await auth.api.getSession({ headers: await headers() });
  if (!session?.user?.id) {
    throw new Error("Unauthorized");
  }

  const role = await getUserRole(session.user.id);
  return {
    userId: session.user.id,
    email: session.user.email || "",
    role,
  };
}
