import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { ZoneEditor } from "@/components/zone-editor";
import type { SessionUser } from "@/types/auth";
import * as visionApi from "@/lib/visionguard-api";

vi.mock("@/lib/visionguard-api", () => ({
  loadDashboardData: vi.fn(),
  visionguardApi: {
    createZone: vi.fn(),
    updateZone: vi.fn(),
    deleteZone: vi.fn(),
  },
}));

const mockSession: SessionUser = {
  id: "user-1",
  organization_id: "org-1",
  email: "admin@school.edu",
  first_name: "Admin",
  last_name: "User",
  role: "admin",
  status: "active",
  organization: { id: "org-1", name: "Test Org", slug: "test-org" },
};

describe("ZoneEditor", () => {
  beforeEach(() => {
    vi.resetAllMocks();
  });

  it("renders zone editor canvas and handles empty zones state", async () => {
    vi.mocked(visionApi.loadDashboardData).mockResolvedValueOnce({
      organization: null,
      staff: [],
      invitations: [],
      edgeDevices: [],
      pairingCodes: [],
      cameras: [
        {
          id: "cam-101",
          organization_id: "org-1",
          edge_device_id: "edge-1",
          site_id: null,
          name: "Main Entrance",
          location_name: "Building A",
          manufacturer: "Axis",
          model: "P3245",
          serial_fingerprint: null,
          enabled: true,
          status: "online",
          last_health_report_at: null,
          last_error_code: null,
          last_error_summary: null,
          latest_observed_fps: 30,
          latest_latency_ms: 12,
          latest_packet_loss_percent: 0,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
          deactivated_at: null,
        },
      ],
      zonesByCamera: { "cam-101": [] },
      healthByCamera: {},
      events: [],
      alertRules: [],
      notifications: [],
      unreadCount: 0,
      metricsCurrent: null,
      metricsSummary: null,
      metricsTimeseries: null,
      metricsBreakdown: null,
    });

    render(<ZoneEditor cameraId="cam-101" session={mockSession} />);

    expect(
      await screen.findByText(/Zone Management & Canvas Editor/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/No zones created for this camera yet/i),
    ).toBeInTheDocument();
  });
});
