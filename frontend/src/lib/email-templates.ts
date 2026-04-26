/**
 * Email body template helpers.
 *
 * All user-supplied values are escaped before injection into HTML to
 * prevent HTML injection attacks. Plain-text templates use the raw
 * values since they are not interpreted as markup.
 *
 * Refs: Frontend review §Critical 4
 */

/**
 * Escape characters that have special meaning in HTML.
 * Covers the five standard XML/HTML escapes.
 */
export function escapeHtml(unsafe: string): string {
  return unsafe
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#x27;");
}

export interface ResetPasswordTemplateArgs {
  /** Raw (unescaped) display name from the database */
  name: string | undefined | null;
  /** Full reset URL including the token query parameter */
  url: string;
}

/**
 * Build the plain-text body for a password-reset email.
 * No escaping is required for plain text.
 */
export function resetPasswordText({
  name,
  url,
}: ResetPasswordTemplateArgs): string {
  const greeting = name || "there";
  return [
    `Hello ${greeting},`,
    "",
    "You requested a password reset. Click the link below to set a new password:",
    "",
    url,
    "",
    "This link will expire in 1 hour. If you did not request this, you can safely ignore this email.",
    "",
    "— Monte Carlo Retire",
  ].join("\n");
}

/**
 * Build the HTML body for a password-reset email.
 *
 * - `name` is HTML-escaped before injection.
 * - `url` is used as an href attribute value (already a valid URL from
 *   Better Auth) and also HTML-escaped for the displayed code block.
 */
export function resetPasswordHtml({
  name,
  url,
}: ResetPasswordTemplateArgs): string {
  const safeName = escapeHtml(name || "there");
  // URL-encode the query string portion to prevent injection via crafted tokens
  const safeUrl = encodeResetUrl(url);
  const displayUrl = escapeHtml(safeUrl);

  return [
    `<p>Hello ${safeName},</p>`,
    "<p>You requested a password reset. Click the link below to set a new password:</p>",
    `<p><a href="${displayUrl}" style="display:inline-block;padding:12px 24px;background:#2563eb;color:#fff;text-decoration:none;border-radius:6px;">Reset Password</a></p>`,
    `<p>Or copy this URL: <code>${displayUrl}</code></p>`,
    "<p>This link will expire in 1 hour. If you did not request this, you can safely ignore this email.</p>",
    "<p>— Monte Carlo Retire</p>",
  ].join("");
}

/**
 * Encode the query-string parameters of a reset URL so that a crafted token
 * (e.g. containing `&redirect=evil.com`) cannot inject additional parameters.
 *
 * The URL origin + pathname are left untouched; only each query-parameter
 * *value* is percent-encoded.
 */
export function encodeResetUrl(rawUrl: string): string {
  try {
    const parsed = new URL(rawUrl);
    const params = new URLSearchParams();
    parsed.searchParams.forEach((value, key) => {
      params.set(key, encodeURIComponent(value));
    });
    // Replace the search string (preserves path, hash, origin)
    parsed.search = params.toString();
    return parsed.toString();
  } catch {
    // Not a valid URL — return as-is (Better Auth always provides a valid URL)
    return rawUrl;
  }
}
