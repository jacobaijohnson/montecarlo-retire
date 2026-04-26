import { createHmac, timingSafeEqual } from "crypto";

/**
 * HMAC-based demo session cookie helpers.
 *
 * Cookie format: <base64url-payload>.<hex-hmac>
 * The HMAC is keyed with DEMO_COOKIE_SECRET / BETTER_AUTH_SECRET / ADMIN_PASSWORD.
 *
 * Refs: Frontend review §Critical 1
 */

function getDemoSecret(): string {
  const secret =
    process.env.DEMO_COOKIE_SECRET ||
    process.env.BETTER_AUTH_SECRET ||
    process.env.ADMIN_PASSWORD;
  if (!secret || secret.length < 16) {
    throw new Error("No suitable secret available for demo cookie signing");
  }
  return secret;
}

function signPayload(payload: string, secret: string): string {
  return createHmac("sha256", secret).update(payload).digest("hex");
}

export function buildDemoCookieValue(user: Record<string, unknown>): string {
  const secret = getDemoSecret();
  const payload = Buffer.from(JSON.stringify(user)).toString("base64url");
  const sig = signPayload(payload, secret);
  return `${payload}.${sig}`;
}

export function verifyDemoCookie(
  cookieValue: string
): Record<string, unknown> | null {
  try {
    const secret = getDemoSecret();
    const dotIndex = cookieValue.lastIndexOf(".");
    if (dotIndex === -1) return null;
    const payload = cookieValue.slice(0, dotIndex);
    const sig = cookieValue.slice(dotIndex + 1);
    const expected = signPayload(payload, secret);
    // Constant-time comparison to prevent timing attacks
    const sigBuf = Buffer.from(sig, "hex");
    const expBuf = Buffer.from(expected, "hex");
    if (
      sigBuf.length !== expBuf.length ||
      !timingSafeEqual(sigBuf, expBuf)
    ) {
      return null;
    }
    return JSON.parse(Buffer.from(payload, "base64url").toString("utf8"));
  } catch {
    return null;
  }
}
