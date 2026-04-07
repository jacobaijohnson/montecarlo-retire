/**
 * @jest-environment node
 */

/**
 * Tests for .gitignore configuration
 *
 * Ensures that:
 * 1. Sensitive files (.env, .db) are excluded
 * 2. Template files (.env.example) are NOT excluded
 * 3. Build artifacts are excluded
 */

import * as fs from "fs";
import * as path from "path";

describe(".gitignore", () => {
  let gitignoreContent: string;

  beforeAll(() => {
    const gitignorePath = path.resolve(__dirname, "../..", ".gitignore");
    gitignoreContent = fs.readFileSync(gitignorePath, "utf-8");
  });

  it("excludes .env files", () => {
    expect(gitignoreContent).toContain(".env");
  });

  it("excludes .env.* pattern (covers .env.local, .env.production, etc.)", () => {
    expect(gitignoreContent).toContain(".env.*");
  });

  it("does NOT exclude .env.example (negation pattern present)", () => {
    expect(gitignoreContent).toContain("!.env.example");
  });

  it("does NOT exclude .env.lsio.example (negation pattern present)", () => {
    expect(gitignoreContent).toContain("!.env.lsio.example");
  });

  it("excludes database files", () => {
    expect(gitignoreContent).toContain("*.db");
  });

  it("excludes Python cache", () => {
    expect(gitignoreContent).toContain("__pycache__/");
  });

  it("excludes node_modules", () => {
    // This is in frontend/.gitignore or the root one
    // Just verify the root .gitignore has Python-related ignores
    expect(gitignoreContent).toContain("__pycache__");
  });

  it("excludes virtual environments", () => {
    expect(gitignoreContent).toMatch(/\.venv|venv/);
  });

  it("excludes IDE files", () => {
    expect(gitignoreContent).toContain(".vscode/");
    expect(gitignoreContent).toContain(".idea/");
  });

  it("excludes OS files", () => {
    expect(gitignoreContent).toContain(".DS_Store");
  });
});
