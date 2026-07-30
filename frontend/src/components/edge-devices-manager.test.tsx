import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { EdgeDevicesManager } from "@/components/edge-devices-manager";
import type { SessionUser } from "@/types/auth";
import * as visionApi from "@/lib/visionguard-api";

vi.mock("@/lib/visionguard-api", () => ({
  loadDashboardData: vi.fn(),
  visionguardApi: {
    createPairingCode: vi.fn(),
    revokePairingCode: vi.fn(),
    updateEdgeDevice: vi.fn(),
    revokeEdgeDevice: vi.fn(),
    rotateEdgeCredential: vi.fn(),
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

describe("EdgeDevicesManager", () => {
  beforeEach(() => {
    vi.resetAllMocks();
  });

  it("renders paired edge devices telemetry and summary cards from backend", async () => {
    vi.mocked(visionApi.loadDashboardData).mockResolvedValueOnce({
      organization: null,
      staff: [],
      invitations: [],
      edgeDevices: [
        {
          id: "device-1",
          display_name: "Front Gate Edge Box",
          device_identifier: "edge-001",
          pairing_status: "paired",
          status: "online",
          credential_version: 1,
          agent_version: "v1.2.0",
          platform: "Linux x86_64",
          hostname: "edge-box-1",
          last_heartbeat_at: new Date().toISOString(),
          last_ip_address: "192.168.1.50",
          uptime_seconds: 86400,
          queue_depth: 0,
          health_status: "healthy",
          paired_at: new Date().toISOString(),
          revoked_at: null,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        },
      ],
      pairingCodes: [],
      cameras: [],
      zonesByCamera: {},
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

    render(<EdgeDevicesManager session={mockSession} />);

    expect(await screen.findByText("Front Gate Edge Box")).toBeInTheDocument();
    expect(screen.getByText("Total Devices")).toBeInTheDocument();
  });

  it("handles empty edge devices state gracefully", async () => {
    vi.mocked(visionApi.loadDashboardData).mockResolvedValueOnce({
      organization: null,
      staff: [],
      invitations: [],
      edgeDevices: [],
      pairingCodes: [],
      cameras: [],
      zonesByCamera: {},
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

    render(<EdgeDevicesManager session={mockSession} />);

    expect(
      await screen.findByText(/No edge devices paired yet/i),
    ).toBeInTheDocument();
  });
});
