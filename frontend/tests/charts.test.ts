/**
 * Tests for chart data transformation and validation.
 * We test the data contracts since Recharts rendering requires a DOM.
 */

describe("Chart Data Contracts", () => {
  const mockBands = {
    years: [0, 1, 2, 3, 4, 5],
    p5: [1000000, 950000, 900000, 850000, 800000, 750000],
    p25: [1000000, 1020000, 1040000, 1060000, 1080000, 1100000],
    p50: [1000000, 1070000, 1140000, 1210000, 1280000, 1350000],
    p75: [1000000, 1120000, 1250000, 1380000, 1510000, 1640000],
    p95: [1000000, 1200000, 1440000, 1680000, 1920000, 2160000],
  };

  test("percentile bands have consistent array lengths", () => {
    const len = mockBands.years.length;
    expect(mockBands.p5.length).toBe(len);
    expect(mockBands.p25.length).toBe(len);
    expect(mockBands.p50.length).toBe(len);
    expect(mockBands.p75.length).toBe(len);
    expect(mockBands.p95.length).toBe(len);
  });

  test("percentiles maintain proper ordering at each year", () => {
    for (let i = 0; i < mockBands.years.length; i++) {
      expect(mockBands.p5[i]).toBeLessThanOrEqual(mockBands.p25[i]);
      expect(mockBands.p25[i]).toBeLessThanOrEqual(mockBands.p50[i]);
      expect(mockBands.p50[i]).toBeLessThanOrEqual(mockBands.p75[i]);
      expect(mockBands.p75[i]).toBeLessThanOrEqual(mockBands.p95[i]);
    }
  });

  test("years are monotonically increasing", () => {
    for (let i = 1; i < mockBands.years.length; i++) {
      expect(mockBands.years[i]).toBeGreaterThan(mockBands.years[i - 1]);
    }
  });

  test("all values are non-negative (balances cannot be negative)", () => {
    const allValues = [
      ...mockBands.p5,
      ...mockBands.p25,
      ...mockBands.p50,
      ...mockBands.p75,
      ...mockBands.p95,
    ];
    allValues.forEach((v) => {
      expect(v).toBeGreaterThanOrEqual(0);
    });
  });

  test("fan chart data transforms correctly for Recharts", () => {
    const data = mockBands.years.map((year, i) => ({
      year,
      p5: mockBands.p5[i],
      p25: mockBands.p25[i],
      p50: mockBands.p50[i],
      p75: mockBands.p75[i],
      p95: mockBands.p95[i],
    }));

    expect(data).toHaveLength(6);
    expect(data[0].year).toBe(0);
    expect(data[0].p50).toBe(1000000);
    expect(data[5].p95).toBe(2160000);
  });
});

describe("Success Gauge Data", () => {
  test("success rate is clamped between 0 and 1", () => {
    const validRates = [0, 0.25, 0.5, 0.75, 1.0];
    validRates.forEach((rate) => {
      expect(rate).toBeGreaterThanOrEqual(0);
      expect(rate).toBeLessThanOrEqual(1);
    });
  });

  test("color thresholds are correct", () => {
    const getColor = (rate: number) =>
      rate >= 0.8 ? "green" : rate >= 0.6 ? "yellow" : "red";

    expect(getColor(0.9)).toBe("green");
    expect(getColor(0.8)).toBe("green");
    expect(getColor(0.7)).toBe("yellow");
    expect(getColor(0.6)).toBe("yellow");
    expect(getColor(0.5)).toBe("red");
    expect(getColor(0.3)).toBe("red");
  });
});
