import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { RecordingsWorkspace } from "@/components/recordings-workspace";
import { visionguardApi } from "@/lib/visionguard-api";
import type { Camera } from "@/types/domain";

vi.mock("@/lib/visionguard-api", () => ({
  visionguardApi: {
    timelineAvailability: vi.fn(),
    createPlaybackJob: vi.fn(),
    playbackJob: vi.fn(),
    createClipExportJob: vi.fn(),
    clipExportJob: vi.fn(),
    createRecordingThumbnails: vi.fn(),
    preserveEvidence: vi.fn(),
  },
}));

const camera: Camera = {
  id: "camera-1",
  organization_id: "organization-1",
  edge_device_id: "edge-1",
  site_id: "site-1",
  name: "North gate",
  location_name: "North gate",
  manufacturer: null,
  model: null,
  serial_fingerprint: null,
  enabled: true,
  status: "online",
  last_health_report_at: null,
  last_error_code: null,
  last_error_summary: null,
  latest_observed_fps: null,
  latest_latency_ms: null,
  latest_packet_loss_percent: null,
  created_at: "2026-07-30T00:00:00Z",
  updated_at: "2026-07-30T00:00:00Z",
  deactivated_at: null,
};

const operatorPermissions = {
  role: "operator" as const,
  can_view_live: true,
  can_view_recordings: true,
  can_export_clips: true,
  can_share_clips: false,
  can_search: false,
  can_manage_monitoring_agents: false,
  can_manage_incidents: false,
  can_view_runtime_telemetry: false,
};

const viewerPermissions = {
  ...operatorPermissions,
  role: "viewer" as const,
  can_export_clips: false,
};

describe("RecordingsWorkspace", () => {
  afterEach(() => {
    vi.clearAllMocks();
  });

  it("renders timeline gaps, playback, clip export, evidence, and thumbnails from real API state", async () => {
    vi.mocked(visionguardApi.timelineAvailability).mockResolvedValue({
      organization_id: "organization-1",
      site_id: "site-1",
      edge_device_id: "edge-1",
      camera_id: "camera-1",
      from_time: "2026-07-30T06:00:00Z",
      to_time: "2026-07-30T06:10:00Z",
      availability: "partial",
      intervals: [
        {
          started_at: "2026-07-30T06:00:00Z",
          ended_at: "2026-07-30T06:05:00Z",
          segment_count: 2,
          byte_size: 4096,
          retention_expires_at: null,
        },
      ],
      gaps: [
        {
          started_at: "2026-07-30T06:05:00Z",
          ended_at: "2026-07-30T06:10:00Z",
          reason: "edge_offline",
        },
      ],
      generated_at: "2026-07-30T06:10:01Z",
      permissions: operatorPermissions,
      failure: null,
    });
    vi.mocked(visionguardApi.createPlaybackJob).mockResolvedValue({
      id: "job-1",
      camera_id: "camera-1",
      started_at: "2026-07-30T06:00:00Z",
      ended_at: "2026-07-30T06:05:00Z",
      status: "READY",
      package_format: "mp4",
      playback_expires_at: "2026-07-30T06:20:00Z",
      failure_code: null,
      ready_at: "2026-07-30T06:01:00Z",
      access_url: "https://storage.example.invalid/private/playback.mp4",
      access_expires_at: "2026-07-30T06:16:00Z",
    });
    vi.mocked(visionguardApi.createClipExportJob).mockResolvedValue({
      id: "export-job-1",
      organization_id: "organization-1",
      site_id: "site-1",
      edge_device_id: "edge-1",
      camera_id: "camera-1",
      requested_by_user_id: "user-1",
      idempotency_key: "export-camera-1-1",
      title: null,
      started_at: "2026-07-30T06:00:00Z",
      ended_at: "2026-07-30T06:05:00Z",
      status: "completed",
      output_clip_id: "clip-1",
      output_clip: {
        id: "clip-1",
        organization_id: "organization-1",
        camera_id: "camera-1",
        event_id: null,
        requested_by_user_id: "user-1",
        title: null,
        started_at: "2026-07-30T06:00:00Z",
        ended_at: "2026-07-30T06:05:00Z",
        status: "ready",
        content_type: "video/mp4",
        size_bytes: 2048,
        checksum_sha256:
          "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        retention_expires_at: "2026-08-01T06:00:00Z",
        revoked_at: null,
        access_url: "https://storage.example.invalid/private/export.mp4",
        access_expires_at: "2026-07-30T06:16:00Z",
        created_at: "2026-07-30T06:01:00Z",
        updated_at: "2026-07-30T06:02:00Z",
      },
      failure_code: null,
      processing_started_at: "2026-07-30T06:00:10Z",
      completed_at: "2026-07-30T06:01:00Z",
      failed_at: null,
      cancelled_at: null,
      expires_at: "2026-08-06T06:00:00Z",
      created_at: "2026-07-30T06:00:00Z",
      updated_at: "2026-07-30T06:01:00Z",
    });
    vi.mocked(visionguardApi.createRecordingThumbnails).mockResolvedValue([
      {
        id: "thumbnail-1",
        camera_id: "camera-1",
        capture_timestamp: "2026-07-30T06:00:30Z",
        status: "READY",
        width: 320,
        height: 180,
        access_url: "https://storage.example.invalid/private/thumb.jpg",
        access_expires_at: "2026-07-30T06:16:00Z",
        failure_code: null,
      },
    ]);
    vi.mocked(visionguardApi.preserveEvidence).mockResolvedValue({
      id: "evidence-1",
      camera_id: "camera-1",
      clip_id: "clip-1",
      status: "AVAILABLE",
      checksum_sha256:
        "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      byte_size: 2048,
      media_format: "mp4",
      protection_status: "evidence_linked",
    });

    render(<RecordingsWorkspace cameras={[camera]} />);

    fireEvent.click(screen.getByRole("button", { name: "Refresh" }));

    expect(await screen.findByText(/Coverage timeline/i)).toBeInTheDocument();
    expect(screen.getByText(/PARTIAL from/i)).toBeInTheDocument();
    expect(screen.getByText(/edge_offline/i)).toBeInTheDocument();
    expect(visionguardApi.timelineAvailability).toHaveBeenCalledWith(
      "camera-1",
      expect.objectContaining({
        from_time: expect.any(String),
        to_time: expect.any(String),
      }),
    );

    fireEvent.click(screen.getByRole("button", { name: /Prepare playback/i }));
    expect(await screen.findByText("Playback is ready.")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText(/Playback job: READY/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Export clip/i }));
    expect(await screen.findByText("Clip export is ready.")).toBeInTheDocument();
    expect(screen.getByText(/Clip export job: completed/i)).toBeInTheDocument();
    expect(screen.getByText(/Checksum a{64}/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Preserve as evidence/i }));
    expect(
      await screen.findByText(/Evidence archive AVAILABLE/i),
    ).toBeInTheDocument();
    expect(visionguardApi.preserveEvidence).toHaveBeenCalledWith({
      clip_id: "clip-1",
    });

    fireEvent.click(screen.getByRole("button", { name: /Thumbnails/i }));
    expect(await screen.findByAltText("Recording thumbnail")).toHaveAttribute(
      "src",
      "https://storage.example.invalid/private/thumb.jpg",
    );
  });

  it("hides clip export controls for a viewer timeline", async () => {
    vi.mocked(visionguardApi.timelineAvailability).mockResolvedValue({
      organization_id: "organization-1",
      site_id: "site-1",
      edge_device_id: "edge-1",
      camera_id: "camera-1",
      from_time: "2026-07-30T06:00:00Z",
      to_time: "2026-07-30T06:10:00Z",
      availability: "complete",
      intervals: [
        {
          started_at: "2026-07-30T06:00:00Z",
          ended_at: "2026-07-30T06:10:00Z",
          segment_count: 4,
          byte_size: 8192,
          retention_expires_at: null,
        },
      ],
      gaps: [],
      generated_at: "2026-07-30T06:10:01Z",
      permissions: viewerPermissions,
      failure: null,
    });

    render(<RecordingsWorkspace cameras={[camera]} />);

    fireEvent.click(screen.getByRole("button", { name: "Refresh" }));

    expect(await screen.findByText(/Coverage timeline/i)).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /Export clip/i }),
    ).not.toBeInTheDocument();
  });
});
