"use client";

import { useState, useEffect, useCallback } from "react";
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

export default function AdminUsersPage() {
  const [users, setUsers] = useState<UserRecord[]>([]);
  const [filter, setFilter] = useState<string>("all");
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState<string | null>(null);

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
    if (!confirm("Are you sure you want to permanently delete this user?"))
      return;
    setActionLoading(userId);
    try {
      await fetch(`/api/admin/users/${userId}`, { method: "DELETE" });
      await fetchUsers();
    } catch {
      console.error("Delete failed");
    } finally {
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

                    {/* Active: Role promotion/demotion + Ban */}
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
                        onClick={() => deleteUser(user.id)}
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
