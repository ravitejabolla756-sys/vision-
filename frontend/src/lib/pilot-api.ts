import { apiClient, type RequestOptions } from "@/lib/api-client";
import type {
  DemoDashboard,
  DemoSession,
  FounderMetrics,
  PilotDashboard,
  PilotOnboarding,
  PilotWorkspace,
  PilotWorkspaceUpsert,
  Site,
} from "@/types/pilot";

function dashboardPath(range?: { from?: string; to?: string }): string {
  const query = new URLSearchParams();
  if (range?.from) query.set("from", range.from);
  if (range?.to) query.set("to", range.to);
  const serialized = query.toString();
  return serialized
    ? `/api/v1/pilot/dashboard?${serialized}`
    : "/api/v1/pilot/dashboard";
}

export const pilotApi = {
  workspace: (options?: RequestOptions) =>
    apiClient.get<PilotWorkspace>("/api/v1/pilot/workspace", options),
  upsertWorkspace: (body: PilotWorkspaceUpsert) =>
    apiClient.put<PilotWorkspace>("/api/v1/pilot/workspace", body, {
      csrf: true,
    }),
  dashboard: (
    range?: { from?: string; to?: string },
    options?: RequestOptions,
  ) => apiClient.get<PilotDashboard>(dashboardPath(range), options),
  recordActivity: () =>
    apiClient.post<{ recorded: boolean }>("/api/v1/pilot/activity", undefined, {
      csrf: true,
    }),
  onboarding: (options?: RequestOptions) =>
    apiClient.get<PilotOnboarding>("/api/v1/pilot/onboarding", options),
  attestOnboarding: (step: "credentials_local" | "stream_test") =>
    apiClient.post<PilotOnboarding>(
      "/api/v1/pilot/onboarding/attest",
      { step, confirmed: true },
      { csrf: true },
    ),
  listSites: (options?: RequestOptions) =>
    apiClient.get<Site[]>("/api/v1/model-registry/sites", options),
  createSite: (name: string) =>
    apiClient.post<Site>(
      "/api/v1/model-registry/sites",
      { name },
      { csrf: true },
    ),
  createDemoSession: (body: { approved_asset_id: string; camera_id: string }) =>
    apiClient.post<DemoSession>("/api/v1/pilot/demo-sessions", body, {
      csrf: true,
    }),
  demoDashboard: (options?: RequestOptions) =>
    apiClient.get<DemoDashboard>("/api/v1/pilot/demo", options),
  completeDemoSession: (id: string) =>
    apiClient.post<DemoSession>(
      `/api/v1/pilot/demo-sessions/${id}/complete`,
      undefined,
      { csrf: true },
    ),
  resetDemoSession: (id: string) =>
    apiClient.post<DemoSession>(
      `/api/v1/pilot/demo-sessions/${id}/reset`,
      undefined,
      { csrf: true },
    ),
  founderMetrics: (options?: RequestOptions) =>
    apiClient.get<FounderMetrics>("/api/v1/internal/founder-metrics", options),
};
