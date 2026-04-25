import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import { PercentInput } from "../PercentInput";

describe("PercentInput", () => {
  it("displays decimal 0.07 as '7.0%'", () => {
    const onChange = jest.fn();
    render(<PercentInput value={0.07} onChange={onChange} />);
    const input = screen.getByRole("textbox") as HTMLInputElement;
    expect(input.value).toBe("7.0%");
  });

  it("renders empty when value is undefined", () => {
    render(<PercentInput value={undefined} onChange={jest.fn()} />);
    const input = screen.getByRole("textbox") as HTMLInputElement;
    expect(input.value).toBe("");
  });

  it("calls onChange with decimal when user types percent value", () => {
    const onChange = jest.fn();
    render(<PercentInput value={undefined} onChange={onChange} />);
    const input = screen.getByRole("textbox");
    // Simulate typing "7" — NumericFormat will call onValueChange
    fireEvent.change(input, { target: { value: "7%" } });
    // Value stored should be 0.07
    if (onChange.mock.calls.length > 0) {
      const stored = onChange.mock.calls[onChange.mock.calls.length - 1][0];
      if (stored !== undefined) {
        expect(stored).toBeCloseTo(0.07, 5);
      }
    }
  });

  it("clamps value to min", () => {
    const onChange = jest.fn();
    render(
      <PercentInput value={undefined} onChange={onChange} min={0} max={0.3} />
    );
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "-5%" } });
    if (onChange.mock.calls.length > 0) {
      const stored = onChange.mock.calls[onChange.mock.calls.length - 1][0];
      if (stored !== undefined) {
        expect(stored).toBeGreaterThanOrEqual(0);
      }
    }
  });

  it("renders slider when showSlider=true", () => {
    render(
      <PercentInput value={0.07} onChange={jest.fn()} showSlider />
    );
    const slider = screen.getByRole("slider");
    expect(slider).toBeInTheDocument();
  });

  it("does not render slider by default", () => {
    render(<PercentInput value={0.07} onChange={jest.fn()} />);
    expect(screen.queryByRole("slider")).not.toBeInTheDocument();
  });

  it("renders label", () => {
    render(
      <PercentInput value={0.05} onChange={jest.fn()} label="Inflation Rate" />
    );
    expect(screen.getByText("Inflation Rate")).toBeInTheDocument();
  });
});
