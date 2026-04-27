/**
 * Database abstraction layer — supports PostgreSQL (pg) and SQLite (better-sqlite3).
 *
 * Mode detection:
 *   - If DATABASE_URL or BETTER_AUTH_DATABASE_URL starts with "file:" or ends with ".db"/".sqlite",
 *     or if USE_SQLITE=true, we use better-sqlite3.
 *   - Otherwise, we use pg.Pool (PostgreSQL).
 *
 * For Better Auth:
 *   - PostgreSQL mode: getPool() returns a pg.Pool (Better Auth uses it via Kysely pg adapter)
 *   - SQLite mode: getBetterAuthDb() returns a better-sqlite3 Database instance
 *
 * For custom API routes:
 *   - getPool() always returns an object with a `.query(sql, params)` method
 *     that returns `{ rows: [...] }` — compatible with pg.Pool interface.
 *   - In SQLite mode, the wrapper translates PostgreSQL-style $1/$2 params to ?,
 *     and rewrites common PG-specific SQL to SQLite equivalents.
 */

// ---------------------------------------------------------------------------
// Mode detection
// ---------------------------------------------------------------------------
const dbUrl =
  process.env.BETTER_AUTH_DATABASE_URL ||
  process.env.DATABASE_URL ||
  "";

const _isSqlite =
  process.env.USE_SQLITE === "true" ||
  dbUrl.startsWith("file:") ||
  dbUrl.endsWith(".db") ||
  dbUrl.endsWith(".sqlite") ||
  dbUrl.startsWith("/"); // Absolute path like /config/db/retirement.db

export function isSqliteMode(): boolean {
  return _isSqlite;
}

// ---------------------------------------------------------------------------
// SQLite mode (better-sqlite3)
// ---------------------------------------------------------------------------

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type BetterSqlite3Database = any;

const SQLITE_DB_KEY = "__retire_sqlite_db" as const;

declare global {
  // eslint-disable-next-line no-var
  var __retire_sqlite_db: BetterSqlite3Database | undefined;
  // eslint-disable-next-line no-var
  var __retire_pg_pool: import("pg").Pool | undefined;
}

function getSqlitePath(): string {
  let p = dbUrl;
  // Strip file: prefix
  if (p.startsWith("file:")) p = p.slice(5);
  // Default path for LSIO container
  if (!p) p = "/config/db/retirement.db";
  return p;
}

function createSqliteDb(): BetterSqlite3Database {
  // Dynamic require to avoid bundling issues when pg mode is used
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const Database = require("better-sqlite3");
  const dbPath = getSqlitePath();
  const db = new Database(dbPath);
  // Enable WAL mode for better concurrent read performance
  db.pragma("journal_mode = WAL");
  db.pragma("foreign_keys = ON");
  return db;
}

/**
 * Returns the better-sqlite3 Database instance (singleton).
 * Used by Better Auth directly as its database adapter.
 */
export function getBetterAuthDb(): BetterSqlite3Database {
  if (!globalThis[SQLITE_DB_KEY]) {
    globalThis[SQLITE_DB_KEY] = createSqliteDb();
  }
  return globalThis[SQLITE_DB_KEY];
}

// ---------------------------------------------------------------------------
// SQL translation: PostgreSQL → SQLite
// ---------------------------------------------------------------------------

/**
 * Translate PostgreSQL-flavored SQL to SQLite-compatible SQL.
 * Handles the most common patterns used in this app's API routes.
 */
function pgToSqlite(sql: string, params?: unknown[]): { sql: string; params: unknown[] } {
  let s = sql;

  // 1. Replace $1, $2, ... with ? (and reorder params accordingly)
  //    pg uses $N (1-indexed); SQLite uses positional ?
  s = s.replace(/\$(\d+)/g, "?");

  // 2. NOW() → datetime('now')
  s = s.replace(/\bNOW\(\)/gi, "datetime('now')");

  // 3. SERIAL PRIMARY KEY → INTEGER PRIMARY KEY AUTOINCREMENT
  s = s.replace(/\bSERIAL\s+PRIMARY\s+KEY/gi, "INTEGER PRIMARY KEY AUTOINCREMENT");

  // 4. TIMESTAMP → TEXT (SQLite stores dates as text)
  s = s.replace(/\bTIMESTAMP\b/gi, "TEXT");

  // 5. VARCHAR(N) → TEXT
  s = s.replace(/\bVARCHAR\(\d+\)/gi, "TEXT");

  // 6. BOOLEAN → INTEGER
  s = s.replace(/\bBOOLEAN\b/gi, "INTEGER");

  // 7. ANY($N) → special handling
  //    PostgreSQL: WHERE key = ANY($1) with params = [[array]]
  //    SQLite: WHERE key IN (?, ?, ?) with flattened array
  //    We handle this by detecting the pattern and expanding
  const newParams: unknown[] = params ? [...params] : [];

  // Handle ANY() pattern: "= ANY(?)" where the param is an array
  const anyMatch = s.match(/=\s*ANY\(\?\)/i);
  if (anyMatch && newParams.length > 0) {
    // Find which param index corresponds to the ANY(?)
    // Count the ? marks before the ANY(?) to find the param index
    const beforeAny = s.slice(0, s.indexOf("ANY(?)"));
    const paramIdx = (beforeAny.match(/\?/g) || []).length;

    const arrayParam = newParams[paramIdx];
    if (Array.isArray(arrayParam)) {
      const placeholders = arrayParam.map(() => "?").join(", ");
      s = s.replace(/=\s*ANY\(\?\)/i, `IN (${placeholders})`);
      // Replace the array param with its individual elements
      newParams.splice(paramIdx, 1, ...arrayParam);
    }
  }

  // 8. RETURNING ... → remove (SQLite doesn't support RETURNING in older versions,
  //    but SQLite 3.35+ does. We'll keep it if the SQLite version supports it.)
  //    Actually, Alpine's SQLite is usually recent enough. Let's keep RETURNING.

  return { sql: s, params: newParams };
}

// ---------------------------------------------------------------------------
// pg.Pool-compatible wrapper for SQLite
// ---------------------------------------------------------------------------

// eslint-disable-next-line @typescript-eslint/no-explicit-any
interface QueryResult {
  rows: any[];
  rowCount: number;
}

interface PoolLike {
  query(sql: string, params?: unknown[]): Promise<QueryResult>;
}

function createSqlitePoolWrapper(): PoolLike {
  return {
    async query(sql: string, params?: unknown[]): Promise<QueryResult> {
      const db = getBetterAuthDb();
      const translated = pgToSqlite(sql, params);

      const trimmed = translated.sql.trim().toUpperCase();
      const isSelect = trimmed.startsWith("SELECT");
      const hasReturning = /\bRETURNING\b/i.test(translated.sql);

      if (isSelect || hasReturning) {
        // Use .all() for SELECT queries and queries with RETURNING
        const stmt = db.prepare(translated.sql);
        const rows = stmt.all(...(translated.params || []));
        return { rows, rowCount: rows.length };
      } else {
        // Use .run() for INSERT, UPDATE, DELETE without RETURNING
        const stmt = db.prepare(translated.sql);
        const result = stmt.run(...(translated.params || []));
        return { rows: [], rowCount: result.changes };
      }
    },
  };
}

// ---------------------------------------------------------------------------
// PostgreSQL mode (pg)
// ---------------------------------------------------------------------------

const PG_POOL_KEY = "__retire_pg_pool" as const;

function createPgPool(): import("pg").Pool {
  // Dynamic require to avoid bundling better-sqlite3 when pg mode is used
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const { Pool } = require("pg");
  return new Pool({
    connectionString: dbUrl,
    max: 10,
    idleTimeoutMillis: 30_000,
    connectionTimeoutMillis: 5_000,
  });
}

// ---------------------------------------------------------------------------
// Public API
// ---------------------------------------------------------------------------

/**
 * Returns a pool-like object with `.query(sql, params)` → `{ rows }`.
 * In PostgreSQL mode, returns an actual pg.Pool.
 * In SQLite mode, returns a wrapper around better-sqlite3.
 */
export function getPool(): PoolLike {
  if (_isSqlite) {
    return createSqlitePoolWrapper();
  }
  // PostgreSQL
  if (!globalThis[PG_POOL_KEY]) {
    globalThis[PG_POOL_KEY] = createPgPool();
  }
  return globalThis[PG_POOL_KEY];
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
      key   TEXT PRIMARY KEY,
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
    return (result.rows[0] as Record<string, string>)?.role || "user";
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
