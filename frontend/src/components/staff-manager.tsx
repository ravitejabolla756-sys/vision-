"use client";

import { useEffect, useState, useCallback } from "react";
import {
  Users,
  UserPlus,
  Mail,
  Shield,
  Trash2,
  Edit2,
  Clock,
  Loader2,
  CheckCircle2,
  AlertTriangle,
} from "lucide-react";

import { visionguardApi, loadDashboardData } from "@/lib/visionguard-api";
import type {
  DashboardData,
  StaffMember,
  Invitation,
  Role,
} from "@/types/domain";
import type { SessionUser } from "@/types/auth";

export function StaffManager({ session }: { session: SessionUser }) {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Invite modal state
  const [isInviteOpen, setIsInviteOpen] = useState(false);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<"admin" | "operator" | "viewer">(
    "operator",
  );
  const [inviting, setInviting] = useState(false);

  const isAdmin = session.role === "owner" || session.role === "admin";

  const refresh = useCallback(async () => {
    try {
      const res = await loadDashboardData(session.role);
      setData(res);
      setLoading(false);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load staff list.",
      );
      setLoading(false);
    }
  }, [session.role]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const handleInviteSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inviteEmail.trim()) return;
    setInviting(true);
    setError(null);
    try {
      await visionguardApi.inviteStaff({
        email: inviteEmail.trim(),
        role: inviteRole,
      });
      setIsInviteOpen(false);
      setInviteEmail("");
      refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to send staff invitation.",
      );
    } finally {
      setInviting(false);
    }
  };

  const handleToggleStaffState = async (member: StaffMember) => {
    if (member.id === session.id) {
      setError("You cannot deactivate your own active session account.");
      return;
    }
    if (member.role === "owner") {
      setError("Organization owners cannot be deactivated.");
      return;
    }

    try {
      if (member.status === "active") {
        await visionguardApi.deactivateStaff(member.id);
      } else {
        await visionguardApi.reactivateStaff(member.id);
      }
      refresh();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to update staff member status.",
      );
    }
  };

  const handleRevokeInvitation = async (id: string) => {
    try {
      await visionguardApi.revokeInvitation(id);
      refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to revoke invitation.",
      );
    }
  };

  if (loading) {
    return (
      <div className="flex min-h-[50vh] flex-col items-center justify-center p-8">
        <Loader2 className="mb-4 h-8 w-8 animate-spin text-primary" />
        <p className="text-sm text-slate-500">
          Loading organization team telemetry...
        </p>
      </div>
    );
  }

  const staff = data?.staff || [];
  const invitations = data?.invitations || [];

  const activeCount = staff.filter((s) => s.status === "active").length;
  const deactivatedCount = staff.filter(
    (s) => s.status === "disabled" || s.status === "suspended",
  ).length;
  const pendingInvites = invitations.filter(
    (i) => i.status === "pending",
  ).length;

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Staff & Team Management
          </h1>
          <p className="mt-1 text-xs text-slate-500">
            Grant operators and administrators role-based access to Vision OS
            safety features.
          </p>
        </div>
        {isAdmin && (
          <button
            onClick={() => setIsInviteOpen(true)}
            className="flex items-center rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-white shadow-panel transition-all hover:bg-primary-hover"
          >
            <UserPlus className="mr-2 h-4 w-4" /> Invite Staff Member
          </button>
        )}
      </div>

      {error && (
        <div className="flex items-center justify-between rounded-xl border border-border bg-red-50 p-4 text-xs text-critical">
          <span>{error}</span>
          <button onClick={() => setError(null)} className="ml-2 underline">
            Dismiss
          </button>
        </div>
      )}

      {/* Summary Grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
        <div className="rounded-xl border border-border bg-white p-4">
          <span className="text-xs font-medium text-slate-500">
            Total Active Team
          </span>
          <div className="mt-1 text-2xl font-extrabold text-slate-900">
            {activeCount}
          </div>
        </div>
        <div className="rounded-xl border border-border bg-white p-4">
          <span className="text-xs font-medium text-primary">
            Pending Invitations
          </span>
          <div className="mt-1 text-2xl font-extrabold text-primary">
            {pendingInvites}
          </div>
        </div>
        <div className="rounded-xl border border-border bg-white p-4">
          <span className="text-xs font-medium text-slate-500">
            Deactivated Staff
          </span>
          <div className="mt-1 text-2xl font-extrabold text-slate-500">
            {deactivatedCount}
          </div>
        </div>
        <div className="rounded-xl border border-border bg-white p-4">
          <span className="text-xs font-medium text-slate-500">Your Role</span>
          <div className="mt-1 text-lg font-bold capitalize text-slate-900">
            {session.role}
          </div>
        </div>
      </div>

      {/* Staff Members Table */}
      <div className="overflow-hidden rounded-xl border border-border bg-white shadow-panel">
        <div className="flex items-center justify-between border-b border-border p-5">
          <h3 className="text-base font-bold text-slate-900">
            Active Organization Members
          </h3>
          <span className="text-xs text-slate-500">{staff.length} members</span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border bg-slate-50 font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-5 py-3.5">Member Name</th>
                <th className="px-5 py-3.5">Email</th>
                <th className="px-5 py-3.5">Role</th>
                <th className="px-5 py-3.5">Status</th>
                <th className="px-5 py-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 text-slate-600">
              {staff.map((member) => (
                <tr
                  key={member.id}
                  className="transition-colors hover:bg-slate-50/40"
                >
                  <td className="px-5 py-4 font-semibold text-slate-900">
                    {member.first_name} {member.last_name}
                    {member.id === session.id && (
                      <span className="ml-2 rounded bg-indigo-500/20 px-2 py-0.5 font-mono text-[10px] text-primary">
                        (You)
                      </span>
                    )}
                  </td>
                  <td className="px-5 py-4 text-slate-600">{member.email}</td>
                  <td className="px-5 py-4">
                    <span className="rounded border border-border bg-slate-50 px-2.5 py-1 text-[10px] font-bold uppercase text-slate-600">
                      {member.role}
                    </span>
                  </td>
                  <td className="px-5 py-4">
                    <span
                      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[10px] font-bold capitalize ${
                        member.status === "active"
                          ? "border border-emerald-500/30 bg-emerald-50 text-success"
                          : "bg-slate-50 text-slate-600"
                      }`}
                    >
                      {member.status}
                    </span>
                  </td>
                  <td className="px-5 py-4 text-right">
                    {isAdmin &&
                      member.id !== session.id &&
                      member.role !== "owner" && (
                        <button
                          onClick={() => handleToggleStaffState(member)}
                          className={`text-xs ${
                            member.status === "active"
                              ? "text-critical hover:text-critical"
                              : "text-success hover:text-success"
                          } underline`}
                        >
                          {member.status === "active"
                            ? "Deactivate"
                            : "Reactivate"}
                        </button>
                      )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Pending Invitations Table */}
      {isAdmin && invitations.length > 0 && (
        <div className="space-y-4 rounded-xl border border-border bg-white p-5 shadow-panel">
          <h3 className="text-sm font-bold text-slate-900">
            Pending Staff Invitations
          </h3>
          <div className="divide-y divide-slate-800/60">
            {invitations.map((inv) => (
              <div
                key={inv.id}
                className="flex items-center justify-between py-3 text-xs"
              >
                <div className="flex items-center space-x-3">
                  <Mail className="h-4 w-4 text-primary" />
                  <div>
                    <div className="font-semibold text-slate-900">{inv.email}</div>
                    <div className="text-[10px] text-slate-500">
                      Role:{" "}
                      <span className="uppercase text-slate-600">
                        {inv.role}
                      </span>{" "}
                      | Expires: {new Date(inv.expires_at).toLocaleDateString()}
                    </div>
                  </div>
                </div>

                <div className="flex items-center space-x-3">
                  <span
                    className={`rounded px-2 py-0.5 text-[10px] font-bold uppercase ${
                      inv.status === "pending"
                        ? "bg-indigo-500/20 text-primary"
                        : "bg-slate-50 text-slate-600"
                    }`}
                  >
                    {inv.status}
                  </span>
                  {inv.status === "pending" && (
                    <button
                      onClick={() => handleRevokeInvitation(inv.id)}
                      className="text-[10px] text-critical underline hover:text-critical"
                    >
                      Revoke
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Invite Modal */}
      {isInviteOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-white/80 p-4 backdrop-blur-sm">
          <form
            onSubmit={handleInviteSubmit}
            className="w-full max-w-md space-y-4 rounded-xl border border-border bg-slate-50 p-6"
          >
            <h3 className="text-base font-bold text-slate-900">
              Invite Team Member
            </h3>

            <div className="space-y-3 text-xs">
              <div>
                <label className="mb-1 block font-medium text-slate-600">
                  Email Address *
                </label>
                <input
                  type="email"
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                  placeholder="operator@school.edu"
                  className="w-full rounded-lg border border-border bg-white px-3 py-2 text-slate-900 focus:outline-none focus:ring-2 focus:ring-primary"
                  required
                />
              </div>

              <div>
                <label className="mb-1 block font-medium text-slate-600">
                  Assign Security Role
                </label>
                <select
                  value={inviteRole}
                  onChange={(e) => setInviteRole(e.target.value as any)}
                  className="w-full rounded-lg border border-border bg-white px-3 py-2 text-slate-900 focus:outline-none"
                >
                  <option value="operator">
                    Operator (View & Resolve Safety Alerts)
                  </option>
                  <option value="admin">
                    Administrator (Full Camera & Device Config)
                  </option>
                  <option value="viewer">
                    Viewer (Read-only Dashboard Access)
                  </option>
                </select>
              </div>
            </div>

            <div className="flex justify-end space-x-2 pt-2">
              <button
                type="button"
                onClick={() => setIsInviteOpen(false)}
                className="px-4 py-2 text-xs text-slate-500 hover:text-slate-900"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={inviting}
                className="flex items-center rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-white hover:bg-primary-hover"
              >
                {inviting ? (
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                ) : null}
                Send Invitation
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}



