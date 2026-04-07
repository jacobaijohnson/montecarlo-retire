/**
 * @jest-environment node
 */

/**
 * Tests for the console-only email transport (src/lib/email.ts)
 *
 * Verifies that password reset emails are logged to stdout
 * and that the function handles edge cases gracefully.
 */

describe("sendEmail (console transport)", () => {
  let sendEmail: (options: {
    to: string;
    subject: string;
    text: string;
    html?: string;
  }) => Promise<void>;
  let consoleSpy: jest.SpyInstance;

  beforeEach(() => {
    jest.resetModules();
    consoleSpy = jest.spyOn(console, "log").mockImplementation(() => {});
    const emailModule = require("@/lib/email");
    sendEmail = emailModule.sendEmail;
  });

  afterEach(() => {
    consoleSpy.mockRestore();
  });

  it("logs the recipient and message to console", async () => {
    await sendEmail({
      to: "user@example.com",
      subject: "Reset your password",
      text: "Click here: https://app.example.com/reset-password?token=abc123",
    });

    const logOutput = consoleSpy.mock.calls
      .map((c: unknown[]) => c.join(" "))
      .join("\n");
    expect(logOutput).toContain("user@example.com");
    expect(logOutput).toContain(
      "https://app.example.com/reset-password?token=abc123"
    );
  });

  it("includes a visual separator for easy scanning in docker logs", async () => {
    await sendEmail({
      to: "test@test.com",
      subject: "Reset",
      text: "https://example.com/reset",
    });

    const logOutput = consoleSpy.mock.calls
      .map((c: unknown[]) => c.join(" "))
      .join("\n");
    // Should have some kind of visual separator (━ or === or --- or similar)
    expect(logOutput).toMatch(/[━=\-]{3,}/);
  });

  it("logs the subject line", async () => {
    await sendEmail({
      to: "test@test.com",
      subject: "Password Reset Request",
      text: "Click the link",
    });

    const logOutput = consoleSpy.mock.calls
      .map((c: unknown[]) => c.join(" "))
      .join("\n");
    expect(logOutput).toContain("Password Reset Request");
  });

  it("does not throw on empty email", async () => {
    await expect(
      sendEmail({ to: "", subject: "test", text: "test" })
    ).resolves.not.toThrow();
  });

  it("does not throw on empty text", async () => {
    await expect(
      sendEmail({ to: "user@test.com", subject: "test", text: "" })
    ).resolves.not.toThrow();
  });

  it("includes PASSWORD RESET header for log searchability", async () => {
    await sendEmail({
      to: "user@test.com",
      subject: "Reset",
      text: "link",
    });

    const logOutput = consoleSpy.mock.calls
      .map((c: unknown[]) => c.join(" "))
      .join("\n");
    expect(logOutput).toContain("PASSWORD RESET");
  });
});
