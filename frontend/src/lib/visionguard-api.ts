import { apiClient, type RequestOptions } from "@/lib/api-client";
import type { SessionResponse } from "@/types/auth";
import type {
  AlertRule,
  AlertRuleUpdateRequest,
  Camera,
  CameraCountingConfig,
  CountingLine,
  CameraHealthHistory,
  DashboardData,
  EdgeCredentialRotation,
  EdgeDevice,
  EventStatus,
  EventFeedback,
  EventFeedbackCategory,
  ModelDashboard,
  ModelDeploymentAssignment,
  EventType,
  Invitation,
  MediaAccess,
  MetricBreakdown,
  MetricCurrent,
  MetricSummary,
  MetricTimeseries,
  NotificationItem,
  Organization,
  PairingCode,
  PairingCodeCreated,
  PolygonPoint,
  CopilotSummaryData,
  SafetyEvent,
  StaffMember,
  TimelineAvailability,
  PlaybackJob,
  ClipExportJob,
  RecordingThumbnail,
  EvidenceArchive,
  Zone,
  ZoneType,
} from "@/types/domain";

type Page<T> = { data: T[] };
type Values = Record<string, string | number | boolean | null | undefined>;

function pathWithQuery(path: string, values: Values = {}): string {
  const query = new URLSearchParams();
  Object.entries(values).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      query.set(key, String(value));
    }
  });
  const serialized = query.toString();
  return serialized ? `${path}?${serialized}` : path;
}

async function page<T>(path: string, options?: RequestOptions): Promise<T[]> {
  const response: Page<T> = await apiClient.getPage<T>(path, options);
  return response.data;
}

function metricRange(): { from: string; to: string } {
  const to = new Date();
  const from = new Date(to.getTime() - 24 * 60 * 60 * 1000);
  return { from: from.toISOString(), to: to.toISOString() };
}

export async function loadDashboardData(
  role: string,
  options?: RequestOptions,
): Promise<DashboardData> {
  const admin = role === "owner" || role === "admin";
  const { from, to } = metricRange();
  const [
    organization,
    staffResult,
    invitationsResult,
    edgeDevices,
    pairingCodesResult,
    cameras,
    events,
    alertRules,
    notifications,
    unreadCountResult,
    metricsCurrent,
    metricsSummary,
    metricsTimeseries,
    metricsBreakdown,
  ] = await Promise.all([
    apiClient
      .get<Organization>("/api/v1/organizations/current", options)
      .catch(() => null),
    admin
      ? page<StaffMember>("/api/v1/staff?limit=100", options).catch(() => [])
      : [],
    admin
      ? page<Invitation>("/api/v1/staff/invitations?limit=100", options).catch(
          () => [],
        )
      : [],
    page<EdgeDevice>("/api/v1/edge-devices?limit=100", options).catch(() => []),
    admin
      ? page<PairingCode>(
          "/api/v1/edge-devices/pairing-codes?limit=50",
          options,
        ).catch(() => [])
      : [],
    page<Camera>("/api/v1/cameras?limit=100", options).catch(() => []),
    page<SafetyEvent>("/api/v1/events?limit=25", options).catch(() => []),
    page<AlertRule>("/api/v1/alert-rules?limit=100", options).catch(() => []),
    page<NotificationItem>("/api/v1/notifications?limit=25", options).catch(
      () => [],
    ),
    apiClient
      .get<{ unread_count: number }>(
        "/api/v1/notifications/unread-count",
        options,
      )
      .catch(() => ({ unread_count: 0 })),
    apiClient
      .get<MetricCurrent>("/api/v1/metrics/current", options)
      .catch(() => null),
    apiClient
      .get<MetricSummary>(
        pathWithQuery("/api/v1/metrics/summary", { from, to }),
        options,
      )
      .catch(() => null),
    apiClient
      .get<MetricTimeseries>(
        pathWithQuery("/api/v1/metrics/timeseries", {
          from,
          to,
          metric_type: "entries",
          interval_seconds: 3600,
        }),
        options,
      )
      .catch(() => null),
    apiClient
      .get<MetricBreakdown>(
        pathWithQuery("/api/v1/metrics/breakdown", {
          from,
          to,
          group_by: "camera",
        }),
        options,
      )
      .catch(() => null),
  ]);

  const zonesByCameraEntries = await Promise.all(
    cameras.map(
      async (camera) =>
        [
          camera.id,
          await apiClient
            .get<Zone[]>(`/api/v1/cameras/${camera.id}/zones`, options)
            .catch(() => []),
        ] as const,
    ),
  );
  const healthByCameraEntries = await Promise.all(
    cameras.map(
      async (camera) =>
        [
          camera.id,
          (
            await apiClient
              .get<CameraHealthHistory>(
                `/api/v1/cameras/${camera.id}/health`,
                options,
              )
              .catch(() => ({ camera, reports: [] }))
          ).reports,
        ] as const,
    ),
  );

  return {
    organization,
    staff: staffResult,
    invitations: invitationsResult,
    edgeDevices,
    pairingCodes: pairingCodesResult,
    cameras,
    zonesByCamera: Object.fromEntries(zonesByCameraEntries),
    healthByCamera: Object.fromEntries(healthByCameraEntries),
    events,
    alertRules,
    notifications,
    unreadCount: unreadCountResult.unread_count,
    metricsCurrent,
    metricsSummary,
    metricsTimeseries,
    metricsBreakdown,
  };
}

export const visionguardApi = {
  me: (options?: RequestOptions) =>
    apiClient.get<SessionResponse>("/api/v1/auth/me", options),
  logout: () =>
    apiClient.post<{ logged_out: boolean }>("/api/v1/auth/logout", undefined, {
      csrf: true,
    }),
  acceptInvitation: (body: {
    token: string;
    password: string;
    first_name: string;
    last_name: string;
    phone?: string;
  }) =>
    apiClient.post<{ staff: StaffMember }>(
      "/api/v1/auth/invitations/accept",
      body,
    ),
  updateOrganization: (body: Partial<Organization>) =>
    apiClient.patch<Organization>("/api/v1/organizations/current", body, {
      csrf: true,
    }),
  inviteStaff: (body: {
    email: string;
    role: "admin" | "operator" | "viewer";
  }) =>
    apiClient.post<Invitation>("/api/v1/staff/invitations", body, {
      csrf: true,
    }),
  updateStaff: (
    userId: string,
    body: Partial<
      Pick<StaffMember, "first_name" | "last_name" | "phone" | "role">
    >,
  ) =>
    apiClient.patch<StaffMember>(`/api/v1/staff/${userId}`, body, {
      csrf: true,
    }),
  deactivateStaff: (userId: string) =>
    apiClient.post<StaffMember>(
      `/api/v1/staff/${userId}/deactivate`,
      undefined,
      { csrf: true },
    ),
  reactivateStaff: (userId: string) =>
    apiClient.post<StaffMember>(
      `/api/v1/staff/${userId}/reactivate`,
      undefined,
      { csrf: true },
    ),
  revokeInvitation: (id: string) =>
    apiClient.post<Invitation>(
      `/api/v1/staff/invitations/${id}/revoke`,
      undefined,
      { csrf: true },
    ),
  createPairingCode: () =>
    apiClient.post<PairingCodeCreated>(
      "/api/v1/edge-devices/pairing-codes",
      undefined,
      { csrf: true },
    ),
  revokePairingCode: (id: string) =>
    apiClient.post<PairingCode>(
      `/api/v1/edge-devices/pairing-codes/${id}/revoke`,
      undefined,
      { csrf: true },
    ),
  updateEdgeDevice: (id: string, body: { display_name: string }) =>
    apiClient.patch<EdgeDevice>(`/api/v1/edge-devices/${id}`, body, {
      csrf: true,
    }),
  revokeEdgeDevice: (id: string) =>
    apiClient.post<EdgeDevice>(`/api/v1/edge-devices/${id}/revoke`, undefined, {
      csrf: true,
    }),
  rotateEdgeCredential: (id: string) =>
    apiClient.post<EdgeCredentialRotation>(
      `/api/v1/edge-devices/${id}/rotate-credential`,
      undefined,
      { csrf: true },
    ),
  createCamera: (body: {
    edge_device_id: string;
    site_id?: string;
    name: string;
    location_name?: string;
    manufacturer?: string;
    model?: string;
    serial_fingerprint?: string;
  }) => apiClient.post<Camera>("/api/v1/cameras", body, { csrf: true }),
  updateCamera: (id: string, body: Partial<Camera>) =>
    apiClient.patch<Camera>(`/api/v1/cameras/${id}`, body, { csrf: true }),
  deactivateCamera: (id: string) =>
    apiClient.post<Camera>(`/api/v1/cameras/${id}/deactivate`, undefined, {
      csrf: true,
    }),
  reactivateCamera: (id: string) =>
    apiClient.post<Camera>(`/api/v1/cameras/${id}/reactivate`, undefined, {
      csrf: true,
    }),
  cameraCountingConfig: (id: string) =>
    apiClient.get<CameraCountingConfig>(
      `/api/v1/cameras/${id}/counting-config`,
    ),
  updateCameraCountingConfig: (id: string, lines: CountingLine[]) =>
    apiClient.put<CameraCountingConfig>(
      `/api/v1/cameras/${id}/counting-config`,
      { lines },
      { csrf: true },
    ),
  cameraHealth: (id: string) =>
    apiClient.get<CameraHealthHistory>(`/api/v1/cameras/${id}/health`),
  createZone: (
    cameraId: string,
    body: {
      name: string;
      zone_type: ZoneType;
      normalized_polygon: PolygonPoint[];
      enabled?: boolean;
    },
  ) =>
    apiClient.post<Zone>(`/api/v1/cameras/${cameraId}/zones`, body, {
      csrf: true,
    }),
  updateZone: (cameraId: string, zoneId: string, body: Partial<Zone>) =>
    apiClient.patch<Zone>(`/api/v1/cameras/${cameraId}/zones/${zoneId}`, body, {
      csrf: true,
    }),
  deleteZone: (cameraId: string, zoneId: string) =>
    apiClient.delete<Zone>(`/api/v1/cameras/${cameraId}/zones/${zoneId}`, {
      csrf: true,
    }),
  acknowledgeEvent: (id: string, note?: string) =>
    apiClient.post<SafetyEvent>(
      `/api/v1/events/${id}/acknowledge`,
      { note },
      { csrf: true },
    ),
  resolveEvent: (id: string, note?: string) =>
    apiClient.post<SafetyEvent>(
      `/api/v1/events/${id}/resolve`,
      { note },
      { csrf: true },
    ),
  falsePositiveEvent: (id: string, reason_code: string, note?: string) =>
    apiClient.post<SafetyEvent>(
      `/api/v1/events/${id}/false-positive`,
      { reason_code, note },
      { csrf: true },
    ),
  mediaAccess: (eventId: string, mediaId: string) =>
    apiClient.get<MediaAccess>(
      `/api/v1/events/${eventId}/media/${mediaId}/access`,
    ),
  createAlertRule: (body: {
    name: string;
    event_type: EventType;
    minimum_confidence?: number;
    cooldown_seconds: number;
    recipient_user_ids: string[];
    channels: ("in_app" | "email")[];
  }) => apiClient.post<AlertRule>("/api/v1/alert-rules", body, { csrf: true }),
  updateAlertRule: (id: string, body: AlertRuleUpdateRequest) =>
    apiClient.patch<AlertRule>(`/api/v1/alert-rules/${id}`, body, {
      csrf: true,
    }),
  setAlertRuleEnabled: (id: string, enabled: boolean) =>
    apiClient.post<AlertRule>(
      `/api/v1/alert-rules/${id}/${enabled ? "reactivate" : "deactivate"}`,
      undefined,
      { csrf: true },
    ),
  markNotificationRead: (id: string) =>
    apiClient.post<NotificationItem>(
      `/api/v1/notifications/${id}/read`,
      undefined,
      { csrf: true },
    ),
  markAllNotificationsRead: () =>
    apiClient.post<{ updated_count: number }>(
      "/api/v1/notifications/read-all",
      undefined,
      { csrf: true },
    ),
  generateCopilotSummary: (eventId: string, forceRegenerate = false) =>
    apiClient.post<CopilotSummaryData>(
      `/api/v1/events/${eventId}/copilot-summary`,
      { force_regenerate: forceRegenerate },
      { csrf: true },
    ),
  modelDashboard: (options?: RequestOptions) =>
    apiClient.get<ModelDashboard>("/api/v1/model-registry/dashboard", options),
  rollbackModelAssignment: (assignmentId: string) =>
    apiClient.post<ModelDeploymentAssignment>(
      `/api/v1/model-registry/assignments/${assignmentId}/rollback`,
      undefined,
      { csrf: true },
    ),
  recordEventFeedback: (
    eventId: string,
    body: { category: EventFeedbackCategory },
  ) =>
    apiClient.post<EventFeedback>(`/api/v1/events/${eventId}/feedback`, body, {
      csrf: true,
    }),
  timelineAvailability: (
    cameraId: string,
    values: { from_time: string; to_time: string },
  ) =>
    apiClient.get<TimelineAvailability>(
      pathWithQuery(
        `/api/v1/cameras/${cameraId}/timeline-availability`,
        values,
      ),
    ),
  createPlaybackJob: (
    cameraId: string,
    body: {
      idempotency_key: string;
      camera_id: string;
      started_at: string;
      ended_at: string;
      package_format: "mp4";
    },
  ) =>
    apiClient.post<PlaybackJob>(
      `/api/v1/cameras/${cameraId}/playback-jobs`,
      body,
      { csrf: true },
    ),
  playbackJob: (jobId: string) =>
    apiClient.get<PlaybackJob>(`/api/v1/playback-jobs/${jobId}`),
  createClipExportJob: (
    cameraId: string,
    body: {
      idempotency_key: string;
      camera_id: string;
      title?: string;
      started_at: string;
      ended_at: string;
    },
  ) =>
    apiClient.post<ClipExportJob>(
      `/api/v1/cameras/${cameraId}/clip-export-jobs`,
      body,
      { csrf: true },
    ),
  clipExportJob: (jobId: string) =>
    apiClient.get<ClipExportJob>(`/api/v1/clip-export-jobs/${jobId}`),
  createRecordingThumbnails: (body: {
    camera_id: string;
    from_time: string;
    to_time: string;
    interval_seconds: number;
    width: number;
    height: number;
  }) =>
    apiClient.post<RecordingThumbnail[]>("/api/v1/recording-thumbnails", body, {
      csrf: true,
    }),
  preserveEvidence: (body: { clip_id: string }) =>
    apiClient.post<EvidenceArchive>("/api/v1/evidence-archives", body, {
      csrf: true,
    }),
};
