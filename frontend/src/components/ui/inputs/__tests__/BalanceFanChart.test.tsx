import React from "react";
import { render, screen } from "@testing-library/react";
import { BalanceFanChart } from "@/components/charts/balance-fan-chart";

const MOCK_BANDS = {
  years: [2025, 2030, 2035, 2040],
  p5: [500000, 400000, 300000, 100000],
  p25: [750000, 700000, 650000, 550000],
  p50: [1000000, 1050000, 1100000, 950000],
  p75: [1300000, 1400000, 1500000, 1400000],
  p95: [1800000, 2000000, 2200000, 2100000],
};

// Mock recharts to avoid SVG render issues in jsdom
jest.mock("recharts", () => {
  const MockComp = ({ children }: { children?: React.ReactNode }) => (
    <div>{children}</div>
  );
  return {
    ResponsiveContainer: MockComp,
    ComposedChart: MockComp,
    Area: ({ dataKey }: { dataKey: string }) => (
      <div data-testid={`area-${dataKey}`} />
    ),
    Line: ({ dataKey }: { dataKey: string }) => (
      <div data-testid={`line-${dataKey}`} />
    ),
    XAxis: MockComp,
    YAxis: MockComp,
    CartesianGrid: MockComp,
    Tooltip: MockComp,
    Legend: MockComp,
  };
});

describe("BalanceFanChart", () => {
  it("renders no-data placeholder when bands is empty", () => {
    render(
      <BalanceFanChart bands={{ years: [], p5: [], p25: [], p50: [], p75: [], p95: [] }} />
    );
    expect(screen.getByText("No data available")).toBeInTheDocument();
  });

  it("renders paired Area bands for outerLow, inner, outerHigh", () => {
    render(<BalanceFanChart bands={MOCK_BANDS} />);
    expect(screen.getByTestId("area-outerLow")).toBeInTheDocument();
    expect(screen.getByTestId("area-inner")).toBeInTheDocument();
    expect(screen.getByTestId("area-outerHigh")).toBeInTheDocument();
  });

  it("renders a Line for median (p50)", () => {
    render(<BalanceFanChart bands={MOCK_BANDS} />);
    expect(screen.getByTestId("line-p50")).toBeInTheDocument();
  });

  it("renders accessible data table with aria-label", () => {
    render(<BalanceFanChart bands={MOCK_BANDS} />);
    expect(
      screen.getByRole("table", { name: /Portfolio balance percentile data/ })
    ).toBeInTheDocument();
  });

  it("accessible table has correct column headers", () => {
    render(<BalanceFanChart bands={MOCK_BANDS} />);
    expect(screen.getByText("Year")).toBeInTheDocument();
    expect(screen.getByText("Median (50th)")).toBeInTheDocument();
    expect(screen.getByText("5th Percentile")).toBeInTheDocument();
    expect(screen.getByText("95th Percentile")).toBeInTheDocument();
  });

  it("legend explains outer band = 90% of outcomes", () => {
    render(<BalanceFanChart bands={MOCK_BANDS} />);
    const matches = screen.getAllByText(/Outer band.*90%.*outcomes/i);
    expect(matches.length).toBeGreaterThan(0);
  });

  it("legend explains inner band = 50% of outcomes", () => {
    render(<BalanceFanChart bands={MOCK_BANDS} />);
    const matches = screen.getAllByText(/Inner band.*50%.*outcomes/i);
    expect(matches.length).toBeGreaterThan(0);
  });
});
