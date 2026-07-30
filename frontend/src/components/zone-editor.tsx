"use client";

import { useEffect, useState, useRef, useCallback } from "react";
import Link from "next/link";
import {
  Layers,
  Plus,
  Trash2,
  Save,
  RotateCcw,
  ArrowLeft,
  Loader2,
  CheckCircle2,
  AlertTriangle,
  Info,
} from "lucide-react";

import { visionguardApi, loadDashboardData } from "@/lib/visionguard-api";
import type { Zone, PolygonPoint, ZoneType, Camera } from "@/types/domain";
import type { SessionUser } from "@/types/auth";

const ZONE_TYPES: ZoneType[] = [
  "restricted",
  "crowd",
  "entry_exit",
  "road_lane",
  "entry_gate",
  "exit_gate",
  "parking_zone",
  "no_stop",
  "restricted_vehicle",
  "generic",
];

// Helper: Cross product check for self-intersecting polygon segments
function doLinesIntersect(
  p1: PolygonPoint,
  p2: PolygonPoint,
  p3: PolygonPoint,
  p4: PolygonPoint,
): boolean {
  const ccw = (a: PolygonPoint, b: PolygonPoint, c: PolygonPoint) =>
    (c.y - a.y) * (b.x - a.x) > (b.y - a.y) * (c.x - a.x);
  return (
    ccw(p1, p3, p4) !== ccw(p2, p3, p4) && ccw(p1, p2, p3) !== ccw(p1, p2, p4)
  );
}

function isSelfIntersecting(pts: PolygonPoint[]): boolean {
  if (pts.length < 4) return false;
  const n = pts.length;
  for (let i = 0; i < n; i++) {
    const a1 = pts[i];
    const a2 = pts[(i + 1) % n];
    for (let j = i + 2; j < n; j++) {
      if (i === 0 && j === n - 1) continue; // Adjacent edge
      const b1 = pts[j];
      const b2 = pts[(j + 1) % n];
      if (doLinesIntersect(a1, a2, b1, b2)) return true;
    }
  }
  return false;
}

export function ZoneEditor({
  cameraId,
  session,
}: {
  cameraId: string;
  session: SessionUser;
}) {
  const [camera, setCamera] = useState<Camera | null>(null);
  const [zones, setZones] = useState<Zone[]>([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Active polygon editing state
  const [points, setPoints] = useState<PolygonPoint[]>([]);
  const [selectedPointIndex, setSelectedPointIndex] = useState<number | null>(
    null,
  );
  const [zoneName, setZoneName] = useState("");
  const [zoneType, setZoneType] = useState<ZoneType>("restricted");
  const [crowdThreshold, setCrowdThreshold] = useState<number>(5);
  const [editingZoneId, setEditingZoneId] = useState<string | null>(null);

  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const fetchZones = useCallback(async () => {
    try {
      const dashboard = await loadDashboardData(session.role);
      const cam = dashboard.cameras.find((c) => c.id === cameraId);
      if (cam) setCamera(cam);

      const existingZones = dashboard.zonesByCamera[cameraId] || [];
      setZones(existingZones);
      setLoading(false);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load camera zones.",
      );
      setLoading(false);
    }
  }, [cameraId, session.role]);

  useEffect(() => {
    fetchZones();
  }, [fetchZones]);

  // Redraw canvas
  const drawCanvas = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const w = canvas.width;
    const h = canvas.height;

    // Clear & background grid
    ctx.fillStyle = "#020617";
    ctx.fillRect(0, 0, w, h);

    // Draw camera placeholder grid
    ctx.strokeStyle = "#1e293b";
    ctx.lineWidth = 1;
    for (let x = 0; x < w; x += 40) {
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, h);
      ctx.stroke();
    }
    for (let y = 0; y < h; y += 40) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(w, y);
      ctx.stroke();
    }

    // Draw existing zones
    zones.forEach((z) => {
      if (z.id === editingZoneId) return; // Skip currently edited
      const zPts = z.normalized_polygon || [];
      if (zPts.length < 3) return;

      ctx.beginPath();
      ctx.moveTo(zPts[0].x * w, zPts[0].y * h);
      for (let i = 1; i < zPts.length; i++) {
        ctx.lineTo(zPts[i].x * w, zPts[i].y * h);
      }
      ctx.closePath();
      ctx.fillStyle = "rgba(99, 102, 241, 0.15)";
      ctx.fill();
      ctx.strokeStyle = "rgba(99, 102, 241, 0.6)";
      ctx.lineWidth = 2;
      ctx.stroke();
    });

    // Draw current active polygon
    if (points.length > 0) {
      ctx.beginPath();
      ctx.moveTo(points[0].x * w, points[0].y * h);
      for (let i = 1; i < points.length; i++) {
        ctx.lineTo(points[i].x * w, points[i].y * h);
      }
      if (points.length >= 3) ctx.closePath();

      const intersect = isSelfIntersecting(points);
      ctx.fillStyle = intersect
        ? "rgba(239, 68, 68, 0.2)"
        : "rgba(16, 185, 129, 0.2)";
      ctx.fill();

      ctx.strokeStyle = intersect ? "#ef4444" : "#10b981";
      ctx.lineWidth = 2.5;
      ctx.stroke();

      // Draw vertices
      points.forEach((pt, idx) => {
        ctx.beginPath();
        ctx.arc(
          pt.x * w,
          pt.y * h,
          selectedPointIndex === idx ? 8 : 5,
          0,
          Math.PI * 2,
        );
        ctx.fillStyle = selectedPointIndex === idx ? "#6366f1" : "#ffffff";
        ctx.fill();
        ctx.strokeStyle = "#0f172a";
        ctx.lineWidth = 2;
        ctx.stroke();
      });
    }
  }, [zones, editingZoneId, points, selectedPointIndex]);

  useEffect(() => {
    drawCanvas();
  }, [drawCanvas]);

  const handleCanvasClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const x = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const y = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height));

    // Check if clicked near an existing vertex to select
    const hitIdx = points.findIndex(
      (pt) => Math.hypot(pt.x - x, pt.y - y) < 0.03,
    );

    if (hitIdx !== -1) {
      setSelectedPointIndex(hitIdx);
    } else {
      // Add new vertex point
      setPoints([...points, { x, y }]);
      setSelectedPointIndex(points.length);
    }
  };

  const handleSaveZone = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!zoneName.trim()) {
      setError("Please provide a zone name.");
      return;
    }
    if (points.length < 3) {
      setError("A zone polygon must contain at least 3 points.");
      return;
    }
    if (isSelfIntersecting(points)) {
      setError(
        "Invalid self-intersecting polygon. Adjust points so lines do not cross.",
      );
      return;
    }

    setSubmitting(true);
    setError(null);
    try {
      if (editingZoneId) {
        await visionguardApi.updateZone(cameraId, editingZoneId, {
          name: zoneName.trim(),
          zone_type: zoneType,
          normalized_polygon: points,
          crowd_threshold: crowdThreshold,
        });
        setNotice("Zone updated successfully.");
      } else {
        await visionguardApi.createZone(cameraId, {
          name: zoneName.trim(),
          zone_type: zoneType,
          normalized_polygon: points,
        });
        setNotice("Zone created successfully.");
      }
      setEditingZoneId(null);
      setPoints([]);
      setZoneName("");
      fetchZones();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to save zone configuration.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteZone = async (zoneId: string) => {
    if (!confirm("Are you sure you want to delete this zone?")) return;
    try {
      await visionguardApi.deleteZone(cameraId, zoneId);
      setNotice("Zone deleted.");
      fetchZones();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete zone.");
    }
  };

  if (loading) {
    return (
      <div className="flex min-h-[50vh] flex-col items-center justify-center p-8">
        <Loader2 className="mb-4 h-8 w-8 animate-spin text-indigo-400" />
        <p className="text-sm text-slate-400">
          Loading camera zone editor canvas...
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <Link
          href="/cameras"
          className="mb-3 inline-flex items-center text-xs text-slate-400 transition-colors hover:text-white"
        >
          <ArrowLeft className="mr-1 h-4 w-4" /> Back to Cameras
        </Link>
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-white">
              Zone Management & Canvas Editor
            </h1>
            <p className="mt-1 text-xs text-slate-400">
              Configure optical detection zones for{" "}
              <span className="font-semibold text-white">
                {camera?.name || cameraId}
              </span>
              .
            </p>
          </div>
        </div>
      </div>

      {error && (
        <div className="flex items-center justify-between rounded-xl border border-red-500/20 bg-red-500/10 p-4 text-xs text-red-400">
          <span>{error}</span>
          <button onClick={() => setError(null)} className="ml-2 underline">
            Dismiss
          </button>
        </div>
      )}

      {notice && (
        <div className="flex items-center justify-between rounded-xl border border-emerald-500/20 bg-emerald-500/10 p-4 text-xs text-emerald-300">
          <span>{notice}</span>
          <button onClick={() => setNotice(null)} className="ml-2 underline">
            Dismiss
          </button>
        </div>
      )}

      {/* Main Grid: Canvas & Form */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Canvas Area */}
        <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-950 p-6 shadow-xl lg:col-span-2">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center text-sm font-bold text-white">
              <Layers className="mr-2 h-4 w-4 text-indigo-400" /> Interactive
              Polygon Canvas
            </h3>
            <div className="flex items-center space-x-2 text-xs">
              <button
                onClick={() => {
                  if (selectedPointIndex !== null) {
                    setPoints(
                      points.filter((_, i) => i !== selectedPointIndex),
                    );
                    setSelectedPointIndex(null);
                  }
                }}
                disabled={selectedPointIndex === null}
                className="rounded border border-slate-800 bg-slate-900 px-2.5 py-1 text-slate-300 hover:bg-slate-800 disabled:opacity-40"
              >
                Delete Selected Vertex
              </button>
              <button
                onClick={() => setPoints([])}
                className="rounded border border-slate-800 bg-slate-900 px-2.5 py-1 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                Clear Canvas
              </button>
            </div>
          </div>

          <div className="relative aspect-video overflow-hidden rounded-xl border border-slate-800 bg-slate-900">
            <canvas
              ref={canvasRef}
              width={640}
              height={360}
              onClick={handleCanvasClick}
              className="h-full w-full cursor-crosshair"
            />
          </div>

          <div className="flex items-center space-x-2 rounded-lg border border-slate-800 bg-slate-900 p-3 text-[11px] text-slate-400">
            <Info className="h-4 w-4 flex-shrink-0 text-indigo-400" />
            <span>
              Click on the frame canvas to place polygon vertices. Coordinates
              are normalized (0.0 to 1.0) for frame-independent detection on
              edge agents.
            </span>
          </div>
        </div>

        {/* Sidebar: Form & Existing Zones */}
        <div className="space-y-6">
          {/* Zone Form */}
          <form
            onSubmit={handleSaveZone}
            className="space-y-4 rounded-2xl border border-slate-800 bg-slate-950 p-6 shadow-xl"
          >
            <h3 className="text-sm font-bold text-white">
              {editingZoneId
                ? "Edit Zone Configuration"
                : "New Zone Configuration"}
            </h3>

            <div className="space-y-3 text-xs">
              <div>
                <label className="mb-1 block font-medium text-slate-300">
                  Zone Name *
                </label>
                <input
                  type="text"
                  value={zoneName}
                  onChange={(e) => setZoneName(e.target.value)}
                  placeholder="e.g. Restricted North Corridor"
                  className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  required
                />
              </div>

              <div>
                <label className="mb-1 block font-medium text-slate-300">
                  Zone Type
                </label>
                <select
                  value={zoneType}
                  onChange={(e) => setZoneType(e.target.value as ZoneType)}
                  className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 capitalize text-white focus:outline-none"
                >
                  {ZONE_TYPES.map((t) => (
                    <option key={t} value={t}>
                      {t.replace("_", " ")}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="flex justify-end space-x-2 pt-2">
              <button
                type="submit"
                disabled={submitting || points.length < 3}
                className="flex w-full items-center justify-center rounded-lg bg-indigo-600 py-2 text-xs font-semibold text-white shadow-lg shadow-indigo-600/20 hover:bg-indigo-500 disabled:opacity-50"
              >
                {submitting ? (
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                ) : (
                  <Save className="mr-2 h-4 w-4" />
                )}
                Save Zone Polygon
              </button>
            </div>
          </form>

          {/* Existing Zones List */}
          <div className="space-y-3 rounded-2xl border border-slate-800 bg-slate-950 p-6 text-xs shadow-xl">
            <h3 className="text-sm font-bold text-white">
              Existing Configured Zones
            </h3>
            {zones.length === 0 ? (
              <p className="text-xs text-slate-500">
                No zones created for this camera yet.
              </p>
            ) : (
              <div className="space-y-2">
                {zones.map((z) => (
                  <div
                    key={z.id}
                    className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-900 p-3"
                  >
                    <div>
                      <div className="font-bold text-white">{z.name}</div>
                      <div className="text-[10px] capitalize text-slate-500">
                        {z.zone_type.replace("_", " ")}
                      </div>
                    </div>
                    <div className="flex items-center space-x-2">
                      <button
                        onClick={() => {
                          setEditingZoneId(z.id);
                          setZoneName(z.name);
                          setZoneType(z.zone_type);
                          setPoints(z.normalized_polygon || []);
                        }}
                        className="font-semibold text-indigo-400 hover:text-indigo-300"
                      >
                        Edit
                      </button>
                      <button
                        onClick={() => handleDeleteZone(z.id)}
                        className="text-red-400 hover:text-red-300"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
