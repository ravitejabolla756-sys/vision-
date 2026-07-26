import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import { EventFeedbackControls } from "@/components/event-feedback-controls";
import { ModelRegistryDashboard } from "@/components/model-registry-dashboard";
import { visionguardApi } from "@/lib/visionguard-api";
import type {
  ModelDashboard,
  ModelPerformanceReport,
  ModelRegistryEntry,
} from "@/types/domain";

vi.mock("@/lib/visionguard-api", () => ({
  visionguardApi: {
    modelDashboard: vi.fn(),
    rollbackModelAssignment: vi.fn(),
    recordEventFeedback: vi.fn(),
  },
}));

function model(id: string, name: string): ModelRegistryEntry {
  return {
    id,
    organization_id: "org-1",
    model_name: name,
    model_type: "object_detection",
    version: "2026.07.1",
    sha256: "a".repeat(64),
    runtime: "onnxruntime",
    input_shape: [1, 3, 640, 640],
    output_contract: { format: "detections_v1" },
    supported_classes: ["helmet", "no_helmet"],
    license: "Apache-2.0",
    dataset_version: "licensed-2026.07",
    evaluation_report_version: "eval-2026.07",
    target_hardware: ["cpu-x86_64"],
    release_status: "approved",
    created_by_user_id: "user-1",
    approved_by_user_id: "user-1",
    approved_at: "2026-07-24T00:00:00Z",
    created_at: "2026-07-20T00:00:00Z",
    updated_at: "2026-07-24T00:00:00Z",
  };
}

const report: ModelPerformanceReport = {
  id: "report-1",
  organization_id: "org-1",
  source_report_id: "eval-1",
  model_id: "model-1",
  comparison_model_id: null,
  assignment_id: "assignment-active",
  camera_id: "camera-1",
  edge_device_id: "edge-1",
  source: "production",
  window_start: "2026-07-25T00:00:00Z",
  window_end: "2026-07-26T00:00:00Z",
  labelled_sample_count: 120,
  camera_count: 4,
  camera_hours: 96,
  precision: 0.92,
  recall: 0.88,
  count_mae: 0.3,
  false_alerts_per_camera_hour: 0.04,
  event_delay_ms: 640,
  inference_latency_ms: 35,
  hardware: { accelerator: "RTX A2000" },
  feedback_distribution: { correct: 9, false_positive: 1 },
  regression_metrics: { precision_delta: -0.01 },
  created_at: "2026-07-26T00:01:00Z",
  updated_at: "2026-07-26T00:01:00Z",
};

const dashboard: ModelDashboard = {
  models: [
    {
      model: model("model-1", "helmet-local"),
      latest_report: report,
      feedback_distribution: { correct: 9, false_positive: 1 },
      regressions: { precision_delta: -0.01 },
      active_camera_count: 4,
    },
    {
      model: model("model-2", "helmet-candidate"),
      latest_report: null,
      feedback_distribution: {},
      regressions: null,
      active_camera_count: 0,
    },
  ],
  assignments: [
    {
      id: "assignment-active",
      organization_id: "org-1",
      model_id: "model-1",
      detection_pack: "helmet",
      scope: "camera",
      rollout_mode: "active",
      site_id: null,
      edge_device_id: null,
      camera_id: "camera-1",
      assigned_by_user_id: "user-1",
      is_active: true,
      alerts_enabled: true,
      supersedes_assignment_id: "assignment-old",
      rollback_of_assignment_id: null,
      deactivated_at: null,
      rolled_back_at: null,
      rolled_back_by_user_id: null,
      created_at: "2026-07-26T00:00:00Z",
      updated_at: "2026-07-26T00:00:00Z",
    },
    {
      id: "assignment-shadow",
      organization_id: "org-1",
      model_id: "model-2",
      detection_pack: "helmet",
      scope: "camera",
      rollout_mode: "shadow",
      site_id: null,
      edge_device_id: null,
      camera_id: "camera-1",
      assigned_by_user_id: "user-1",
      is_active: true,
      alerts_enabled: false,
      supersedes_assignment_id: null,
      rollback_of_assignment_id: null,
      deactivated_at: null,
      rolled_back_at: null,
      rolled_back_by_user_id: null,
      created_at: "2026-07-26T00:00:00Z",
      updated_at: "2026-07-26T00:00:00Z",
    },
  ],
  measured_report_count: 1,
  unmeasured_notice: "Metrics are shown only when measured evidence exists.",
};

describe("ModelRegistryDashboard", () => {
  beforeEach(() => {
    vi.mocked(visionguardApi.modelDashboard).mockResolvedValue(dashboard);
    vi.mocked(visionguardApi.rollbackModelAssignment).mockResolvedValue(
      dashboard.assignments[0],
    );
  });

  it("renders measured values, explicit gaps, and shadow alert suppression", async () => {
    render(<ModelRegistryDashboard canManage />);

    expect(await screen.findByText("helmet-local")).toBeInTheDocument();
    expect(screen.getByText("92.0%")).toBeInTheDocument();
    expect(screen.getByText("0.040")).toBeInTheDocument();
    expect(screen.getAllByText("Not measured").length).toBeGreaterThan(0);
    expect(screen.getByText("Suppressed (shadow)")).toBeInTheDocument();
    expect(screen.getByText(/RTX A2000/)).toBeInTheDocument();
    expect(
      screen.getByText(/Model weights are never stored here/),
    ).toBeInTheDocument();
  });

  it("exposes audited rollback for active assignments", async () => {
    render(<ModelRegistryDashboard canManage />);
    const rollbackButtons = await screen.findAllByRole("button", {
      name: "Rollback",
    });
    expect(rollbackButtons).toHaveLength(2);
    fireEvent.click(rollbackButtons[0]);

    await waitFor(() =>
      expect(visionguardApi.rollbackModelAssignment).toHaveBeenCalledWith(
        "assignment-active",
      ),
    );
  });
});

describe("EventFeedbackControls", () => {
  it("offers all anonymous feedback categories and sends bounded context", async () => {
    vi.mocked(visionguardApi.recordEventFeedback).mockResolvedValue({
      id: "feedback-1",
      event_id: "event-1",
      user_id: "user-1",
      model_id: "model-1",
      assignment_id: "assignment-active",
      category: "wrong_count",
      created_at: "2026-07-26T00:00:00Z",
    });
    render(<EventFeedbackControls disabled={false} eventId="event-1" />);

    fireEvent.change(screen.getByLabelText("Feedback category"), {
      target: { value: "wrong_count" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Save model feedback" }),
    );

    await waitFor(() =>
      expect(visionguardApi.recordEventFeedback).toHaveBeenCalledWith(
        "event-1",
        {
          category: "wrong_count",
        },
      ),
    );
    expect(screen.getAllByRole("option")).toHaveLength(8);
    expect(
      await screen.findByText(/Anonymous model feedback saved/),
    ).toBeInTheDocument();
  });
});
