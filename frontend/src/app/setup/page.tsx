"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { BarChart3, Check, Loader2, Shield, ArrowRight } from "lucide-react";

/**
 * First-Boot Setup Wizard
 *
 * Shown when no admin account exists. Guides the operator through
 * creating the initial admin account — similar to Nextcloud, Gitea,
 * and Portainer's first-run experience.
 *
 * SECURITY: The /api/setup/create-admin endpoint only works when
 * no admin exists. Once setup is complete, this page redirects to login.
 */
export default function SetupPage() {
  const router = useRouter();
  const [step, setStep] = useState<"check" | "form" | "done">("check");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [name, setName] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  // On mount, check if setup is actually needed
  useEffect(() => {
    async function checkSetup() {
      try {
        const res = await fetch("/api/setup/status");
        const data = await res.json();
        if (!data.setupRequired) {
          // Setup already done — redirect to login
          router.replace("/login");
          return;
        }
        setStep("form");
      } catch {
        // If we can't check, show the form anyway
        setStep("form");
      }
    }
    checkSetup();
  }, [router]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");

    // Validation
    if (!email || !password) {
      setError("Email and password are required.");
      return;
    }
    if (!email.includes("@") || !email.includes(".")) {
      setError("Please enter a valid email address.");
      return;
    }
    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setSaving(true);
    try {
      const res = await fetch("/api/setup/create-admin", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password, name: name || "Admin" }),
      });
      const data = await res.json();

      if (!res.ok) {
        setError(data.error || "Failed to create admin account.");
        setSaving(false);
        return;
      }

      setStep("done");
      // Redirect to login after a brief pause
      setTimeout(() => router.push("/login"), 2500);
    } catch {
      setError("Network error. Please try again.");
      setSaving(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-4">
      <div className="w-full max-w-lg">
        {/* Header */}
        <div className="text-center mb-8">
          <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-primary/10">
            <BarChart3 className="h-8 w-8 text-primary" />
          </div>
          <h1 className="text-3xl font-bold">Monte Carlo Retire</h1>
          <p className="text-muted-foreground mt-2">First-Time Setup</p>
        </div>

        {/* Loading state */}
        {step === "check" && (
          <div className="rounded-lg border bg-card p-8 text-center">
            <Loader2 className="h-8 w-8 animate-spin mx-auto text-primary" />
            <p className="mt-4 text-muted-foreground">
              Checking system status...
            </p>
          </div>
        )}

        {/* Setup form */}
        {step === "form" && (
          <div className="rounded-lg border bg-card p-8">
            <div className="flex items-center gap-3 mb-6">
              <Shield className="h-6 w-6 text-primary" />
              <div>
                <h2 className="text-xl font-semibold">
                  Create Admin Account
                </h2>
                <p className="text-sm text-muted-foreground">
                  Set up the administrator account to get started.
                </p>
              </div>
            </div>

            <form onSubmit={handleSubmit} className="space-y-4">
              {error && (
                <div className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
                  {error}
                </div>
              )}

              <div>
                <label
                  htmlFor="name"
                  className="block text-sm font-medium mb-1"
                >
                  Display Name
                </label>
                <input
                  id="name"
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                  placeholder="Admin"
                  autoComplete="name"
                />
                <p className="text-xs text-muted-foreground mt-1">
                  Optional. Shown in the app UI.
                </p>
              </div>

              <div>
                <label
                  htmlFor="email"
                  className="block text-sm font-medium mb-1"
                >
                  Email Address <span className="text-destructive">*</span>
                </label>
                <input
                  id="email"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                  placeholder="admin@example.com"
                  autoComplete="email"
                  required
                />
              </div>

              <div>
                <label
                  htmlFor="password"
                  className="block text-sm font-medium mb-1"
                >
                  Password <span className="text-destructive">*</span>
                </label>
                <input
                  id="password"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                  placeholder="Minimum 8 characters"
                  autoComplete="new-password"
                  minLength={8}
                  required
                />
              </div>

              <div>
                <label
                  htmlFor="confirm-password"
                  className="block text-sm font-medium mb-1"
                >
                  Confirm Password <span className="text-destructive">*</span>
                </label>
                <input
                  id="confirm-password"
                  type="password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                  placeholder="Re-enter password"
                  autoComplete="new-password"
                  required
                />
              </div>

              <div className="pt-2">
                <button
                  type="submit"
                  disabled={saving}
                  className="w-full rounded-md bg-primary px-4 py-3 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50 flex items-center justify-center gap-2"
                >
                  {saving ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Creating Account...
                    </>
                  ) : (
                    <>
                      Create Admin Account
                      <ArrowRight className="h-4 w-4" />
                    </>
                  )}
                </button>
              </div>
            </form>

            <div className="mt-6 rounded-md bg-muted/50 p-4">
              <p className="text-xs text-muted-foreground">
                <strong>Tip:</strong> You can also pre-configure the admin
                account by setting <code>ADMIN_EMAIL</code> and{" "}
                <code>ADMIN_PASSWORD</code> environment variables before
                starting the container. This is useful for automated
                deployments.
              </p>
            </div>
          </div>
        )}

        {/* Success state */}
        {step === "done" && (
          <div className="rounded-lg border bg-card p-8 text-center">
            <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-green-500/10">
              <Check className="h-6 w-6 text-green-500" />
            </div>
            <h2 className="text-xl font-semibold mb-2">Setup Complete</h2>
            <p className="text-muted-foreground">
              Your admin account has been created. Redirecting to login...
            </p>
          </div>
        )}

        {/* Footer */}
        <p className="text-center text-xs text-muted-foreground mt-6">
          Monte Carlo Retire — Self-Hosted Retirement Planning
        </p>
      </div>
    </div>
  );
}
