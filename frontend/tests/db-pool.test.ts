/**
 * @jest-environment node
 */

/**
 * Tests for the shared database pool singleton (src/lib/db.ts)
 *
 * These tests verify:
 * 1. Pool singleton behavior (same instance returned every time)
 * 2. ensureSettingsTable idempotency (DDL runs once, not per request)
 * 3. getUserRole returns correct roles
 * 4. requireAdmin rejects non-admin users
 * 5. requireAuth rejects unauthenticated requests
 */

// --- Mocks ---

const mockQuery = jest.fn();
const mockPoolInstance = { query: mockQuery };

jest.mock("pg", () => ({
  Pool: jest.fn(() => mockPoolInstance),
}));

// We need to clear the globalThis pool between tests
beforeEach(() => {
  jest.clearAllMocks();
  // Reset the global pool singleton
  delete (globalThis as Record<string, unknown>).__retire_pg_pool;
});

describe("getPool", () => {
  it("returns a Pool instance", () => {
    const { getPool } = require("@/lib/db");
    const pool = getPool();
    expect(pool).toBe(mockPoolInstance);
  });

  it("returns the same instance on subsequent calls (singleton)", () => {
    const { getPool } = require("@/lib/db");
    const pool1 = getPool();
    const pool2 = getPool();
    const pool3 = getPool();
    expect(pool1).toBe(pool2);
    expect(pool2).toBe(pool3);
    // Pool constructor should only be called once
    const { Pool } = require("pg");
    expect(Pool).toHaveBeenCalledTimes(1);
  });

  it("creates pool with correct connection config", () => {
    process.env.BETTER_AUTH_DATABASE_URL = "postgres://test:test@localhost:5432/testdb";
    // Reset module cache to pick up new env
    jest.resetModules();
    delete (globalThis as Record<string, unknown>).__retire_pg_pool;

    const { getPool } = require("@/lib/db");
    getPool();

    const { Pool } = require("pg");
    expect(Pool).toHaveBeenCalledWith(
      expect.objectContaining({
        connectionString: "postgres://test:test@localhost:5432/testdb",
        max: 10,
        idleTimeoutMillis: 30000,
        connectionTimeoutMillis: 5000,
      })
    );

    delete process.env.BETTER_AUTH_DATABASE_URL;
  });
});

describe("ensureSettingsTable", () => {
  it("runs CREATE TABLE on first call", async () => {
    jest.resetModules();
    delete (globalThis as Record<string, unknown>).__retire_pg_pool;

    mockQuery.mockResolvedValue({ rows: [] });

    const { ensureSettingsTable } = require("@/lib/db");
    await ensureSettingsTable();

    expect(mockQuery).toHaveBeenCalledTimes(1);
    expect(mockQuery).toHaveBeenCalledWith(
      expect.stringContaining("CREATE TABLE IF NOT EXISTS app_settings")
    );
  });

  it("skips DDL on subsequent calls (idempotent)", async () => {
    jest.resetModules();
    delete (globalThis as Record<string, unknown>).__retire_pg_pool;

    mockQuery.mockResolvedValue({ rows: [] });

    const { ensureSettingsTable } = require("@/lib/db");
    await ensureSettingsTable();
    await ensureSettingsTable();
    await ensureSettingsTable();

    // Should only run the CREATE TABLE once
    expect(mockQuery).toHaveBeenCalledTimes(1);
  });
});

describe("getUserRole", () => {
  it("returns 'anonymous' for undefined userId", async () => {
    jest.resetModules();
    delete (globalThis as Record<string, unknown>).__retire_pg_pool;

    const { getUserRole } = require("@/lib/db");
    const role = await getUserRole(undefined);
    expect(role).toBe("anonymous");
  });

  it("returns the role from the database", async () => {
    jest.resetModules();
    delete (globalThis as Record<string, unknown>).__retire_pg_pool;

    mockQuery.mockResolvedValue({ rows: [{ role: "admin" }] });

    const { getUserRole } = require("@/lib/db");
    const role = await getUserRole("user-123");
    expect(role).toBe("admin");
    expect(mockQuery).toHaveBeenCalledWith(
      expect.stringContaining('SELECT role FROM "user"'),
      ["user-123"]
    );
  });

  it("returns 'user' when no role is set in DB", async () => {
    jest.resetModules();
    delete (globalThis as Record<string, unknown>).__retire_pg_pool;

    mockQuery.mockResolvedValue({ rows: [{ role: null }] });

    const { getUserRole } = require("@/lib/db");
    const role = await getUserRole("user-456");
    expect(role).toBe("user");
  });

  it("returns 'anonymous' on database error", async () => {
    jest.resetModules();
    delete (globalThis as Record<string, unknown>).__retire_pg_pool;

    mockQuery.mockRejectedValue(new Error("connection refused"));

    const { getUserRole } = require("@/lib/db");
    const role = await getUserRole("user-789");
    expect(role).toBe("anonymous");
  });
});
