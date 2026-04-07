/**
 * @jest-environment node
 */

/**
 * Tests for dependency hygiene
 *
 * Ensures that:
 * 1. @types/* packages are in devDependencies, not dependencies
 * 2. Build-only tools (typescript, postcss, tailwindcss) are in devDependencies
 * 3. No nodemailer dependency exists (console-only email)
 * 4. No unused heavy packages are present
 */

import * as fs from "fs";
import * as path from "path";

describe("package.json dependency hygiene", () => {
  let pkg: {
    dependencies: Record<string, string>;
    devDependencies: Record<string, string>;
  };

  beforeAll(() => {
    const pkgPath = path.resolve(__dirname, "..", "package.json");
    pkg = JSON.parse(fs.readFileSync(pkgPath, "utf-8"));
  });

  describe("@types packages belong in devDependencies", () => {
    it("@types/node is in devDependencies", () => {
      expect(pkg.devDependencies["@types/node"]).toBeDefined();
      expect(pkg.dependencies["@types/node"]).toBeUndefined();
    });

    it("@types/react is in devDependencies", () => {
      expect(pkg.devDependencies["@types/react"]).toBeDefined();
      expect(pkg.dependencies["@types/react"]).toBeUndefined();
    });

    it("@types/react-dom is in devDependencies", () => {
      expect(pkg.devDependencies["@types/react-dom"]).toBeDefined();
      expect(pkg.dependencies["@types/react-dom"]).toBeUndefined();
    });

    it("@types/pg is in devDependencies", () => {
      expect(pkg.devDependencies["@types/pg"]).toBeDefined();
      expect(pkg.dependencies["@types/pg"]).toBeUndefined();
    });
  });

  describe("build-only tools belong in devDependencies", () => {
    it("typescript is in devDependencies", () => {
      expect(pkg.devDependencies["typescript"]).toBeDefined();
      expect(pkg.dependencies["typescript"]).toBeUndefined();
    });

    it("postcss is in devDependencies", () => {
      expect(pkg.devDependencies["postcss"]).toBeDefined();
      expect(pkg.dependencies["postcss"]).toBeUndefined();
    });

    it("tailwindcss is in devDependencies", () => {
      expect(pkg.devDependencies["tailwindcss"]).toBeDefined();
      expect(pkg.dependencies["tailwindcss"]).toBeUndefined();
    });

    it("@tailwindcss/postcss is in devDependencies", () => {
      expect(pkg.devDependencies["@tailwindcss/postcss"]).toBeDefined();
      expect(pkg.dependencies["@tailwindcss/postcss"]).toBeUndefined();
    });
  });

  describe("removed packages stay removed", () => {
    it("nodemailer is not installed (console-only email)", () => {
      expect(pkg.dependencies["nodemailer"]).toBeUndefined();
      expect(pkg.devDependencies["nodemailer"]).toBeUndefined();
    });

    it("@types/nodemailer is not installed", () => {
      expect(pkg.dependencies["@types/nodemailer"]).toBeUndefined();
      expect(pkg.devDependencies["@types/nodemailer"]).toBeUndefined();
    });

    it("autoprefixer is not installed (Tailwind v4 handles it)", () => {
      expect(pkg.dependencies["autoprefixer"]).toBeUndefined();
      expect(pkg.devDependencies["autoprefixer"]).toBeUndefined();
    });

    it("react-hook-form is not installed (unused)", () => {
      expect(pkg.dependencies["react-hook-form"]).toBeUndefined();
      expect(pkg.devDependencies["react-hook-form"]).toBeUndefined();
    });

    it("zod is not installed (unused)", () => {
      expect(pkg.dependencies["zod"]).toBeUndefined();
      expect(pkg.devDependencies["zod"]).toBeUndefined();
    });
  });

  describe("required runtime dependencies are present", () => {
    it("next is in dependencies", () => {
      expect(pkg.dependencies["next"]).toBeDefined();
    });

    it("react is in dependencies", () => {
      expect(pkg.dependencies["react"]).toBeDefined();
    });

    it("react-dom is in dependencies", () => {
      expect(pkg.dependencies["react-dom"]).toBeDefined();
    });

    it("better-auth is in dependencies", () => {
      expect(pkg.dependencies["better-auth"]).toBeDefined();
    });

    it("pg is in dependencies", () => {
      expect(pkg.dependencies["pg"]).toBeDefined();
    });
  });

  describe("TypeScript version compatibility", () => {
    it("uses TypeScript 5.x (compatible with Next.js 15)", () => {
      const tsVersion = pkg.devDependencies["typescript"];
      expect(tsVersion).toBeDefined();
      // Should be 5.x, not 6.x
      expect(tsVersion).toMatch(/^[\^~]?5\./);
    });
  });
});
