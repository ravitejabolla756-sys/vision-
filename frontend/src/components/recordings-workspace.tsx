"use client";

import { useMemo, useState } from "react";
import {
  CalendarClock,
  Download,
  Image as ImageIcon,
  Play,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";

import { visionguardApi } from "@/lib/visionguard-api";
import type {
  Camera,
  ClipExportJob,
  EvidenceArchive,
  PlaybackJob,
  RecordingThumbnail,
  TimelineAvailability,
} from "@/types/domain";

function isoLocal(hoursAgo: number): string {
  const value = new Date(Date.now() - hoursAgo * 60 * 60 * 1000);
  value.setSeconds(0, 0);
  return value.toISOString().slice(0, 19);
}

function toIso(value: string): string {
  return new Date(value).toISOString();
}

function formatTime(value: string): string {
  return new Date(value).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });
}

function exportIdempotencyKey(
  cameraId: string,
  fromTime: string,
  toTime: string,
): string {
  return `export-${cameraId}-${toIso(fromTime)}-${toIso(toTime)}`.replace(
    /[^A-Za-z0-9_.:-]/g,
    ":",
  );
}

export function RecordingsWorkspace({ cameras }: { cameras: Camera[] }) {
  const recordingCameras = cameras.filter(
    (camera) => camera.enabled && camera.site_id,
  );
  const [cameraId, setCameraId] = useState(recordingCameras[0]?.id ?? "");
  const [fromTime, setFromTime] = useState(isoLocal(1));
  const [toTime, setToTime] = useState(isoLocal(0));
  const [timeline, setTimeline] = useState<TimelineAvailability | null>(null);
  const [thumbnails, setThumbnails] = useState<RecordingThumbnail[]>([]);
  const [job, setJob] = useState<PlaybackJob | null>(null);
  const [clipExportJob, setClipExportJob] = useState<ClipExportJob | null>(
    null,
  );
  const [evidenceArchive, setEvidenceArchive] =
    useState<EvidenceArchive | null>(null);
  const [status, setStatus] = useState<string>("");
  const [loading, setLoading] = useState(false);

  const selectedCamera = useMemo(
    () => recordingCameras.find((camera) => camera.id === cameraId) ?? null,
    [cameraId, recordingCameras],
  );
  const canExportClips = timeline?.permissions.can_export_clips ?? false;

  async function loadTimeline() {
    if (!cameraId) return;
    setLoading(true);
    setStatus("");
    try {
      const data = await visionguardApi.timelineAvailability(cameraId, {
        from_time: toIso(fromTime),
        to_time: toIso(toTime),
      });
      setTimeline(data);
      setJob(null);
      setClipExportJob(null);
      setEvidenceArchive(null);
    } catch {
      setStatus("Timeline unavailable for the selected camera and range.");
    } finally {
      setLoading(false);
    }
  }

  async function preparePlayback() {
    if (!cameraId) return;
    setLoading(true);
    setStatus("");
    try {
      const data = await visionguardApi.createPlaybackJob(cameraId, {
        camera_id: cameraId,
        idempotency_key:
          `playback-${cameraId}-${toIso(fromTime)}-${toIso(toTime)}`.replace(
            /[^A-Za-z0-9_.:-]/g,
            ":",
          ),
        started_at: toIso(fromTime),
        ended_at: toIso(toTime),
        package_format: "mp4",
      });
      setJob(data);
      setStatus(
        data.status === "READY"
          ? "Playback is ready."
          : "Playback job queued for the Edge Agent.",
      );
    } catch {
      setStatus(
        "Playback cannot be prepared. Check gaps, permissions, or Edge state.",
      );
    } finally {
      setLoading(false);
    }
  }

  async function refreshPlayback() {
    if (!job) return;
    const data = await visionguardApi.playbackJob(job.id);
    setJob(data);
  }

  async function requestThumbnails() {
    if (!cameraId) return;
    setLoading(true);
    setStatus("");
    const request = {
      camera_id: cameraId,
      from_time: toIso(fromTime),
      to_time: toIso(toTime),
      interval_seconds: 60,
      width: 320,
      height: 180,
    };
    try {
      let data = await visionguardApi.createRecordingThumbnails(request);
      setThumbnails(data);
      if (
        data.some(
          (thumbnail) => !thumbnail.access_url && thumbnail.status !== "FAILED",
        )
      ) {
        for (let attempt = 0; attempt < 30; attempt += 1) {
          await new Promise((resolve) => window.setTimeout(resolve, 2000));
          data = await visionguardApi.createRecordingThumbnails(request);
          setThumbnails(data);
          if (
            data.every(
              (thumbnail) =>
                thumbnail.access_url || thumbnail.status === "FAILED",
            )
          ) {
            break;
          }
        }
      }
      setStatus(
        data.some((thumbnail) => thumbnail.access_url)
          ? "Recording thumbnails are ready."
          : "Thumbnail jobs requested from the Edge Agent.",
      );
    } catch {
      setStatus("Thumbnails cannot be requested for this range.");
    } finally {
      setLoading(false);
    }
  }

  async function requestClipExport() {
    if (!cameraId) return;
    setLoading(true);
    setStatus("");
    try {
      const data = await visionguardApi.createClipExportJob(cameraId, {
        camera_id: cameraId,
        idempotency_key: exportIdempotencyKey(cameraId, fromTime, toTime),
        started_at: toIso(fromTime),
        ended_at: toIso(toTime),
      });
      setClipExportJob(data);
      setEvidenceArchive(null);
      setStatus(
        data.status === "completed"
          ? "Clip export is ready."
          : "Clip export job queued for the Edge Agent.",
      );
    } catch {
      setStatus(
        "Clip export cannot be prepared. Check gaps, permissions, or Edge state.",
      );
    } finally {
      setLoading(false);
    }
  }

  async function refreshClipExport() {
    if (!clipExportJob) return;
    const data = await visionguardApi.clipExportJob(clipExportJob.id);
    setClipExportJob(data);
  }

  async function preserveEvidence() {
    if (!clipExportJob?.output_clip?.id) return;
    setLoading(true);
    setStatus("");
    try {
      const data = await visionguardApi.preserveEvidence({
        clip_id: clipExportJob.output_clip.id,
      });
      setEvidenceArchive(data);
      setStatus(
        data.status === "AVAILABLE"
          ? "Evidence archive verification succeeded."
          : "Evidence archive verification is still in progress.",
      );
    } catch {
      setStatus("Evidence preservation failed or was not permitted.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-primary">
            Vision OS Video
          </p>
          <h1 className="mt-2 text-2xl font-semibold text-slate-900">Recordings</h1>
          <p className="mt-1 max-w-3xl text-sm text-slate-500">
            Historical recording tools use synchronized segment metadata.
            Prepared playback, thumbnails, and clips are temporary private media
            assets.
          </p>
        </div>
        <button
          type="button"
          onClick={loadTimeline}
          disabled={!cameraId || loading}
          className="inline-flex items-center justify-center rounded-md bg-primary px-4 py-2 text-sm font-semibold text-white hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-60"
        >
          <RefreshCw className="mr-2 h-4 w-4" />
          Refresh
        </button>
      </div>

      <div className="grid gap-3 rounded-lg border border-border bg-white p-4 md:grid-cols-3">
        <label className="space-y-1 text-sm text-slate-600">
          <span>Camera</span>
          <select
            value={cameraId}
            onChange={(event) => setCameraId(event.target.value)}
            className="w-full rounded-md border border-border bg-slate-50 px-3 py-2 text-slate-900"
          >
            {recordingCameras.map((camera) => (
              <option key={camera.id} value={camera.id}>
                {camera.name}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-sm text-slate-600">
          <span>Start</span>
          <input
            type="datetime-local"
            step={1}
            value={fromTime}
            onChange={(event) => setFromTime(event.target.value)}
            className="w-full rounded-md border border-border bg-slate-50 px-3 py-2 text-slate-900"
          />
        </label>
        <label className="space-y-1 text-sm text-slate-600">
          <span>End</span>
          <input
            type="datetime-local"
            step={1}
            value={toTime}
            onChange={(event) => setToTime(event.target.value)}
            className="w-full rounded-md border border-border bg-slate-50 px-3 py-2 text-slate-900"
          />
        </label>
      </div>

      {!selectedCamera && (
        <div className="rounded-lg border border-border bg-white p-6 text-sm text-slate-500">
          No recording-capable camera metadata is available for this
          organization.
        </div>
      )}

      {timeline && (
        <div className="space-y-4 rounded-lg border border-border bg-white p-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-sm font-semibold text-slate-900">
                Coverage timeline
              </p>
              <p className="text-xs text-slate-500">
                {timeline.availability.toUpperCase()} from{" "}
                {formatTime(timeline.from_time)} to{" "}
                {formatTime(timeline.to_time)}
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                onClick={preparePlayback}
                className="button-secondary px-3 py-2 text-xs"
              >
                <Play className="mr-1 inline h-3.5 w-3.5" /> Prepare playback
              </button>
              <button
                onClick={requestThumbnails}
                className="button-secondary px-3 py-2 text-xs"
              >
                <ImageIcon className="mr-1 inline h-3.5 w-3.5" /> Thumbnails
              </button>
              {canExportClips && (
                <button
                  onClick={requestClipExport}
                  className="button-secondary px-3 py-2 text-xs"
                >
                  <Download className="mr-1 inline h-3.5 w-3.5" /> Export clip
                </button>
              )}
            </div>
          </div>
          <div className="flex h-10 overflow-hidden rounded-md border border-border bg-slate-50">
            {timeline.intervals.length === 0 && (
              <div className="flex flex-1 items-center justify-center text-xs text-slate-500">
                No available recording metadata
              </div>
            )}
            {timeline.intervals.map((interval) => (
              <div
                key={`${interval.started_at}-${interval.ended_at}`}
                className="min-w-12 flex-1 bg-emerald-500/70"
                title={`${interval.segment_count} segments`}
              />
            ))}
            {timeline.gaps.map((gap) => (
              <div
                key={`${gap.started_at}-${gap.ended_at}`}
                className="min-w-8 flex-1 bg-amber-500/70"
                title={gap.reason}
              />
            ))}
          </div>
          <div className="grid gap-2 text-xs text-slate-500 md:grid-cols-2">
            {timeline.intervals.map((interval) => (
              <div
                key={interval.started_at}
                className="rounded border border-border p-2"
              >
                Available {formatTime(interval.started_at)} -{" "}
                {formatTime(interval.ended_at)} | {interval.segment_count}{" "}
                segments
              </div>
            ))}
            {timeline.gaps.map((gap) => (
              <div
                key={gap.started_at}
                className="rounded border border-amber-500/30 bg-amber-500/10 p-2 text-amber-100"
              >
                Gap {formatTime(gap.started_at)} - {formatTime(gap.ended_at)} |{" "}
                {gap.reason}
              </div>
            ))}
          </div>
        </div>
      )}

      {job && (
        <div className="space-y-3 rounded-lg border border-border bg-white p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-semibold text-slate-900">
              Playback job: {job.status}
            </p>
            <button
              onClick={refreshPlayback}
              className="rounded-md border border-border px-3 py-1.5 text-xs text-slate-700"
            >
              Refresh job
            </button>
          </div>
          {job.access_url ? (
            <video
              src={job.access_url}
              controls
              className="aspect-video w-full rounded-md bg-black"
            />
          ) : (
            <div className="flex aspect-video items-center justify-center rounded-md bg-slate-50 text-sm text-slate-500">
              Waiting for Edge-prepared private playback media
            </div>
          )}
        </div>
      )}

      {clipExportJob && (
        <div className="space-y-3 rounded-lg border border-border bg-white p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-semibold text-slate-900">
              Clip export job: {clipExportJob.status}
            </p>
            <button
              onClick={refreshClipExport}
              className="rounded-md border border-border px-3 py-1.5 text-xs text-slate-700"
            >
              Refresh export
            </button>
          </div>
          {clipExportJob.output_clip?.access_url ? (
            <div className="space-y-3">
              <video
                src={clipExportJob.output_clip.access_url}
                controls
                className="aspect-video w-full rounded-md bg-black"
              />
              <div className="flex flex-wrap items-center gap-3 text-xs text-slate-500">
                <span>
                  Checksum{" "}
                  {clipExportJob.output_clip.checksum_sha256 ?? "pending"}
                </span>
                <span>Bytes {clipExportJob.output_clip.size_bytes ?? 0}</span>
              </div>
              <button
                onClick={preserveEvidence}
                disabled={loading}
                className="button-primary px-3 py-2 text-xs disabled:cursor-not-allowed disabled:opacity-60"
              >
                Preserve as evidence
              </button>
            </div>
          ) : (
            <div className="flex aspect-video items-center justify-center rounded-md bg-slate-50 text-sm text-slate-500">
              Waiting for Edge-prepared clip export media
            </div>
          )}
        </div>
      )}

      {evidenceArchive && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-50 p-4 text-sm text-emerald-100">
          Evidence archive {evidenceArchive.status} | checksum{" "}
          {evidenceArchive.checksum_sha256 ?? "pending"} | bytes{" "}
          {evidenceArchive.byte_size} | protection{" "}
          {evidenceArchive.protection_status}
        </div>
      )}

      {thumbnails.length > 0 && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {thumbnails.map((thumbnail) => (
            <div
              key={thumbnail.id}
              className="rounded-lg border border-border bg-white p-3"
            >
              {thumbnail.access_url ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={thumbnail.access_url}
                  alt="Recording thumbnail"
                  className="aspect-video w-full rounded object-cover"
                />
              ) : (
                <div className="flex aspect-video items-center justify-center rounded bg-slate-50 text-xs text-slate-500">
                  {thumbnail.status}
                </div>
              )}
              <p className="mt-2 text-xs text-slate-500">
                {formatTime(thumbnail.capture_timestamp)}
              </p>
            </div>
          ))}
        </div>
      )}

      {status && (
        <div className="rounded-lg border border-border bg-white p-3 text-sm text-slate-600">
          <CalendarClock className="mr-2 inline h-4 w-4 text-primary" />
          {status}
        </div>
      )}

      <div className="rounded-lg border border-border bg-white p-4 text-xs text-slate-500">
        <ShieldCheck className="mr-2 inline h-4 w-4 text-success" />
        RTSP credentials and continuous recordings remain on the Edge Agent.
        Search, public sharing, live walls, and permanent cloud recording are
        not enabled here.
        <Download className="ml-4 mr-2 inline h-4 w-4 text-slate-500" />
        Clip export and evidence actions require completed Edge-prepared media.
      </div>
    </section>
  );
}



