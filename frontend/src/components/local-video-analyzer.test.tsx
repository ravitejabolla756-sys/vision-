import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { LocalVideoAnalyzer } from "@/components/local-video-analyzer";
import { localAnalyzerClient } from "@/lib/local-analyzer-client";

vi.mock("@/lib/local-analyzer-client", () => ({
  localAnalyzerClient: {
    health: vi.fn(),
    status: vi.fn(),
    startBrowser: vi.fn(),
    startRtsp: vi.fn(),
    processFrame: vi.fn(),
    setLine: vi.fn(),
    stop: vi.fn(),
    reset: vi.fn(),
    snapshot: vi.fn(),
  },
}));

const telemetry = {
  running: true,
  source: "rtsp" as const,
  visible_people: 2,
  visible_vehicles: 3,
  visible_by_class: { person: 2, car: 3 },
  unique_visits: 5,
  unique_visits_by_class: { person: 2, car: 3 },
  entries_by_class: { person: 2, car: 2 },
  exits_by_class: { person: 1 },

  entries: 4,
  exits: 1,
  line: null,
  tracks: [],
  model: {
    name: "approved-local-model",
    version: "1.0.0",
    score_note: "Model-specific score.",
  },
  provider: {
    configured_provider: "openvino",
    active_provider: "openvino_gpu",
    available: true,
    fallback_used: false,
    reason: null,
    model_name: "approved-local-model",
    model_version: "1.0.0",
    supported_classes: ["person", "car"],
    unsupported_classes: ["van"],
    device: "GPU.0",
    runtime_label: "Intel OpenVINO GPU",
    model_precision: "FP16",
    input_resolution: [640, 640],
  },
  tracker: {
    name: "ByteTrack-compatible IOU tracker",
    minimum_confirmed_hits: 2,
    match_threshold: 0.8,
    lost_track_timeout_seconds: 2,
    class_lock_hits: 3,
    maximum_track_age_frames: 4,
    centroid_history_size: 32,
  },
  frame_id: 1,
  inference_duration_ms: 22,
  average_inference_ms: 22,
  p95_inference_ms: 22,
  frame_age_ms: 30,
  average_frame_age_ms: 30,
  p95_frame_age_ms: 30,
  source_fps: 25,
  capture_fps: 2,
  inference_fps: 2,
  display_fps: 2,
  frames_received: 1,
  frames_processed: 1,
  frames_dropped: 0,
  capture_queue_depth: 0,
  metadata_queue_depth: 0,
  observed_at: 1,
  last_error: null,
};

describe("LocalVideoAnalyzer", () => {
  beforeEach(() => {
    vi.mocked(localAnalyzerClient.health).mockResolvedValue({
      status: "ok",
      local_only: true,
      model: telemetry.model,
      provider: telemetry.provider,
      tracker: telemetry.tracker,
    });
    vi.mocked(localAnalyzerClient.status).mockResolvedValue(telemetry);
    vi.mocked(localAnalyzerClient.startBrowser).mockResolvedValue({
      ...telemetry,
      source: "upload",
    });
    vi.mocked(localAnalyzerClient.startRtsp).mockResolvedValue(telemetry);
    vi.mocked(localAnalyzerClient.processFrame).mockResolvedValue(telemetry);
    vi.mocked(localAnalyzerClient.setLine).mockImplementation((start, end) =>
      Promise.resolve({ ...telemetry, line: { start, end } }),
    );
    vi.mocked(localAnalyzerClient.stop).mockResolvedValue({
      ...telemetry,
      running: false,
      source: null,
    });
    vi.mocked(localAnalyzerClient.reset).mockResolvedValue({
      ...telemetry,
      running: false,
      source: null,
      visible_people: 0,
      visible_vehicles: 0,
      entries: 0,
      exits: 0,
      line: null,
    });
    vi.mocked(localAnalyzerClient.snapshot).mockRejectedValue(
      new Error("not ready"),
    );
  });

  it("offers three local sources and no pilot or approved-asset dependency", async () => {
    render(<LocalVideoAnalyzer />);

    expect(
      await screen.findByText("Intel OpenVINO GPU connected"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Upload Video" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Laptop Webcam" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "RTSP URL" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Stop" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reset" })).toBeInTheDocument();
    expect(screen.queryByText(/approved asset/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/pilot workspace/i)).not.toBeInTheDocument();
  });

  it("sends RTSP credentials only to the local analyzer client and clears the password", async () => {
    render(<LocalVideoAnalyzer />);
    await screen.findByText("Intel OpenVINO GPU connected");
    fireEvent.click(screen.getByRole("button", { name: "RTSP URL" }));
    fireEvent.change(screen.getByLabelText("RTSP URL"), {
      target: { value: "rtsp://camera.local/live" },
    });
    fireEvent.change(screen.getByLabelText("Username"), {
      target: { value: "operator" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "private-password" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Start" }));

    await waitFor(() =>
      expect(localAnalyzerClient.startRtsp).toHaveBeenCalledWith({
        url: "rtsp://camera.local/live",
        username: "operator",
        password: "private-password",
      }),
    );
    await waitFor(() =>
      expect(screen.getByLabelText("Password")).toHaveValue(""),
    );
  });

  it("activates exactly one normalized two-click counting line", async () => {
    render(<LocalVideoAnalyzer />);
    await screen.findByText("Intel OpenVINO GPU connected");
    const overlay = screen.getByLabelText("Local analyzer overlay");
    vi.spyOn(overlay, "getBoundingClientRect").mockReturnValue({
      left: 0,
      top: 0,
      width: 1000,
      height: 1000,
      right: 1000,
      bottom: 1000,
      x: 0,
      y: 0,
      toJSON: () => ({}),
    });

    fireEvent.click(overlay, { clientX: 100, clientY: 500 });
    fireEvent.click(overlay, { clientX: 900, clientY: 500 });

    await waitFor(() =>
      expect(localAnalyzerClient.setLine).toHaveBeenCalledWith(
        { x: 0.1, y: 0.5 },
        { x: 0.9, y: 0.5 },
      ),
    );
    expect(localAnalyzerClient.setLine).toHaveBeenCalledTimes(1);
  });
});
