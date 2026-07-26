import { render, screen, waitFor } from "@testing-library/react";

import { DemoLab } from "@/components/demo-lab";
import { PilotDashboard } from "@/components/pilot-dashboard";
import { pilotApi } from "@/lib/pilot-api";
import type { SafetyEvent } from "@/types/domain";
import type {
  DemoDashboard,
  PilotDashboard as PilotDashboardData,
  PilotWorkspace,
} from "@/types/pilot";

vi.mock("@/lib/pilot-api", () => ({
  pilotApi: {
    dashboard: vi.fn(),
    recordActivity: vi.fn(),
    workspace: vi.fn(),
    demoDashboard: vi.fn(),
    createDemoSession: vi.fn(),
    completeDemoSession: vi.fn(),
    resetDemoSession: vi.fn(),
  },
}));

vi.mock("@/lib/visionguard-api", () => ({
  visionguardApi: {
    acknowledgeEvent: vi.fn(),
    recordEventFeedback: vi.fn(),
    resolveEvent: vi.fn(),
    generateCopilotSummary: vi.fn(),
  },
}));

const workspace: PilotWorkspace = {
  id: "pilot-1",
  organization_id: "org-1",
  name: "Customer campus pilot",
  status: "active",
  conversion_state: "evaluating",
  site_id: "site-1",
  site_name: "Main campus",
  edge_device_id: "edge-1",
  edge_device_name: "Campus Edge",
  camera_ids: ["camera-1", "camera-2"],
  cameras: [
    { id: "camera-1", name: "Gate", status: "online", enabled: true },
    { id: "camera-2", name: "Corridor", status: "online", enabled: true },
  ],
  responsible_operator_ids: ["user-1"],
  responsible_operators: [
    {
      id: "user-1",
      display_name: "Pilot Operator",
      role: "operator",
      status: "active",
    },
  ],
  enabled_detection_packs: ["person_counting", "vehicle_counting"],
  retention_policy: { snapshot_days: 30, clip_days: 14, metadata_days: 90 },
  notification_policy: {
    channels: ["in_app"],
    critical_events_immediate: true,
    response_target_minutes: 15,
  },
  hardware_profile: {
    profile: "cpu",
    cpu: "Recorded pilot CPU",
    accelerator: null,
    ram_gb: 16,
    operating_system: "Linux",
  },
  known_limitations: ["Night performance not yet evaluated"],
  start_date: "2026-07-20",
  end_date: "2026-08-20",
  created_at: "2026-07-20T00:00:00Z",
  updated_at: "2026-07-26T00:00:00Z",
};

const dashboard: PilotDashboardData = {
  workspace,
  pilot_health: "healthy",
  measured_at: "2026-07-26T12:00:00Z",
  metrics: {
    range_start: "2026-07-20T00:00:00Z",
    range_end: "2026-07-26T12:00:00Z",
    camera_count: 2,
    cameras_connected: 2,
    camera_uptime_percent: 97.5,
    processing_hours: null,
    events_detected: 8,
    events_reviewed: 6,
    correct_detections: 5,
    false_positives: 1,
    wrong_counts: 1,
    missed_event_feedback: 0,
    average_response_seconds: 180,
    average_resolution_seconds: 420,
    weekly_active_operators: 1,
    copilot_summaries_generated: 2,
    edge_agent_uptime_percent: 99,
    verified_events: 5,
    false_alerts_per_camera_day: 0.125,
    detection_pack_usage: { person_counting: 5, vehicle_counting: 3 },
    count_mae: null,
    measurement_notes: [
      "Processing hours require bounded camera health samples.",
    ],
  },
};

const demoEvent = {
  id: "event-demo-1",
  organization_id: "org-1",
  edge_device_id: "edge-1",
  camera_id: "camera-1",
  zone_id: null,
  edge_event_id: "demo-edge-1",
  data_origin: "demo",
  demo_session_id: "demo-1",
  event_type: "person",
  confidence: 0.88,
  status: "new",
  occurred_at: "2026-07-26T12:00:00Z",
  edge_detected_at: "2026-07-26T12:00:00Z",
  cloud_received_at: "2026-07-26T12:00:01Z",
  person_count: 3,
  metadata: {
    simulated: true,
    source: "approved_demo_video",
    detection_boxes: [],
    notes: null,
  },
  media: [],
  actions: [],
  created_at: "2026-07-26T12:00:01Z",
  updated_at: "2026-07-26T12:00:01Z",
} satisfies SafetyEvent;

const demo: DemoDashboard = {
  session: {
    id: "demo-1",
    organization_id: "org-1",
    pilot_id: "pilot-1",
    camera_id: "camera-1",
    approved_asset_id: "approved-campus-demo-v1",
    status: "running",
    label: "Demo",
    started_at: "2026-07-26T12:00:00Z",
    completed_at: null,
    reset_at: null,
    created_at: "2026-07-26T12:00:00Z",
    updated_at: "2026-07-26T12:00:00Z",
  },
  events: [demoEvent],
  person_count: 3,
  vehicle_count: 2,
  workflow_note: "Demo data is isolated from live pilot metrics.",
};

beforeEach(() => {
  vi.mocked(pilotApi.recordActivity).mockResolvedValue({ recorded: true });
});

test("pilot dashboard renders measured values and preserves missing telemetry", async () => {
  vi.mocked(pilotApi.dashboard).mockResolvedValue(dashboard);

  render(<PilotDashboard canManage role="owner" />);

  expect(await screen.findByText("Customer campus pilot")).toBeInTheDocument();
  expect(screen.getByText("2 / 2")).toBeInTheDocument();
  expect(screen.getByText("0.125")).toBeInTheDocument();
  expect(screen.getAllByText("Not measured")).toHaveLength(2);
  expect(
    screen.getByRole("link", { name: "Export measured CSV" }),
  ).toHaveAttribute(
    "href",
    expect.stringContaining("/api/v1/pilot/report.csv"),
  );
});

test("demo workflow is conspicuously labelled and shows approved counts", async () => {
  vi.mocked(pilotApi.workspace).mockResolvedValue(workspace);
  vi.mocked(pilotApi.demoDashboard).mockResolvedValue(demo);

  render(<DemoLab canManage />);

  await waitFor(() =>
    expect(screen.getByText("approved-campus-demo-v1")).toBeInTheDocument(),
  );
  expect(screen.getAllByText(/Demo/i).length).toBeGreaterThan(2);
  expect(screen.getByText("3")).toBeInTheDocument();
  expect(screen.getByText("2")).toBeInTheDocument();
  expect(
    screen.getByText(/never enter pilot or founder metrics/i),
  ).toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Generate Copilot summary" }),
  ).toBeInTheDocument();
});
