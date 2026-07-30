"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Camera,
  CheckCircle2,
  Clock,
  Cpu,
  Eye,
  Loader2,
  Plus,
  ShieldAlert,
  Wifi,
  WifiOff,
} from "lucide-react";

import { loadDashboardData, visionguardApi } from "@/lib/visionguard-api";
import { RealtimeClient } from "@/lib/realtime-client";
import type { DashboardData } from "@/types/domain";
import type { SessionUser } from "@/types/auth";

export function DashboardOverview({ session }: { session: SessionUser }) {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [wsStatus, setWsStatus] = useState("connecting");
  const [newEventFlash, setNewEventFlash] = useState(false);

  const isAdmin = session.role === "owner" || session.role === "admin";
  const canOperate = isAdmin || session.role === "operator";

  const refresh = useCallback(async () => {
    try {
      const res = await loadDashboardData(session.role);
      setData(res);
      setLoading(false);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to load dashboard statistics.",
      );
      setLoading(false);
    }
  }, [session.role]);

  useEffect(() => {
    refresh();

    const client = new RealtimeClient({
      onMessage: (msg) => {
        if (msg.type === "event.created" || msg.type === "event.updated") {
          setNewEventFlash(true);
          window.setTimeout(() => setNewEventFlash(false), 2000);
          refresh();
        }
      },
      onResync: () => refresh(),
      onStatus: (status) => setWsStatus(status),
    });
    client.connect();
    return () => client.close();
  }, [refresh]);

  const handleAcknowledge = async (id: string) => {
    try {
      await visionguardApi.acknowledgeEvent(id);
      refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to acknowledge event.",
      );
    }
  };

  const handleResolve = async (id: string) => {
    try {
      await visionguardApi.resolveEvent(id);
      refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to resolve event.");
    }
  };

  if (loading) {
    return (
      <div className="space-y-6 animate-pulse">
        <div className="h-8 w-64 rounded-lg bg-slate-200" />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
          {[1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="h-28 rounded-xl border border-border bg-white" />
          ))}
        </div>
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
          <div className="h-80 rounded-xl border border-border bg-white xl:col-span-2" />
          <div className="h-80 rounded-xl border border-border bg-white" />
        </div>
      </div>
    );
  }

  const cameras = data?.cameras || [];
  const events = data?.events || [];
  const edgeDevices = data?.edgeDevices || [];

  const onlineCameras = cameras.filter((c) => c.status === "online").length;
  const degradedOrOfflineCameras = cameras.filter(
    (c) => c.status !== "online",
  ).length;
  const unresolvedEvents = events.filter(
    (e) => e.status === "new" || e.status === "active",
  );
  const onlineEdge = edgeDevices.filter((d) => d.status === "online").length;

  return (
    <div className="space-y-6">
      <div className="page-header">
        <div>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="page-title">Safety Operations Dashboard</h1>
            <span className={wsStatus === "connected" ? "badge-success" : "badge-warning"}>
              {wsStatus === "connected" ? (
                <>
                  <Wifi className="mr-1 h-3.5 w-3.5" /> Event channel connected
                </>
              ) : (
                <>
                  <WifiOff className="mr-1 h-3.5 w-3.5" /> Reconnecting
                </>
              )}
            </span>
          </div>
          <p className="page-subtitle">
            Recorded Edge events, device health, and privacy-safe metrics.
          </p>
        </div>

        <div className="page-actions">
          {isAdmin && (
            <>
              <Link href="/cameras/onboarding" className="button-primary">
                <Plus className="mr-1.5 h-4 w-4" /> Add Camera
              </Link>
              <Link href="/edge-devices" className="button-secondary">
                <Cpu className="mr-1.5 h-4 w-4 text-primary" /> Pair Edge Device
              </Link>
              <Link href="/alert-rules" className="button-secondary">
                <ShieldAlert className="mr-1.5 h-4 w-4 text-primary" /> Create Rule
              </Link>
            </>
          )}
          <Link href="/events" className="button-tertiary text-sm font-medium">
            View All Events <ArrowRight className="ml-1.5 h-4 w-4" />
          </Link>
        </div>
      </div>

      {error && (
        <div className="flex items-center justify-between rounded-xl border border-border bg-red-50 p-4 text-sm text-critical">
          <span>{error}</span>
          <button onClick={() => setError(null)} className="underline">
            Dismiss
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <div className="kpi-card">
          <div className="flex items-center justify-between">
            <span className="kpi-label">Visible cameras online</span>
            <Camera className="h-4 w-4 text-success" />
          </div>
          <div className="kpi-value">{onlineCameras}</div>
          <div className="mt-2 text-xs text-slate-500">Operational feeds</div>
        </div>

        <div className="kpi-card">
          <div className="flex items-center justify-between">
            <span className="kpi-label">Needs camera review</span>
            <AlertTriangle className="h-4 w-4 text-warning" />
          </div>
          <div className="kpi-value">{degradedOrOfflineCameras}</div>
          <div className="mt-2 text-xs text-slate-500">Offline or degraded</div>
        </div>

        <div className="kpi-card">
          <div className="flex items-center justify-between">
            <span className="kpi-label">Unresolved events</span>
            <ShieldAlert className="h-4 w-4 text-critical" />
          </div>
          <div className="kpi-value">{unresolvedEvents.length}</div>
          <div className="mt-2 text-xs text-slate-500">Action required</div>
        </div>

        <div className="kpi-card">
          <div className="flex items-center justify-between">
            <span className="kpi-label">Loaded event records</span>
            <Clock className="h-4 w-4 text-info" />
          </div>
          <div className="kpi-value">{events.length}</div>
          <div className="mt-2 text-xs text-slate-500">Current API result set</div>
        </div>

        <div className="kpi-card">
          <div className="flex items-center justify-between">
            <span className="kpi-label">Edge system health</span>
            <Cpu className="h-4 w-4 text-primary" />
          </div>
          <div className="kpi-value">
            {onlineEdge} / {edgeDevices.length}
          </div>
          <div className="mt-2 text-xs text-slate-500">Units reporting heartbeat</div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <section className="section-card xl:col-span-2">
          <div className="section-card-body space-y-4">
            <div className="flex items-center justify-between border-b border-border pb-3">
              <div className="flex items-center gap-2">
                <ShieldAlert className="h-5 w-5 text-critical" />
                <h2 className="text-base font-semibold text-slate-900">Unresolved Safety Events</h2>
              </div>
              <span className="badge-neutral">{unresolvedEvents.length} unresolved</span>
            </div>

            {unresolvedEvents.length === 0 ? (
              <div className="compact-empty-state min-h-[180px]">
                <CheckCircle2 className="h-8 w-8 text-success" />
                <div>
                  <div className="text-sm font-medium text-slate-900">No unresolved safety events</div>
                  <div className="mt-1 text-xs">The current loaded result set has no active operator work.</div>
                </div>
                <Link href="/alert-rules" className="button-secondary text-xs">
                  Review alert rules
                </Link>
              </div>
            ) : (
              <div className="space-y-3">
                {unresolvedEvents.slice(0, 4).map((evt) => (
                  <div key={evt.id} className="rounded-xl border border-border bg-slate-50 p-4">
                    <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                      <div className="space-y-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="badge-critical uppercase">
                            {evt.event_type.replace("_", " ")}
                          </span>
                          <span className="text-xs text-slate-500">
                            {new Date(evt.occurred_at).toLocaleTimeString()}
                          </span>
                        </div>
                        <div className="text-sm font-semibold text-slate-900">
                          Detector Score: {(evt.confidence * 100).toFixed(0)}%
                        </div>
                        <div className="rounded-lg border border-border bg-white p-2.5 text-[11px] text-slate-500">
                          The local detector reported confidence <span className="font-semibold text-slate-700">{evt.confidence.toFixed(2)}</span>. This is a model-specific score and does not guarantee real-world accuracy. Human verification required.
                        </div>
                      </div>

                      <div className="flex items-center gap-2">
                        <Link href={`/events/${evt.id}`} className="icon-button" title="View details">
                          <Eye className="h-4 w-4" />
                        </Link>
                        {canOperate && (
                          <>
                            <button onClick={() => handleAcknowledge(evt.id)} className="button-secondary px-3 py-1.5 text-xs">
                              Acknowledge
                            </button>
                            <button onClick={() => handleResolve(evt.id)} className="button-primary px-3 py-1.5 text-xs">
                              Resolve
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>

        <section className="section-card">
          <div className="section-card-body space-y-4">
            <div className="flex items-center justify-between border-b border-border pb-3">
              <div className="flex items-center gap-2">
                <Activity className="h-5 w-5 text-primary" />
                <h2 className="text-base font-semibold text-slate-900">Event Timeline</h2>
              </div>
              {newEventFlash && <span className="badge-info">New event</span>}
            </div>

            {events.length === 0 ? (
              <div className="compact-empty-state min-h-[180px]">
                <Activity className="h-8 w-8 text-slate-400" />
                <div>
                  <div className="text-sm font-medium text-slate-900">No events recorded yet</div>
                  <div className="mt-1 text-xs">Add cameras and alert rules to begin receiving event activity.</div>
                </div>
              </div>
            ) : (
              <div className="max-h-96 space-y-3 overflow-y-auto pr-1">
                {events.slice(0, 10).map((evt) => (
                  <div key={evt.id} className="flex items-center justify-between rounded-xl border border-border bg-slate-50 p-3 text-xs">
                    <div>
                      <div className="font-semibold capitalize text-slate-900">
                        {evt.event_type.replace("_", " ")}
                      </div>
                      <div className="text-[11px] text-slate-500">
                        {new Date(evt.occurred_at).toLocaleTimeString()}
                      </div>
                    </div>
                    <span
                      className={
                        evt.status === "resolved"
                          ? "badge-success"
                          : evt.status === "acknowledged"
                            ? "badge-warning"
                            : "badge-critical"
                      }
                    >
                      {evt.status}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>
      </div>

      <section className="section-card">
        <div className="section-card-body space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900">Camera Sensor Overview</h2>
            <Link href="/cameras" className="button-tertiary text-sm font-medium">
              View All Cameras
            </Link>
          </div>

          {cameras.length === 0 ? (
            <div className="compact-empty-state min-h-[170px]">
              <Camera className="h-8 w-8 text-slate-400" />
              <div>
                <div className="text-sm font-medium text-slate-900">No cameras configured</div>
                <div className="mt-1 text-xs">Add camera metadata to begin edge-local monitoring and event review.</div>
              </div>
              {isAdmin && (
                <Link href="/cameras/onboarding" className="button-primary text-xs">
                  <Plus className="mr-1.5 h-4 w-4" /> Add Camera
                </Link>
              )}
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
              {cameras.slice(0, 8).map((cam) => (
                <div key={cam.id} className="rounded-xl border border-border bg-slate-50 p-4">
                  <div className="flex items-center justify-between gap-3">
                    <span className="truncate text-sm font-semibold text-slate-900">{cam.name}</span>
                    <span className={`status-dot ${cam.status === "online" ? "bg-green-500" : cam.status === "degraded" ? "bg-amber-500" : "bg-slate-400"}`} />
                  </div>
                  <div className="mt-2 text-xs text-slate-500">{cam.location_name || "Unassigned zone"}</div>
                  <div className="mt-4 flex items-center justify-between border-t border-border pt-3 text-[11px] text-slate-500">
                    <span>FPS: {cam.latest_observed_fps || 0}</span>
                    <Link href={`/cameras/${cam.id}/zones`} className="button-tertiary px-0 py-0 text-[11px] font-medium">
                      Manage Zones
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
