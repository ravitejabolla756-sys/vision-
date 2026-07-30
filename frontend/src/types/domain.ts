import type { SessionUser } from "@/types/auth";

export type Role = SessionUser["role"];
export type StaffStatus = "active" | "invited" | "suspended" | "disabled";
export type EventType =
  | "person"
  | "intrusion"
  | "crowd"
  | "boundary_crossing"
  | "loitering"
  | "fall"
  | "fire"
  | "smoke"
  | "fight"
  | "vehicle_count"
  | "vehicle_count_threshold"
  | "wrong_direction_candidate"
  | "stopped_vehicle_candidate"
  | "parking_occupancy"
  | "congestion_candidate"
  | "restricted_vehicle_candidate";
export type EventStatus =
  | "new"
  | "active"
  | "acknowledged"
  | "resolved"
  | "false_positive"
  | "archived";
export type Severity = "low" | "medium" | "high" | "critical";
export type CameraStatus =
  "pending" | "online" | "degraded" | "offline" | "error" | "disabled";
export type ZoneType =
  | "restricted"
  | "crowd"
  | "entry_exit"
  | "road_lane"
  | "entry_gate"
  | "exit_gate"
  | "parking_zone"
  | "no_stop"
  | "restricted_vehicle"
  | "generic";
export type MetricType = "occupancy" | "entries" | "exits";

export type Organization = {
  id: string;
  name: string;
  slug: string;
  email: string;
  phone: string | null;
  address: string | null;
  city: string | null;
  state: string | null;
  country: string;
  timezone: string;
  language: string;
  created_at: string;
  updated_at: string;
};

export type StaffMember = {
  id: string;
  organization_id: string;
  email: string;
  first_name: string;
  last_name: string;
  phone: string | null;
  role: Role;
  status: StaffStatus;
  created_at: string;
  updated_at: string;
  last_login_at: string | null;
};

export type Invitation = {
  id: string;
  organization_id: string;
  email: string;
  role: Exclude<Role, "owner">;
  status: "pending" | "expired" | "accepted" | "revoked";
  expires_at: string;
  accepted_at?: string | null;
  revoked_at?: string | null;
  invited_by_user_id: string;
  created_at: string;
  updated_at: string;
  invitation_url?: string | null;
};

export type EdgeDevice = {
  id: string;
  display_name: string;
  device_identifier: string;
  pairing_status: string;
  status: "unpaired" | "online" | "degraded" | "offline" | "revoked";
  credential_version: number;
  agent_version: string | null;
  platform: string | null;
  hostname: string | null;
  last_heartbeat_at: string | null;
  last_ip_address: string | null;
  uptime_seconds: number | null;
  queue_depth: number | null;
  health_status: string | null;
  paired_at: string | null;
  revoked_at: string | null;
  created_at: string;
  updated_at: string;
};

export type PairingCode = {
  id: string;
  status: "active" | "used" | "expired" | "revoked";
  expires_at: string;
  used_at: string | null;
  revoked_at: string | null;
  created_at: string;
};

export type PairingCodeCreated = PairingCode & { code: string };
export type EdgeCredentialRotation = {
  device_id: string;
  credential: string;
  credential_version: number;
};

export type Camera = {
  id: string;
  organization_id: string;
  edge_device_id: string;
  site_id: string | null;
  name: string;
  location_name: string | null;
  manufacturer: string | null;
  model: string | null;
  serial_fingerprint: string | null;
  enabled: boolean;
  status: CameraStatus;
  last_health_report_at: string | null;
  last_error_code: string | null;
  last_error_summary: string | null;
  latest_observed_fps: number | null;
  latest_latency_ms: number | null;
  latest_packet_loss_percent: number | null;
  created_at: string;
  updated_at: string;
  deactivated_at: string | null;
};

export type PolygonPoint = { x: number; y: number };

export type CountingLine = {
  id: string;
  target: "people" | "vehicles";
  direction: "entry" | "exit" | "forward" | "reverse";
  start: PolygonPoint;
  end: PolygonPoint;
  reverse_direction: boolean;
};

export type CameraCountingConfig = {
  camera_id: string;
  lines: CountingLine[];
};

export type Zone = {
  id: string;
  camera_id: string;
  name: string;
  zone_type: ZoneType;
  normalized_polygon: PolygonPoint[];
  enabled: boolean;
  crowd_threshold: number | null;
  schedule_config: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
  deactivated_at: string | null;
};

export type CameraHealthReport = {
  id: string;
  camera_id: string;
  edge_device_id: string;
  status: CameraStatus;
  received_at: string;
  edge_observed_at: string | null;
  observed_fps: number | null;
  latency_ms: number | null;
  packet_loss_percent: number | null;
  error_code: string | null;
  error_summary: string | null;
  safe_metadata: Record<string, unknown> | null;
};

export type CameraHealthHistory = {
  camera: Camera;
  reports: CameraHealthReport[];
};

export type EventMedia = {
  id: string;
  event_id: string;
  media_type: "snapshot" | "clip";
  content_type: string;
  expected_size_bytes: number;
  actual_size_bytes: number | null;
  checksum: string | null;
  upload_status: "pending" | "uploaded" | "failed" | "expired";
  uploaded_at: string | null;
  retention_expires_at: string;
  created_at: string;
};

export type EventAction = {
  id: string;
  event_id: string;
  user_id: string;
  action: "acknowledged" | "resolved" | "marked_false_positive";
  reason_code: string | null;
  note: string | null;
  created_at: string;
};

export type SafetyEvent = {
  id: string;
  organization_id: string;
  edge_device_id: string;
  data_origin: "live" | "demo" | "test";
  demo_session_id: string | null;
  camera_id: string;
  zone_id: string | null;
  edge_event_id: string;
  event_type: EventType;
  confidence: number;
  status: EventStatus;
  occurred_at: string;
  edge_detected_at: string | null;
  cloud_received_at: string;
  person_count: number | null;
  metadata: {
    simulated: boolean;
    source: "edge_simulator" | "edge_detector" | "approved_demo_video";
    detection_boxes: unknown[];
    notes: string | null;
    model_id?: string | null;
    model_assignment_id?: string | null;
    model_version?: string | null;
  };
  media: EventMedia[];
  actions: EventAction[];
  created_at: string;
  updated_at: string;
};

export type MediaAccess = {
  media_id: string;
  access_url: string;
  expires_at: string;
};

export type AlertRule = {
  id: string;
  name: string;
  event_type: EventType;
  minimum_severity: Severity | null;
  minimum_confidence: number | null;
  cooldown_seconds: number;
  enabled: boolean;
  camera_ids: string[];
  zone_ids: string[];
  recipient_user_ids: string[];
  channels: ("in_app" | "email")[];
  created_by_user_id: string;
  updated_by_user_id: string | null;
  created_at: string;
  updated_at: string;
  deactivated_at: string | null;
};

export type AlertRuleUpdateRequest = {
  name?: string;
  minimum_severity?: Severity | null;
  minimum_confidence?: number | null;
  cooldown_seconds?: number;
  camera_ids?: string[];
  zone_ids?: string[];
  recipient_user_ids?: string[];
  channels?: ("in_app" | "email")[];
  enabled?: boolean;
};

export type NotificationItem = {
  id: string;
  event_id: string;
  alert_rule_id: string;
  title: string;
  body: string;
  severity: Severity;
  status: "unread" | "read";
  read_at: string | null;
  created_at: string;
  event: {
    id: string;
    event_type: EventType;
    severity: Severity;
    camera_id: string;
    camera_name: string | null;
    zone_id: string | null;
    occurred_at: string;
  };
};

export type MetricCurrentSource = {
  camera_id: string;
  zone_id: string | null;
  occupancy: number | null;
  occupancy_bucket_start: string | null;
  occupancy_received_at: string | null;
  occupancy_stale: boolean;
  entries_today: number;
  exits_today: number;
};

export type MetricCurrent = {
  timezone: string;
  local_date: string;
  stale_after_seconds: number;
  sources: MetricCurrentSource[];
};

export type MetricSummary = {
  timezone: string;
  from_timestamp: string;
  to_timestamp: string;
  occupancy_average: number | null;
  occupancy_peak: number | null;
  occupancy_latest: number | null;
  total_entries: number;
  total_exits: number;
  bucket_count: number;
  sample_count: number;
};

export type MetricTimeseriesPoint = {
  bucket_start: string;
  metric_type: MetricType;
  value: number | null;
  peak_value: number | null;
  latest_value: number | null;
  bucket_count: number;
  sample_count: number;
};

export type MetricTimeseries = {
  timezone: string;
  interval_seconds: number;
  points: MetricTimeseriesPoint[];
};

export type MetricBreakdown = {
  timezone: string;
  group_by: "camera" | "zone";
  items: {
    group_id: string | null;
    group_name: string | null;
    occupancy_average: number | null;
    occupancy_peak: number | null;
    total_entries: number;
    total_exits: number;
    bucket_count: number;
  }[];
};

export type RealtimeMessage = {
  version: 1;
  message_id: string;
  type:
    | "connection.ready"
    | "system.heartbeat"
    | "event.created"
    | "event.updated"
    | "event.media_updated"
    | "notification.created"
    | "notification.updated"
    | "metric.updated";
  occurred_at: string;
  payload: Record<string, unknown>;
};

export type DashboardData = {
  organization: Organization | null;
  staff: StaffMember[];
  invitations: Invitation[];
  edgeDevices: EdgeDevice[];
  pairingCodes: PairingCode[];
  cameras: Camera[];
  zonesByCamera: Record<string, Zone[]>;
  healthByCamera: Record<string, CameraHealthReport[]>;
  events: SafetyEvent[];
  alertRules: AlertRule[];
  notifications: NotificationItem[];
  unreadCount: number;
  metricsCurrent: MetricCurrent | null;
  metricsSummary: MetricSummary | null;
  metricsTimeseries: MetricTimeseries | null;
  metricsBreakdown: MetricBreakdown | null;
};

export type CopilotSummaryData = {
  summary: string;
  severity: "informational" | "low" | "medium" | "high" | "critical";
  requires_human_review: boolean;
  recommended_actions: string[];
  trigger_explanation: string[];
  limitations: string[];
  confidence_note: string;
};

export type ModelReleaseStatus =
  | "draft"
  | "evaluated"
  | "shadow"
  | "canary"
  | "approved"
  | "deprecated"
  | "revoked";

export type ModelAssignmentScope =
  "organization" | "site" | "edge_device" | "camera";
export type ModelRolloutMode = "active" | "shadow" | "canary";
export type ModelPerformanceSource =
  "evaluation" | "shadow" | "canary" | "production";
export type EventFeedbackCategory =
  | "correct"
  | "false_positive"
  | "wrong_count"
  | "missed_context"
  | "wrong_event_type"
  | "uncertain"
  | "poor_media"
  | "model_failure";

export type ModelRegistryEntry = {
  id: string;
  organization_id: string;
  model_name: string;
  model_type: string;
  version: string;
  sha256: string;
  runtime: string;
  input_shape: (number | string)[];
  output_contract: Record<string, unknown>;
  supported_classes: string[];
  license: string;
  dataset_version: string;
  evaluation_report_version: string | null;
  target_hardware: string[];
  release_status: ModelReleaseStatus;
  created_by_user_id: string;
  approved_by_user_id: string | null;
  approved_at: string | null;
  created_at: string;
  updated_at: string;
};

export type ModelDeploymentAssignment = {
  id: string;
  organization_id: string;
  model_id: string;
  detection_pack: string;
  scope: ModelAssignmentScope;
  rollout_mode: ModelRolloutMode;
  site_id: string | null;
  edge_device_id: string | null;
  camera_id: string | null;
  assigned_by_user_id: string;
  is_active: boolean;
  alerts_enabled: boolean;
  supersedes_assignment_id: string | null;
  rollback_of_assignment_id: string | null;
  deactivated_at: string | null;
  rolled_back_at: string | null;
  rolled_back_by_user_id: string | null;
  created_at: string;
  updated_at: string;
};

export type ModelPerformanceReport = {
  id: string;
  organization_id: string;
  source_report_id: string;
  model_id: string;
  comparison_model_id: string | null;
  assignment_id: string | null;
  camera_id: string | null;
  edge_device_id: string | null;
  source: ModelPerformanceSource;
  window_start: string;
  window_end: string;
  labelled_sample_count: number | null;
  camera_count: number;
  camera_hours: number | null;
  precision: number | null;
  recall: number | null;
  count_mae: number | null;
  false_alerts_per_camera_hour: number | null;
  event_delay_ms: number | null;
  inference_latency_ms: number | null;
  hardware: Record<string, unknown>;
  feedback_distribution: Partial<Record<EventFeedbackCategory, number>> | null;
  regression_metrics: Record<string, number> | null;
  created_at: string;
  updated_at: string;
};

export type ModelDashboardItem = {
  model: ModelRegistryEntry;
  latest_report: ModelPerformanceReport | null;
  feedback_distribution: Partial<Record<EventFeedbackCategory, number>>;
  regressions: Record<string, number> | null;
  active_camera_count: number;
};

export type ModelDashboard = {
  models: ModelDashboardItem[];
  assignments: ModelDeploymentAssignment[];
  measured_report_count: number;
  unmeasured_notice: string;
};

export type EventFeedback = {
  id: string;
  event_id: string;
  user_id: string;
  model_id: string | null;
  assignment_id: string | null;
  category: EventFeedbackCategory;
  created_at: string;
};

export type TimelineInterval = {
  started_at: string;
  ended_at: string;
  segment_count: number;
  byte_size: number;
  retention_expires_at: string | null;
};

export type TimelineGap = {
  started_at: string;
  ended_at: string;
  reason:
    | "not_recorded"
    | "edge_offline"
    | "missing_segment"
    | "expired"
    | "catalog_unavailable";
};

export type TimelineAvailability = {
  organization_id: string;
  site_id: string;
  edge_device_id: string;
  camera_id: string;
  from_time: string;
  to_time: string;
  availability: "none" | "partial" | "complete" | "unknown";
  intervals: TimelineInterval[];
  gaps: TimelineGap[];
  generated_at: string;
  permissions: {
    role: Role;
    can_view_live: boolean;
    can_view_recordings: boolean;
    can_export_clips: boolean;
    can_share_clips: boolean;
    can_search: boolean;
    can_manage_monitoring_agents: boolean;
    can_manage_incidents: boolean;
    can_view_runtime_telemetry: boolean;
  };
  failure: null | { failure_code: string; message: string; retryable: boolean };
};

export type PlaybackJob = {
  id: string;
  camera_id: string;
  started_at: string;
  ended_at: string;
  status:
    | "REQUESTED"
    | "CLAIMED"
    | "PREPARING"
    | "UPLOADING"
    | "READY"
    | "FAILED"
    | "EXPIRED"
    | "CANCELLED";
  package_format: "mp4";
  playback_expires_at: string;
  failure_code: string | null;
  ready_at: string | null;
  access_url: string | null;
  access_expires_at: string | null;
};

export type ClipAsset = {
  id: string;
  organization_id: string;
  camera_id: string;
  event_id: string | null;
  requested_by_user_id: string;
  title: string | null;
  started_at: string;
  ended_at: string;
  status: "pending" | "ready" | "failed" | "expired" | "revoked";
  content_type: string | null;
  size_bytes: number | null;
  checksum_sha256: string | null;
  retention_expires_at: string | null;
  revoked_at: string | null;
  access_url: string | null;
  access_expires_at: string | null;
  created_at: string;
  updated_at: string;
};

export type ClipExportJob = {
  id: string;
  organization_id: string;
  site_id: string;
  edge_device_id: string;
  camera_id: string;
  requested_by_user_id: string;
  idempotency_key: string;
  title: string | null;
  started_at: string;
  ended_at: string;
  status:
    | "queued"
    | "running"
    | "completed"
    | "failed"
    | "cancelled"
    | "expired";
  output_clip_id: string | null;
  output_clip: ClipAsset | null;
  failure_code:
    | "edge_offline"
    | "source_unavailable"
    | "insufficient_recording"
    | "export_failed"
    | null;
  processing_started_at: string | null;
  completed_at: string | null;
  failed_at: string | null;
  cancelled_at: string | null;
  expires_at: string | null;
  created_at: string;
  updated_at: string;
};

export type RecordingThumbnail = {
  id: string;
  camera_id: string;
  capture_timestamp: string;
  status: "REQUESTED" | "CLAIMED" | "READY" | "FAILED" | "EXPIRED";
  width: number;
  height: number;
  access_url: string | null;
  access_expires_at: string | null;
  failure_code: string | null;
};

export type EvidenceArchive = {
  id: string;
  camera_id: string;
  clip_id: string;
  status: "VERIFYING" | "AVAILABLE" | "FAILED";
  checksum_sha256: string | null;
  byte_size: number;
  media_format: string;
  protection_status: string;
};
