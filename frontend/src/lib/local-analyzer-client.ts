export type AnalyzerPoint = { x: number; y: number };

export type AnalyzerTrack = {
  track_id: string;
  class_name: string;
  confidence: number;
  box: { x1: number; y1: number; x2: number; y2: number };
};

export type AnalyzerTelemetry = {
  running: boolean;
  source: "upload" | "webcam" | "rtsp" | null;
  visible_people: number;
  visible_vehicles: number;
  visible_by_class: Record<string, number>;
  unique_visits: number;
  unique_visits_by_class: Record<string, number>;
  entries: number;
  entries_by_class: Record<string, number>;
  exits: number;
  exits_by_class: Record<string, number>;
  line: { start: AnalyzerPoint; end: AnalyzerPoint } | null;
  tracks: AnalyzerTrack[];
  model: {
    name: string;
    version: string;
    score_note: string;
  };
  provider: {
    configured_provider: string;
    active_provider: string;
    available: boolean;
    fallback_used: boolean;
    reason: string | null;
    model_name: string;
    model_version: string;
    supported_classes: string[];
    unsupported_classes: string[];
    device: string | null;
    runtime_label: string | null;
    model_precision: string | null;
    input_resolution: number[] | null;
  };
  tracker: {
    name: string;
    minimum_confirmed_hits: number;
    match_threshold: number;
    lost_track_timeout_seconds: number;
    class_lock_hits: number;
    maximum_track_age_frames: number;
    centroid_history_size: number;
  };
  frame_id: number | null;
  inference_duration_ms: number | null;
  average_inference_ms: number | null;
  p95_inference_ms: number | null;
  frame_age_ms: number | null;
  average_frame_age_ms: number | null;
  p95_frame_age_ms: number | null;
  source_fps: number | null;
  capture_fps: number | null;
  inference_fps: number | null;
  display_fps: number | null;
  frames_received: number;
  frames_processed: number;
  frames_dropped: number;
  capture_queue_depth: number;
  metadata_queue_depth: number;
  observed_at: number | null;
  last_error: string | null;
};

const ANALYZER_BASE_URL = "http://127.0.0.1:8766/v1/analyzer";
const LOCAL_HEADERS = { "X-VisionGuard-Local": "1" };

async function analyzerFetch(
  resource: string,
  init?: RequestInit,
): Promise<Response> {
  const response = await fetch(`${ANALYZER_BASE_URL}/${resource}`, {
    ...init,
    cache: "no-store",
    headers: {
      ...LOCAL_HEADERS,
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    let message = "The local analyzer request failed.";
    try {
      const payload = (await response.json()) as { error?: string };
      if (payload.error) message = payload.error;
    } catch {
      // Keep the bounded local error.
    }
    throw new Error(message);
  }
  return response;
}

async function telemetry(
  resource: string,
  init?: RequestInit,
): Promise<AnalyzerTelemetry> {
  return (await (
    await analyzerFetch(resource, init)
  ).json()) as AnalyzerTelemetry;
}

export const localAnalyzerClient = {
  async health(): Promise<{
    status: string;
    local_only: boolean;
    model: AnalyzerTelemetry["model"];
    provider: AnalyzerTelemetry["provider"];
    tracker: AnalyzerTelemetry["tracker"];
  }> {
    return (await (await analyzerFetch("health")).json()) as {
      status: string;
      local_only: boolean;
      model: AnalyzerTelemetry["model"];
      provider: AnalyzerTelemetry["provider"];
      tracker: AnalyzerTelemetry["tracker"];
    };
  },

  status: () => telemetry("status"),

  startBrowser: (source: "upload" | "webcam") =>
    telemetry("browser/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ source }),
    }),

  startRtsp: (input: { url: string; username: string; password: string }) =>
    telemetry("rtsp/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...input, transport: "tcp" }),
    }),

  processFrame: (frame: Blob) =>
    telemetry("frame", {
      method: "POST",
      headers: { "Content-Type": "image/jpeg" },
      body: frame,
    }),

  setLine: (start: AnalyzerPoint, end: AnalyzerPoint) =>
    telemetry("line", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ start, end }),
    }),

  stop: () => telemetry("stop", { method: "POST", body: "{}" }),

  reset: () => telemetry("reset", { method: "POST", body: "{}" }),

  async snapshot(): Promise<Blob> {
    return (await analyzerFetch("snapshot.jpg")).blob();
  },
};
