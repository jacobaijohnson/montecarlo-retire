/**
 * Tests for AdvisorDisclaimerModal lifecycle.
 */

import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { AdvisorDisclaimerModal } from "@/components/advisor/AdvisorDisclaimerModal";

const LS_KEY = "advisor_disclaimer_accepted_at";

// Radix Dialog uses globalThis.matchMedia which jsdom doesn't have
beforeAll(() => {
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    value: jest.fn().mockImplementation((query: string) => ({
      matches: false,
      media: query,
      onchange: null,
      addListener: jest.fn(),
      removeListener: jest.fn(),
      addEventListener: jest.fn(),
      removeEventListener: jest.fn(),
      dispatchEvent: jest.fn(),
    })),
  });
});

describe("AdvisorDisclaimerModal", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  test("shows modal when no localStorage key exists", async () => {
    render(<AdvisorDisclaimerModal />);
    await waitFor(() => {
      expect(
        screen.getByText("Before you use the AI Advisor")
      ).toBeInTheDocument();
    });
  });

  test("does not show modal when localStorage key already set", () => {
    localStorage.setItem(LS_KEY, new Date().toISOString());
    render(<AdvisorDisclaimerModal />);
    expect(
      screen.queryByText("Before you use the AI Advisor")
    ).not.toBeInTheDocument();
  });

  test("Continue button is disabled before checkbox is ticked", async () => {
    render(<AdvisorDisclaimerModal />);
    await waitFor(() =>
      expect(
        screen.getByText("Before you use the AI Advisor")
      ).toBeInTheDocument()
    );
    const btn = screen.getByRole("button", { name: /continue/i });
    expect(btn).toBeDisabled();
  });

  test("Continue button enables after checkbox is ticked", async () => {
    render(<AdvisorDisclaimerModal />);
    await waitFor(() =>
      expect(
        screen.getByText("Before you use the AI Advisor")
      ).toBeInTheDocument()
    );
    const checkbox = screen.getByRole("checkbox");
    fireEvent.click(checkbox);
    const btn = screen.getByRole("button", { name: /continue/i });
    expect(btn).not.toBeDisabled();
  });

  test("accepting sets localStorage key and hides modal", async () => {
    render(<AdvisorDisclaimerModal />);
    await waitFor(() =>
      expect(
        screen.getByText("Before you use the AI Advisor")
      ).toBeInTheDocument()
    );

    // Tick checkbox, then click Continue
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: /continue/i }));

    await waitFor(() => {
      expect(localStorage.getItem(LS_KEY)).not.toBeNull();
    });

    // Modal should no longer be visible
    expect(
      screen.queryByText("Before you use the AI Advisor")
    ).not.toBeInTheDocument();
  });

  test("sets a valid ISO timestamp on acceptance", async () => {
    render(<AdvisorDisclaimerModal />);
    await waitFor(() =>
      screen.getByText("Before you use the AI Advisor")
    );
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: /continue/i }));

    await waitFor(() => {
      const val = localStorage.getItem(LS_KEY);
      expect(val).not.toBeNull();
      expect(new Date(val!).toISOString()).toBe(val);
    });
  });

  test("modal cannot be dismissed without accepting (escape/overlay ignored)", async () => {
    render(<AdvisorDisclaimerModal />);
    await waitFor(() =>
      screen.getByText("Before you use the AI Advisor")
    );

    // Press Escape — should be blocked
    fireEvent.keyDown(document, { key: "Escape", code: "Escape" });

    // Modal must still be present
    expect(
      screen.getByText("Before you use the AI Advisor")
    ).toBeInTheDocument();
    expect(localStorage.getItem(LS_KEY)).toBeNull();
  });
});
