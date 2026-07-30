"use client";

import { useEffect, useState, useCallback } from "react";
import {
  Cpu,
  Plus,
  Copy,
  Check,
  RotateCw,
  Trash2,
  Edit2,
  Clock,
  ShieldAlert,
  Loader2,
  RefreshCw,
  AlertTriangle,
} from "lucide-react";

import { visionguardApi, loadDashboardData } from "@/lib/visionguard-api";
import type {
  DashboardData,
  EdgeDevice,
  PairingCode,
  PairingCodeCreated,
} from "@/types/domain";
import type { SessionUser } from "@/types/auth";

export function EdgeDevicesManager({ session }: { session: SessionUser }) {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Pairing code state
  const [activeCode, setActiveCode] = useState<PairingCodeCreated | null>(null);
  const [generatingCode, setGeneratingCode] = useState(false);
  const [copied, setCopied] = useState(false);

  // Modals state
  const [renameDevice, setRenameDevice] = useState<EdgeDevice | null>(null);
  const [newName, setNewName] = useState("");
  const [revokeDevice, setRevokeDevice] = useState<EdgeDevice | null>(null);

  const isAdmin = session.role === "owner" || session.role === "admin";

  const refresh = useCallback(async () => {
    try {
      const res = await loadDashboardData(session.role);
      setData(res);
      setLoading(false);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to load edge device telemetry.",
      );
      setLoading(false);
    }
  }, [session.role]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const handleCreateCode = async () => {
    setGeneratingCode(true);
    setError(null);
    try {
      const created = await visionguardApi.createPairingCode();
      setActiveCode(created);
      refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to generate pairing code.",
      );
    } finally {
      setGeneratingCode(false);
    }
  };

  const handleCopyCode = (code: string) => {
    navigator.clipboard.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleRevokeCode = async (id: string) => {
    try {
      await visionguardApi.revokePairingCode(id);
      if (activeCode?.id === id) setActiveCode(null);
      refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to revoke pairing code.",
      );
    }
  };

  const handleRenameSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!renameDevice || !newName.trim()) return;
    try {
      await visionguardApi.updateEdgeDevice(renameDevice.id, {
        display_name: newName.trim(),
      });
      setRenameDevice(null);
      setNewName("");
      refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to rename device.");
    }
  };

  const handleRotateCredential = async (id: string) => {
    try {
      await visionguardApi.rotateEdgeCredential(id);
      alert("Device credentials rotated successfully.");
      refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to rotate credentials.",
      );
    }
  };

  const handleRevokeDevice = async () => {
    if (!revokeDevice) return;
    try {
      await visionguardApi.revokeEdgeDevice(revokeDevice.id);
      setRevokeDevice(null);
      refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to revoke edge device.",
      );
    }
  };

  if (loading) {
    return (
      <div className="flex min-h-[50vh] flex-col items-center justify-center p-8">
        <Loader2 className="mb-4 h-8 w-8 animate-spin text-primary" />
        <p className="text-sm text-slate-500">
          Loading edge device telemetry...
        </p>
      </div>
    );
  }

  const devices = data?.edgeDevices || [];
  const codes = data?.pairingCodes || [];

  const onlineCount = devices.filter((d) => d.status === "online").length;
  const degradedCount = devices.filter((d) => d.status === "degraded").length;
  const offlineCount = devices.filter((d) => d.status === "offline").length;
  const revokedCount = devices.filter((d) => d.status === "revoked").length;

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Edge Devices
          </h1>
          <p className="mt-1 text-xs text-slate-500">
            Manage local on-premise Vision OS processing units and securely pair
            hardware agents.
          </p>
        </div>
        <div className="flex items-center space-x-3">
          <button
            onClick={refresh}
            className="rounded-lg border border-border bg-slate-50 p-2 text-xs text-slate-600 transition-colors hover:bg-slate-100"
            title="Refresh devices"
          >
            <RefreshCw className="h-4 w-4" />
          </button>
          {isAdmin && (
            <button
              onClick={handleCreateCode}
              disabled={generatingCode}
              className="flex items-center rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-white shadow-panel transition-all hover:bg-primary-hover disabled:opacity-50"
            >
              {generatingCode ? (
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              ) : (
                <Plus className="mr-2 h-4 w-4" />
              )}
              Pair New Device
            </button>
          )}
        </div>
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
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
        <div className="rounded-xl border border-border bg-white p-4">
          <span className="text-xs font-medium text-slate-500">
            Total Devices
          </span>
          <div className="mt-1 text-2xl font-extrabold text-slate-900">
            {devices.length}
          </div>
        </div>
        <div className="rounded-xl border border-border bg-white p-4">
          <span className="text-xs font-medium text-success">Online</span>
          <div className="mt-1 text-2xl font-extrabold text-success">
            {onlineCount}
          </div>
        </div>
        <div className="rounded-xl border border-border bg-white p-4">
          <span className="text-xs font-medium text-warning">Degraded</span>
          <div className="mt-1 text-2xl font-extrabold text-warning">
            {degradedCount}
          </div>
        </div>
        <div className="rounded-xl border border-border bg-white p-4">
          <span className="text-xs font-medium text-slate-500">Offline</span>
          <div className="mt-1 text-2xl font-extrabold text-slate-500">
            {offlineCount}
          </div>
        </div>
        <div className="col-span-2 rounded-xl border border-border bg-white p-4 sm:col-span-1">
          <span className="text-xs font-medium text-critical">Revoked</span>
          <div className="mt-1 text-2xl font-extrabold text-critical">
            {revokedCount}
          </div>
        </div>
      </div>

      {/* Active Pairing Code Callout */}
      {activeCode && (
        <div className="space-y-4 rounded-xl border border-border bg-white p-6 shadow-panel">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-2 text-primary">
              <Cpu className="h-5 w-5" />
              <span className="text-sm font-bold">
                New Edge Pairing Code Generated
              </span>
            </div>
            <button
              onClick={() => handleRevokeCode(activeCode.id)}
              className="text-xs text-critical underline hover:text-critical"
            >
              Revoke Code
            </button>
          </div>

          <div className="flex flex-col items-start justify-between gap-4 rounded-xl border border-border bg-slate-50/90 p-4 sm:flex-row sm:items-center">
            <div>
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                6-Digit Code
              </div>
              <div className="mt-1 font-mono text-3xl font-extrabold tracking-widest text-primary">
                {activeCode.code}
              </div>
            </div>
            <button
              onClick={() => handleCopyCode(activeCode.code)}
              className="flex items-center rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-white shadow-md transition-colors hover:bg-primary-hover"
            >
              {copied ? (
                <Check className="mr-2 h-4 w-4" />
              ) : (
                <Copy className="mr-2 h-4 w-4" />
              )}
              {copied ? "Copied!" : "Copy Code"}
            </button>
          </div>

          <div className="space-y-1 rounded-lg border border-border/80 bg-slate-50/60 p-3 text-xs text-slate-600">
            <span className="font-semibold text-slate-900">
              How to connect your edge hardware:
            </span>
            <p className="font-mono text-[11px] text-primary">
              visionguard-edge pair --code {activeCode.code}
            </p>
            <p className="pt-1 text-[11px] text-slate-500">
              Code expires at{" "}
              {new Date(activeCode.expires_at).toLocaleTimeString()}.
              Credentials will be securely stored on-premise.
            </p>
          </div>
        </div>
      )}

      {/* Devices List Table */}
      <div className="overflow-hidden rounded-xl border border-border bg-white shadow-panel">
        <div className="flex items-center justify-between border-b border-border p-5">
          <h3 className="text-base font-bold text-slate-900">
            Paired Edge Devices
          </h3>
          <span className="text-xs text-slate-500">
            {devices.length} registered
          </span>
        </div>

        {devices.length === 0 ? (
          <div className="p-12 text-center text-sm text-slate-500">
            <Cpu className="mx-auto mb-3 h-10 w-10 text-slate-600" />
            No edge devices paired yet. Click &quot;Pair New Device&quot; to
            generate a pairing code for your local hardware agent.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border bg-slate-50 font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-3.5">Device Name</th>
                  <th className="px-5 py-3.5">Status</th>
                  <th className="px-5 py-3.5">Version & Platform</th>
                  <th className="px-5 py-3.5">Last Heartbeat</th>
                  <th className="px-5 py-3.5">Paired Date</th>
                  <th className="px-5 py-3.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 text-slate-600">
                {devices.map((device) => (
                  <tr
                    key={device.id}
                    className="transition-colors hover:bg-slate-50/40"
                  >
                    <td className="px-5 py-4 font-semibold text-slate-900">
                      <div>{device.display_name}</div>
                      <div className="mt-0.5 font-mono text-[10px] text-slate-500">
                        {device.device_identifier}
                      </div>
                    </td>
                    <td className="px-5 py-4">
                      <span
                        className={`inline-flex items-center rounded-full px-2.5 py-1 text-[10px] font-bold capitalize ${
                          device.status === "online"
                            ? "border border-emerald-500/30 bg-emerald-50 text-success"
                            : device.status === "degraded"
                              ? "border border-amber-500/30 bg-amber-500/10 text-warning"
                              : device.status === "revoked"
                                ? "border border-red-500/30 bg-red-50 text-critical"
                                : "border border-border bg-slate-50 text-slate-600"
                        }`}
                      >
                        <span
                          className={`mr-1.5 h-1.5 w-1.5 rounded-full ${
                            device.status === "online"
                              ? "bg-emerald-400"
                              : device.status === "degraded"
                                ? "bg-amber-400"
                                : "bg-slate-400"
                          }`}
                        />
                        {device.status}
                      </span>
                    </td>
                    <td className="px-5 py-4">
                      <div>{device.agent_version || "v1.0.0"}</div>
                      <div className="text-[10px] text-slate-500">
                        {device.platform || "Linux x86_64"}
                      </div>
                    </td>
                    <td className="px-5 py-4 text-slate-500">
                      {device.last_heartbeat_at
                        ? new Date(device.last_heartbeat_at).toLocaleString()
                        : "Never"}
                    </td>
                    <td className="px-5 py-4 text-slate-500">
                      {new Date(device.created_at).toLocaleDateString()}
                    </td>
                    <td className="space-x-2 px-5 py-4 text-right">
                      {isAdmin && device.status !== "revoked" && (
                        <>
                          <button
                            onClick={() => {
                              setRenameDevice(device);
                              setNewName(device.display_name);
                            }}
                            className="rounded p-1.5 text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900"
                            title="Rename Device"
                          >
                            <Edit2 className="h-4 w-4" />
                          </button>
                          <button
                            onClick={() => handleRotateCredential(device.id)}
                            className="rounded p-1.5 text-slate-500 transition-colors hover:bg-slate-100 hover:text-warning"
                            title="Rotate Credentials"
                          >
                            <RotateCw className="h-4 w-4" />
                          </button>
                          <button
                            onClick={() => setRevokeDevice(device)}
                            className="rounded p-1.5 text-slate-500 transition-colors hover:bg-slate-100 hover:text-critical"
                            title="Revoke Device"
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Pairing Code History */}
      {isAdmin && codes.length > 0 && (
        <div className="space-y-4 rounded-xl border border-border bg-white p-5">
          <h3 className="text-sm font-bold text-slate-900">Pairing Code History</h3>
          <div className="grid gap-2">
            {codes.slice(0, 5).map((codeItem) => (
              <div
                key={codeItem.id}
                className="flex items-center justify-between rounded-xl border border-border bg-slate-50/60 p-3 text-xs"
              >
                <div className="flex items-center space-x-3">
                  <Clock className="h-4 w-4 text-slate-500" />
                  <div>
                    <div className="font-medium text-slate-600">
                      Pairing Token {codeItem.id.slice(0, 8)}
                    </div>
                    <div className="text-[10px] text-slate-500">
                      Created: {new Date(codeItem.created_at).toLocaleString()}{" "}
                      | Expires:{" "}
                      {new Date(codeItem.expires_at).toLocaleTimeString()}
                    </div>
                  </div>
                </div>
                <div className="flex items-center space-x-3">
                  <span
                    className={`rounded px-2 py-0.5 text-[10px] font-bold uppercase ${
                      codeItem.status === "active"
                        ? "bg-emerald-500/20 text-success"
                        : codeItem.status === "used"
                          ? "bg-blue-500/20 text-blue-300"
                          : "bg-slate-50 text-slate-600"
                    }`}
                  >
                    {codeItem.status}
                  </span>
                  {codeItem.status === "active" && (
                    <button
                      onClick={() => handleRevokeCode(codeItem.id)}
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

      {/* Rename Modal */}
      {renameDevice && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-white/80 p-4 backdrop-blur-sm">
          <form
            onSubmit={handleRenameSubmit}
            className="w-full max-w-md space-y-4 rounded-xl border border-border bg-slate-50 p-6"
          >
            <h3 className="text-base font-bold text-slate-900">
              Rename Edge Device
            </h3>
            <input
              type="text"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              className="w-full rounded-lg border border-border bg-white px-3 py-2 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-primary"
              placeholder="Display Name"
              required
            />
            <div className="flex justify-end space-x-2">
              <button
                type="button"
                onClick={() => setRenameDevice(null)}
                className="px-4 py-2 text-xs text-slate-500 hover:text-slate-900"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-white hover:bg-primary-hover"
              >
                Save Changes
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Revoke Confirmation Modal */}
      {revokeDevice && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-white/80 p-4 backdrop-blur-sm">
          <div className="w-full max-w-md space-y-4 rounded-xl border border-border bg-slate-50 p-6">
            <div className="flex items-center space-x-3 text-critical">
              <AlertTriangle className="h-6 w-6" />
              <h3 className="text-base font-bold text-slate-900">
                Revoke Edge Device?
              </h3>
            </div>
            <p className="text-xs leading-relaxed text-slate-600">
              Revoking{" "}
              <span className="font-semibold text-slate-900">
                {revokeDevice.display_name}
              </span>{" "}
              will permanently disconnect the hardware agent and stop safety
              telemetry.
            </p>
            <div className="flex justify-end space-x-2 pt-2">
              <button
                onClick={() => setRevokeDevice(null)}
                className="px-4 py-2 text-xs text-slate-500 hover:text-slate-900"
              >
                Cancel
              </button>
              <button
                onClick={handleRevokeDevice}
                className="rounded-lg bg-red-600 px-4 py-2 text-xs font-semibold text-slate-900 hover:bg-red-500"
              >
                Confirm Revocation
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}



