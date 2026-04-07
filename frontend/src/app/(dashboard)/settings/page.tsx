"use client";

import { useState, useEffect, useCallback } from "react";
import { useAuthStore } from "@/lib/store/auth-store";

// ─── Types ───────────────────────────────────────────────────────────────────
type Tab = "profile" | "invites" | "simulation" | "ai" | "compliance";

interface Invite {
  id: number;
  code: string;
  created_by: string;
  created_at: string;
  expires_at: string;
  used: boolean;
  used_by: string | null;
  used_at: string | null;
  label: string | null;
  status: "active" | "used" | "expired";
}

// ─── Component ───────────────────────────────────────────────────────────────
export default function SettingsPage() {
  const { user } = useAuthStore();
  const role = user?.role || "user";
  const isAdmin = role === "admin";
  const isTrusted = role === "trusted";

  // Tab state
  const [activeTab, setActiveTab] = useState<Tab>("profile");

  // Available tabs based on role
  const tabs: { id: Tab; label: string; roles: string[] }[] = [
    { id: "profile", label: "Profile", roles: ["admin", "trusted", "user"] },
    { id: "invites", label: "Invites", roles: ["admin", "trusted"] },
    { id: "simulation", label: "Simulation Engine", roles: ["admin"] },
    { id: "ai", label: "AI Advisor", roles: ["admin"] },
    { id: "compliance", label: "Compliance & Branding", roles: ["admin"] },
  ];

  const visibleTabs = tabs.filter((t) => t.roles.includes(role));

  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold mb-6">Settings</h1>

      <div className="flex gap-6">
        {/* Vertical Tab Navigation */}
        <div className="w-48 shrink-0 space-y-1">
          {visibleTabs.map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`w-full text-left px-4 py-2 rounded-md text-sm font-medium transition-colors ${
                activeTab === tab.id
                  ? "bg-primary/10 text-primary"
                  : "text-muted-foreground hover:bg-accent hover:text-accent-foreground"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {/* Tab Content */}
        <div className="flex-1 min-w-0">
          {activeTab === "profile" && <ProfileTab />}
          {activeTab === "invites" && (isAdmin || isTrusted) && <InvitesTab />}
          {activeTab === "simulation" && isAdmin && <SimulationTab />}
          {activeTab === "ai" && isAdmin && <AIAdvisorTab />}
          {activeTab === "compliance" && isAdmin && <ComplianceTab />}
        </div>
      </div>
    </div>
  );
}

// ─── Profile Tab ─────────────────────────────────────────────────────────────
function ProfileTab() {
  const { user } = useAuthStore();
  const [name, setName] = useState(user?.name || "");
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");

  // Change password state
  const [showPasswordForm, setShowPasswordForm] = useState(false);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [passwordSaving, setPasswordSaving] = useState(false);
  const [passwordMessage, setPasswordMessage] = useState("");
  const [passwordError, setPasswordError] = useState("");

  const handleSave = async () => {
    setSaving(true);
    setMessage("");
    try {
      const res = await fetch("/api/profile", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name }),
      });
      if (res.ok) {
        setMessage("Profile updated successfully.");
      } else {
        setMessage("Failed to update profile.");
      }
    } catch {
      setMessage("Error updating profile.");
    }
    setSaving(false);
  };

  const handleChangePassword = async () => {
    setPasswordError("");
    setPasswordMessage("");

    if (newPassword.length < 8) {
      setPasswordError("New password must be at least 8 characters.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setPasswordError("Passwords do not match.");
      return;
    }

    setPasswordSaving(true);
    try {
      const { authClient } = await import("@/lib/auth-client");
      const { error } = await authClient.changePassword({
        currentPassword,
        newPassword,
      });
      if (error) {
        setPasswordError(error.message || "Failed to change password.");
      } else {
        setPasswordMessage("Password changed successfully.");
        setCurrentPassword("");
        setNewPassword("");
        setConfirmPassword("");
        setShowPasswordForm(false);
      }
    } catch {
      setPasswordError("Error changing password.");
    }
    setPasswordSaving(false);
  };

  return (
    <div className="space-y-6">
      <div className="rounded-lg border bg-card p-6">
        <h2 className="text-lg font-semibold mb-4">Your Profile</h2>

        <div className="space-y-4 max-w-md">
          <div>
            <label className="block text-sm font-medium mb-1">Email</label>
            <input
              type="email"
              value={user?.email || ""}
              disabled
              className="w-full rounded-md border bg-muted px-3 py-2 text-sm text-muted-foreground"
            />
            <p className="text-xs text-muted-foreground mt-1">
              Email cannot be changed.
            </p>
          </div>

          <div>
            <label className="block text-sm font-medium mb-1">
              Display Name
            </label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
              placeholder="Your name"
            />
          </div>

          <div>
            <label className="block text-sm font-medium mb-1">Role</label>
            <input
              type="text"
              value={(user?.role || "user").toUpperCase()}
              disabled
              className="w-full rounded-md border bg-muted px-3 py-2 text-sm text-muted-foreground capitalize"
            />
          </div>

          <button
            onClick={handleSave}
            disabled={saving}
            className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
          >
            {saving ? "Saving..." : "Save Changes"}
          </button>

          {message && (
            <p className="text-sm text-green-600">{message}</p>
          )}
        </div>
      </div>

      <div className="rounded-lg border bg-card p-6">
        <h2 className="text-lg font-semibold mb-2">Change Password</h2>
        <p className="text-sm text-muted-foreground mb-4">
          Update your password by entering your current password and choosing a
          new one. Minimum 8 characters.
        </p>

        {!showPasswordForm ? (
          <button
            onClick={() => setShowPasswordForm(true)}
            className="rounded-md border px-4 py-2 text-sm font-medium hover:bg-accent"
          >
            Change Password
          </button>
        ) : (
          <div className="space-y-4 max-w-md">
            {passwordError && (
              <div className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
                {passwordError}
              </div>
            )}
            <div>
              <label className="block text-sm font-medium mb-1">
                Current Password
              </label>
              <input
                type="password"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                autoComplete="current-password"
              />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">
                New Password
              </label>
              <input
                type="password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                autoComplete="new-password"
                minLength={8}
              />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">
                Confirm New Password
              </label>
              <input
                type="password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                autoComplete="new-password"
              />
            </div>
            <div className="flex gap-3">
              <button
                onClick={handleChangePassword}
                disabled={passwordSaving}
                className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
              >
                {passwordSaving ? "Saving..." : "Update Password"}
              </button>
              <button
                onClick={() => {
                  setShowPasswordForm(false);
                  setCurrentPassword("");
                  setNewPassword("");
                  setConfirmPassword("");
                  setPasswordError("");
                }}
                className="rounded-md border px-4 py-2 text-sm font-medium hover:bg-accent"
              >
                Cancel
              </button>
            </div>
          </div>
        )}

        {passwordMessage && (
          <p className="mt-3 text-sm text-green-600">{passwordMessage}</p>
        )}
      </div>
    </div>
  );
}

// ─── Invites Tab ─────────────────────────────────────────────────────────────
function InvitesTab() {
  const [invites, setInvites] = useState<Invite[]>([]);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [label, setLabel] = useState("");
  const [newCode, setNewCode] = useState("");

  const fetchInvites = useCallback(async () => {
    try {
      const res = await fetch("/api/invites");
      const data = await res.json();
      setInvites(data.invites || []);
    } catch {
      // ignore
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    fetchInvites();
  }, [fetchInvites]);

  const generateInvite = async () => {
    setGenerating(true);
    setNewCode("");
    try {
      const res = await fetch("/api/invites", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ label: label || null }),
      });
      const data = await res.json();
      if (data.invite) {
        setNewCode(data.invite.code);
        setLabel("");
        fetchInvites();
      }
    } catch {
      // ignore
    }
    setGenerating(false);
  };

  const activeInvites = invites.filter((i) => i.status === "active");
  const usedInvites = invites.filter((i) => i.status === "used");
  const expiredInvites = invites.filter((i) => i.status === "expired");

  return (
    <div className="space-y-6">
      {/* Generate New Invite */}
      <div className="rounded-lg border bg-card p-6">
        <h2 className="text-lg font-semibold mb-4">Generate Invite Code</h2>
        <div className="flex gap-3 items-end max-w-lg">
          <div className="flex-1">
            <label className="block text-sm font-medium mb-1">
              Label (optional)
            </label>
            <input
              type="text"
              value={label}
              onChange={(e) => setLabel(e.target.value)}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
              placeholder="e.g., For John"
            />
          </div>
          <button
            onClick={generateInvite}
            disabled={generating}
            className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
          >
            {generating ? "Generating..." : "Generate"}
          </button>
        </div>

        {newCode && (
          <div className="mt-4 rounded-md border border-green-500/30 bg-green-500/10 p-4">
            <p className="text-sm font-medium text-green-600">
              New invite code generated:
            </p>
            <p className="mt-1 font-mono text-lg font-bold">{newCode}</p>
            <p className="mt-1 text-xs text-muted-foreground">
              Share this code with the person you want to invite. It expires
              after one use or the configured expiry time.
            </p>
          </div>
        )}
      </div>

      {/* Active Invites */}
      <div className="rounded-lg border bg-card p-6">
        <h2 className="text-lg font-semibold mb-4">
          Active Invites ({activeInvites.length})
        </h2>
        {loading ? (
          <p className="text-sm text-muted-foreground">Loading...</p>
        ) : activeInvites.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No active invite codes.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left">
                  <th className="pb-2 font-medium">Code</th>
                  <th className="pb-2 font-medium">Label</th>
                  <th className="pb-2 font-medium">Created</th>
                  <th className="pb-2 font-medium">Expires</th>
                </tr>
              </thead>
              <tbody>
                {activeInvites.map((inv) => (
                  <tr key={inv.id} className="border-b">
                    <td className="py-2 font-mono">{inv.code}</td>
                    <td className="py-2">{inv.label || "—"}</td>
                    <td className="py-2">
                      {new Date(inv.created_at).toLocaleDateString()}
                    </td>
                    <td className="py-2">
                      {new Date(inv.expires_at).toLocaleDateString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* History */}
      {(usedInvites.length > 0 || expiredInvites.length > 0) && (
        <div className="rounded-lg border bg-card p-6">
          <h2 className="text-lg font-semibold mb-4">
            History ({usedInvites.length + expiredInvites.length})
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left">
                  <th className="pb-2 font-medium">Code</th>
                  <th className="pb-2 font-medium">Status</th>
                  <th className="pb-2 font-medium">Used By</th>
                  <th className="pb-2 font-medium">Date</th>
                </tr>
              </thead>
              <tbody>
                {[...usedInvites, ...expiredInvites].map((inv) => (
                  <tr key={inv.id} className="border-b">
                    <td className="py-2 font-mono text-muted-foreground">
                      {inv.code}
                    </td>
                    <td className="py-2">
                      <span
                        className={`inline-block rounded-full px-2 py-0.5 text-xs font-medium ${
                          inv.status === "used"
                            ? "bg-blue-500/10 text-blue-600"
                            : "bg-red-500/10 text-red-600"
                        }`}
                      >
                        {inv.status}
                      </span>
                    </td>
                    <td className="py-2">{inv.used_by || "—"}</td>
                    <td className="py-2">
                      {inv.used_at
                        ? new Date(inv.used_at).toLocaleDateString()
                        : new Date(inv.expires_at).toLocaleDateString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

// ─── Simulation Engine Tab (Admin Only) ──────────────────────────────────────
function SimulationTab() {
  const [settings, setSettings] = useState({
    sim_default_seed: "42",
    sim_max_workers: "4",
    sim_antithetic_variates: "true",
    sim_default_n_simulations: "10000",
    sim_default_inflation: "0.03",
    sim_default_return: "0.07",
    sim_default_std_dev: "0.15",
  });
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    fetch("/api/admin/settings")
      .then((r) => r.json())
      .then((data) => {
        if (data.settings) {
          setSettings((prev) => ({ ...prev, ...data.settings }));
        }
      })
      .catch(() => {});
  }, []);

  const handleSave = async () => {
    setSaving(true);
    setMessage("");
    try {
      const res = await fetch("/api/admin/settings", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(settings),
      });
      if (res.ok) setMessage("Simulation settings saved.");
      else setMessage("Failed to save.");
    } catch {
      setMessage("Error saving settings.");
    }
    setSaving(false);
  };

  const update = (key: string, value: string) =>
    setSettings((prev) => ({ ...prev, [key]: value }));

  return (
    <div className="space-y-6">
      <div className="rounded-lg border bg-card p-6">
        <h2 className="text-lg font-semibold mb-4">
          Monte Carlo Simulation Defaults
        </h2>
        <p className="text-sm text-muted-foreground mb-6">
          These defaults apply to all new simulations. Users can override them
          per-scenario.
        </p>

        <div className="grid grid-cols-2 gap-4 max-w-lg">
          <div>
            <label className="block text-sm font-medium mb-1">
              Random Seed
            </label>
            <input
              type="number"
              value={settings.sim_default_seed}
              onChange={(e) => update("sim_default_seed", e.target.value)}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">
              Max Workers
            </label>
            <input
              type="number"
              value={settings.sim_max_workers}
              onChange={(e) => update("sim_max_workers", e.target.value)}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">
              # Simulations
            </label>
            <input
              type="number"
              value={settings.sim_default_n_simulations}
              onChange={(e) =>
                update("sim_default_n_simulations", e.target.value)
              }
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">
              Antithetic Variates
            </label>
            <select
              value={settings.sim_antithetic_variates}
              onChange={(e) =>
                update("sim_antithetic_variates", e.target.value)
              }
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            >
              <option value="true">Enabled</option>
              <option value="false">Disabled</option>
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">
              Default Inflation Rate
            </label>
            <input
              type="number"
              step="0.01"
              value={settings.sim_default_inflation}
              onChange={(e) => update("sim_default_inflation", e.target.value)}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">
              Default Return Rate
            </label>
            <input
              type="number"
              step="0.01"
              value={settings.sim_default_return}
              onChange={(e) => update("sim_default_return", e.target.value)}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">
              Default Std Deviation
            </label>
            <input
              type="number"
              step="0.01"
              value={settings.sim_default_std_dev}
              onChange={(e) => update("sim_default_std_dev", e.target.value)}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            />
          </div>
        </div>

        <div className="mt-6">
          <button
            onClick={handleSave}
            disabled={saving}
            className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
          >
            {saving ? "Saving..." : "Save Simulation Settings"}
          </button>
          {message && (
            <p className="mt-2 text-sm text-green-600">{message}</p>
          )}
        </div>
      </div>
    </div>
  );
}

// ─── AI Advisor Tab (Admin Only) ─────────────────────────────────────────────
function AIAdvisorTab() {
  const [settings, setSettings] = useState({
    ai_ollama_host: "http://ollama:11434",
    ai_default_model: "llama3.2:3b",
    ai_temperature: "0.7",
    ai_timeout: "120",
    ai_enabled: "true",
  });
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    fetch("/api/admin/settings")
      .then((r) => r.json())
      .then((data) => {
        if (data.settings) {
          setSettings((prev) => ({ ...prev, ...data.settings }));
        }
      })
      .catch(() => {});
  }, []);

  const handleSave = async () => {
    setSaving(true);
    setMessage("");
    try {
      const res = await fetch("/api/admin/settings", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(settings),
      });
      if (res.ok) setMessage("AI Advisor settings saved.");
      else setMessage("Failed to save.");
    } catch {
      setMessage("Error saving settings.");
    }
    setSaving(false);
  };

  const update = (key: string, value: string) =>
    setSettings((prev) => ({ ...prev, [key]: value }));

  return (
    <div className="space-y-6">
      <div className="rounded-lg border bg-card p-6">
        <h2 className="text-lg font-semibold mb-4">AI Advisor Configuration</h2>
        <p className="text-sm text-muted-foreground mb-6">
          Configure the local Ollama instance used for AI-powered retirement
          advice. The Ollama container must be running in Docker.
        </p>

        <div className="space-y-4 max-w-lg">
          <div>
            <label className="block text-sm font-medium mb-1">
              AI Advisor
            </label>
            <select
              value={settings.ai_enabled}
              onChange={(e) => update("ai_enabled", e.target.value)}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            >
              <option value="true">Enabled</option>
              <option value="false">Disabled</option>
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium mb-1">
              Ollama Host URL
            </label>
            <input
              type="text"
              value={settings.ai_ollama_host}
              onChange={(e) => update("ai_ollama_host", e.target.value)}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
              placeholder="http://ollama:11434"
            />
          </div>

          <div>
            <label className="block text-sm font-medium mb-1">
              Default Model
            </label>
            <input
              type="text"
              value={settings.ai_default_model}
              onChange={(e) => update("ai_default_model", e.target.value)}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
              placeholder="llama3.2:3b"
            />
            <p className="text-xs text-muted-foreground mt-1">
              Must be a model available in your Ollama instance.
            </p>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium mb-1">
                Temperature
              </label>
              <input
                type="number"
                step="0.1"
                min="0"
                max="2"
                value={settings.ai_temperature}
                onChange={(e) => update("ai_temperature", e.target.value)}
                className="w-full rounded-md border bg-background px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">
                Timeout (seconds)
              </label>
              <input
                type="number"
                value={settings.ai_timeout}
                onChange={(e) => update("ai_timeout", e.target.value)}
                className="w-full rounded-md border bg-background px-3 py-2 text-sm"
              />
            </div>
          </div>
        </div>

        <div className="mt-6">
          <button
            onClick={handleSave}
            disabled={saving}
            className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
          >
            {saving ? "Saving..." : "Save AI Settings"}
          </button>
          {message && (
            <p className="mt-2 text-sm text-green-600">{message}</p>
          )}
        </div>
      </div>
    </div>
  );
}

// ─── Compliance & Branding Tab (Admin Only) ──────────────────────────────────
function ComplianceTab() {
  const [settings, setSettings] = useState({
    app_name: "Monte Carlo Retire",
    app_tagline: "Monte Carlo Retirement Simulator",
    report_disclaimer: "",
    report_show_disclaimer: "true",
  });
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    fetch("/api/admin/settings")
      .then((r) => r.json())
      .then((data) => {
        if (data.settings) {
          setSettings((prev) => ({ ...prev, ...data.settings }));
        }
      })
      .catch(() => {});
  }, []);

  const handleSave = async () => {
    setSaving(true);
    setMessage("");
    try {
      const res = await fetch("/api/admin/settings", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(settings),
      });
      if (res.ok) setMessage("Compliance & branding settings saved.");
      else setMessage("Failed to save.");
    } catch {
      setMessage("Error saving settings.");
    }
    setSaving(false);
  };

  const update = (key: string, value: string) =>
    setSettings((prev) => ({ ...prev, [key]: value }));

  return (
    <div className="space-y-6">
      <div className="rounded-lg border bg-card p-6">
        <h2 className="text-lg font-semibold mb-4">Branding</h2>
        <div className="space-y-4 max-w-lg">
          <div>
            <label className="block text-sm font-medium mb-1">
              Application Name
            </label>
            <input
              type="text"
              value={settings.app_name}
              onChange={(e) => update("app_name", e.target.value)}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">Tagline</label>
            <input
              type="text"
              value={settings.app_tagline}
              onChange={(e) => update("app_tagline", e.target.value)}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            />
          </div>
        </div>
      </div>

      <div className="rounded-lg border bg-card p-6">
        <h2 className="text-lg font-semibold mb-4">
          SEC/FINRA Compliance Disclaimer
        </h2>
        <p className="text-sm text-muted-foreground mb-4">
          This disclaimer is appended to all generated reports. Leave blank to
          use the built-in default.
        </p>
        <div className="space-y-4 max-w-lg">
          <div>
            <label className="block text-sm font-medium mb-1">
              Show Disclaimer
            </label>
            <select
              value={settings.report_show_disclaimer}
              onChange={(e) =>
                update("report_show_disclaimer", e.target.value)
              }
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
            >
              <option value="true">Yes — Show on all reports</option>
              <option value="false">No — Hide disclaimer</option>
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">
              Custom Disclaimer Text
            </label>
            <textarea
              value={settings.report_disclaimer}
              onChange={(e) => update("report_disclaimer", e.target.value)}
              rows={5}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm"
              placeholder="Leave blank to use the built-in SEC/FINRA disclaimer."
            />
          </div>
        </div>

        <div className="mt-6">
          <button
            onClick={handleSave}
            disabled={saving}
            className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
          >
            {saving ? "Saving..." : "Save Compliance Settings"}
          </button>
          {message && (
            <p className="mt-2 text-sm text-green-600">{message}</p>
          )}
        </div>
      </div>
    </div>
  );
}
