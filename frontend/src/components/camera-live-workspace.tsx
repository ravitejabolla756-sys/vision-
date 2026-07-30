"use client";
/* eslint-disable @next/next/no-img-element -- authenticated blob previews cannot use Next Image optimization. */

import { useCallback, useEffect, useRef, useState } from "react";

import { visionguardApi } from "@/lib/visionguard-api";
import type { Camera, CountingLine, PolygonPoint } from "@/types/domain";

type LocalTelemetry = {
  status: "online" | "offline";
  credentials_configured: boolean;
  people: {
    visible: number;
    entries: number;
    exits: number;
    occupancy: number;
  } | null;
  vehicles: {
    visible: number;
    by_class: Record<string, number>;
    by_class_direction: Record<string, Record<string, number>>;
  } | null;
  boxes: Array<{
    class_name: string;
    original_model_class: string;
    track_id: number;
    confidence: number;
    box: { x1: number; y1: number; x2: number; y2: number };
  }>;
};

const OBJECT_CLASS_COLORS: Record<string, string> = {
  person: "#22d3ee",
  car: "#22c55e",
  bus: "#f97316",
  van: "#a855f7",
  truck: "#ef4444",
  motorcycle: "#facc15",
  bicycle: "#3b82f6",
};

const OBJECT_CLASS_PREFIXES: Record<string, string> = {
  person: "P",
  car: "C",
  bus: "B",
  van: "V",
  truck: "T",
  motorcycle: "M",
  bicycle: "BI",
};

export function CameraLiveWorkspace({
  camera,
  canEdit,
}: {
  camera: Camera;
  canEdit: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [edgeUrl, setEdgeUrl] = useState("http://127.0.0.1:8765");
  const [token, setToken] = useState("");
  const [rtspUrl, setRtspUrl] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [connected, setConnected] = useState(false);
  const [telemetry, setTelemetry] = useState<LocalTelemetry | null>(null);
  const [snapshotUrl, setSnapshotUrl] = useState<string | null>(null);
  const snapshotRef = useRef<string | null>(null);
  const [lines, setLines] = useState<CountingLine[]>([]);
  const [firstPoint, setFirstPoint] = useState<PolygonPoint | null>(null);
  const [target, setTarget] = useState<"people" | "vehicles">("people");
  const [direction, setDirection] =
    useState<CountingLine["direction"]>("entry");
  const [reverse, setReverse] = useState(false);
  const [message, setMessage] = useState(
    "Open the workspace to configure this camera.",
  );

  const localFetch = useCallback(
    (resource: string, init?: RequestInit) =>
      fetch(
        `${edgeUrl.replace(/\/$/, "")}/v1/cameras/${camera.id}/${resource}`,
        {
          ...init,
          cache: "no-store",
          headers: {
            Authorization: `Bearer ${token}`,
            ...(init?.headers ?? {}),
          },
        },
      ),
    [camera.id, edgeUrl, token],
  );

  useEffect(() => {
    if (!open) return;
    void visionguardApi
      .cameraCountingConfig(camera.id)
      .then((value) => setLines(value.lines))
      .catch(() => setMessage("Counting configuration could not be loaded."));
  }, [camera.id, open]);

  useEffect(() => {
    if (!connected || !token) return;
    let stopped = false;
    const poll = async () => {
      try {
        const [statusResponse, imageResponse] = await Promise.all([
          localFetch("status"),
          localFetch("snapshot.jpg"),
        ]);
        if (!statusResponse.ok)
          throw new Error("Edge authorization or camera status failed.");
        if (!stopped)
          setTelemetry((await statusResponse.json()) as LocalTelemetry);
        if (imageResponse.ok && !stopped) {
          const next = URL.createObjectURL(await imageResponse.blob());
          if (snapshotRef.current) URL.revokeObjectURL(snapshotRef.current);
          snapshotRef.current = next;
          setSnapshotUrl(next);
        }
      } catch {
        if (!stopped)
          setMessage(
            "Local Edge preview is unavailable. Check URL, token, TLS, and stream.",
          );
      }
    };
    void poll();
    const timer = window.setInterval(() => void poll(), 1000);
    return () => {
      stopped = true;
      window.clearInterval(timer);
    };
  }, [connected, localFetch, token]);

  useEffect(
    () => () => {
      if (snapshotRef.current) URL.revokeObjectURL(snapshotRef.current);
    },
    [],
  );

  const configureCredentials = async () => {
    const response = await localFetch("credentials", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        url: rtspUrl,
        username,
        password,
        transport: "tcp",
      }),
    });
    if (!response.ok)
      throw new Error("Camera details were rejected by the Edge Agent.");
    setPassword("");
    setConnected(true);
    setMessage(
      "Credentials stored on this Edge Agent only. Waiting for preview and inference.",
    );
  };

  const pointFromClick = (
    event: React.MouseEvent<SVGSVGElement>,
  ): PolygonPoint => {
    const bounds = event.currentTarget.getBoundingClientRect();
    return {
      x: Math.max(0, Math.min(1, (event.clientX - bounds.left) / bounds.width)),
      y: Math.max(0, Math.min(1, (event.clientY - bounds.top) / bounds.height)),
    };
  };

  const drawPoint = (point: PolygonPoint) => {
    if (!firstPoint) {
      setFirstPoint(point);
      setMessage("Click the opposite end of the counting line.");
      return;
    }
    const next: CountingLine = {
      id: `${target}-${Date.now()}`,
      target,
      direction,
      start: firstPoint,
      end: point,
      reverse_direction: reverse,
    };
    setLines((current) => [...current, next]);
    setFirstPoint(null);
    setMessage(
      "Line added locally. Save configuration to activate it on Edge.",
    );
  };

  const saveLines = async () => {
    const saved = await visionguardApi.updateCameraCountingConfig(
      camera.id,
      lines,
    );
    setLines(saved.lines);
    setMessage(
      "Counting lines saved. Edge will apply them on its next configuration sync.",
    );
  };

  return (
    <div className="mt-4 rounded-lg border border-slate-200 bg-slate-950 p-3 text-white">
      <button
        className="text-sm font-semibold"
        onClick={() => setOpen((value) => !value)}
        type="button"
      >
        {open
          ? "Close live counting workspace"
          : "Open live counting workspace"}
      </button>
      {!open ? null : (
        <div className="mt-3 grid gap-4">
          <p className="text-xs text-slate-300">
            The browser connects directly to this paired Edge Agent. RTSP
            details and the local token are kept in memory and are never sent to
            Vision OS cloud APIs.
          </p>
          <div className="grid gap-2 md:grid-cols-3">
            <input
              aria-label="Local Edge URL"
              className="rounded bg-white px-3 py-2 text-sm text-slate-950"
              onChange={(e) => setEdgeUrl(e.target.value)}
              value={edgeUrl}
            />
            <input
              aria-label="Local Edge token"
              className="rounded bg-white px-3 py-2 text-sm text-slate-950"
              onChange={(e) => setToken(e.target.value)}
              placeholder="Local Edge access token"
              type="password"
              value={token}
            />
            <button
              className="rounded bg-cyan-400 px-3 py-2 text-sm font-semibold text-slate-950"
              onClick={() => {
                setConnected(true);
                setMessage("Connecting directly to Edge...");
              }}
              type="button"
            >
              Connect preview
            </button>
          </div>
          {canEdit ? (
            <div className="grid gap-2 md:grid-cols-4">
              <input
                aria-label="RTSP URL"
                className="rounded bg-white px-3 py-2 text-sm text-slate-950"
                onChange={(e) => setRtspUrl(e.target.value)}
                placeholder="rtsp://camera-host/path (no embedded password)"
                value={rtspUrl}
              />
              <input
                aria-label="Camera username"
                className="rounded bg-white px-3 py-2 text-sm text-slate-950"
                onChange={(e) => setUsername(e.target.value)}
                placeholder="Camera username"
                value={username}
              />
              <input
                aria-label="Camera password"
                className="rounded bg-white px-3 py-2 text-sm text-slate-950"
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Camera password"
                type="password"
                value={password}
              />
              <button
                className="rounded border border-cyan-300 px-3 py-2 text-sm"
                onClick={() =>
                  void configureCredentials().catch((error: Error) =>
                    setMessage(error.message),
                  )
                }
                type="button"
              >
                Save to Edge only
              </button>
            </div>
          ) : null}
          <div className="relative aspect-video overflow-hidden rounded bg-black">
            {snapshotUrl ? (
              <img
                alt={`Live local preview for ${camera.name}`}
                className="h-full w-full"
                src={snapshotUrl}
              />
            ) : (
              <div className="grid h-full place-items-center text-sm text-slate-400">
                No local preview frame yet
              </div>
            )}
            <svg
              aria-label="Counting line editor"
              className="absolute inset-0 h-full w-full"
              onClick={(event) => canEdit && drawPoint(pointFromClick(event))}
              role="img"
              viewBox="0 0 1000 1000"
              preserveAspectRatio="none"
            >
              {telemetry?.boxes.map((item) => {
                const color = OBJECT_CLASS_COLORS[item.class_name] ?? "#f8fafc";
                const prefix =
                  OBJECT_CLASS_PREFIXES[item.class_name] ??
                  item.class_name.slice(0, 2).toUpperCase();
                return (
                  <g key={`${item.class_name}-${item.track_id}`}>
                    <rect
                      fill="none"
                      height={(item.box.y2 - item.box.y1) * 1000}
                      stroke={color}
                      strokeWidth="4"
                      width={(item.box.x2 - item.box.x1) * 1000}
                      x={item.box.x1 * 1000}
                      y={item.box.y1 * 1000}
                    />
                    <text
                      fill={color}
                      fontSize="24"
                      fontWeight="700"
                      x={item.box.x1 * 1000}
                      y={Math.max(26, item.box.y1 * 1000 - 8)}
                    >
                      {item.class_name.toUpperCase()} · {prefix}-{item.track_id}{" "}
                      · {Math.round(item.confidence * 100)}%
                    </text>
                  </g>
                );
              })}
              {lines.map((line) => (
                <line
                  key={line.id}
                  stroke={line.target === "people" ? "#22d3ee" : "#facc15"}
                  strokeWidth="7"
                  x1={line.start.x * 1000}
                  x2={line.end.x * 1000}
                  y1={line.start.y * 1000}
                  y2={line.end.y * 1000}
                />
              ))}
              {firstPoint ? (
                <circle
                  cx={firstPoint.x * 1000}
                  cy={firstPoint.y * 1000}
                  fill="#fb7185"
                  r="12"
                />
              ) : null}
            </svg>
          </div>
          <p className="rounded border border-slate-700 bg-slate-900/80 px-3 py-2 text-xs leading-5 text-slate-300">
            Bounding-box labels show model-specific scores, not calibrated
            probabilities or guaranteed accuracy. Anonymous track IDs are local
            tracking references, not identities. Human verification is required.
          </p>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Metric label="People visible" value={telemetry?.people?.visible} />
            <Metric label="People entries" value={telemetry?.people?.entries} />
            <Metric
              label="Vehicles visible"
              value={telemetry?.vehicles?.visible}
            />
            <Metric label="Configured lines" value={lines.length} />
          </div>
          {canEdit ? (
            <div className="flex flex-wrap gap-2 text-sm">
              <select
                className="rounded bg-white px-2 py-2 text-slate-950"
                onChange={(e) => {
                  const value = e.target.value as "people" | "vehicles";
                  setTarget(value);
                  if (
                    value === "people" &&
                    !["entry", "exit"].includes(direction)
                  )
                    setDirection("entry");
                }}
                value={target}
              >
                <option value="people">Count people</option>
                <option value="vehicles">Count vehicles</option>
              </select>
              <select
                className="rounded bg-white px-2 py-2 text-slate-950"
                onChange={(e) =>
                  setDirection(e.target.value as CountingLine["direction"])
                }
                value={direction}
              >
                <option value="entry">Entry</option>
                <option value="exit">Exit</option>
                {target === "vehicles" ? (
                  <>
                    <option value="forward">Forward</option>
                    <option value="reverse">Reverse</option>
                  </>
                ) : null}
              </select>
              <label className="flex items-center gap-2 rounded border border-slate-600 px-3">
                <input
                  checked={reverse}
                  onChange={(e) => setReverse(e.target.checked)}
                  type="checkbox"
                />{" "}
                Flip counted side
              </label>
              <button
                className="rounded border border-slate-600 px-3"
                onClick={() => {
                  setLines([]);
                  setFirstPoint(null);
                }}
                type="button"
              >
                Clear lines
              </button>
              <button
                className="rounded bg-cyan-400 px-3 py-2 font-semibold text-slate-950"
                onClick={() =>
                  void saveLines().catch(() =>
                    setMessage("Counting lines could not be saved."),
                  )
                }
                type="button"
              >
                Save counting configuration
              </button>
            </div>
          ) : null}
          <p className="text-xs text-slate-300">{message}</p>
        </div>
      )}
    </div>
  );
}

function Metric({
  label,
  value,
}: {
  label: string;
  value: number | undefined;
}) {
  return (
    <div className="rounded bg-slate-900 p-3">
      <p className="text-xs text-slate-400">{label}</p>
      <p className="text-xl font-semibold">{value ?? "?"}</p>
    </div>
  );
}
