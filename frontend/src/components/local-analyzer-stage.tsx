/* eslint-disable @next/next/no-img-element -- RTSP preview is a localhost blob. */

import type { RefObject } from "react";

import type {
  AnalyzerPoint,
  AnalyzerTelemetry,
} from "@/lib/local-analyzer-client";

export type AnalyzerSourceMode = "upload" | "webcam" | "rtsp";

export function LocalAnalyzerStage({
  mode,
  fileUrl,
  snapshotUrl,
  videoRef,
  canvasRef,
  telemetry,
  lineStart,
  lineEnd,
  onOverlayClick,
  onVideoEnded,
}: {
  mode: AnalyzerSourceMode;
  fileUrl: string | null;
  snapshotUrl: string | null;
  videoRef: RefObject<HTMLVideoElement | null>;
  canvasRef: RefObject<HTMLCanvasElement | null>;
  telemetry: AnalyzerTelemetry | null;
  lineStart: AnalyzerPoint | null;
  lineEnd: AnalyzerPoint | null;
  onOverlayClick: (event: React.MouseEvent<SVGSVGElement>) => void;
  onVideoEnded: () => void;
}) {
  const hasPreview =
    mode === "rtsp"
      ? Boolean(snapshotUrl)
      : mode === "webcam" || Boolean(fileUrl);
  return (
    <>
      <section className="overflow-hidden rounded-xl border border-slate-800 bg-black shadow-lg">
        <div className="relative aspect-video">
          {mode === "rtsp" ? (
            snapshotUrl ? (
              <img
                alt="Local RTSP analysis preview"
                className="h-full w-full object-contain"
                src={snapshotUrl}
              />
            ) : null
          ) : (
            <video
              className="h-full w-full object-contain"
              loop={mode === "upload"}
              muted
              onEnded={onVideoEnded}
              playsInline
              ref={videoRef}
              src={mode === "upload" ? (fileUrl ?? undefined) : undefined}
            />
          )}
          {!hasPreview ? (
            <div className="absolute inset-0 grid place-items-center text-sm text-slate-400">
              Select a source to display local video
            </div>
          ) : null}
          <svg
            aria-label="Local analyzer overlay"
            className="absolute inset-0 h-full w-full"
            onClick={onOverlayClick}
            preserveAspectRatio="none"
            role="img"
            viewBox="0 0 1000 1000"
          >
            <defs>
              <marker
                id="line-arrow"
                markerHeight="8"
                markerWidth="8"
                orient="auto"
                refX="7"
                refY="4"
              >
                <path d="M0,0 L8,4 L0,8 z" fill="#fb7185" />
              </marker>
            </defs>
            {telemetry?.tracks.map((track) => {
              const color =
                track.class_name === "person" ? "#22d3ee" : "#facc15";
              return (
                <g key={track.track_id}>
                  <rect
                    fill="none"
                    height={(track.box.y2 - track.box.y1) * 1000}
                    stroke={color}
                    strokeWidth="4"
                    width={(track.box.x2 - track.box.x1) * 1000}
                    x={track.box.x1 * 1000}
                    y={track.box.y1 * 1000}
                  />
                  <text
                    fill={color}
                    fontSize="24"
                    fontWeight="700"
                    x={track.box.x1 * 1000}
                    y={Math.max(26, track.box.y1 * 1000 - 8)}
                  >
                    {track.class_name} · {track.track_id} ·{" "}
                    {track.confidence.toFixed(2)}
                  </text>
                </g>
              );
            })}
            {lineStart && lineEnd ? (
              <line
                markerEnd="url(#line-arrow)"
                stroke="#fb7185"
                strokeWidth="7"
                x1={lineStart.x * 1000}
                x2={lineEnd.x * 1000}
                y1={lineStart.y * 1000}
                y2={lineEnd.y * 1000}
              />
            ) : null}
            {lineStart && !lineEnd ? (
              <circle
                cx={lineStart.x * 1000}
                cy={lineStart.y * 1000}
                fill="#fb7185"
                r="12"
              />
            ) : null}
          </svg>
        </div>
        <canvas className="hidden" ref={canvasRef} />
      </section>

      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <Metric label="Visible people" value={telemetry?.visible_people ?? 0} />
        <Metric
          label="Visible vehicles"
          value={telemetry?.visible_vehicles ?? 0}
        />
        <Metric label="Unique visits" value={telemetry?.unique_visits ?? 0} />
        <Metric label="Total entries" value={telemetry?.entries ?? 0} />
        <Metric label="Total exits" value={telemetry?.exits ?? 0} />
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-sm font-semibold text-ink">
          Local runtime diagnostics
        </h2>
        <div className="mt-4 grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2 lg:grid-cols-4">
          <Diagnostic
            label="Active provider"
            value={telemetry?.provider.runtime_label}
          />
          <Diagnostic label="Device" value={telemetry?.provider.device} />
          <Diagnostic label="Model" value={telemetry?.model.name} />
          <Diagnostic
            label="Input resolution"
            value={telemetry?.provider.input_resolution?.join(" x ")}
          />
          <Diagnostic label="Tracker" value={telemetry?.tracker.name} />
          <Diagnostic
            label="Source FPS"
            value={formatMetric(telemetry?.source_fps)}
          />
          <Diagnostic
            label="Inference FPS"
            value={formatMetric(telemetry?.inference_fps)}
          />
          <Diagnostic
            label="Display FPS"
            value={formatMetric(telemetry?.display_fps)}
          />
          <Diagnostic
            label="Frame age"
            value={formatMetric(telemetry?.frame_age_ms, " ms")}
          />
          <Diagnostic
            label="p95 inference"
            value={formatMetric(telemetry?.p95_inference_ms, " ms")}
          />
          <Diagnostic
            label="Dropped frames"
            value={telemetry?.frames_dropped ?? 0}
          />
          <Diagnostic
            label="Queue depth"
            value={`${telemetry?.capture_queue_depth ?? 0} / ${telemetry?.metadata_queue_depth ?? 0}`}
          />
          <Diagnostic
            label="Active tracks"
            value={telemetry?.tracks.length ?? 0}
          />
          <Diagnostic
            label="Last analyzer error"
            value={telemetry?.last_error}
          />
        </div>
      </section>
    </>
  );
}

function Metric({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-xs font-semibold uppercase tracking-wide text-steel">
        {label}
      </p>
      <p className="mt-2 text-3xl font-semibold text-ink">
        {value.toLocaleString()}
      </p>
    </div>
  );
}

function Diagnostic({
  label,
  value,
}: {
  label: string;
  value: string | number | null | undefined;
}) {
  return (
    <div>
      <p className="text-xs font-semibold uppercase tracking-wide text-steel">
        {label}
      </p>
      <p className="mt-1 font-medium text-ink">{value ?? "Unavailable"}</p>
    </div>
  );
}

function formatMetric(value: number | null | undefined, suffix = ""): string {
  return value === null || value === undefined
    ? "Unavailable"
    : `${value.toFixed(1)}${suffix}`;
}
