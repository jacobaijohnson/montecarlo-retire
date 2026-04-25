"use client";

import { useState, useEffect, useCallback } from "react";
import * as AlertDialog from "@radix-ui/react-alert-dialog";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
} from "@/components/ui/card";
import {
  Users,
  CheckCircle,
  XCircle,
  Ban,
  ShieldCheck,
  Shield,
  Clock,
  Trash2,
  UserCheck,
  ChevronUp,
  ChevronDown,
  KeyRound,
  X,
  Eye,
  EyeOff,
} from "lucide-react";

interface UserRecord {
  id: string;
  name: string;
  email: string;
  role: string;
  banned: boolean;
  banReason: string | null;
  createdAt: string;
  status: "active" | "pending" | "banned";
}

const ROLE_ORDER = ["user", "trusted", "admin"] as const;
type Role = (typeof ROLE_ORDER)[number];

// ─── Reset Password Modal ────────────────────────────────────────────────────
function ResetPasswordModal({
  user,
  onClose,
}: {
  user: UserRecord;
  onClose: () => void;
}) {
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);

  const handleReset = async () => {
    setError("");
    if (newPassword.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setSaving(true);
    try {
      const res = await fetch(`/api/admin/users/${user.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "reset_password", password: newPassword }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.error || "Failed to reset password.");
      } else {
        setSuccess(true);
        setTimeout(() => onClose(), 1500);
      }
    } catch {
      setError("Error resetting password.");
    }
    setSaving(false);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
      <div className="w-full max-w-md rounded-lg border bg-card p-6 shadow-lg">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold flex items-center gap-2">
            <KeyRound className="h-5 w-5" />
            Reset Password
          </h3>
          <button
            onClick={onClose}
            className="rounded-md p-1 hover:bg-accent"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <p className="text-sm text-muted-foreground mb-4">
          Set a new password for <strong>{user.name || user.email}</strong>.
          The user will need to use this new password to log in.
        </p>

        {success ? (
          <div className="rounded-md bg-green-500/10 p-3 text-sm text-green-500">
            Password reset successfully.
          </div>
        ) : (
          <div className="space-y-4">
            {error && (
              <div className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
                {error}
              </div>
            )}

            <div>
              <label className="block text-sm font-medium mb-1">
                New Password
              </label>
              <div className="relative">
                <input
                  type={showPassword ? "text" : "password"}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  className="w-full rounded-md border bg-background px-3 py-2 text-sm pr-10"
                  placeholder="Minimum 8 characters"
                  autoComplete="new-password"
                  minLength={8}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
                >
                  {showPassword ? (
                    <EyeOff className="h-4 w-4" />
                  ) : (
                    <Eye className="h-4 w-4" />
                  )}
                </button>
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium mb-1">
                Confirm Password
              </label>
              <input
                type={showPassword ? "text" : "password"}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                placeholder="Re-enter new password"
                autoComplete="new-password"
              />
            </div>

            <div className="flex gap-3 justify-end">
              <Button variant="outline" size="sm" onClick={onClose}>
                Cancel
              </Button>
              <Button
                size="sm"
                onClick={handleReset}
                disabled={saving}
              >
                {saving ? "Resetting..." : "Reset Password"}
              </Button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

// ─── Main Component ──────────────────────────────────────────────────────────
export default function AdminUsersPage() {
  const [users, setUsers] = useState<UserRecord[]>([]);
  const [filter, setFilter] = useState<string>("all");
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState<string | null>(null);
  const [resetPasswordUser, setResetPasswordUser] = useState<UserRecord | null>(
    null
  );
  const [deleteTarget, setDeleteTarget] = useState<UserRecord | null>(null);

  const fetchUsers = useCallback(async () => {
    setLoading(true);
    try {
      const url =
        filter === "all"
          ? "/api/admin/users"
          : `/api/admin/users?status=${filter}`;
      const res = await fetch(url);
      const data = await res.json();
      setUsers(data.users || []);
    } catch {
      console.error("Failed to fetch users");
    } finally {
      setLoading(false);
    }
  }, [filter]);

  useEffect(() => {
    fetchUsers();
  }, [fetchUsers]);

  const performAction = async (
    userId: string,
    action: string,
    extra?: Record<string, string>
  ) => {
    setActionLoading(userId);
    try {
      await fetch(`/api/admin/users/${userId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action, ...extra }),
      });
      await fetchUsers();
    } catch {
      console.error("Action failed");
    } finally {
      setActionLoading(null);
    }
  };

  const deleteUser = async (userId: string) => {
    setActionLoading(userId);
    try {
      await fetch(`/api/admin/users/${userId}`, { method: "DELETE" });
      await fetchUsers();
    } catch {
      console.error("Delete failed");
    } finally {
      setDeleteTarget(null);
      setActionLoading(null);
    }
  };

  const promoteUser = (userId: string, currentRole: string) => {
    const idx = ROLE_ORDER.indexOf(currentRole as Role);
    if (idx < ROLE_ORDER.length - 1) {
      const newRole = ROLE_ORDER[idx + 1];
      performAction(userId, "set_role", { role: newRole });
    }
  };

  const demoteUser = (userId: string, currentRole: string) => {
    const idx = ROLE_ORDER.indexOf(currentRole as Role);
    if (idx > 0) {
      const newRole = ROLE_ORDER[idx - 1];
      performAction(userId, "set_role", { role: newRole });
    }
  };

  const pendingCount = users.filter((u) => u.status === "pending").length;

  const roleBadge = (role: string) => {
    switch (role) {
      case "admin":
        return (
          <span className="inline-flex items-center gap-1 rounded-full bg-primary/10 px-2 py-0.5 text-xs text-primary">
            <ShieldCheck className="h-3 w-3" /> Admin
          </span>
        );
      case "trusted":
        return (
          <span className="inline-flex items-center gap-1 rounded-full bg-purple-500/10 px-2 py-0.5 text-xs text-purple-500">
            <Shield className="h-3 w-3" /> Trusted
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1 rounded-full bg-gray-500/10 px-2 py-0.5 text-xs text-gray-500">
            <UserCheck className="h-3 w-3" /> User
          </span>
        );
    }
  };

  const statusBadge = (status: string) => {
    switch (status) {
      case "active":
        return (
          <span className="inline-flex items-center gap-1 rounded-full bg-green-500/10 px-2 py-0.5 text-xs text-green-500">
            <CheckCircle className="h-3 w-3" /> Active
          </span>
        );
      case "pending":
        return (
          <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/10 px-2 py-0.5 text-xs text-amber-500">
            <Clock className="h-3 w-3" /> Pending
          </span>
        );
      case "banned":
        return (
          <span className="inline-flex items-center gap-1 rounded-full bg-red-500/10 px-2 py-0.5 text-xs text-red-500">
            <Ban className="h-3 w-3" /> Banned
          </span>
        );
      default:
        return null;
    }
  };

  return (
    <div className="space-y-6 p-6">
      {/* Reset Password Modal */}
      {resetPasswordUser && (
        <ResetPasswordModal
          user={resetPasswordUser}
          onClose={() => setResetPasswordUser(null)}
        />
      )}

      {/* Delete User Confirmation Dialog */}
      <AlertDialog.Root
        open={!!deleteTarget}
        onOpenChange={(open) => { if (!open) setDeleteTarget(null); }}
      >
        <AlertDialog.Portal>
          <AlertDialog.Overlay className="fixed inset-0 z-50 bg-black/50" />
          <AlertDialog.Content className="fixed left-1/2 top-1/2 z-50 w-full max-w-md -translate-x-1/2 -translate-y-1/2 rounded-lg border bg-card p-6 shadow-lg">
            <AlertDialog.Title className="text-lg font-semibold">
              Permanently delete user?
            </AlertDialog.Title>
            <AlertDialog.Description className="mt-2 text-sm text-muted-foreground">
              <strong>{deleteTarget?.name || deleteTarget?.email}</strong> and
              all associated data will be permanently removed. This action
              cannot be undone.
            </AlertDialog.Description>
            <div className="mt-6 flex justify-end gap-3">
              <AlertDialog.Cancel asChild>
                <Button variant="outline">Cancel</Button>
              </AlertDialog.Cancel>
              <AlertDialog.Action asChild>
                <Button
                  variant="destructive"
                  onClick={() => deleteTarget && deleteUser(deleteTarget.id)}
                >
                  Delete user
                </Button>
              </AlertDialog.Action>
            </div>
          </AlertDialog.Content>
        </AlertDialog.Portal>
      </AlertDialog.Root>

      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold flex items-center gap-2">
            <Users className="h-8 w-8" />
            User Management
          </h1>
          <p className="text-muted-foreground">
            Manage accounts, approve registrations, and assign roles.
          </p>
        </div>
        {pendingCount > 0 && (
          <div className="rounded-full bg-amber-500/10 px-4 py-2 text-amber-500 font-medium">
            {pendingCount} pending approval
          </div>
        )}
      </div>

      {/* Role Legend */}
      <Card>
        <CardContent className="py-4">
          <div className="flex flex-wrap gap-6 text-sm">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-primary" />
              <span>
                <strong>Admin</strong> — Full system control, manage users,
                change settings
              </span>
            </div>
            <div className="flex items-center gap-2">
              <Shield className="h-4 w-4 text-purple-500" />
              <span>
                <strong>Trusted</strong> — Full app access + can generate
                invite codes
              </span>
            </div>
            <div className="flex items-center gap-2">
              <UserCheck className="h-4 w-4 text-gray-500" />
              <span>
                <strong>User</strong> — Standard app access only
              </span>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Filter tabs */}
      <div className="flex gap-2">
        {["all", "active", "pending", "banned"].map((f) => (
          <Button
            key={f}
            variant={filter === f ? "default" : "outline"}
            size="sm"
            onClick={() => setFilter(f)}
          >
            {f.charAt(0).toUpperCase() + f.slice(1)}
          </Button>
        ))}
      </div>

      {/* User list */}
      {loading ? (
        <p className="text-muted-foreground">Loading users...</p>
      ) : users.length === 0 ? (
        <Card>
          <CardContent className="py-8 text-center text-muted-foreground">
            No users found for this filter.
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          {users.map((user) => {
            const currentRoleIdx = ROLE_ORDER.indexOf(
              (user.role || "user") as Role
            );
            const canPromote =
              user.status === "active" && currentRoleIdx < ROLE_ORDER.length - 1;
            const canDemote =
              user.status === "active" && currentRoleIdx > 0;
            const isDisabled = actionLoading === user.id;

            return (
              <Card key={user.id}>
                <CardContent className="flex items-center justify-between py-4">
                  <div className="space-y-1">
                    <div className="flex items-center gap-3">
                      <span className="font-medium">
                        {user.name || "—"}
                      </span>
                      {statusBadge(user.status)}
                      {roleBadge(user.role || "user")}
                    </div>
                    <p className="text-sm text-muted-foreground">
                      {user.email}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      Joined{" "}
                      {new Date(user.createdAt).toLocaleDateString()}
                    </p>
                  </div>

                  <div className="flex items-center gap-2">
                    {/* Pending: Approve / Reject */}
                    {user.status === "pending" && (
                      <>
                        <Button
                          size="sm"
                          onClick={() =>
                            performAction(user.id, "approve")
                          }
                          disabled={isDisabled}
                          className="bg-green-600 hover:bg-green-700"
                        >
                          <CheckCircle className="mr-1 h-3 w-3" />
                          Approve
                        </Button>
                        <Button
                          size="sm"
                          variant="destructive"
                          onClick={() =>
                            performAction(user.id, "reject")
                          }
                          disabled={isDisabled}
                        >
                          <XCircle className="mr-1 h-3 w-3" />
                          Reject
                        </Button>
                      </>
                    )}

                    {/* Active: Role promotion/demotion + Ban + Reset Password */}
                    {user.status === "active" && user.role !== "admin" && (
                      <>
                        {/* Promote button */}
                        {canPromote && (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() =>
                              promoteUser(user.id, user.role || "user")
                            }
                            disabled={isDisabled}
                            title={`Promote to ${ROLE_ORDER[currentRoleIdx + 1]}`}
                          >
                            <ChevronUp className="mr-1 h-3 w-3" />
                            Promote to{" "}
                            {ROLE_ORDER[currentRoleIdx + 1]
                              .charAt(0)
                              .toUpperCase() +
                              ROLE_ORDER[currentRoleIdx + 1].slice(1)}
                          </Button>
                        )}

                        {/* Demote button */}
                        {canDemote && (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() =>
                              demoteUser(user.id, user.role || "user")
                            }
                            disabled={isDisabled}
                            title={`Demote to ${ROLE_ORDER[currentRoleIdx - 1]}`}
                          >
                            <ChevronDown className="mr-1 h-3 w-3" />
                            Demote
                          </Button>
                        )}

                        {/* Reset Password button */}
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => setResetPasswordUser(user)}
                          disabled={isDisabled}
                          title="Reset user password"
                        >
                          <KeyRound className="mr-1 h-3 w-3" />
                          Reset PW
                        </Button>

                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() =>
                            performAction(user.id, "ban")
                          }
                          disabled={isDisabled}
                        >
                          <Ban className="mr-1 h-3 w-3" />
                          Ban
                        </Button>
                      </>
                    )}

                    {/* Banned: Unban */}
                    {user.status === "banned" &&
                      user.banReason !== "pending_approval" && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() =>
                            performAction(user.id, "unban")
                          }
                          disabled={isDisabled}
                        >
                          Unban
                        </Button>
                      )}

                    {/* Delete (non-admin only) */}
                    {user.role !== "admin" && (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => setDeleteTarget(user)}
                        disabled={isDisabled}
                        className="text-destructive hover:text-destructive"
                      >
                        <Trash2 className="h-3 w-3" />
                      </Button>
                    )}
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
