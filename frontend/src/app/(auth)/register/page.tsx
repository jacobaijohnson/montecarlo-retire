"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useAuthStore } from "@/lib/store/auth-store";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { BarChart3, Lock, Key, Mail, ShieldCheck } from "lucide-react";

interface RegistrationConfig {
  registration_open: boolean;
  gates: string[];
  requires_approval: boolean;
}

export default function RegisterPage() {
  const router = useRouter();
  const { register, isLoading, error, clearError } = useAuthStore();
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [inviteCode, setInviteCode] = useState("");
  const [localError, setLocalError] = useState("");
  const [pendingApproval, setPendingApproval] = useState(false);

  // Dynamic registration config
  const [config, setConfig] = useState<RegistrationConfig | null>(null);
  const [configLoading, setConfigLoading] = useState(true);

  useEffect(() => {
    fetch("/api/auth/config")
      .then((r) => r.json())
      .then((data) => {
        setConfig(data);
        setConfigLoading(false);
      })
      .catch(() => {
        // Default to closed if we can't reach the config endpoint
        setConfig({
          registration_open: false,
          gates: [],
          requires_approval: false,
        });
        setConfigLoading(false);
      });
  }, []);

  const hasInviteGate = config?.gates.includes("invite") ?? false;
  const hasAllowlistGate = config?.gates.includes("allowlist") ?? false;
  const requiresApproval = config?.requires_approval ?? false;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLocalError("");

    if (password !== confirmPassword) {
      setLocalError("Passwords do not match");
      return;
    }
    if (password.length < 8) {
      setLocalError("Password must be at least 8 characters");
      return;
    }

    try {
      await register(
        email,
        name,
        password,
        inviteCode || undefined
      );

      if (requiresApproval) {
        setPendingApproval(true);
      } else {
        router.push("/scenarios");
      }
    } catch {
      // Error is handled by the store
    }
  };

  const displayError = localError || error;

  // Loading state
  if (configLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background">
        <p className="text-muted-foreground">Loading...</p>
      </div>
    );
  }

  // Registration is closed
  if (!config?.registration_open) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background p-4">
        <Card className="w-full max-w-md">
          <CardHeader className="text-center">
            <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-destructive/10">
              <Lock className="h-6 w-6 text-destructive" />
            </div>
            <CardTitle className="text-2xl">Registration Closed</CardTitle>
            <CardDescription>
              New account registration is currently disabled. Contact the
              server administrator to request access.
            </CardDescription>
          </CardHeader>
          <CardFooter className="justify-center">
            <Link href="/login" className="text-primary hover:underline text-sm">
              Already have an account? Sign in
            </Link>
          </CardFooter>
        </Card>
      </div>
    );
  }

  // Account created, pending approval
  if (pendingApproval) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background p-4">
        <Card className="w-full max-w-md">
          <CardHeader className="text-center">
            <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-amber-500/10">
              <ShieldCheck className="h-6 w-6 text-amber-500" />
            </div>
            <CardTitle className="text-2xl">Account Pending Approval</CardTitle>
            <CardDescription>
              Your account has been created successfully. An administrator
              will review and approve your access. You will be able to sign
              in once approved.
            </CardDescription>
          </CardHeader>
          <CardFooter className="justify-center">
            <Link href="/login" className="text-primary hover:underline text-sm">
              Back to Sign In
            </Link>
          </CardFooter>
        </Card>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-4">
      <Card className="w-full max-w-md">
        <CardHeader className="text-center">
          <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-primary/10">
            <BarChart3 className="h-6 w-6 text-primary" />
          </div>
          <CardTitle className="text-2xl">Create Account</CardTitle>
          <CardDescription>
            Start planning your retirement today
          </CardDescription>
        </CardHeader>

        <form onSubmit={handleSubmit}>
          <CardContent className="space-y-4">
            {displayError && (
              <div className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
                {displayError}
              </div>
            )}

            {/* Gate info banner */}
            {(hasInviteGate || hasAllowlistGate) && (
              <div className="rounded-md bg-muted p-3 text-sm space-y-1">
                <p className="font-medium text-foreground">
                  Registration requirements:
                </p>
                <p className="text-muted-foreground">
                  You need{" "}
                  {[
                    hasAllowlistGate && "an approved email address",
                    hasInviteGate && "a valid invite code",
                  ]
                    .filter(Boolean)
                    .join(" or ")}{" "}
                  to register.
                </p>
                {requiresApproval && (
                  <p className="text-amber-600 text-xs mt-1">
                    Accounts also require admin approval after registration.
                  </p>
                )}
              </div>
            )}

            <div className="space-y-2">
              <label htmlFor="name" className="text-sm font-medium">
                Full Name
              </label>
              <Input
                id="name"
                type="text"
                placeholder="John Doe"
                value={name}
                onChange={(e) => {
                  setName(e.target.value);
                  clearError();
                  setLocalError("");
                }}
                required
                autoComplete="name"
              />
            </div>

            <div className="space-y-2">
              <label htmlFor="email" className="text-sm font-medium flex items-center gap-1">
                <Mail className="h-3.5 w-3.5" />
                Email
              </label>
              <Input
                id="email"
                type="email"
                placeholder="you@example.com"
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  clearError();
                  setLocalError("");
                }}
                required
                autoComplete="email"
              />
              {hasAllowlistGate && (
                <p className="text-xs text-muted-foreground">
                  Must match an allowed email or domain.
                </p>
              )}
            </div>

            {/* Invite Code field — only shown when invite gate is active */}
            {hasInviteGate && (
              <div className="space-y-2">
                <label
                  htmlFor="inviteCode"
                  className="text-sm font-medium flex items-center gap-1"
                >
                  <Key className="h-3.5 w-3.5" />
                  Invite Code
                  {hasAllowlistGate && (
                    <span className="text-xs text-muted-foreground font-normal ml-1">
                      (or use an allowed email)
                    </span>
                  )}
                </label>
                <Input
                  id="inviteCode"
                  type="text"
                  placeholder="Enter your invite code"
                  value={inviteCode}
                  onChange={(e) => {
                    setInviteCode(e.target.value.trim());
                    clearError();
                    setLocalError("");
                  }}
                  autoComplete="off"
                />
              </div>
            )}

            <div className="space-y-2">
              <label htmlFor="password" className="text-sm font-medium">
                Password
              </label>
              <Input
                id="password"
                type="password"
                placeholder="At least 8 characters"
                value={password}
                onChange={(e) => {
                  setPassword(e.target.value);
                  clearError();
                  setLocalError("");
                }}
                required
                autoComplete="new-password"
              />
            </div>

            <div className="space-y-2">
              <label htmlFor="confirmPassword" className="text-sm font-medium">
                Confirm Password
              </label>
              <Input
                id="confirmPassword"
                type="password"
                placeholder="Confirm your password"
                value={confirmPassword}
                onChange={(e) => {
                  setConfirmPassword(e.target.value);
                  setLocalError("");
                }}
                required
                autoComplete="new-password"
              />
            </div>
          </CardContent>

          <CardFooter className="flex flex-col gap-4">
            <Button type="submit" className="w-full" disabled={isLoading}>
              {isLoading ? "Creating account..." : "Create Account"}
            </Button>
            <p className="text-sm text-muted-foreground">
              Already have an account?{" "}
              <Link href="/login" className="text-primary hover:underline">
                Sign in
              </Link>
            </p>
          </CardFooter>
        </form>
      </Card>
    </div>
  );
}
