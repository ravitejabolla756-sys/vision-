"use client";

import type { ReactNode } from "react";
import { useCallback, useEffect, useState } from "react";

import { CameraLiveWorkspace } from "@/components/camera-live-workspace";
import { EventFeedbackControls } from "@/components/event-feedback-controls";
import { RealtimeClient } from "@/lib/realtime-client";
import { loadDashboardData, visionguardApi } from "@/lib/visionguard-api";
import type { SessionUser } from "@/types/auth";
import type {
  AlertRule,
  Camera,
  DashboardData,
  EdgeDevice,
  EventMedia,
  Invitation,
  NotificationItem,
  SafetyEvent,
  StaffMember,
  Zone,
  CopilotSummaryData,
} from "@/types/domain";

export type OperationsView =
  | "overview"
  | "events"
  | "cameras"
  | "edge"
  | "staff"
  | "alerts"
  | "notifications"
  | "metrics"
  | "organization";

const emptyData: DashboardData = {
  organization: null,
  staff: [],
  invitations: [],
  edgeDevices: [],
  pairingCodes: [],
  cameras: [],
  zonesByCamera: {},
  events: [],
  healthByCamera: {},
  alertRules: [],
  notifications: [],
  unreadCount: 0,
  metricsCurrent: null,
  metricsSummary: null,
  metricsTimeseries: null,
  metricsBreakdown: null,
};

function canManage(role: SessionUser["role"]): boolean {
  return role === "owner" || role === "admin";
}

function canRespond(role: SessionUser["role"]): boolean {
  return role === "owner" || role === "admin" || role === "operator";
}

function dateTime(value: string | null): string {
  return value ? new Date(value).toLocaleString() : "Not reported";
}

function statusCount<T extends string>(
  items: { status: T }[],
  status: T,
): number {
  return items.filter((item) => item.status === status).length;
}

function safeMessage(error: unknown, fallback = "The request failed."): string {
  return error instanceof Error ? error.message : fallback;
}
function metadataNumber(
  metadata: Record<string, unknown> | null | undefined,
  key: string,
): number | null {
  const value = metadata?.[key];
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function metadataRecord(
  metadata: Record<string, unknown> | null | undefined,
  key: string,
): Record<string, unknown> | null {
  const value = metadata?.[key];
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    return null;
  }
  return value as Record<string, unknown>;
}

function formatCounts(value: Record<string, unknown> | null): string {
  if (!value) {
    return "Not reported";
  }
  const parts = Object.entries(value).flatMap(([label, count]) => {
    if (typeof count === "number" && count > 0) {
      return [`${label.replace("_", " ")}: ${count}`];
    }
    if (count && typeof count === "object" && !Array.isArray(count)) {
      return Object.entries(count as Record<string, unknown>)
        .filter(
          ([, nestedCount]) =>
            typeof nestedCount === "number" && nestedCount > 0,
        )
        .map(
          ([nestedLabel, nestedCount]) =>
            `${label.replace("_", " ")} ${nestedLabel.replace("_", " ")}: ${nestedCount}`,
        );
    }
    return [];
  });
  return parts.length > 0 ? parts.join(", ") : "0";
}

export function OperationsDashboard({
  session,
  initialView,
}: {
  session: SessionUser;
  initialView: OperationsView;
}) {
  const [view, setView] = useState<OperationsView>(initialView);
  const [data, setData] = useState<DashboardData>(emptyData);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [socketStatus, setSocketStatus] = useState("connecting");

  const refresh = useCallback(async () => {
    const loaded = await loadDashboardData(session.role);
    setData(loaded);
  }, [session.role]);

  const resync = useCallback(() => {
    refresh().catch((caught) => {
      setError(safeMessage(caught, "Unable to resynchronize backend data."));
    });
  }, [refresh]);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    loadDashboardData(session.role, { signal: controller.signal })
      .then(setData)
      .catch((caught) => {
        if (!controller.signal.aborted) {
          setError(safeMessage(caught, "Unable to load backend data."));
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [session.role]);

  useEffect(() => {
    const realtime = new RealtimeClient({
      onStatus: setSocketStatus,
      onResync: () => {
        resync();
      },
      onMessage: (message) => {
        if (
          message.type === "event.created" ||
          message.type === "event.updated" ||
          message.type === "event.media_updated" ||
          message.type === "notification.created" ||
          message.type === "notification.updated" ||
          message.type === "metric.updated"
        ) {
          setNotice(`${message.type.replace(".", " ")} received`);
          resync();
        }
      },
    });
    realtime.connect();
    return () => realtime.close();
  }, [resync]);

  async function runAction(action: () => Promise<unknown>, success: string) {
    setError(null);
    setNotice(null);
    try {
      await action();
      await refresh();
      setNotice(success);
    } catch (caught) {
      setError(safeMessage(caught));
    }
  }

  const systemState =
    !data.organization ||
    data.cameras.some((camera) =>
      ["degraded", "error"].includes(camera.status),
    ) ||
    data.edgeDevices.some((device) => device.status === "degraded")
      ? "degraded"
      : "operational";

  return (
    <section className="grid gap-5">
      <div className="rounded-lg border border-slate-200 bg-white/90 p-5 shadow-sm">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-signal">
              {session.organization.name}
            </p>
            <h1 className="mt-1 text-3xl font-semibold text-ink">
              VISION OS operations
            </h1>
            <p className="mt-2 text-sm text-steel">
              Backend session: {session.first_name} {session.last_name} -{" "}
              {session.role}
            </p>
          </div>
          <div aria-live="polite" className="text-sm text-steel">
            WebSocket:{" "}
            <span className="font-medium text-ink">{socketStatus}</span> -
            System: <span className="font-medium text-ink">{systemState}</span>
          </div>
        </div>

        <nav
          aria-label="Operations sections"
          className="mt-5 flex flex-wrap gap-2"
        >
          {[
            ["overview", "Overview"],
            ["events", "Events"],
            ["cameras", "Cameras"],
            ["edge", "Edge"],
            ["staff", "Staff"],
            ["alerts", "Alert rules"],
            ["notifications", `Notifications (${data.unreadCount})`],
            ["metrics", "Metrics"],
            ["organization", "Organization"],
          ].map(([key, label]) => (
            <button
              key={key}
              className={`rounded-md px-3 py-2 text-sm font-medium focus:outline-none focus:ring-2 focus:ring-signal ${
                view === key
                  ? "bg-slate-900 text-white"
                  : "bg-slate-100 text-steel hover:bg-slate-200"
              }`}
              onClick={() => setView(key as OperationsView)}
              type="button"
            >
              {label}
            </button>
          ))}
        </nav>
      </div>

      <ErrorBanner message={error} />
      {notice ? (
        <div
          aria-live="polite"
          className="rounded-md border border-sky-200 bg-sky-50 p-3 text-sm text-sky-900"
        >
          {notice}
        </div>
      ) : null}
      {loading ? (
        <div className="rounded-lg border border-slate-200 bg-white/90 p-6 text-sm text-steel">
          Loading authenticated backend data...
        </div>
      ) : null}

      {view === "overview" ? <Overview data={data} /> : null}
      {view === "events" ? (
        <Events data={data} role={session.role} runAction={runAction} />
      ) : null}
      {view === "cameras" ? (
        <Cameras data={data} role={session.role} runAction={runAction} />
      ) : null}
      {view === "edge" ? (
        <EdgeDevices data={data} role={session.role} runAction={runAction} />
      ) : null}
      {view === "staff" ? (
        <Staff data={data} role={session.role} runAction={runAction} />
      ) : null}
      {view === "alerts" ? (
        <AlertRules data={data} role={session.role} runAction={runAction} />
      ) : null}
      {view === "notifications" ? (
        <Notifications data={data} runAction={runAction} />
      ) : null}
      {view === "metrics" ? <Metrics data={data} /> : null}
      {view === "organization" ? (
        <Organization data={data} role={session.role} runAction={runAction} />
      ) : null}
    </section>
  );
}

function Overview({ data }: { data: DashboardData }) {
  const activeEvents = data.events.filter((event) =>
    ["new", "acknowledged"].includes(event.status),
  );
  return (
    <div className="grid gap-4 lg:grid-cols-4">
      <MetricCard
        label="Edge online"
        value={statusCount(data.edgeDevices, "online")}
        hint={`${data.edgeDevices.length} registered`}
      />
      <MetricCard
        label="Cameras online"
        value={statusCount(data.cameras, "online")}
        hint={`${data.cameras.length} registered`}
      />
      <MetricCard
        label="Active events"
        value={activeEvents.length}
        hint="new or acknowledged"
      />
      <MetricCard
        label="Unread notifications"
        value={data.unreadCount}
        hint="personal inbox"
      />
      <Panel
        title="Recent events"
        description="REST data is authoritative after reconnect."
      >
        <EventList events={data.events.slice(0, 5)} />
      </Panel>
      <Panel
        title="Anonymous operational metrics"
        description="Counts only, no identity or attendance."
      >
        <MetricsSummary data={data} />
      </Panel>
    </div>
  );
}

function Events({
  data,
  role,
  runAction,
}: {
  data: DashboardData;
  role: SessionUser["role"];
  runAction: RunAction;
}) {
  return (
    <Panel
      title="Events and media"
      description="Real backend events only. Lifecycle changes use CSRF-protected APIs."
    >
      <EventList
        events={data.events}
        actions={(event) => (
          <EventActions event={event} role={role} runAction={runAction} />
        )}
      />
    </Panel>
  );
}

function Cameras({ data, role, runAction }: ViewProps) {
  return (
    <Panel
      title="Cameras and zones"
      description="Safe cloud metadata only. RTSP URLs and camera credentials are never requested here."
    >
      {canManage(role) ? (
        <CameraForm devices={data.edgeDevices} runAction={runAction} />
      ) : (
        <ReadOnlyNotice />
      )}
      <div className="mt-5 grid gap-3">
        {data.cameras.length === 0 ? (
          <EmptyState message="No cameras registered in this organization." />
        ) : null}
        {data.cameras.map((camera) => (
          <CameraCard
            key={camera.id}
            camera={camera}
            edgeDevices={data.edgeDevices}
            role={role}
            runAction={runAction}
            zones={data.zonesByCamera[camera.id] ?? []}
          />
        ))}
      </div>
    </Panel>
  );
}

function EdgeDevices({ data, role, runAction }: ViewProps) {
  const [latestSecret, setLatestSecret] = useState<{
    label: string;
    value: string;
  } | null>(null);
  return (
    <Panel
      title="Edge devices"
      description="Pairing codes and credentials are shown once and never persisted in browser storage."
    >
      {canManage(role) ? (
        <button
          className="rounded-md bg-slate-900 px-4 py-2 text-sm font-semibold text-white"
          onClick={() =>
            void runAction(async () => {
              const created = await visionguardApi.createPairingCode();
              setLatestSecret({ label: "Pairing code", value: created.code });
            }, "Pairing code created.")
          }
          type="button"
        >
          Create pairing code
        </button>
      ) : (
        <ReadOnlyNotice />
      )}
      {latestSecret ? (
        <SensitiveBox label={latestSecret.label} value={latestSecret.value} />
      ) : null}
      <div className="mt-5 grid gap-3">
        {data.edgeDevices.length === 0 ? (
          <EmptyState message="No Edge devices paired." />
        ) : null}
        {data.edgeDevices.map((device) => (
          <EdgeDeviceCard
            key={device.id}
            device={device}
            role={role}
            runAction={runAction}
            setLatestSecret={setLatestSecret}
          />
        ))}
      </div>
    </Panel>
  );
}

function Staff({ data, role, runAction }: ViewProps) {
  return (
    <Panel
      title="Staff and invitations"
      description="Owner/admin management backed by staff APIs."
    >
      {canManage(role) ? (
        <StaffInviteForm runAction={runAction} />
      ) : (
        <ReadOnlyNotice />
      )}
      <div className="mt-5 grid gap-3">
        {data.staff.length === 0 ? (
          <EmptyState message="No staff list available for this role." />
        ) : null}
        {data.staff.map((staff) => (
          <StaffRow
            key={staff.id}
            canEdit={canManage(role)}
            runAction={runAction}
            staff={staff}
          />
        ))}
      </div>
      <h3 className="mt-6 font-semibold text-ink">Invitations</h3>
      <div className="mt-3 grid gap-2">
        {data.invitations.length === 0 ? (
          <EmptyState message="No invitations returned." />
        ) : null}
        {data.invitations.map((invitation) => (
          <InvitationRow
            key={invitation.id}
            canEdit={canManage(role)}
            invitation={invitation}
            runAction={runAction}
          />
        ))}
      </div>
    </Panel>
  );
}

function AlertRules({ data, role, runAction }: ViewProps) {
  const firstRecipient = data.staff.find(
    (staff) => staff.status === "active",
  )?.id;
  return (
    <Panel
      title="Alert rules"
      description="Supported People Intelligence events are person, intrusion, boundary crossing, crowd, and loitering. Channels are in-app and email only."
    >
      {canManage(role) && firstRecipient ? (
        <ActionButton
          label="Create intrusion rule"
          onClick={() =>
            runAction(
              () =>
                visionguardApi.createAlertRule({
                  name: "Restricted-zone intrusion review",
                  event_type: "intrusion",
                  minimum_confidence: 0.5,
                  cooldown_seconds: 60,
                  recipient_user_ids: [firstRecipient],
                  channels: ["in_app", "email"],
                }),
              "Alert rule created.",
            )
          }
        />
      ) : (
        <ReadOnlyNotice />
      )}
      <div className="mt-5 grid gap-3">
        {data.alertRules.length === 0 ? (
          <EmptyState message="No alert rules configured." />
        ) : null}
        {data.alertRules.map((rule) => (
          <AlertRuleRow
            key={rule.id}
            canEdit={canManage(role)}
            rule={rule}
            runAction={runAction}
          />
        ))}
      </div>
    </Panel>
  );
}

function Notifications({
  data,
  runAction,
}: {
  data: DashboardData;
  runAction: RunAction;
}) {
  return (
    <Panel
      title="Personal notifications"
      description="Only notifications for the signed-in staff user are shown."
    >
      <ActionButton
        disabled={data.unreadCount === 0}
        label="Mark all read"
        onClick={() =>
          runAction(
            () => visionguardApi.markAllNotificationsRead(),
            "Notifications marked read.",
          )
        }
      />
      <div className="mt-5 grid gap-3">
        {data.notifications.length === 0 ? (
          <EmptyState message="No personal notifications." />
        ) : null}
        {data.notifications.map((notification) => (
          <NotificationRow
            key={notification.id}
            notification={notification}
            runAction={runAction}
          />
        ))}
      </div>
    </Panel>
  );
}

function Metrics({ data }: { data: DashboardData }) {
  const sources = data.metricsCurrent?.sources ?? [];
  const vehicleRows = data.cameras.map((camera) => {
    const latest = data.healthByCamera[camera.id]?.[0];
    const metadata = latest?.safe_metadata;
    return {
      camera,
      counts: metadataRecord(metadata, "vehicle_visible_by_class"),
      current: metadataNumber(metadata, "vehicles_currently_visible"),
      directions: metadataRecord(metadata, "vehicle_counts_by_class_direction"),
      modelVersion:
        typeof metadata?.vehicle_model_version === "string"
          ? metadata.vehicle_model_version
          : "Not reported",
      observedAt: metadataNumber(metadata, "vehicle_observed_at"),
      occupancy: metadataNumber(metadata, "estimated_parked_occupancy"),
    };
  });
  return (
    <Panel
      title="People and vehicle intelligence metrics"
      description="Anonymous counts, track totals, entries, exits, vehicle classes, and estimated occupancy. No named attendance, licence plates, or identity inference."
    >
      <MetricsSummary data={data} />
      <div className="mt-5 overflow-x-auto">
        <table className="min-w-full text-left text-sm">
          <thead>
            <tr className="border-b">
              <th className="py-2">Camera / zone</th>
              <th>Current visible occupancy</th>
              <th>Active anonymous tracks</th>
              <th>Entries</th>
              <th>Exits</th>
              <th>Estimated occupancy</th>
              <th>Crowd threshold</th>
              <th>Data freshness</th>
              <th>Model version</th>
            </tr>
          </thead>
          <tbody>
            {sources.map((source) => {
              const camera = data.cameras.find(
                (item) => item.id === source.camera_id,
              );
              const zone = source.zone_id
                ? data.zonesByCamera[source.camera_id]?.find(
                    (item) => item.id === source.zone_id,
                  )
                : null;
              const estimated = Math.max(
                0,
                source.entries_today - source.exits_today,
              );
              return (
                <tr
                  key={`${source.camera_id}-${source.zone_id ?? "camera"}`}
                  className="border-b"
                >
                  <td className="py-2">
                    {camera?.name ?? source.camera_id.slice(0, 8)}
                    {zone ? ` / ${zone.name}` : " / full frame"}
                  </td>
                  <td>{source.occupancy ?? "No visible bucket"}</td>
                  <td>{source.occupancy ?? "Not reported"}</td>
                  <td>{source.entries_today}</td>
                  <td>{source.exits_today}</td>
                  <td>{estimated}</td>
                  <td>{zone?.crowd_threshold ?? "Not configured"}</td>
                  <td>{source.occupancy_stale ? "stale" : "current"}</td>
                  <td>not reported</td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {sources.length === 0 ? (
          <EmptyState message="No Edge metrics have been ingested." />
        ) : null}
      </div>

      <div className="mt-8 overflow-x-auto">
        <h3 className="text-base font-semibold text-ink">
          Vehicle intelligence
        </h3>
        <table className="mt-3 min-w-full text-left text-sm">
          <thead>
            <tr className="border-b">
              <th className="py-2">Camera</th>
              <th>Vehicles currently visible</th>
              <th>Visible by class</th>
              <th>Direction counts</th>
              <th>Estimated parked occupancy</th>
              <th>Model version</th>
              <th>Data timestamp</th>
            </tr>
          </thead>
          <tbody>
            {vehicleRows.map((row) => (
              <tr key={row.camera.id} className="border-b">
                <td className="py-2">{row.camera.name}</td>
                <td>{row.current ?? "Not reported"}</td>
                <td>{formatCounts(row.counts)}</td>
                <td>{formatCounts(row.directions)}</td>
                <td>{row.occupancy ?? "Not estimated"}</td>
                <td>{row.modelVersion}</td>
                <td>
                  {row.observedAt
                    ? dateTime(new Date(row.observedAt * 1000).toISOString())
                    : "Not reported"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {vehicleRows.length === 0 ? (
          <EmptyState message="No vehicle camera metadata has been reported." />
        ) : null}
      </div>
    </Panel>
  );
}
function Organization({ data, role, runAction }: ViewProps) {
  const [name, setName] = useState(data.organization?.name ?? "");
  useEffect(
    () => setName(data.organization?.name ?? ""),
    [data.organization?.name],
  );
  return (
    <Panel
      title="Organization settings"
      description="Tenant context comes from the backend session."
    >
      {data.organization ? (
        <dl className="grid gap-3 text-sm sm:grid-cols-2">
          <Info label="Slug" value={data.organization.slug} />
          <Info label="Timezone" value={data.organization.timezone} />
          <Info label="Country" value={data.organization.country} />
          <Info label="Language" value={data.organization.language} />
        </dl>
      ) : (
        <EmptyState message="Organization details could not be loaded." />
      )}
      {canManage(role) ? (
        <form
          className="mt-5 flex flex-wrap gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            void runAction(
              () => visionguardApi.updateOrganization({ name }),
              "Organization updated.",
            );
          }}
        >
          <label className="grid min-w-72 gap-1 text-sm">
            <span>Name</span>
            <input
              className="rounded-md border border-slate-300 px-3 py-2"
              onChange={(event) => setName(event.target.value)}
              value={name}
            />
          </label>
          <button
            className="self-end rounded-md bg-slate-900 px-4 py-2 text-sm font-semibold text-white"
            type="submit"
          >
            Save
          </button>
        </form>
      ) : (
        <ReadOnlyNotice />
      )}
    </Panel>
  );
}

type RunAction = (
  action: () => Promise<unknown>,
  success: string,
) => Promise<void>;
type ViewProps = {
  data: DashboardData;
  role: SessionUser["role"];
  runAction: RunAction;
};

function MetricCard({
  label,
  value,
  hint,
}: {
  label: string;
  value: number;
  hint: string;
}) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white/90 p-5">
      <p className="text-sm text-steel">{label}</p>
      <p className="mt-2 text-3xl font-semibold text-ink">{value}</p>
      <p className="mt-1 text-xs text-steel">{hint}</p>
    </div>
  );
}

function EventCopilotSummary({ eventId }: { eventId: string }) {
  const [summary, setSummary] = useState<CopilotSummaryData | null>(null);
  const [loading, setLoading] = useState(false);
  const [status, setStatus] = useState<
    "idle" | "success" | "unavailable" | "error"
  >("idle");
  const [errorMessage, setErrorMessage] = useState("");

  const handleGenerate = async (force = false) => {
    setLoading(true);
    setStatus("idle");
    setErrorMessage("");
    try {
      const response = await visionguardApi.generateCopilotSummary(
        eventId,
        force,
      );
      setSummary(response);
      setStatus("success");
    } catch (err: any) {
      if (err?.code === "COPILOT_UNAVAILABLE" || err?.status === 503) {
        setStatus("unavailable");
      } else {
        setStatus("error");
        setErrorMessage(err?.message || "Failed to generate AI summary.");
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mt-3 border-t border-slate-100 pt-3">
      {status === "idle" && !loading ? (
        <button
          onClick={() => handleGenerate(false)}
          className="text-sky-850 rounded-md bg-sky-50 px-3 py-1.5 text-xs font-semibold transition-colors hover:bg-sky-100"
          type="button"
        >
          Generate AI Summary
        </button>
      ) : null}

      {loading ? (
        <div className="flex items-center gap-2 text-xs text-steel">
          <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-sky-600 border-t-transparent"></span>
          Analyzing safety event...
        </div>
      ) : null}

      {status === "unavailable" ? (
        <div className="rounded-md border border-amber-100 bg-amber-50 p-2.5 text-xs text-amber-800">
          AI Copilot provider is currently offline or unavailable. Please try
          again later.
        </div>
      ) : null}

      {status === "error" ? (
        <div className="flex flex-col gap-1.5 rounded-md border border-red-100 bg-red-50 p-2.5 text-xs text-red-700">
          <span>Failed to generate AI summary: {errorMessage}</span>
          <button
            onClick={() => handleGenerate(true)}
            className="text-left font-semibold text-red-800 underline transition-colors hover:text-red-900"
            type="button"
          >
            Retry
          </button>
        </div>
      ) : null}

      {status === "success" && summary ? (
        <div className="flex flex-col gap-3 rounded-md border border-slate-200 bg-slate-50 p-3.5 text-xs text-slate-800">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-slate-700">
              AI Safety Summary
            </span>
            <span
              className={`rounded px-2 py-0.5 text-[10px] font-bold uppercase text-white ${
                summary.severity === "critical" || summary.severity === "high"
                  ? "bg-red-500"
                  : summary.severity === "medium"
                    ? "bg-amber-500"
                    : "bg-sky-600"
              }`}
            >
              {summary.severity} severity
            </span>
          </div>

          <p className="text-sm font-medium leading-relaxed text-slate-900">
            {summary.summary}
          </p>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <span className="mb-1 block font-semibold text-slate-600">
                Trigger Explanation
              </span>
              <ul className="flex list-inside list-disc flex-col gap-0.5 pl-1 text-steel">
                {summary.trigger_explanation.map((item, idx) => (
                  <li key={idx}>{item}</li>
                ))}
              </ul>
            </div>
            <div>
              <span className="mb-1 block font-semibold text-slate-600">
                Recommended Actions
              </span>
              <ul className="flex list-inside list-disc flex-col gap-0.5 pl-1 text-steel">
                {summary.recommended_actions.map((item, idx) => (
                  <li key={idx}>{item}</li>
                ))}
              </ul>
            </div>
          </div>

          <div className="grid gap-3 border-t border-slate-200 pt-3 sm:grid-cols-2">
            <div>
              <span className="mb-1 block font-semibold text-slate-600">
                Limitations
              </span>
              <ul className="flex list-inside list-disc flex-col gap-0.5 pl-1 text-steel">
                {summary.limitations.map((item, idx) => (
                  <li key={idx}>{item}</li>
                ))}
              </ul>
            </div>
            <div>
              <span className="mb-1 block font-semibold text-slate-600">
                Confidence Note
              </span>
              <p className="italic leading-normal text-steel">
                {summary.confidence_note}
              </p>
            </div>
          </div>

          <div className="mt-1 flex items-center justify-between border-t border-slate-200 pt-2 text-[10px] text-steel">
            <span>AI-generated advisory Ã¢â‚¬â€ verify before acting.</span>
            <button
              onClick={() => handleGenerate(true)}
              className="hover:text-sky-850 font-semibold text-sky-700 underline transition-colors"
              type="button"
            >
              Regenerate
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function EventList({
  events,
  actions,
}: {
  events: SafetyEvent[];
  actions?: (event: SafetyEvent) => ReactNode;
}) {
  if (events.length === 0) {
    return <EmptyState message="No events returned by the backend." />;
  }
  return (
    <div className="mt-4 grid gap-3">
      {events.map((event) => (
        <article
          key={event.id}
          className="rounded-md border border-slate-200 p-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="font-semibold capitalize text-ink">
                {event.event_type.replace("_", " ")}
              </h3>
              <p className="text-sm text-steel">
                {dateTime(event.occurred_at)} - confidence{" "}
                {Math.round(event.confidence * 100)}%
              </p>
            </div>
            <StatusPill value={event.status} />
          </div>
          <p className="mt-2 text-sm text-steel">
            Camera {event.camera_id.slice(0, 8)} - media {event.media.length} -
            actions {event.actions.length}
          </p>
          {event.media.length > 0 ? <MediaList event={event} /> : null}
          {actions ? (
            <div className="mt-3 flex flex-wrap gap-2">{actions(event)}</div>
          ) : null}
          <EventCopilotSummary eventId={event.id} />
        </article>
      ))}
    </div>
  );
}

function EventActions({
  event,
  role,
  runAction,
}: {
  event: SafetyEvent;
  role: SessionUser["role"];
  runAction: RunAction;
}) {
  const unauthorized = !canRespond(role);
  return (
    <>
      <ActionButton
        disabled={unauthorized || event.status !== "new"}
        label="Acknowledge"
        onClick={() =>
          runAction(
            () => visionguardApi.acknowledgeEvent(event.id),
            "Event acknowledged.",
          )
        }
        title={unauthorized ? "Viewer accounts are read-only." : undefined}
      />
      <ActionButton
        disabled={
          unauthorized ||
          event.status === "resolved" ||
          event.status === "false_positive"
        }
        label="Resolve"
        onClick={() =>
          runAction(
            () => visionguardApi.resolveEvent(event.id),
            "Event resolved.",
          )
        }
        title={unauthorized ? "Viewer accounts are read-only." : undefined}
      />
      <ActionButton
        disabled={unauthorized || event.status === "false_positive"}
        label="False positive"
        onClick={() =>
          runAction(
            () =>
              visionguardApi.falsePositiveEvent(event.id, "operator_review"),
            "Event marked false positive.",
          )
        }
        title={unauthorized ? "Viewer accounts are read-only." : undefined}
      />
      <EventFeedbackControls disabled={unauthorized} eventId={event.id} />
    </>
  );
}

function MediaList({ event }: { event: SafetyEvent }) {
  const [access, setAccess] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="mt-3 grid gap-2">
      {event.media.map((media) => (
        <div key={media.id} className="rounded-md bg-slate-50 p-3 text-sm">
          <span className="capitalize">{media.media_type}</span> -{" "}
          {media.upload_status}
          <button
            className="ml-3 rounded-md border border-slate-300 px-2 py-1 text-xs font-medium"
            onClick={async () => {
              try {
                const result = await visionguardApi.mediaAccess(
                  event.id,
                  media.id,
                );
                setAccess((current) => ({
                  ...current,
                  [media.id]: result.access_url,
                }));
              } catch {
                setError("Media access expired or unavailable.");
              }
            }}
            type="button"
          >
            Request authorized access
          </button>
          {access[media.id] ? (
            <MediaPreview media={media} url={access[media.id]} />
          ) : null}
        </div>
      ))}
      {error ? <p className="text-sm text-red-700">{error}</p> : null}
    </div>
  );
}

function MediaPreview({ media, url }: { media: EventMedia; url: string }) {
  if (media.media_type === "snapshot") {
    return (
      // Signed event-media URLs are short-lived and not compatible with static Next image config.
      // eslint-disable-next-line @next/next/no-img-element
      <img
        alt="Authorized event snapshot"
        className="mt-2 max-h-72 rounded-md"
        src={url}
      />
    );
  }
  return (
    <video className="mt-2 max-h-72 rounded-md" controls src={url}>
      Clip is unavailable.
    </video>
  );
}

function CameraCard({
  camera,
  edgeDevices,
  role,
  runAction,
  zones,
}: {
  camera: Camera;
  edgeDevices: EdgeDevice[];
  role: SessionUser["role"];
  runAction: RunAction;
  zones: Zone[];
}) {
  const edge = edgeDevices.find(
    (device) => device.id === camera.edge_device_id,
  );
  return (
    <article className="rounded-md border border-slate-200 p-4">
      <div className="flex flex-wrap justify-between gap-2">
        <div>
          <h3 className="font-semibold text-ink">{camera.name}</h3>
          <p className="text-sm text-steel">
            {camera.location_name ?? "No location"} - last health{" "}
            {dateTime(camera.last_health_report_at)}
          </p>
        </div>
        <StatusPill value={camera.status} />
      </div>
      <p className="mt-2 text-sm text-steel">
        Assigned Edge: {edge?.display_name ?? camera.edge_device_id.slice(0, 8)}
      </p>
      <CameraLiveWorkspace camera={camera} canEdit={canManage(role)} />
      <ZoneList
        camera={camera}
        canEdit={canManage(role)}
        runAction={runAction}
        zones={zones}
      />
      {canManage(role) ? (
        <div className="mt-3 flex gap-2">
          <ActionButton
            label={camera.enabled ? "Deactivate" : "Reactivate"}
            onClick={() =>
              runAction(
                () =>
                  camera.enabled
                    ? visionguardApi.deactivateCamera(camera.id)
                    : visionguardApi.reactivateCamera(camera.id),
                "Camera state updated.",
              )
            }
          />
        </div>
      ) : null}
    </article>
  );
}

function CameraForm({
  devices,
  runAction,
}: {
  devices: EdgeDevice[];
  runAction: RunAction;
}) {
  const firstDevice = devices.find((device) => device.status !== "revoked");
  const [name, setName] = useState("");
  return (
    <form
      className="grid gap-3 rounded-md bg-slate-50 p-4 sm:grid-cols-[1fr_1fr_auto]"
      onSubmit={(event) => {
        event.preventDefault();
        if (!firstDevice || !name.trim()) {
          return;
        }
        void runAction(
          () =>
            visionguardApi.createCamera({
              edge_device_id: firstDevice.id,
              location_name: "Configured in cloud UI",
              name,
            }),
          "Camera created.",
        );
        setName("");
      }}
    >
      <label className="grid gap-1 text-sm">
        <span>Camera name</span>
        <input
          className="rounded-md border border-slate-300 px-3 py-2"
          onChange={(event) => setName(event.target.value)}
          required
          value={name}
        />
      </label>
      <p className="self-end text-sm text-steel">
        Assigned to {firstDevice?.display_name ?? "no available Edge device"}
      </p>
      <button
        className="self-end rounded-md bg-slate-900 px-4 py-2 text-sm font-semibold text-white disabled:opacity-60"
        disabled={!firstDevice}
        type="submit"
      >
        Create
      </button>
    </form>
  );
}

function ZoneList({
  camera,
  zones,
  canEdit,
  runAction,
}: {
  camera: Camera;
  zones: Zone[];
  canEdit: boolean;
  runAction: RunAction;
}) {
  return (
    <div className="mt-3">
      <h4 className="text-sm font-semibold text-ink">Zones</h4>
      <div className="mt-2 flex flex-wrap gap-2">
        {zones.length === 0 ? (
          <span className="text-sm text-steel">No zones.</span>
        ) : null}
        {zones.map((zone) => (
          <span
            key={zone.id}
            className="rounded-md border border-slate-200 px-2 py-1 text-xs"
          >
            {zone.name} - {zone.zone_type}
          </span>
        ))}
      </div>
      {canEdit ? (
        <button
          className="mt-3 rounded-md border border-slate-300 px-3 py-2 text-sm font-medium"
          onClick={() =>
            runAction(
              () =>
                visionguardApi.createZone(camera.id, {
                  name: `Restricted ${zones.length + 1}`,
                  normalized_polygon: [
                    { x: 0.1, y: 0.1 },
                    { x: 0.8, y: 0.1 },
                    { x: 0.8, y: 0.8 },
                  ],
                  zone_type: "restricted",
                }),
              "Zone created with normalized coordinates.",
            )
          }
          type="button"
        >
          Add restricted zone
        </button>
      ) : null}
    </div>
  );
}

function EdgeDeviceCard({
  device,
  role,
  runAction,
  setLatestSecret,
}: {
  device: EdgeDevice;
  role: SessionUser["role"];
  runAction: RunAction;
  setLatestSecret: (value: { label: string; value: string } | null) => void;
}) {
  return (
    <article className="rounded-md border border-slate-200 p-4">
      <div className="flex flex-wrap justify-between gap-2">
        <h3 className="font-semibold text-ink">{device.display_name}</h3>
        <StatusPill value={device.status} />
      </div>
      <p className="mt-2 text-sm text-steel">
        Last heartbeat {dateTime(device.last_heartbeat_at)} - queue{" "}
        {device.queue_depth ?? 0}
      </p>
      {canManage(role) ? (
        <div className="mt-3 flex flex-wrap gap-2">
          <ActionButton
            label="Rotate credential"
            onClick={() => {
              if (
                window.confirm(
                  "Rotate this Edge credential? The new value is shown once.",
                )
              ) {
                void runAction(async () => {
                  const rotated = await visionguardApi.rotateEdgeCredential(
                    device.id,
                  );
                  setLatestSecret({
                    label: "Rotated Edge credential",
                    value: rotated.credential,
                  });
                }, "Credential rotated.");
              }
            }}
          />
          <ActionButton
            label="Revoke device"
            onClick={() => {
              if (window.confirm("Revoke this Edge device?")) {
                void runAction(
                  () => visionguardApi.revokeEdgeDevice(device.id),
                  "Device revoked.",
                );
              }
            }}
          />
        </div>
      ) : null}
    </article>
  );
}

function StaffInviteForm({ runAction }: { runAction: RunAction }) {
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<"admin" | "operator" | "viewer">("viewer");
  return (
    <form
      className="grid gap-3 rounded-md bg-slate-50 p-4 sm:grid-cols-[1fr_160px_auto]"
      onSubmit={(event) => {
        event.preventDefault();
        void runAction(
          () => visionguardApi.inviteStaff({ email, role }),
          "Invitation created.",
        );
        setEmail("");
      }}
    >
      <label className="grid gap-1 text-sm">
        <span>Email</span>
        <input
          className="rounded-md border border-slate-300 px-3 py-2"
          onChange={(event) => setEmail(event.target.value)}
          required
          type="email"
          value={email}
        />
      </label>
      <label className="grid gap-1 text-sm">
        <span>Role</span>
        <select
          className="rounded-md border border-slate-300 px-3 py-2"
          onChange={(event) =>
            setRole(event.target.value as "admin" | "operator" | "viewer")
          }
          value={role}
        >
          <option value="viewer">Viewer</option>
          <option value="operator">Operator</option>
          <option value="admin">Admin</option>
        </select>
      </label>
      <button
        className="self-end rounded-md bg-slate-900 px-4 py-2 text-sm font-semibold text-white"
        type="submit"
      >
        Invite
      </button>
    </form>
  );
}

function StaffRow({
  staff,
  canEdit,
  runAction,
}: {
  staff: StaffMember;
  canEdit: boolean;
  runAction: RunAction;
}) {
  return (
    <div className="rounded-md border border-slate-200 p-4">
      <div className="flex flex-wrap justify-between gap-2">
        <span className="font-medium">
          {staff.first_name} {staff.last_name}
        </span>
        <StatusPill value={`${staff.role} - ${staff.status}`} />
      </div>
      <p className="mt-1 text-sm text-steel">{staff.email}</p>
      {canEdit && staff.role !== "owner" ? (
        <div className="mt-3 flex gap-2">
          <ActionButton
            label={staff.status === "active" ? "Deactivate" : "Reactivate"}
            onClick={() =>
              runAction(
                () =>
                  staff.status === "active"
                    ? visionguardApi.deactivateStaff(staff.id)
                    : visionguardApi.reactivateStaff(staff.id),
                "Staff status updated.",
              )
            }
          />
        </div>
      ) : null}
    </div>
  );
}

function InvitationRow({
  invitation,
  canEdit,
  runAction,
}: {
  invitation: Invitation;
  canEdit: boolean;
  runAction: RunAction;
}) {
  return (
    <div className="rounded-md border border-slate-200 p-3 text-sm">
      {invitation.email} - {invitation.role} - {invitation.status}
      {invitation.invitation_url ? (
        <SensitiveBox
          label="Invitation URL"
          value={invitation.invitation_url}
        />
      ) : null}
      {canEdit && invitation.status === "pending" ? (
        <div className="mt-2">
          <ActionButton
            label="Revoke"
            onClick={() =>
              runAction(
                () => visionguardApi.revokeInvitation(invitation.id),
                "Invitation revoked.",
              )
            }
          />
        </div>
      ) : null}
    </div>
  );
}

function AlertRuleRow({
  rule,
  canEdit,
  runAction,
}: {
  rule: AlertRule;
  canEdit: boolean;
  runAction: RunAction;
}) {
  return (
    <div className="rounded-md border border-slate-200 p-4">
      <div className="flex flex-wrap justify-between gap-2">
        <span className="font-semibold">{rule.name}</span>
        <StatusPill value={rule.enabled ? "enabled" : "disabled"} />
      </div>
      <p className="mt-1 text-sm text-steel">
        {rule.event_type} - channels {rule.channels.join(", ")} - cooldown{" "}
        {rule.cooldown_seconds}s
      </p>
      {canEdit ? (
        <ActionButton
          label={rule.enabled ? "Deactivate" : "Reactivate"}
          onClick={() =>
            runAction(
              () => visionguardApi.setAlertRuleEnabled(rule.id, !rule.enabled),
              "Alert rule updated.",
            )
          }
        />
      ) : null}
    </div>
  );
}

function NotificationRow({
  notification,
  runAction,
}: {
  notification: NotificationItem;
  runAction: RunAction;
}) {
  return (
    <div className="rounded-md border border-slate-200 p-4">
      <div className="flex flex-wrap justify-between gap-2">
        <span className="font-semibold">{notification.title}</span>
        <StatusPill value={notification.status} />
      </div>
      <p className="mt-1 text-sm text-steel">{notification.body}</p>
      {notification.status === "unread" ? (
        <ActionButton
          label="Mark read"
          onClick={() =>
            runAction(
              () => visionguardApi.markNotificationRead(notification.id),
              "Notification marked read.",
            )
          }
        />
      ) : null}
    </div>
  );
}

function MetricsSummary({ data }: { data: DashboardData }) {
  const summary = data.metricsSummary;
  return (
    <div className="mt-4 grid gap-3 sm:grid-cols-3">
      <MetricCard
        label="Avg visible occupancy"
        value={summary?.occupancy_average ?? 0}
        hint={summary ? "anonymous counts" : "no data"}
      />
      <MetricCard
        label="Entries"
        value={summary?.total_entries ?? 0}
        hint="last 24 hours"
      />
      <MetricCard
        label="Exits"
        value={summary?.total_exits ?? 0}
        hint="last 24 hours"
      />
    </div>
  );
}

function StatusPill({ value }: { value: string }) {
  return (
    <span className="inline-flex rounded-full border border-slate-300 px-2 py-1 text-xs font-medium capitalize text-steel">
      {value.replace("_", " ")}
    </span>
  );
}

function ErrorBanner({ message }: { message: string | null }) {
  if (!message) {
    return null;
  }
  return (
    <div
      className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-900"
      role="alert"
    >
      {message}
    </div>
  );
}

function Panel({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <section className="rounded-lg border border-slate-200 bg-white/90 p-5 shadow-sm">
      <h2 className="text-xl font-semibold text-ink">{title}</h2>
      <p className="mt-1 text-sm text-steel">{description}</p>
      <div className="mt-4">{children}</div>
    </section>
  );
}

function ActionButton({
  label,
  onClick,
  disabled,
  title,
}: {
  label: string;
  onClick: () => void;
  disabled?: boolean;
  title?: string;
}) {
  return (
    <button
      className="mt-2 rounded-md border border-slate-300 px-3 py-2 text-sm font-medium text-steel hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
      disabled={disabled}
      onClick={onClick}
      title={title}
      type="button"
    >
      {label}
    </button>
  );
}

function EmptyState({ message }: { message: string }) {
  return (
    <p className="mt-4 rounded-md bg-slate-50 p-3 text-sm text-steel">
      {message}
    </p>
  );
}

function ReadOnlyNotice() {
  return (
    <p className="rounded-md bg-slate-50 p-3 text-sm text-steel">
      Your role can view this area. Backend authorization blocks management
      actions.
    </p>
  );
}

function SensitiveBox({ label, value }: { label: string; value: string }) {
  return (
    <div className="mt-3 rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">
      <p className="font-medium">
        {label} shown once. Do not store it in browser storage or logs.
      </p>
      <code className="mt-2 block break-all rounded bg-white p-2">{value}</code>
    </div>
  );
}

function Info({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="font-medium text-ink">{label}</dt>
      <dd className="text-steel">{value}</dd>
    </div>
  );
}
