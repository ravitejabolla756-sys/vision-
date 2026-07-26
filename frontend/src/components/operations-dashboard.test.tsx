import { render, screen, waitFor } from "@testing-library/react";

import { OperationsDashboard } from "@/components/operations-dashboard";
import { loadDashboardData } from "@/lib/visionguard-api";

vi.mock("@/lib/realtime-client", () => ({
  RealtimeClient: class {
    connect() {}
    close() {}
  },
}));

vi.mock("@/lib/visionguard-api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/visionguard-api")>(
    "@/lib/visionguard-api",
  );
  return {
    ...actual,
    loadDashboardData: vi.fn(),
  };
});

const session = {
  email: "owner@example.com",
  first_name: "Pilot",
  id: "user-1",
  last_name: "Owner",
  organization: { id: "org-1", name: "Pilot School", slug: "pilot" },
  organization_id: "org-1",
  role: "owner" as const,
  status: "active",
};

describe("OperationsDashboard", () => {
  beforeEach(() => {
    vi.mocked(loadDashboardData).mockResolvedValue({
      alertRules: [],
      cameras: [
        {
          created_at: "2026-07-20T00:00:00Z",
          deactivated_at: null,
          edge_device_id: "edge-1",
          site_id: null,
          enabled: true,
          id: "camera-1",
          last_error_code: null,
          last_error_summary: null,
          last_health_report_at: "2026-07-20T00:00:00Z",
          latest_latency_ms: null,
          latest_observed_fps: null,
          latest_packet_loss_percent: null,
          location_name: "Main Gate",
          manufacturer: null,
          model: null,
          name: "Gate Camera",
          organization_id: "org-1",
          serial_fingerprint: null,
          status: "online",
          updated_at: "2026-07-20T00:00:00Z",
        },
      ],
      edgeDevices: [
        {
          agent_version: "0.1.0",
          created_at: "2026-07-20T00:00:00Z",
          credential_version: 1,
          device_identifier: "edge-identifier",
          display_name: "Hallway Edge",
          health_status: "healthy",
          hostname: "edge-host",
          id: "edge-1",
          last_heartbeat_at: "2026-07-20T00:00:00Z",
          last_ip_address: null,
          paired_at: "2026-07-20T00:00:00Z",
          pairing_status: "paired",
          platform: "linux",
          queue_depth: 0,
          revoked_at: null,
          status: "online",
          updated_at: "2026-07-20T00:00:00Z",
          uptime_seconds: 100,
        },
      ],
      events: [],
      invitations: [],
      metricsBreakdown: null,
      metricsCurrent: {
        local_date: "2026-07-20",
        sources: [],
        stale_after_seconds: 180,
        timezone: "Asia/Kolkata",
      },
      metricsSummary: {
        bucket_count: 1,
        from_timestamp: "2026-07-19T00:00:00Z",
        occupancy_average: 7,
        occupancy_latest: 7,
        occupancy_peak: 8,
        sample_count: 12,
        timezone: "Asia/Kolkata",
        to_timestamp: "2026-07-20T00:00:00Z",
        total_entries: 3,
        total_exits: 1,
      },
      metricsTimeseries: null,
      notifications: [],
      organization: null,
      pairingCodes: [],
      staff: [],
      unreadCount: 0,
      zonesByCamera: { "camera-1": [] },
      healthByCamera: { "camera-1": [] },
    });
  });

  it("renders real backend sections without fake incident labels", async () => {
    render(<OperationsDashboard initialView="cameras" session={session} />);

    await waitFor(() =>
      expect(screen.getByText("Gate Camera")).toBeInTheDocument(),
    );
    expect(
      screen.getByText(/RTSP URLs and camera credentials are never requested/i),
    ).toBeInTheDocument();
    expect(
      screen.queryByText(/fire|smoke|weapon|face recognition/i),
    ).not.toBeInTheDocument();
  });
});
