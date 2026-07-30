"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import {
  Camera as CameraIcon,
  Plus,
  Search,
  Activity,
  Edit2,
  Trash2,
  CheckCircle2,
  AlertTriangle,
  Loader2,
  Layers,
  X,
} from "lucide-react";

import { visionguardApi, loadDashboardData } from "@/lib/visionguard-api";
import type { DashboardData, Camera } from "@/types/domain";
import type { SessionUser } from "@/types/auth";

export function CamerasManager({ session }: { session: SessionUser }) {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filters state
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [deviceFilter, setDeviceFilter] = useState("all");

  // Modals state
  const [editingCamera, setEditingCamera] = useState<Camera | null>(null);
  const [editName, setEditName] = useState("");
  const [editLocation, setEditLocation] = useState("");
  const [selectedCameraDetails, setSelectedCameraDetails] =
    useState<Camera | null>(null);

  const isAdmin = session.role === "owner" || session.role === "admin";

  const refresh = useCallback(async () => {
    try {
      const res = await loadDashboardData(session.role);
      setData(res);
      setLoading(false);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load cameras list.",
      );
      setLoading(false);
    }
  }, [session.role]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const handleEditSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingCamera) return;
    try {
      await visionguardApi.updateCamera(editingCamera.id, {
        name: editName.trim(),
        location_name: editLocation.trim() || null,
      });
      setEditingCamera(null);
      refresh();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to update camera metadata.",
      );
    }
  };

  const handleToggleDeactivate = async (cam: Camera) => {
    try {
      if (cam.deactivated_at) {
        await visionguardApi.reactivateCamera(cam.id);
      } else {
        await visionguardApi.deactivateCamera(cam.id);
      }
      refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to toggle camera state.",
      );
    }
  };

  if (loading) {
    return (
      <div className="flex min-h-[50vh] flex-col items-center justify-center p-8">
        <Loader2 className="mb-4 h-8 w-8 animate-spin text-primary" />
        <p className="text-sm text-slate-500">
          Loading registered camera sensors...
        </p>
      </div>
    );
  }

  const cameras = data?.cameras || [];
  const edgeDevices = data?.edgeDevices || [];
  const zonesByCamera = data?.zonesByCamera || {};

  const onlineCount = cameras.filter((c) => c.status === "online").length;
  const offlineCount = cameras.filter((c) => c.status === "offline").length;
  const degradedCount = cameras.filter((c) => c.status === "degraded").length;
  const inactiveCount = cameras.filter((c) => Boolean(c.deactivated_at)).length;

  const filteredCameras = cameras.filter((cam) => {
    const matchesSearch =
      cam.name.toLowerCase().includes(search.toLowerCase()) ||
      (cam.location_name || "").toLowerCase().includes(search.toLowerCase());
    const matchesStatus = statusFilter === "all" || cam.status === statusFilter;
    const matchesDevice =
      deviceFilter === "all" || cam.edge_device_id === deviceFilter;
    return matchesSearch && matchesStatus && matchesDevice;
  });

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Camera Management
          </h1>
          <p className="mt-1 text-xs text-slate-500">
            Registered optical sensors, zones, and telemetry reporting.
          </p>
        </div>
        {isAdmin && (
          <Link
            href="/cameras/onboarding"
            className="flex items-center rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-white shadow-panel transition-all hover:bg-primary-hover"
          >
            <Plus className="mr-2 h-4 w-4" /> Add Camera Metadata
          </Link>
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

      {/* Summary Cards */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
        <div className="rounded-xl border border-border bg-white p-4">
          <span className="text-xs font-medium text-slate-500">
            Total Cameras
          </span>
          <div className="mt-1 text-2xl font-extrabold text-slate-900">
            {cameras.length}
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
          <span className="text-xs font-medium text-slate-500">Inactive</span>
          <div className="mt-1 text-2xl font-extrabold text-slate-500">
            {inactiveCount}
          </div>
        </div>
      </div>

      {/* Filter Bar */}
      <div className="flex flex-col items-center gap-3 rounded-xl border border-border bg-white p-4 text-xs sm:flex-row">
        <div className="relative w-full flex-1">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter camera name or location..."
            className="w-full rounded-lg border border-border bg-slate-50 py-2 pl-9 pr-3 text-slate-900 placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-primary"
          />
        </div>

        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="w-full rounded-lg border border-border bg-slate-50 px-3 py-2 text-slate-900 focus:outline-none sm:w-auto"
        >
          <option value="all">All Statuses</option>
          <option value="online">Online</option>
          <option value="degraded">Degraded</option>
          <option value="offline">Offline</option>
        </select>

        <select
          value={deviceFilter}
          onChange={(e) => setDeviceFilter(e.target.value)}
          className="w-full rounded-lg border border-border bg-slate-50 px-3 py-2 text-slate-900 focus:outline-none sm:w-auto"
        >
          <option value="all">All Edge Devices</option>
          {edgeDevices.map((d) => (
            <option key={d.id} value={d.id}>
              {d.display_name}
            </option>
          ))}
        </select>
      </div>

      {/* Camera Grid */}
      {filteredCameras.length === 0 ? (
        <div className="rounded-xl border border-border bg-white p-12 text-center text-sm text-slate-500">
          <CameraIcon className="mx-auto mb-3 h-10 w-10 text-slate-600" />
          No camera feeds found matching the criteria.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
          {filteredCameras.map((cam) => {
            const edgeName =
              edgeDevices.find((d) => d.id === cam.edge_device_id)
                ?.display_name || "Edge Device";
            const zones = zonesByCamera[cam.id] || [];
            const isInactive = Boolean(cam.deactivated_at);

            return (
              <div
                key={cam.id}
                className={`flex flex-col justify-between space-y-4 rounded-xl border bg-white p-5 transition-all ${
                  isInactive
                    ? "border-border opacity-60"
                    : "border-border shadow-panel hover:border-border"
                }`}
              >
                <div className="space-y-2">
                  <div className="flex items-start justify-between">
                    <div>
                      <h3 className="text-base font-bold text-slate-900">
                        {cam.name}
                      </h3>
                      <div className="mt-0.5 text-xs text-slate-500">
                        {cam.location_name || "Unassigned location"}
                      </div>
                    </div>
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                        cam.status === "online"
                          ? "bg-emerald-500/20 text-success"
                          : "bg-amber-500/20 text-warning"
                      }`}
                    >
                      {cam.status}
                    </span>
                  </div>

                  <div className="space-y-1 rounded-xl border border-border bg-slate-50 p-3 text-xs">
                    <div className="flex justify-between text-slate-500">
                      <span>Edge Scope:</span>
                      <span className="font-medium text-slate-700">
                        {edgeName}
                      </span>
                    </div>
                    <div className="flex justify-between text-slate-500">
                      <span>Observed FPS:</span>
                      <span className="font-mono font-bold text-primary">
                        {cam.latest_observed_fps || 0}
                      </span>
                    </div>
                    <div className="flex justify-between text-slate-500">
                      <span>Zones Configured:</span>
                      <span className="font-bold text-slate-700">
                        {zones.length}
                      </span>
                    </div>
                  </div>
                </div>

                <div className="flex items-center justify-between border-t border-border pt-2">
                  <Link
                    href={`/cameras/${cam.id}/zones`}
                    className="flex items-center rounded-lg border border-border bg-primary/20 px-3 py-1.5 text-xs font-semibold text-primary transition-colors hover:bg-primary hover:text-slate-900"
                  >
                    <Layers className="mr-1.5 h-3.5 w-3.5" /> Zones (
                    {zones.length})
                  </Link>

                  <div className="flex items-center space-x-1">
                    <button
                      onClick={() => {
                        setEditingCamera(cam);
                        setEditName(cam.name);
                        setEditLocation(cam.location_name || "");
                      }}
                      className="rounded p-1.5 text-slate-500 hover:bg-slate-50 hover:text-slate-900"
                      title="Edit Metadata"
                    >
                      <Edit2 className="h-4 w-4" />
                    </button>
                    {isAdmin && (
                      <button
                        onClick={() => handleToggleDeactivate(cam)}
                        className={`rounded p-1.5 transition-colors ${
                          isInactive
                            ? "text-success hover:bg-slate-50"
                            : "text-critical hover:bg-slate-50"
                        }`}
                        title={
                          isInactive ? "Reactivate Camera" : "Deactivate Camera"
                        }
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Edit Safe Metadata Modal */}
      {editingCamera && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-white/80 p-4 backdrop-blur-sm">
          <form
            onSubmit={handleEditSubmit}
            className="w-full max-w-md space-y-4 rounded-xl border border-border bg-slate-50 p-6"
          >
            <h3 className="text-base font-bold text-slate-900">
              Edit Camera Metadata
            </h3>
            <div className="space-y-3 text-xs">
              <div>
                <label className="mb-1 block font-medium text-slate-600">
                  Camera Name
                </label>
                <input
                  type="text"
                  value={editName}
                  onChange={(e) => setEditName(e.target.value)}
                  className="w-full rounded-lg border border-border bg-white px-3 py-2 text-slate-900 focus:outline-none"
                  required
                />
              </div>
              <div>
                <label className="mb-1 block font-medium text-slate-600">
                  Location Label
                </label>
                <input
                  type="text"
                  value={editLocation}
                  onChange={(e) => setEditLocation(e.target.value)}
                  className="w-full rounded-lg border border-border bg-white px-3 py-2 text-slate-900 focus:outline-none"
                />
              </div>
            </div>
            <div className="flex justify-end space-x-2 pt-2">
              <button
                type="button"
                onClick={() => setEditingCamera(null)}
                className="px-4 py-2 text-xs text-slate-500 hover:text-slate-900"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-white hover:bg-primary-hover"
              >
                Save Metadata
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}


