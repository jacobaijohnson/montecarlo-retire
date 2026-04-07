/**
 * Tests for utility functions.
 */

import { formatCurrency, formatPercent, formatDate } from "@/lib/utils";

describe("Utility Functions", () => {
  describe("formatCurrency", () => {
    test("formats positive numbers as USD", () => {
      expect(formatCurrency(1000000)).toBe("$1,000,000");
    });

    test("formats zero", () => {
      expect(formatCurrency(0)).toBe("$0");
    });

    test("formats negative numbers", () => {
      expect(formatCurrency(-50000)).toBe("-$50,000");
    });

    test("rounds to nearest dollar", () => {
      expect(formatCurrency(1234.56)).toBe("$1,235");
    });
  });

  describe("formatPercent", () => {
    test("formats decimal as percentage", () => {
      expect(formatPercent(0.85)).toBe("85.0%");
    });

    test("formats with custom decimal places", () => {
      expect(formatPercent(0.8567, 2)).toBe("85.67%");
    });

    test("formats zero", () => {
      expect(formatPercent(0)).toBe("0.0%");
    });

    test("formats 100%", () => {
      expect(formatPercent(1.0)).toBe("100.0%");
    });
  });

  describe("formatDate", () => {
    test("formats ISO date string", () => {
      const result = formatDate("2025-06-15T12:00:00Z");
      expect(result).toContain("Jun");
      expect(result).toContain("15");
      expect(result).toContain("2025");
    });
  });
});
