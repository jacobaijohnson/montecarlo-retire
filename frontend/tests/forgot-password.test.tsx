/**
 * @jest-environment jsdom
 */
import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";

// --- Mocks ---

// Mock next/navigation
const mockPush = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush }),
  useSearchParams: () => new URLSearchParams(""),
}));

// Mock auth-client
const mockRequestPasswordReset = jest.fn();
const mockResetPassword = jest.fn();
jest.mock("@/lib/auth-client", () => ({
  authClient: {
    requestPasswordReset: (...args: unknown[]) => mockRequestPasswordReset(...args),
    resetPassword: (...args: unknown[]) => mockResetPassword(...args),
  },
}));

// Import pages after mocks
import ForgotPasswordPage from "@/app/(auth)/forgot-password/page";

describe("ForgotPasswordPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it("renders the forgot password form", () => {
    render(<ForgotPasswordPage />);
    expect(screen.getByText("Forgot Password")).toBeInTheDocument();
    expect(screen.getByLabelText(/email/i)).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /request reset link/i })
    ).toBeInTheDocument();
  });

  it("has a link back to sign in", () => {
    render(<ForgotPasswordPage />);
    const link = screen.getByText("Sign in");
    expect(link).toHaveAttribute("href", "/login");
  });

  it("shows success message after submitting email", async () => {
    mockRequestPasswordReset.mockResolvedValue({ data: {}, error: null });

    render(<ForgotPasswordPage />);

    fireEvent.change(screen.getByLabelText(/email/i), {
      target: { value: "test@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: /request reset link/i }));

    await waitFor(() => {
      expect(screen.getByText("Request Submitted")).toBeInTheDocument();
    });

    // Tells user to contact admin for the link
    expect(screen.getByText(/server administrator/i)).toBeInTheDocument();
    expect(screen.getByText(/docker logs/i)).toBeInTheDocument();

    expect(mockRequestPasswordReset).toHaveBeenCalledWith({
      email: "test@example.com",
      redirectTo: "/reset-password",
    });
  });

  it("shows success even if email does not exist (prevents enumeration)", async () => {
    mockRequestPasswordReset.mockResolvedValue({
      data: null,
      error: { message: "User not found" },
    });

    render(<ForgotPasswordPage />);

    fireEvent.change(screen.getByLabelText(/email/i), {
      target: { value: "nonexistent@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: /request reset link/i }));

    await waitFor(() => {
      expect(screen.getByText("Request Submitted")).toBeInTheDocument();
    });
  });

  it("shows error on network failure", async () => {
    mockRequestPasswordReset.mockRejectedValue(new Error("network error"));

    render(<ForgotPasswordPage />);

    fireEvent.change(screen.getByLabelText(/email/i), {
      target: { value: "test@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: /request reset link/i }));

    await waitFor(() => {
      expect(
        screen.getByText(/unable to connect/i)
      ).toBeInTheDocument();
    });
  });

  it("allows trying a different email after success", async () => {
    mockRequestPasswordReset.mockResolvedValue({ data: {}, error: null });

    render(<ForgotPasswordPage />);

    fireEvent.change(screen.getByLabelText(/email/i), {
      target: { value: "test@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: /request reset link/i }));

    await waitFor(() => {
      expect(screen.getByText("Request Submitted")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText(/try a different email/i));

    expect(screen.getByText("Forgot Password")).toBeInTheDocument();
  });
});
