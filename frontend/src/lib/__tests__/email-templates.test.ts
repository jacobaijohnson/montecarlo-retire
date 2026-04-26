/**
 * @jest-environment node
 *
 * Unit tests for email-templates.ts
 *
 * Covers:
 *   - escapeHtml: all five special characters are escaped
 *   - encodeResetUrl: crafted token values are URL-encoded
 *   - resetPasswordHtml: user.name is escaped in the HTML body
 *   - resetPasswordText: plain-text body is built correctly
 *
 * Refs: Frontend review §Critical 4
 */

import {
  escapeHtml,
  encodeResetUrl,
  resetPasswordHtml,
  resetPasswordText,
} from "@/lib/email-templates";

describe("escapeHtml", () => {
  it("escapes special chars (<, >, &, \", ')", () => {
    expect(escapeHtml("<script>alert('xss'&1)</script>")).toBe(
      "&lt;script&gt;alert(&#x27;xss&#x27;&amp;1)&lt;/script&gt;"
    );
  });

  it("escapes & to &amp;", () => {
    expect(escapeHtml("a & b")).toBe("a &amp; b");
  });

  it("escapes < to &lt;", () => {
    expect(escapeHtml("<div>")).toBe("&lt;div&gt;");
  });

  it("escapes > to &gt;", () => {
    expect(escapeHtml("1 > 0")).toBe("1 &gt; 0");
  });

  it('escapes " to &quot;', () => {
    expect(escapeHtml('"quoted"')).toBe("&quot;quoted&quot;");
  });

  it("escapes ' to &#x27;", () => {
    expect(escapeHtml("it's")).toBe("it&#x27;s");
  });

  it("leaves safe strings unchanged", () => {
    expect(escapeHtml("Hello World")).toBe("Hello World");
  });
});

describe("encodeResetUrl — reset link is URL-encoded", () => {
  it("encodes a token containing & so it doesn't split query params", () => {
    const url = "https://app.example.com/reset-password?token=a%26b&callbackURL=/";
    const result = encodeResetUrl(url);
    // The decoded token 'a&b' should be re-encoded in the output
    expect(result).toContain("token=a%2526b");
  });

  it("encodes a token value containing & so injected params can't split", () => {
    // The token value itself contains '&redirect=evil.com' (crafted by attacker).
    // Better Auth percent-encodes the whole value: token=abc%26redirect%3Devil.com
    // Our encodeResetUrl re-encodes that decoded value, preserving the percent-encoded form.
    const url =
      "https://app.example.com/reset-password?token=abc%26redirect%3Devil.com";
    const result = encodeResetUrl(url);
    // The decoded value ('abc&redirect=evil.com') must be re-encoded so it
    // does not appear as a bare & in the final URL.
    expect(result).not.toContain("&redirect=evil.com");
  });

  it("preserves the URL origin and path", () => {
    const url = "https://app.example.com/reset-password?token=abc123";
    const result = encodeResetUrl(url);
    expect(result).toMatch(/^https:\/\/app\.example\.com\/reset-password/);
  });

  it("returns the raw URL if it is not a valid URL", () => {
    expect(encodeResetUrl("not-a-url")).toBe("not-a-url");
  });
});

describe("resetPasswordHtml", () => {
  it("escapes user.name containing HTML tags", () => {
    const html = resetPasswordHtml({
      name: "<img src=x onerror=alert(1)>",
      url: "https://example.com/reset?token=abc",
    });
    expect(html).not.toContain("<img");
    expect(html).toContain("&lt;img");
  });

  it("escapes user.name containing script injection", () => {
    const html = resetPasswordHtml({
      name: "Bob</p><script>evil()</script>",
      url: "https://example.com/reset?token=abc",
    });
    expect(html).not.toContain("<script>");
    expect(html).toContain("&lt;script&gt;");
  });

  it("falls back to 'there' when name is null", () => {
    const html = resetPasswordHtml({ name: null, url: "https://example.com/reset?token=abc" });
    expect(html).toContain("Hello there");
  });

  it("includes the reset link as an href", () => {
    const url = "https://example.com/reset?token=abc";
    const html = resetPasswordHtml({ name: "Alice", url });
    expect(html).toContain("href=");
    expect(html).toContain("abc");
  });
});

describe("resetPasswordText", () => {
  it("contains the URL verbatim in the text body", () => {
    const url = "https://example.com/reset?token=abc";
    const text = resetPasswordText({ name: "Alice", url });
    expect(text).toContain(url);
  });

  it("addresses the user by name", () => {
    const text = resetPasswordText({ name: "Alice", url: "https://example.com/" });
    expect(text).toContain("Hello Alice");
  });

  it("falls back to 'there' when name is null", () => {
    const text = resetPasswordText({ name: null, url: "https://example.com/" });
    expect(text).toContain("Hello there");
  });
});
