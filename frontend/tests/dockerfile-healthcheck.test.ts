/**
 * @jest-environment node
 */

/**
 * Tests for Dockerfile HEALTHCHECK instructions
 *
 * Ensures all Dockerfiles include proper health check configuration
 * for container orchestrators to detect unhealthy containers.
 */

import * as fs from "fs";
import * as path from "path";

describe("Dockerfile health checks", () => {
  const projectRoot = path.resolve(__dirname, "../..");

  describe("Backend Dockerfile", () => {
    let content: string;

    beforeAll(() => {
      content = fs.readFileSync(path.join(projectRoot, "Dockerfile"), "utf-8");
    });

    it("includes a HEALTHCHECK instruction", () => {
      expect(content).toContain("HEALTHCHECK");
    });

    it("checks the /health endpoint", () => {
      expect(content).toContain("/health");
    });

    it("uses curl for health check", () => {
      expect(content).toMatch(/curl.*--fail.*localhost:8000/);
    });

    it("has reasonable interval and timeout", () => {
      expect(content).toMatch(/--interval=\d+s/);
      expect(content).toMatch(/--timeout=\d+s/);
      expect(content).toMatch(/--retries=\d+/);
    });
  });

  describe("Frontend Dockerfile", () => {
    let content: string;

    beforeAll(() => {
      content = fs.readFileSync(
        path.join(projectRoot, "frontend", "Dockerfile"),
        "utf-8"
      );
    });

    it("includes a HEALTHCHECK instruction", () => {
      expect(content).toContain("HEALTHCHECK");
    });

    it("checks port 3000", () => {
      expect(content).toContain("localhost:3000");
    });

    it("has reasonable interval and timeout", () => {
      expect(content).toMatch(/--interval=\d+s/);
      expect(content).toMatch(/--timeout=\d+s/);
      expect(content).toMatch(/--retries=\d+/);
    });
  });

  describe("LSIO Dockerfile", () => {
    let content: string;
    let healthcheckScript: string;

    beforeAll(() => {
      content = fs.readFileSync(
        path.join(projectRoot, "Dockerfile.lsio"),
        "utf-8"
      );
      healthcheckScript = fs.readFileSync(
        path.join(
          projectRoot,
          "root/etc/s6-overlay/scripts/healthcheck"
        ),
        "utf-8"
      );
    });

    it("includes a HEALTHCHECK instruction", () => {
      expect(content).toContain("HEALTHCHECK");
    });

    it("uses the comprehensive healthcheck script", () => {
      expect(content).toContain("/etc/s6-overlay/scripts/healthcheck");
    });

    it("healthcheck script checks frontend on port 4010", () => {
      expect(healthcheckScript).toMatch(/curl.*127\.0\.0\.1:4010/);
    });

    it("healthcheck script checks backend on port 8000", () => {
      expect(healthcheckScript).toMatch(/curl.*127\.0\.0\.1:8000/);
    });

    it("healthcheck script checks tunnel when active", () => {
      expect(healthcheckScript).toMatch(/curl.*127\.0\.0\.1:2000/);
    });

    it("has reasonable interval and timeout", () => {
      expect(content).toMatch(/--interval=\d+s/);
      expect(content).toMatch(/--timeout=\d+s/);
      expect(content).toMatch(/--retries=\d+/);
    });

    it("uses Alpine-based image for smaller size", () => {
      // Runtime stage uses python:3.13-alpine (Alpine-based)
      expect(content).toMatch(/FROM\s+\S*alpine/);
    });
  });

  describe("Backend Dockerfile security", () => {
    let content: string;

    beforeAll(() => {
      content = fs.readFileSync(path.join(projectRoot, "Dockerfile"), "utf-8");
    });

    it("creates a non-root user", () => {
      expect(content).toContain("useradd");
      expect(content).toContain("USER appuser");
    });

    it("runs as non-root user in production stage", () => {
      // The production stage should have USER appuser after the useradd
      const productionSection = content.split("PRODUCTION STAGE")[1] || "";
      expect(productionSection).toContain("USER appuser");
    });
  });
});
