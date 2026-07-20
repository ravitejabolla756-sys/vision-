import type { SessionUser } from "@/types/auth";

export type Role = SessionUser["role"];
export type StaffStatus = "active" | "invited" | "suspended" | "disabled";
export type EventType = "person" | "intrusion" | "crowd" | "boundary_crossing";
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
export type ZoneType = "restricted" | "crowd" | "entry_exit" | "generic";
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

export type Zone = {
  id: string;
  camera_id: string;
  name: string;
  zone_type: ZoneType;
  normalized_polygon: PolygonPoint[];
  enabled: boolean;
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
    source: "edge_simulator";
    detection_boxes: unknown[];
    notes: string | null;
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
  events: SafetyEvent[];
  alertRules: AlertRule[];
  notifications: NotificationItem[];
  unreadCount: number;
  metricsCurrent: MetricCurrent | null;
  metricsSummary: MetricSummary | null;
  metricsTimeseries: MetricTimeseries | null;
  metricsBreakdown: MetricBreakdown | null;
};
