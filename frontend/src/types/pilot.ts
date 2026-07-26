import type { SafetyEvent } from "@/types/domain";

export type PilotState =
  "draft" | "scheduled" | "active" | "paused" | "completed" | "cancelled";

export type PilotConversionState =
  | "not_assessed"
  | "evaluating"
  | "extension_requested"
  | "converted"
  | "not_converted";

export type Site = {
  id: string;
  organization_id: string;
  name: string;
  created_by_user_id: string;
  created_at: string;
  updated_at: string;
};

export type PilotRetentionPolicy = {
  snapshot_days: number;
  clip_days: number;
  metadata_days: number;
};

export type PilotNotificationPolicy = {
  channels: ("in_app" | "email" | "whatsapp")[];
  critical_events_immediate: boolean;
  response_target_minutes: number;
};

export type PilotHardwareProfile = {
  profile: "cpu" | "intel_openvino" | "nvidia_cuda" | "nvidia_tensorrt_future";
  cpu: string;
  accelerator: string | null;
  ram_gb: number | null;
  operating_system: string;
};

export type PilotWorkspace = {
  id: string;
  organization_id: string;
  name: string;
  status: PilotState;
  conversion_state: PilotConversionState;
  site_id: string;
  site_name: string;
  edge_device_id: string;
  edge_device_name: string;
  camera_ids: string[];
  cameras: { id: string; name: string; status: string; enabled: boolean }[];
  responsible_operator_ids: string[];
  responsible_operators: {
    id: string;
    display_name: string;
    role: string;
    status: string;
  }[];
  enabled_detection_packs: string[];
  retention_policy: PilotRetentionPolicy;
  notification_policy: PilotNotificationPolicy;
  hardware_profile: PilotHardwareProfile;
  known_limitations: string[];
  start_date: string;
  end_date: string;
  created_at: string;
  updated_at: string;
};

export type PilotWorkspaceUpsert = Omit<
  PilotWorkspace,
  | "id"
  | "organization_id"
  | "site_name"
  | "edge_device_name"
  | "cameras"
  | "responsible_operators"
  | "created_at"
  | "updated_at"
>;

export type PilotUsageMetrics = {
  range_start: string;
  range_end: string;
  camera_count: number;
  cameras_connected: number;
  camera_uptime_percent: number | null;
  processing_hours: number | null;
  events_detected: number;
  events_reviewed: number;
  correct_detections: number;
  false_positives: number;
  wrong_counts: number;
  missed_event_feedback: number;
  average_response_seconds: number | null;
  average_resolution_seconds: number | null;
  weekly_active_operators: number;
  copilot_summaries_generated: number;
  edge_agent_uptime_percent: number | null;
  verified_events: number;
  false_alerts_per_camera_day: number | null;
  detection_pack_usage: Record<string, number>;
  count_mae: number | null;
  measurement_notes: string[];
};

export type PilotDashboard = {
  workspace: PilotWorkspace;
  metrics: PilotUsageMetrics;
  pilot_health:
    "setup_required" | "scheduled" | "healthy" | "attention" | "completed";
  measured_at: string;
};

export type OnboardingStep = {
  key:
    | "organization"
    | "site"
    | "edge_agent"
    | "camera_metadata"
    | "credentials_local"
    | "stream_test"
    | "zones"
    | "detection_pack"
    | "alert_rule"
    | "first_verified_event";
  label: string;
  complete: boolean;
  source: "derived" | "attested";
  guidance: string;
};

export type PilotOnboarding = {
  steps: OnboardingStep[];
  completed_steps: number;
  total_steps: number;
  ready_for_live_pilot: boolean;
};

export type DemoSession = {
  id: string;
  organization_id: string;
  pilot_id: string;
  camera_id: string;
  approved_asset_id: string;
  status: "ready" | "running" | "completed" | "reset";
  label: "Demo";
  started_at: string | null;
  completed_at: string | null;
  reset_at: string | null;
  created_at: string;
  updated_at: string;
};

export type DemoDashboard = {
  session: DemoSession;
  events: SafetyEvent[];
  person_count: number | null;
  vehicle_count: number | null;
  workflow_note: string;
};

export type FounderMetrics = {
  range_start: string;
  range_end: string;
  organizations: number;
  active_pilots: number;
  cameras_connected: number;
  weekly_processing_hours: number | null;
  weekly_active_users: number;
  verified_events: number;
  false_alerts: number;
  pilot_conversion_state: Record<string, number>;
  measurement_notes: string[];
};
