/**
 * @jest-environment jsdom
 */
import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";

// --- Mocks ---
jest.mock("next/link", () => {
  return ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  );
});

// Import components
import GlobalError from "@/app/global-error";
import DashboardError from "@/app/(dashboard)/error";
import AuthError from "@/app/(auth)/error";
import NotFound from "@/app/not-found";

describe("GlobalError", () => {
  // GlobalError renders its own <html>/<body> (Next.js global-error convention).
  // React 19 throws a validateDOMNesting error when <html> is nested inside
  // the jsdom document. We suppress the console.error for these tests.
  let consoleSpy: jest.SpyInstance;

  beforeEach(() => {
    consoleSpy = jest.spyOn(console, "error").mockImplementation(() => {});
  });

  afterEach(() => {
    consoleSpy.mockRestore();
  });

  it("renders error message and try again button", () => {
    const mockReset = jest.fn();
    render(
      <GlobalError
        error={new Error("test error") as Error & { digest?: string }}
        reset={mockReset}
      />
    );

    expect(screen.getByText("Something went wrong")).toBeInTheDocument();
    expect(screen.getByText("Try again")).toBeInTheDocument();
  });

  it("calls reset when try again is clicked", () => {
    const mockReset = jest.fn();
    render(
      <GlobalError
        error={new Error("test error") as Error & { digest?: string }}
        reset={mockReset}
      />
    );

    fireEvent.click(screen.getByText("Try again"));
    expect(mockReset).toHaveBeenCalledTimes(1);
  });

  it("displays error digest when available", () => {
    const mockReset = jest.fn();
    const error = new Error("test error") as Error & { digest?: string };
    error.digest = "abc123";

    render(<GlobalError error={error} reset={mockReset} />);

    expect(screen.getByText(/abc123/)).toBeInTheDocument();
  });
});

describe("DashboardError", () => {
  it("renders error message with dashboard context", () => {
    const mockReset = jest.fn();
    render(
      <DashboardError
        error={new Error("dashboard error") as Error & { digest?: string }}
        reset={mockReset}
      />
    );

    expect(screen.getByText("Something went wrong")).toBeInTheDocument();
    expect(screen.getByText("dashboard error")).toBeInTheDocument();
  });

  it("has both try again and go to dashboard buttons", () => {
    const mockReset = jest.fn();
    render(
      <DashboardError
        error={new Error("test") as Error & { digest?: string }}
        reset={mockReset}
      />
    );

    expect(screen.getByText("Try again")).toBeInTheDocument();
    expect(screen.getByText("Go to Dashboard")).toBeInTheDocument();
  });

  it("go to dashboard links to /scenarios", () => {
    const mockReset = jest.fn();
    render(
      <DashboardError
        error={new Error("test") as Error & { digest?: string }}
        reset={mockReset}
      />
    );

    const link = screen.getByText("Go to Dashboard");
    expect(link).toHaveAttribute("href", "/scenarios");
  });
});

describe("AuthError", () => {
  it("renders authentication error message", () => {
    const mockReset = jest.fn();
    render(
      <AuthError
        error={new Error("auth failed") as Error & { digest?: string }}
        reset={mockReset}
      />
    );

    expect(screen.getByText("Authentication Error")).toBeInTheDocument();
    expect(screen.getByText("auth failed")).toBeInTheDocument();
  });

  it("has back to login link", () => {
    const mockReset = jest.fn();
    render(
      <AuthError
        error={new Error("test") as Error & { digest?: string }}
        reset={mockReset}
      />
    );

    const link = screen.getByText("Back to Login");
    expect(link).toHaveAttribute("href", "/login");
  });
});

describe("NotFound (404)", () => {
  it("renders 404 page with correct heading", () => {
    render(<NotFound />);

    expect(screen.getByText("404")).toBeInTheDocument();
    expect(screen.getByText("Page not found")).toBeInTheDocument();
  });

  it("has a link to the dashboard", () => {
    render(<NotFound />);

    const link = screen.getByText("Go to Dashboard");
    expect(link).toHaveAttribute("href", "/scenarios");
  });

  it("shows descriptive message", () => {
    render(<NotFound />);

    expect(
      screen.getByText(/does not exist or has been moved/)
    ).toBeInTheDocument();
  });
});
