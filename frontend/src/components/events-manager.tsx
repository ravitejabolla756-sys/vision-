"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import {
  ShieldAlert,
  Search,
  Filter,
  Eye,
  CheckCircle2,
  AlertTriangle,
  RotateCcw,
  Loader2,
  XCircle,
} from "lucide-react";

import { loadDashboardData, visionguardApi } from "@/lib/visionguard-api";
import { RealtimeClient } from "@/lib/realtime-client";
import type {
  DashboardData,
  SafetyEvent,
  EventStatus,
  Severity,
} from "@/types/domain";
import type { SessionUser } from "@/types/auth";

export function EventsManager({ session }: { session: SessionUser }) {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filters state
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [severityFilter, setSeverityFilter] = useState<string>("all");
  const [cameraFilter, setCameraFilter] = useState<string>("all");
  const [sortOrder, setSortOrder] = useState<"newest" | "oldest">("newest");

  // False positive modal state
  const [falsePosEvent, setFalsePosEvent] = useState<SafetyEvent | null>(null);
  const [reasonCode, setReasonCode] = useState("wrong_context");
  const [note, setNote] = useState("");

  const canOperate =
    session.role === "owner" ||
    session.role === "admin" ||
    session.role === "operator";

  const refresh = useCallback(async () => {
    try {
      const res = await loadDashboardData(session.role);
      setData(res);
      setLoading(false);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load events list.",
      );
      setLoading(false);
    }
  }, [session.role]);

  useEffect(() => {
    refresh();

    const client = new RealtimeClient({
      onMessage: (msg) => {
        if (msg.type === "event.created" || msg.type === "event.updated") {
          refresh();
        }
      },
      onResync: () => {
        refresh();
      },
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

  const handleFalsePositiveSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!falsePosEvent) return;
    try {
      await visionguardApi.falsePositiveEvent(
        falsePosEvent.id,
        reasonCode,
        note || undefined,
      );
      setFalsePosEvent(null);
      setNote("");
      refresh();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to submit false positive feedback.",
      );
    }
  };

  if (loading) {
    return (
      <div className="flex min-h-[50vh] flex-col items-center justify-center p-8">
        <Loader2 className="mb-4 h-8 w-8 animate-spin text-primary" />
        <p className="text-sm text-slate-500">
          Loading safety detection events...
        </p>
      </div>
    );
  }

  const events = data?.events || [];
  const cameras = data?.cameras || [];

  // Filtering
  const filteredEvents = events
    .filter((evt) => {
      const matchesSearch =
        evt.event_type.toLowerCase().includes(search.toLowerCase()) ||
        evt.id.toLowerCase().includes(search.toLowerCase());
      const matchesStatus =
        statusFilter === "all" || evt.status === statusFilter;
      const matchesCamera =
        cameraFilter === "all" || evt.camera_id === cameraFilter;
      return matchesSearch && matchesStatus && matchesCamera;
    })
    .sort((a, b) => {
      const timeA = new Date(a.occurred_at).getTime();
      const timeB = new Date(b.occurred_at).getTime();
      return sortOrder === "newest" ? timeB - timeA : timeA - timeB;
    });

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Safety Events Log
          </h1>
          <p className="mt-1 text-xs text-slate-500">
            Recorded Edge event records for the current tenant. Tenant-scoped
            event updates refresh this loaded result set; this is not continuous
            video or a complete detector-history claim.
          </p>
        </div>
        <div className="text-xs text-slate-500">
          Showing{" "}
          <span className="font-bold text-slate-900">{filteredEvents.length}</span>{" "}
          of {events.length} events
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

      {/* Filter Bar */}
      <div className="space-y-3 rounded-xl border border-border bg-white p-4">
        <div className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-2 lg:grid-cols-5">
          {/* Search Input */}
          <div className="relative">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search type or event ID..."
              className="w-full rounded-lg border border-border bg-slate-50 py-2 pl-9 pr-3 text-slate-900 placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>

          {/* Status Filter */}
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-border bg-slate-50 px-3 py-2 text-slate-900 focus:outline-none focus:ring-2 focus:ring-primary"
          >
            <option value="all">All Statuses</option>
            <option value="new">New</option>
            <option value="acknowledged">Acknowledged</option>
            <option value="resolved">Resolved</option>
            <option value="false_positive">False Positive</option>
          </select>

          {/* Camera Filter */}
          <select
            value={cameraFilter}
            onChange={(e) => setCameraFilter(e.target.value)}
            className="rounded-lg border border-border bg-slate-50 px-3 py-2 text-slate-900 focus:outline-none focus:ring-2 focus:ring-primary"
          >
            <option value="all">All Cameras</option>
            {cameras.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>

          {/* Sort Order */}
          <select
            value={sortOrder}
            onChange={(e) => setSortOrder(e.target.value as any)}
            className="rounded-lg border border-border bg-slate-50 px-3 py-2 text-slate-900 focus:outline-none focus:ring-2 focus:ring-primary"
          >
            <option value="newest">Sort: Newest First</option>
            <option value="oldest">Sort: Oldest First</option>
          </select>

          {/* Clear Filters */}
          <button
            onClick={() => {
              setSearch("");
              setStatusFilter("all");
              setCameraFilter("all");
              setSortOrder("newest");
            }}
            className="flex items-center justify-center rounded-lg border border-border bg-slate-50 px-3 py-2 text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900"
          >
            <RotateCcw className="mr-1.5 h-3.5 w-3.5" /> Clear Filters
          </button>
        </div>
      </div>

      {/* Events List Table & Responsive Cards */}
      <div className="overflow-hidden rounded-xl border border-border bg-white shadow-panel">
        {filteredEvents.length === 0 ? (
          <div className="p-12 text-center text-sm text-slate-500">
            <ShieldAlert className="mx-auto mb-3 h-10 w-10 text-slate-600" />
            No events match the selected filter criteria.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border bg-slate-50 font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-3.5">Event Type</th>
                  <th className="px-5 py-3.5">Status</th>
                  <th className="px-5 py-3.5">Confidence Score</th>
                  <th className="px-5 py-3.5">Occurred At</th>
                  <th className="px-5 py-3.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 text-slate-600">
                {filteredEvents.map((evt) => {
                  const cameraName =
                    cameras.find((c) => c.id === evt.camera_id)?.name ||
                    "Camera Feed";
                  return (
                    <tr
                      key={evt.id}
                      className="transition-colors hover:bg-slate-50/40"
                    >
                      <td className="px-5 py-4 font-semibold text-slate-900">
                        <div className="capitalize">
                          {evt.event_type.replace("_", " ")}
                        </div>
                        <div className="mt-0.5 text-[10px] text-slate-500">
                          {cameraName}
                        </div>
                      </td>
                      <td className="px-5 py-4">
                        <span
                          className={`inline-flex items-center rounded-full px-2.5 py-1 text-[10px] font-bold uppercase ${
                            evt.status === "resolved"
                              ? "border border-emerald-500/30 bg-emerald-50 text-success"
                              : evt.status === "acknowledged"
                                ? "border border-amber-500/30 bg-amber-500/10 text-warning"
                                : evt.status === "false_positive"
                                  ? "border border-purple-500/30 bg-purple-500/10 text-purple-300"
                                  : "border border-red-500/30 bg-red-50 text-critical"
                          }`}
                        >
                          {evt.status}
                        </span>
                      </td>
                      <td className="px-5 py-4">
                        <div className="font-mono font-bold text-primary">
                          {(evt.confidence * 100).toFixed(0)}% (
                          {evt.confidence.toFixed(2)})
                        </div>
                        <div className="text-[9px] text-slate-500">
                          Model-generated score
                        </div>
                      </td>
                      <td className="px-5 py-4 text-slate-500">
                        {new Date(evt.occurred_at).toLocaleString()}
                      </td>
                      <td className="space-x-2 px-5 py-4 text-right">
                        <Link
                          href={`/events/${evt.id}`}
                          className="inline-flex items-center rounded-lg border border-border bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        >
                          <Eye className="mr-1 h-3.5 w-3.5" /> View
                        </Link>
                        {canOperate && evt.status === "new" && (
                          <button
                            onClick={() => handleAcknowledge(evt.id)}
                            className="button-secondary px-2.5 py-1 text-xs text-warning"
                          >
                            Ack
                          </button>
                        )}
                        {canOperate && evt.status !== "resolved" && (
                          <button
                            onClick={() => handleResolve(evt.id)}
                            className="button-primary px-2.5 py-1 text-xs"
                          >
                            Resolve
                          </button>
                        )}
                        {canOperate && evt.status !== "false_positive" && (
                          <button
                            onClick={() => setFalsePosEvent(evt)}
                            className="button-secondary px-2.5 py-1 text-xs text-critical"
                          >
                            False Pos
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Mark False Positive Modal */}
      {falsePosEvent && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-white/80 p-4 backdrop-blur-sm">
          <form
            onSubmit={handleFalsePositiveSubmit}
            className="w-full max-w-md space-y-4 rounded-xl border border-border bg-slate-50 p-6"
          >
            <div className="flex items-center space-x-2 text-purple-400">
              <XCircle className="h-5 w-5" />
              <h3 className="text-base font-bold text-slate-900">
                Mark False Positive
              </h3>
            </div>
            <p className="text-xs text-slate-500">
              Feedback supports operator triage and labelled model evaluation.
              It does not automatically retrain a detector or improve model
              accuracy.
            </p>

            <div className="space-y-3 text-xs">
              <div>
                <label className="mb-1 block font-medium text-slate-600">
                  Reason Category
                </label>
                <select
                  value={reasonCode}
                  onChange={(e) => setReasonCode(e.target.value)}
                  className="w-full rounded-lg border border-border bg-white px-3 py-2 text-slate-900 focus:outline-none"
                >
                  <option value="wrong_context">
                    Wrong Context / Lighting
                  </option>
                  <option value="false_reflection">
                    False Reflection / Shadow
                  </option>
                  <option value="non_threat_object">Non-Threat Object</option>
                  <option value="test_simulation">
                    Test / Simulation Frame
                  </option>
                </select>
              </div>

              <div>
                <label className="mb-1 block font-medium text-slate-600">
                  Optional Note
                </label>
                <textarea
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="Details about what caused false detection..."
                  className="h-20 w-full rounded-lg border border-border bg-white p-3 text-xs text-slate-900 focus:outline-none"
                />
              </div>
            </div>

            <div className="flex justify-end space-x-2 pt-2">
              <button
                type="button"
                onClick={() => setFalsePosEvent(null)}
                className="px-4 py-2 text-xs text-slate-500 hover:text-slate-900"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-lg bg-purple-600 px-4 py-2 text-xs font-semibold text-slate-900 hover:bg-purple-500"
              >
                Submit Feedback
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}



