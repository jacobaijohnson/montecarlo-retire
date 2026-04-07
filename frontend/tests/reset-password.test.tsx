/**
 * @jest-environment jsdom
 */
import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";

// --- Mocks ---

const mockPush = jest.fn();
let mockSearchParams = new URLSearchParams("token=valid-token-123");

jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush }),
  useSearchParams: () => mockSearchParams,
}));

const mockResetPassword = jest.fn();
jest.mock("@/lib/auth-client", () => ({
  authClient: {
    resetPassword: (...args: unknown[]) => mockResetPassword(...args),
  },
}));

import ResetPasswordPage from "@/app/(auth)/reset-password/page";

describe("ResetPasswordPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockSearchParams = new URLSearchParams("token=valid-token-123");
  });

  it("renders the reset password form when token is present", () => {
    render(<ResetPasswordPage />);
    expect(screen.getByText("Set New Password")).toBeInTheDocument();
    expect(screen.getByLabelText(/^new password$/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/confirm new password/i)).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /reset password/i })
    ).toBeInTheDocument();
  });

  it("shows invalid link message when no token", () => {
    mockSearchParams = new URLSearchParams("");
    render(<ResetPasswordPage />);
    expect(screen.getByText("Invalid Reset Link")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /request new reset link/i })
    ).toBeInTheDocument();
  });

  it("validates password match", async () => {
    render(<ResetPasswordPage />);

    fireEvent.change(screen.getByLabelText(/^new password$/i), {
      target: { value: "newpassword123" },
    });
    fireEvent.change(screen.getByLabelText(/confirm new password/i), {
      target: { value: "differentpassword" },
    });
    fireEvent.click(screen.getByRole("button", { name: /reset password/i }));

    await waitFor(() => {
      expect(screen.getByText(/passwords do not match/i)).toBeInTheDocument();
    });

    expect(mockResetPassword).not.toHaveBeenCalled();
  });

  it("validates minimum password length", async () => {
    render(<ResetPasswordPage />);

    // Need to use native input value setter for controlled components
    const pwInput = screen.getByLabelText(/^new password$/i);
    const confirmInput = screen.getByLabelText(/confirm new password/i);
    
    fireEvent.change(pwInput, { target: { value: "short" } });
    fireEvent.change(confirmInput, { target: { value: "short" } });
    fireEvent.click(screen.getByRole("button", { name: /reset password/i }));

    await waitFor(() => {
      // Error message + description both contain this text
      const matches = screen.getAllByText(/at least 8 characters/i);
      expect(matches.length).toBeGreaterThanOrEqual(2);
      // The error div specifically
      expect(
        screen.getByText("Password must be at least 8 characters")
      ).toBeInTheDocument();
    });

    expect(mockResetPassword).not.toHaveBeenCalled();
  });

  it("successfully resets password", async () => {
    mockResetPassword.mockResolvedValue({ data: {}, error: null });

    render(<ResetPasswordPage />);

    fireEvent.change(screen.getByLabelText(/^new password$/i), {
      target: { value: "newpassword123" },
    });
    fireEvent.change(screen.getByLabelText(/confirm new password/i), {
      target: { value: "newpassword123" },
    });
    fireEvent.click(screen.getByRole("button", { name: /reset password/i }));

    await waitFor(() => {
      expect(screen.getByText("Password Reset")).toBeInTheDocument();
      expect(
        screen.getByText(/successfully reset/i)
      ).toBeInTheDocument();
    });

    expect(mockResetPassword).toHaveBeenCalledWith({
      newPassword: "newpassword123",
      token: "valid-token-123",
    });
  });

  it("shows error for expired token", async () => {
    mockResetPassword.mockResolvedValue({
      data: null,
      error: { message: "Token expired" },
    });

    render(<ResetPasswordPage />);

    fireEvent.change(screen.getByLabelText(/^new password$/i), {
      target: { value: "newpassword123" },
    });
    fireEvent.change(screen.getByLabelText(/confirm new password/i), {
      target: { value: "newpassword123" },
    });
    fireEvent.click(screen.getByRole("button", { name: /reset password/i }));

    await waitFor(() => {
      expect(screen.getByText(/expired/i)).toBeInTheDocument();
    });
  });

  it("shows sign in button after successful reset", async () => {
    mockResetPassword.mockResolvedValue({ data: {}, error: null });

    render(<ResetPasswordPage />);

    fireEvent.change(screen.getByLabelText(/^new password$/i), {
      target: { value: "newpassword123" },
    });
    fireEvent.change(screen.getByLabelText(/confirm new password/i), {
      target: { value: "newpassword123" },
    });
    fireEvent.click(screen.getByRole("button", { name: /reset password/i }));

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: /sign in/i })
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /sign in/i }));
    expect(mockPush).toHaveBeenCalledWith("/login");
  });
});
