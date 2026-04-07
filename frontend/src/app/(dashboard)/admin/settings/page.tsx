"use client";

import { useState, useEffect, useCallback } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Shield, Lock, UserPlus, Mail, Key, CheckCircle, Save } from "lucide-react";

interface Settings {
  registration_mode: string;
  gates_allowlist: string;
  gates_invite: string;
  gates_approval: string;
  allowed_emails: string;
  allowed_domains: string;
  invite_expiry_hours: string;
}

export default function AdminSettingsPage() {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchSettings = useCallback(async () => {
    try {
      const res = await fetch("/api/admin/settings");
      const data = await res.json();
      setSettings(data.settings);
    } catch {
      setError("Failed to load settings");
    }
  }, []);

  useEffect(() => {
    fetchSettings();
  }, [fetchSettings]);

  const saveSettings = async (updates: Partial<Settings>) => {
    setSaving(true);
    setSaved(false);
    setError(null);
    try {
      const res = await fetch("/api/admin/settings", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(updates),
      });
      if (!res.ok) throw new Error("Failed to save");
      const data = await res.json();
      setSettings(data.settings);
      setSaved(true);
      setTimeout(() => setSaved(false), 3000);
    } catch {
      setError("Failed to save settings");
    } finally {
      setSaving(false);
    }
  };

  if (!settings) {
    return (
      <div className="flex h-full items-center justify-center">
        <p className="text-muted-foreground">Loading settings...</p>
      </div>
    );
  }

  const isClosed = settings.registration_mode === "closed";
  const isGated = settings.registration_mode === "gated";
  const gateAllowlist = settings.gates_allowlist === "true";
  const gateInvite = settings.gates_invite === "true";
  const gateApproval = settings.gates_approval === "true";
  const noEntryGates = !gateAllowlist && !gateInvite;

  return (
    <div className="space-y-6 p-6">
      <div>
        <h1 className="text-3xl font-bold">Registration Settings</h1>
        <p className="text-muted-foreground">
          Control who can create an account on this server.
        </p>
      </div>

      {error && (
        <div className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {error}
        </div>
      )}

      {saved && (
        <div className="flex items-center gap-2 rounded-md bg-green-500/10 p-3 text-sm text-green-500">
          <CheckCircle className="h-4 w-4" />
          Settings saved successfully
        </div>
      )}

      {/* Registration Mode Toggle */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Shield className="h-5 w-5" />
            Registration Mode
          </CardTitle>
          <CardDescription>
            Default is closed. Open registration by switching to gated mode and
            enabling at least one entry gate below.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="flex gap-3">
            <Button
              variant={isClosed ? "default" : "outline"}
              onClick={() =>
                saveSettings({ registration_mode: "closed" })
              }
              disabled={saving}
              className="flex items-center gap-2"
            >
              <Lock className="h-4 w-4" />
              Closed
            </Button>
            <Button
              variant={isGated ? "default" : "outline"}
              onClick={() =>
                saveSettings({ registration_mode: "gated" })
              }
              disabled={saving}
              className="flex items-center gap-2"
            >
              <UserPlus className="h-4 w-4" />
              Open Registration
            </Button>
          </div>
          {isClosed && (
            <p className="mt-3 text-sm text-muted-foreground">
              Only the admin can create accounts. No self-registration.
            </p>
          )}
          {isGated && noEntryGates && !gateApproval && (
            <p className="mt-3 text-sm text-amber-500">
              Registration is open but no gates are enabled — anyone can
              register freely. Enable at least one gate below to restrict access.
            </p>
          )}
        </CardContent>
      </Card>

      {/* Entry Gates (only shown when gated) */}
      {isGated && (
        <>
          <Card>
            <CardHeader>
              <CardTitle className="text-lg">
                Entry Gates
                <span className="ml-2 text-sm font-normal text-muted-foreground">
                  (user must pass at least one)
                </span>
              </CardTitle>
              <CardDescription>
                Enable one or more gates. A new user only needs to satisfy
                any single active gate to register.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-6">
              {/* Allowlist Gate */}
              <div className="space-y-3 rounded-lg border p-4">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Mail className="h-4 w-4 text-blue-500" />
                    <span className="font-medium">Email Allowlist</span>
                  </div>
                  <Button
                    variant={gateAllowlist ? "default" : "outline"}
                    size="sm"
                    onClick={() =>
                      saveSettings({
                        gates_allowlist: gateAllowlist ? "false" : "true",
                      })
                    }
                    disabled={saving}
                  >
                    {gateAllowlist ? "Enabled" : "Disabled"}
                  </Button>
                </div>
                {gateAllowlist && (
                  <div className="space-y-3 pl-6">
                    <div>
                      <label className="text-sm font-medium">
                        Allowed Emails
                      </label>
                      <p className="text-xs text-muted-foreground mb-1">
                        Comma-separated list of exact email addresses
                      </p>
                      <div className="flex gap-2">
                        <Input
                          placeholder="user1@example.com, user2@example.com"
                          defaultValue={settings.allowed_emails}
                          onBlur={(e) =>
                            saveSettings({
                              allowed_emails: e.target.value,
                            })
                          }
                        />
                      </div>
                    </div>
                    <div>
                      <label className="text-sm font-medium">
                        Allowed Domains
                      </label>
                      <p className="text-xs text-muted-foreground mb-1">
                        Comma-separated domains (include @). Anyone with a
                        matching domain can register.
                      </p>
                      <div className="flex gap-2">
                        <Input
                          placeholder="@mycompany.com, @family.net"
                          defaultValue={settings.allowed_domains}
                          onBlur={(e) =>
                            saveSettings({
                              allowed_domains: e.target.value,
                            })
                          }
                        />
                      </div>
                    </div>
                  </div>
                )}
              </div>

              {/* Invite Gate */}
              <div className="space-y-3 rounded-lg border p-4">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Key className="h-4 w-4 text-purple-500" />
                    <span className="font-medium">Invite Codes</span>
                  </div>
                  <Button
                    variant={gateInvite ? "default" : "outline"}
                    size="sm"
                    onClick={() =>
                      saveSettings({
                        gates_invite: gateInvite ? "false" : "true",
                      })
                    }
                    disabled={saving}
                  >
                    {gateInvite ? "Enabled" : "Disabled"}
                  </Button>
                </div>
                {gateInvite && (
                  <div className="pl-6">
                    <div>
                      <label className="text-sm font-medium">
                        Code Expiry (hours)
                      </label>
                      <p className="text-xs text-muted-foreground mb-1">
                        Codes expire after this many hours, or after 1 use —
                        whichever comes first.
                      </p>
                      <div className="flex items-center gap-2">
                        <Input
                          type="number"
                          className="w-24"
                          defaultValue={settings.invite_expiry_hours}
                          onBlur={(e) =>
                            saveSettings({
                              invite_expiry_hours: e.target.value,
                            })
                          }
                        />
                        <span className="text-sm text-muted-foreground">
                          hours
                        </span>
                      </div>
                    </div>
                    <p className="mt-2 text-xs text-muted-foreground">
                      Generate and manage invite codes from the{" "}
                      <a
                        href="/admin/invites"
                        className="text-primary hover:underline"
                      >
                        Invite Codes
                      </a>{" "}
                      page.
                    </p>
                  </div>
                )}
              </div>
            </CardContent>
          </Card>

          {/* Approval Gate (post-entry) */}
          <Card>
            <CardHeader>
              <CardTitle className="text-lg">
                Post-Registration Gate
                <span className="ml-2 text-sm font-normal text-muted-foreground">
                  (applied after entry)
                </span>
              </CardTitle>
              <CardDescription>
                If enabled, new accounts are held pending until you approve them
                — even if they passed an entry gate above.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div className="flex items-center justify-between rounded-lg border p-4">
                <div className="flex items-center gap-2">
                  <CheckCircle className="h-4 w-4 text-amber-500" />
                  <span className="font-medium">Require Admin Approval</span>
                </div>
                <Button
                  variant={gateApproval ? "default" : "outline"}
                  size="sm"
                  onClick={() =>
                    saveSettings({
                      gates_approval: gateApproval ? "false" : "true",
                    })
                  }
                  disabled={saving}
                >
                  {gateApproval ? "Enabled" : "Disabled"}
                </Button>
              </div>
              {gateApproval && (
                <p className="mt-2 text-xs text-muted-foreground">
                  Pending users can be approved from the{" "}
                  <a
                    href="/admin/users"
                    className="text-primary hover:underline"
                  >
                    User Management
                  </a>{" "}
                  page.
                </p>
              )}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
