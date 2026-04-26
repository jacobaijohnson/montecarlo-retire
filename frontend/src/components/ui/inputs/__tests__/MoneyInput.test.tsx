import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MoneyInput } from "../MoneyInput";

// react-number-format requires this for jsdom
Object.defineProperty(window, "getComputedStyle", {
  value: () => ({
    getPropertyValue: () => "",
  }),
});

describe("MoneyInput", () => {
  it("renders empty when value is undefined", () => {
    const onChange = jest.fn();
    render(<MoneyInput value={undefined} onChange={onChange} />);
    const input = screen.getByRole("textbox") as HTMLInputElement;
    expect(input.value).toBe("");
  });

  it("calls onChange with undefined when cleared", () => {
    const onChange = jest.fn();
    render(<MoneyInput value={100} onChange={onChange} />);
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "" } });
    expect(onChange).toHaveBeenCalledWith(undefined);
  });

  it("displays 1000000 as comma-formatted 1,000,000", () => {
    const onChange = jest.fn();
    render(<MoneyInput value={1000000} onChange={onChange} />);
    const input = screen.getByRole("textbox") as HTMLInputElement;
    expect(input.value).toBe("1,000,000");
  });

  it("shows $ prefix by default", () => {
    render(<MoneyInput value={100} onChange={jest.fn()} />);
    expect(screen.getByText("$")).toBeInTheDocument();
  });

  it("shows custom currency symbol", () => {
    render(<MoneyInput value={100} onChange={jest.fn()} currency="EUR" />);
    expect(screen.getByText("€")).toBeInTheDocument();
  });

  it("renders label and helperText", () => {
    render(
      <MoneyInput
        value={0}
        onChange={jest.fn()}
        label="Balance"
        helperText="Enter your total balance"
      />
    );
    expect(screen.getByText("Balance")).toBeInTheDocument();
    expect(screen.getByText("Enter your total balance")).toBeInTheDocument();
  });

  it("renders error instead of helperText", () => {
    render(
      <MoneyInput
        value={0}
        onChange={jest.fn()}
        helperText="helper"
        error="Amount required"
      />
    );
    expect(screen.getByText("Amount required")).toBeInTheDocument();
    expect(screen.queryByText("helper")).not.toBeInTheDocument();
  });
});
