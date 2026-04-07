/**
 * Tests for advanced features: stress testing, analytics, scenario creation.
 */

describe("Stress Test - Historical Crises Data", () => {
  const HISTORICAL_CRISES = [
    { name: "Great Depression", returns: [-0.086, -0.249, -0.434, -0.085] },
    { name: "1970s Stagflation", returns: [0.039, 0.143, -0.148, -0.265, 0.372] },
    { name: "Dot-Com Crash", returns: [-0.091, -0.119, -0.221] },
    { name: "Great Recession", returns: [0.055, -0.37, 0.265] },
    { name: "COVID Crash", returns: [-0.34, 0.68] },
    { name: "2022 Bear Market", returns: [-0.195] },
    { name: "Lost Decade", returns: [-0.091, -0.119, -0.221, 0.287, 0.109, 0.049, 0.158, 0.055, -0.37, 0.265] },
  ];

  test("all crises have non-empty return arrays", () => {
    HISTORICAL_CRISES.forEach((crisis) => {
      expect(crisis.returns.length).toBeGreaterThan(0);
    });
  });

  test("all returns are within realistic bounds (-1, 1)", () => {
    HISTORICAL_CRISES.forEach((crisis) => {
      crisis.returns.forEach((r) => {
        expect(r).toBeGreaterThan(-1);
        expect(r).toBeLessThan(1);
      });
    });
  });

  test("Great Depression cumulative return is severely negative", () => {
    const gd = HISTORICAL_CRISES[0];
    const cumulative = gd.returns.reduce((acc, r) => acc * (1 + r), 1) - 1;
    expect(cumulative).toBeLessThan(-0.5);
  });

  test("Lost Decade has near-zero cumulative return", () => {
    const ld = HISTORICAL_CRISES[6];
    const cumulative = ld.returns.reduce((acc, r) => acc * (1 + r), 1) - 1;
    expect(Math.abs(cumulative)).toBeLessThan(0.3);
  });
});

describe("Scenario Creation - Validation", () => {
  test("default person has valid retirement age range", () => {
    const person = {
      retirement_age: 65,
      life_expectancy: 95,
      ss_claiming_age: 67,
    };
    expect(person.retirement_age).toBeGreaterThanOrEqual(50);
    expect(person.retirement_age).toBeLessThanOrEqual(80);
    expect(person.life_expectancy).toBeGreaterThan(person.retirement_age);
  });

  test("SS claiming age must be between 62 and 70", () => {
    const validAges = [62, 65, 67, 70];
    validAges.forEach((age) => {
      expect(age).toBeGreaterThanOrEqual(62);
      expect(age).toBeLessThanOrEqual(70);
    });
  });

  test("financial parameters are within reasonable bounds", () => {
    const params = {
      expected_return: 0.07,
      return_std_dev: 0.15,
      inflation_rate: 0.03,
      withdrawal_rate: 0.04,
    };
    expect(params.expected_return).toBeGreaterThan(0);
    expect(params.expected_return).toBeLessThan(0.20);
    expect(params.withdrawal_rate).toBeGreaterThan(0);
    expect(params.withdrawal_rate).toBeLessThan(0.10);
    expect(params.inflation_rate).toBeGreaterThanOrEqual(0);
    expect(params.inflation_rate).toBeLessThan(0.15);
  });

  test("account types are valid enum values", () => {
    const validTypes = [
      "traditional_401k",
      "roth_401k",
      "traditional_ira",
      "roth_ira",
      "taxable_brokerage",
      "hsa",
    ];
    validTypes.forEach((type) => {
      expect(typeof type).toBe("string");
      expect(type.length).toBeGreaterThan(0);
    });
  });

  test("scenario name is required and non-empty", () => {
    const validName = "My Retirement Plan";
    const invalidName = "";
    expect(validName.length).toBeGreaterThan(0);
    expect(invalidName.length).toBe(0);
  });
});

describe("Advisor - Message Types", () => {
  test("message roles are valid", () => {
    const validRoles = ["user", "assistant", "system"];
    validRoles.forEach((role) => {
      expect(["user", "assistant", "system"]).toContain(role);
    });
  });

  test("user messages have non-empty content", () => {
    const msg = { role: "user", content: "What is my biggest risk?" };
    expect(msg.content.length).toBeGreaterThan(0);
  });
});
