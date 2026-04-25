import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import { AgeInput } from "../AgeInput";

describe("AgeInput", () => {
  it("renders numeric input and slider", () => {
    const onChange = jest.fn();
    render(<AgeInput value={65} onChange={onChange} />);
    const numericInput = screen.getByRole("spinbutton");
    const slider = screen.getByRole("slider");
    expect(numericInput).toBeInTheDocument();
    expect(slider).toBeInTheDocument();
  });

  it("numeric input reflects value", () => {
    render(<AgeInput value={67} onChange={jest.fn()} />);
    const numericInput = screen.getByRole("spinbutton") as HTMLInputElement;
    expect(numericInput.value).toBe("67");
  });

  it("slider reflects value", () => {
    render(<AgeInput value={67} onChange={jest.fn()} />);
    const slider = screen.getByRole("slider") as HTMLInputElement;
    expect(Number(slider.value)).toBe(67);
  });

  it("slider and numeric input stay in sync: changing slider updates value", () => {
    const onChange = jest.fn();
    render(<AgeInput value={65} onChange={onChange} />);
    const slider = screen.getByRole("slider");
    fireEvent.change(slider, { target: { value: "70" } });
    expect(onChange).toHaveBeenCalledWith(70);
  });

  it("changing numeric input calls onChange", () => {
    const onChange = jest.fn();
    render(<AgeInput value={65} onChange={onChange} />);
    const numericInput = screen.getByRole("spinbutton");
    fireEvent.change(numericInput, { target: { value: "62" } });
    expect(onChange).toHaveBeenCalledWith(62);
  });

  it("clamps numeric input to min", () => {
    const onChange = jest.fn();
    render(<AgeInput value={65} onChange={onChange} min={62} max={70} />);
    const numericInput = screen.getByRole("spinbutton");
    fireEvent.change(numericInput, { target: { value: "50" } });
    expect(onChange).toHaveBeenCalledWith(62);
  });

  it("renders SS marks 62/65/67/70 by default when in range", () => {
    render(<AgeInput value={65} onChange={jest.fn()} min={62} max={70} />);
    expect(screen.getByRole("button", { name: /Set age to 62/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Set age to 70/ })).toBeInTheDocument();
  });

  it("renders label", () => {
    render(<AgeInput value={65} onChange={jest.fn()} label="Retirement Age" />);
    expect(screen.getByText("Retirement Age")).toBeInTheDocument();
  });
});
