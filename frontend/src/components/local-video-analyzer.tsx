"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import {
  LocalAnalyzerStage,
  type AnalyzerSourceMode,
} from "@/components/local-analyzer-stage";
import {
  localAnalyzerClient,
  type AnalyzerPoint,
  type AnalyzerTelemetry,
} from "@/lib/local-analyzer-client";

const BROWSER_FRAME_SAMPLE_INTERVAL_MS = 125;
const RTSP_STATUS_POLL_INTERVAL_MS = 250;

export function LocalVideoAnalyzer() {
  const [mode, setMode] = useState<AnalyzerSourceMode>("upload");
  const [fileName, setFileName] = useState("");
  const [fileUrl, setFileUrl] = useState<string | null>(null);
  const [rtspUrl, setRtspUrl] = useState("");
  const [rtspUsername, setRtspUsername] = useState("");
  const [rtspPassword, setRtspPassword] = useState("");
  const [running, setRunning] = useState(false);
  const [ready, setReady] = useState(false);
  const [runtimeLabel, setRuntimeLabel] = useState("Unavailable");
  const [telemetry, setTelemetry] = useState<AnalyzerTelemetry | null>(null);
  const [snapshotUrl, setSnapshotUrl] = useState<string | null>(null);
  const [lineStart, setLineStart] = useState<AnalyzerPoint | null>(null);
  const [lineEnd, setLineEnd] = useState<AnalyzerPoint | null>(null);
  const [message, setMessage] = useState(
    "Start the localhost analyzer, then choose a local video source.",
  );
  const [error, setError] = useState<string | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const fileUrlRef = useRef<string | null>(null);
  const snapshotUrlRef = useRef<string | null>(null);
  const frameInFlight = useRef(false);

  useEffect(() => {
    void localAnalyzerClient
      .health()
      .then((health) => {
        setReady(health.local_only && health.provider.available);
        setRuntimeLabel(health.provider.runtime_label ?? "Unavailable");
        setMessage(
          `Local analyzer ready · ${health.model.name} ${health.model.version}`,
        );
      })
      .catch(() => {
        setReady(false);
        setRuntimeLabel("Unavailable");
        setMessage(
          "Run `uv run --directory edge-agent visionguard-edge local-analyzer`.",
        );
      });
  }, []);

  const stopBrowserMedia = useCallback(() => {
    mediaStreamRef.current?.getTracks().forEach((track) => track.stop());
    mediaStreamRef.current = null;
    if (videoRef.current) {
      videoRef.current.pause();
      videoRef.current.srcObject = null;
    }
  }, []);

  const stop = useCallback(async () => {
    setRunning(false);
    frameInFlight.current = false;
    stopBrowserMedia();
    try {
      const status = await localAnalyzerClient.stop();
      setTelemetry(status);
      setMessage("Analysis stopped. Counts remain until Reset.");
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "Could not stop analysis.",
      );
    }
  }, [stopBrowserMedia]);

  useEffect(
    () => () => {
      mediaStreamRef.current?.getTracks().forEach((track) => track.stop());
      if (fileUrlRef.current) URL.revokeObjectURL(fileUrlRef.current);
      if (snapshotUrlRef.current) URL.revokeObjectURL(snapshotUrlRef.current);
      void localAnalyzerClient.stop().catch(() => undefined);
    },
    [],
  );

  const sampleFrame = useCallback(async () => {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (
      !video ||
      !canvas ||
      frameInFlight.current ||
      video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA ||
      video.videoWidth < 1 ||
      video.videoHeight < 1
    )
      return;
    frameInFlight.current = true;
    try {
      const scale = Math.min(
        1,
        1280 / video.videoWidth,
        720 / video.videoHeight,
      );
      canvas.width = Math.max(1, Math.round(video.videoWidth * scale));
      canvas.height = Math.max(1, Math.round(video.videoHeight * scale));
      const context = canvas.getContext("2d", { alpha: false });
      if (!context) throw new Error("Browser canvas is unavailable.");
      context.drawImage(video, 0, 0, canvas.width, canvas.height);
      const blob = await new Promise<Blob>((resolve, reject) =>
        canvas.toBlob(
          (value) =>
            value ? resolve(value) : reject(new Error("Frame capture failed.")),
          "image/jpeg",
          0.82,
        ),
      );
      setTelemetry(await localAnalyzerClient.processFrame(blob));
      setError(null);
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "Frame analysis failed.",
      );
    } finally {
      frameInFlight.current = false;
    }
  }, []);

  useEffect(() => {
    if (!running || mode === "rtsp") return;
    void sampleFrame();
    const timer = window.setInterval(
      () => void sampleFrame(),
      BROWSER_FRAME_SAMPLE_INTERVAL_MS,
    );
    return () => window.clearInterval(timer);
  }, [mode, running, sampleFrame]);

  useEffect(() => {
    if (!running || mode !== "rtsp") return;
    let cancelled = false;
    const poll = async () => {
      try {
        const status = await localAnalyzerClient.status();
        if (cancelled) return;
        setTelemetry(status);
        if (!status.running) {
          setRunning(false);
          if (status.last_error)
            setError(`RTSP processing stopped: ${status.last_error}.`);
          return;
        }
        try {
          const blob = await localAnalyzerClient.snapshot();
          if (cancelled) return;
          const nextUrl = URL.createObjectURL(blob);
          if (snapshotUrlRef.current)
            URL.revokeObjectURL(snapshotUrlRef.current);
          snapshotUrlRef.current = nextUrl;
          setSnapshotUrl(nextUrl);
        } catch {
          // The first decoded RTSP frame may not be ready yet.
        }
      } catch (caught) {
        if (!cancelled)
          setError(
            caught instanceof Error ? caught.message : "RTSP polling failed.",
          );
      }
    };
    void poll();
    const timer = window.setInterval(
      () => void poll(),
      RTSP_STATUS_POLL_INTERVAL_MS,
    );
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [mode, running]);

  const start = async () => {
    setError(null);
    if (!ready) {
      setError("The localhost analyzer is not running.");
      return;
    }
    try {
      if (mode === "upload") {
        if (!fileUrl || !videoRef.current)
          throw new Error("Choose a local video first.");
        const status = await localAnalyzerClient.startBrowser("upload");
        setTelemetry(status);
        await videoRef.current.play();
      } else if (mode === "webcam") {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: true,
          audio: false,
        });
        mediaStreamRef.current = stream;
        if (!videoRef.current)
          throw new Error("Webcam preview is unavailable.");
        videoRef.current.srcObject = stream;
        const status = await localAnalyzerClient.startBrowser("webcam");
        setTelemetry(status);
        await videoRef.current.play();
      } else {
        if (!rtspUrl.trim()) throw new Error("Enter an RTSP URL.");
        const status = await localAnalyzerClient.startRtsp({
          url: rtspUrl.trim(),
          username: rtspUsername,
          password: rtspPassword,
        });
        setRtspPassword("");
        setTelemetry(status);
      }
      setRunning(true);
      setMessage("Analyzing locally. Draw one line with two clicks.");
    } catch (caught) {
      stopBrowserMedia();
      setError(
        caught instanceof Error ? caught.message : "Analysis could not start.",
      );
    }
  };

  const reset = async () => {
    setRunning(false);
    stopBrowserMedia();
    frameInFlight.current = false;
    try {
      setTelemetry(await localAnalyzerClient.reset());
      setLineStart(null);
      setLineEnd(null);
      setRtspUrl("");
      setRtspUsername("");
      setRtspPassword("");
      setFileName("");
      setFileUrl(null);
      if (fileUrlRef.current) {
        URL.revokeObjectURL(fileUrlRef.current);
        fileUrlRef.current = null;
      }
      if (snapshotUrlRef.current) {
        URL.revokeObjectURL(snapshotUrlRef.current);
        snapshotUrlRef.current = null;
      }
      setSnapshotUrl(null);
      setMessage("Analyzer reset. Select a source to start again.");
      setError(null);
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "Reset was unsuccessful.",
      );
    }
  };

  const chooseFile = (file: File | undefined) => {
    if (!file) return;
    if (!file.type.startsWith("video/")) {
      setError("Choose a supported video file.");
      return;
    }
    if (fileUrlRef.current) URL.revokeObjectURL(fileUrlRef.current);
    const next = URL.createObjectURL(file);
    fileUrlRef.current = next;
    setFileUrl(next);
    setFileName(file.name);
    setError(null);
  };

  const drawLine = async (event: React.MouseEvent<SVGSVGElement>) => {
    const bounds = event.currentTarget.getBoundingClientRect();
    const point = {
      x: Math.max(0, Math.min(1, (event.clientX - bounds.left) / bounds.width)),
      y: Math.max(0, Math.min(1, (event.clientY - bounds.top) / bounds.height)),
    };
    if (!lineStart || lineEnd) {
      setLineStart(point);
      setLineEnd(null);
      setMessage("Click the other end of the counting line.");
      return;
    }
    try {
      setTelemetry(await localAnalyzerClient.setLine(lineStart, point));
      setLineEnd(point);
      setMessage(
        "Counting line active. Entry is the left-to-right side of the drawn direction.",
      );
      setError(null);
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "Counting line was rejected.",
      );
    }
  };

  return (
    <main className="space-y-6">
      <section className="rounded-xl border border-cyan-200 bg-slate-950 p-6 text-white shadow-lg">
        <p className="text-xs font-bold uppercase tracking-[0.22em] text-cyan-300">
          Vision OS · Local analyzer
        </p>
        <h1 className="mt-3 text-3xl font-semibold">
          Detect, track, and count from your own video
        </h1>
        <p className="mt-2 max-w-3xl text-sm text-slate-300">
          Frames go directly from this browser to the analyzer on 127.0.0.1.
          Videos, webcam frames, RTSP URLs, and credentials are not sent to
          Vision OS cloud APIs.
        </p>
        <p
          className={`mt-4 text-sm font-medium ${ready ? "text-emerald-300" : "text-amber-300"}`}
        >
          {ready ? `${runtimeLabel} connected` : "Local analyzer offline"}
        </p>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="grid gap-3 sm:grid-cols-3">
          {(["upload", "webcam", "rtsp"] as const).map((source) => (
            <button
              aria-pressed={mode === source}
              className={`rounded-lg border px-4 py-3 text-sm font-semibold ${
                mode === source
                  ? "border-cyan-500 bg-cyan-50 text-cyan-900"
                  : "border-slate-200 text-steel"
              }`}
              disabled={running}
              key={source}
              onClick={() => setMode(source)}
              type="button"
            >
              {source === "upload"
                ? "Upload Video"
                : source === "webcam"
                  ? "Laptop Webcam"
                  : "RTSP URL"}
            </button>
          ))}
        </div>

        <div className="mt-4">
          {mode === "upload" ? (
            <label className="grid gap-2 text-sm font-medium text-ink">
              Upload Video
              <input
                accept="video/*"
                className="input"
                disabled={running}
                onChange={(event) => chooseFile(event.target.files?.[0])}
                type="file"
              />
              <span className="text-xs font-normal text-steel">
                {fileName || "The selected file remains in this browser."}
              </span>
            </label>
          ) : null}
          {mode === "webcam" ? (
            <p className="rounded-lg bg-slate-50 p-4 text-sm text-steel">
              Browser permission is requested only after Start. Audio is never
              requested.
            </p>
          ) : null}
          {mode === "rtsp" ? (
            <div className="grid gap-3 md:grid-cols-3">
              <label className="grid gap-1 text-sm font-medium text-ink">
                RTSP URL
                <input
                  className="input"
                  disabled={running}
                  onChange={(event) => setRtspUrl(event.target.value)}
                  placeholder="rtsp://camera-host/path"
                  value={rtspUrl}
                />
              </label>
              <label className="grid gap-1 text-sm font-medium text-ink">
                Username
                <input
                  autoComplete="off"
                  className="input"
                  disabled={running}
                  onChange={(event) => setRtspUsername(event.target.value)}
                  value={rtspUsername}
                />
              </label>
              <label className="grid gap-1 text-sm font-medium text-ink">
                Password
                <input
                  autoComplete="new-password"
                  className="input"
                  disabled={running}
                  onChange={(event) => setRtspPassword(event.target.value)}
                  type="password"
                  value={rtspPassword}
                />
              </label>
            </div>
          ) : null}
        </div>

        <div className="mt-5 flex flex-wrap gap-2">
          <button
            className="button-primary"
            disabled={running || !ready}
            onClick={() => void start()}
            type="button"
          >
            Start
          </button>
          <button
            className="button-secondary"
            disabled={!running}
            onClick={() => void stop()}
            type="button"
          >
            Stop
          </button>
          <button
            className="button-secondary border-red-300 text-red-700"
            onClick={() => void reset()}
            type="button"
          >
            Reset
          </button>
        </div>
      </section>

      <LocalAnalyzerStage
        canvasRef={canvasRef}
        fileUrl={fileUrl}
        lineEnd={lineEnd}
        lineStart={lineStart}
        mode={mode}
        onOverlayClick={(event) => void drawLine(event)}
        onVideoEnded={() => void stop()}
        snapshotUrl={snapshotUrl}
        telemetry={telemetry}
        videoRef={videoRef}
      />

      <section className="rounded-lg border border-slate-200 bg-white p-4 text-sm text-steel">
        <p>{message}</p>
        {telemetry?.model ? (
          <p className="mt-2">
            Model: {telemetry.model.name} {telemetry.model.version}
            {telemetry.inference_duration_ms === null
              ? ""
              : ` · ${telemetry.inference_duration_ms.toFixed(1)} ms`}
          </p>
        ) : null}
        <p className="mt-2 text-xs">
          Detector confidence is a model-generated score, not a calibrated
          probability. Verify counts against annotated footage.
        </p>
      </section>

      {error ? (
        <p
          className="rounded-lg bg-red-50 p-4 text-sm text-red-800"
          role="alert"
        >
          {error}
        </p>
      ) : null}
    </main>
  );
}
