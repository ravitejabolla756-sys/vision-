"use client";

import { useEffect, useState, useCallback } from "react";
import {
  Activity,
  BarChart2,
  Calendar,
  Download,
  Filter,
  Loader2,
  Camera,
  ShieldAlert,
} from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
} from "recharts";

import { groupLoadedEventsByUtcHour } from "@/lib/event-analytics";
import { loadDashboardData } from "@/lib/visionguard-api";
import type { DashboardData } from "@/types/domain";
import type { SessionUser } from "@/types/auth";

const COLORS = [
  "#6366f1",
  "#10b981",
  "#f59e0b",
  "#ef4444",
  "#8b5cf6",
  "#ec4899",
];

export function AnalyticsDashboard({ session }: { session: SessionUser }) {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const res = await loadDashboardData(session.role);
      setData(res);
      setLoading(false);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to load aggregate metrics.",
      );
      setLoading(false);
    }
  }, [session.role]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const handleExportCSV = () => {
    if (!data?.events) return;
    const headers = ["Event ID", "Type", "Status", "Confidence", "Occurred At"];
    const rows = data.events.map((e) => [
      e.id,
      e.event_type,
      e.status,
      e.confidence.toFixed(2),
      e.occurred_at,
    ]);
    const csvContent =
      "data:text/csv;charset=utf-8," +
      [headers.join(","), ...rows.map((r) => r.join(","))].join("\n");
    const encodedUri = encodeURI(csvContent);
    const link = document.createElement("a");
    link.setAttribute("href", encodedUri);
    link.setAttribute("download", `visionos_events_export_${Date.now()}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  if (loading) {
    return (
      <div className="flex min-h-[50vh] flex-col items-center justify-center p-8">
        <Loader2 className="mb-4 h-8 w-8 animate-spin text-primary" />
        <p className="text-sm text-slate-500">
          Loading safety analytics & campus metrics...
        </p>
      </div>
    );
  }

  const events = data?.events || [];
  const cameras = data?.cameras || [];

  // Group events by type for breakdown chart
  const typeCounts: Record<string, number> = {};
  events.forEach((e) => {
    typeCounts[e.event_type] = (typeCounts[e.event_type] || 0) + 1;
  });
  const typeChartData = Object.entries(typeCounts)
    .map(([name, value]) => ({
      name: name.replace("_", " "),
      value,
    }))
    .sort((left, right) => right.value - left.value);

  // Group events by camera
  const cameraCounts: Record<string, number> = {};
  events.forEach((e) => {
    const camName = cameras.find((c) => c.id === e.camera_id)?.name || "Feed";
    cameraCounts[camName] = (cameraCounts[camName] || 0) + 1;
  });
  const cameraChartData = Object.entries(cameraCounts).map(([name, count]) => ({
    name,
    count,
  }));

  const timelineData = groupLoadedEventsByUtcHour(events);

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Analytics and Reports
          </h1>
          <p className="mt-1 text-xs text-slate-500">
            Recorded event distribution and camera health from the current API
            result set.
          </p>
        </div>
        <div className="flex items-center space-x-3">
          <span className="rounded-lg border border-border bg-slate-50 px-3 py-2 text-xs text-slate-600">
            Current API result set
          </span>
          <button
            disabled
            title="Not available yet"
            className="flex cursor-not-allowed items-center rounded-lg border border-border bg-slate-50 px-4 py-2 text-xs font-semibold text-slate-500 opacity-60"
          >
            <Download className="mr-2 h-4 w-4" /> Export CSV (Not available yet)
          </button>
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
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <div className="rounded-xl border border-border bg-white p-4">
          <span className="text-xs font-medium text-slate-500">
            Loaded Events
          </span>
          <div className="mt-1 text-2xl font-extrabold text-slate-900">
            {events.length}
          </div>
        </div>
        <div className="rounded-xl border border-border bg-white p-4">
          <span className="text-xs font-medium text-primary">
            Reviewed Events
          </span>
          <div className="mt-1 text-2xl font-extrabold text-primary">
            {events.filter((event) => event.status !== "new").length}
          </div>
        </div>
        <div className="rounded-xl border border-border bg-white p-4">
          <span className="text-xs font-medium text-success">
            Active Cameras
          </span>
          <div className="mt-1 text-2xl font-extrabold text-success">
            {cameras.filter((c) => c.status === "online").length}
          </div>
        </div>
        <div className="rounded-xl border border-border bg-white p-4">
          <span className="text-xs font-medium text-warning">
            Top Category
          </span>
          <div className="mt-1 truncate text-lg font-bold capitalize text-warning">
            {typeChartData[0]?.name || "None"}
          </div>
        </div>
      </div>

      {/* Charts Grid */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Events Over Time Chart */}
        <div className="space-y-4 rounded-xl border border-border bg-white p-6 shadow-panel">
          <h3 className="flex items-center text-sm font-bold text-slate-900">
            <Activity className="mr-2 h-4 w-4 text-primary" /> Detections by
            UTC Hour
          </h3>
          <p className="text-xs text-slate-500">
            Current fetched records only; historical aggregation is planned.
          </p>
          <div className="h-64">
            {timelineData.length === 0 ? (
              <div className="py-12 text-center text-xs text-slate-500">
                No timestamped event records available
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={timelineData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="hour" stroke="#64748b" fontSize={11} />
                  <YAxis stroke="#64748b" fontSize={11} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0f172a",
                      borderColor: "#1e293b",
                      borderRadius: "8px",
                    }}
                  />
                  <Bar dataKey="events" fill="#6366f1" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        {/* Event Type Distribution */}
        <div className="space-y-4 rounded-xl border border-border bg-white p-6 shadow-panel">
          <h3 className="flex items-center text-sm font-bold text-slate-900">
            <BarChart2 className="mr-2 h-4 w-4 text-success" /> Event
            Category Distribution
          </h3>
          <div className="flex h-64 items-center justify-center">
            {typeChartData.length === 0 ? (
              <div className="text-xs text-slate-500">
                No detection data available
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={typeChartData}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    outerRadius={80}
                    label={({ name, percent }) =>
                      `${name} (${(((percent as number) || 0) * 100).toFixed(0)}%)`
                    }
                  >
                    {typeChartData.map((_, index) => (
                      <Cell
                        key={`cell-${index}`}
                        fill={COLORS[index % COLORS.length]}
                      />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0f172a",
                      borderColor: "#1e293b",
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </div>

      {/* Events by Camera */}
      <div className="space-y-4 rounded-xl border border-border bg-white p-6 shadow-panel">
        <h3 className="flex items-center text-sm font-bold text-slate-900">
          <Camera className="mr-2 h-4 w-4 text-warning" /> Events by Camera
          Feed
        </h3>
        <div className="h-64">
          {cameraChartData.length === 0 ? (
            <div className="py-12 text-center text-xs text-slate-500">
              No camera detection records available
            </div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={cameraChartData} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis type="number" stroke="#64748b" fontSize={11} />
                <YAxis
                  dataKey="name"
                  type="category"
                  stroke="#64748b"
                  fontSize={11}
                  width={120}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0f172a",
                    borderColor: "#1e293b",
                  }}
                />
                <Bar dataKey="count" fill="#10b981" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>
    </div>
  );
}



