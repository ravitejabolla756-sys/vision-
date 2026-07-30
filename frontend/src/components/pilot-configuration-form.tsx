"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { loadDashboardData, visionguardApi } from "@/lib/visionguard-api";
import { pilotApi } from "@/lib/pilot-api";
import type { DashboardData } from "@/types/domain";
import type {
  PilotHardwareProfile,
  PilotWorkspace,
  PilotWorkspaceUpsert,
  Site,
} from "@/types/pilot";

const emptyResources: DashboardData = {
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
};

function numberValue(form: FormData, name: string): number {
  return Number(form.get(name));
}

function csv(value: FormDataEntryValue | null): string[] {
  return String(value ?? "")
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

export function PilotConfigurationForm({
  role,
  existing,
  onSaved,
}: {
  role: string;
  existing: PilotWorkspace | null;
  onSaved: (workspace: PilotWorkspace) => void;
}) {
  const [resources, setResources] = useState(emptyResources);
  const [sites, setSites] = useState<Site[]>([]);
  const [siteId, setSiteId] = useState(existing?.site_id ?? "");
  const [edgeId, setEdgeId] = useState(existing?.edge_device_id ?? "");
  const [cameraIds, setCameraIds] = useState(existing?.camera_ids ?? []);
  const [operatorIds, setOperatorIds] = useState(
    existing?.responsible_operator_ids ?? [],
  );
  const [newSite, setNewSite] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [data, siteItems] = await Promise.all([
      loadDashboardData(role),
      pilotApi.listSites(),
    ]);
    setResources(data);
    setSites(siteItems);
  }, [role]);

  useEffect(() => {
    void load().catch((error: unknown) =>
      setMessage(
        error instanceof Error ? error.message : "Resources failed to load.",
      ),
    );
  }, [load]);

  const edgeCameras = useMemo(
    () =>
      resources.cameras.filter(
        (camera) => camera.edge_device_id === edgeId && camera.enabled,
      ),
    [edgeId, resources.cameras],
  );
  const eligibleCameras = edgeCameras.filter(
    (camera) => camera.site_id === siteId,
  );

  const toggle = (
    id: string,
    current: string[],
    setCurrent: (value: string[]) => void,
    maximum?: number,
  ) => {
    if (current.includes(id)) {
      setCurrent(current.filter((item) => item !== id));
    } else if (!maximum || current.length < maximum) {
      setCurrent([...current, id]);
    }
  };

  const createSite = async () => {
    if (!newSite.trim()) return;
    setBusy(true);
    try {
      const created = await pilotApi.createSite(newSite.trim());
      setSites([...sites, created]);
      setSiteId(created.id);
      setNewSite("");
      setMessage("Site created from recorded customer configuration.");
    } catch (error) {
      setMessage(
        error instanceof Error ? error.message : "Site creation failed.",
      );
    } finally {
      setBusy(false);
    }
  };

  const assignCamera = async (cameraId: string) => {
    if (!siteId) return;
    setBusy(true);
    try {
      await visionguardApi.updateCamera(cameraId, { site_id: siteId });
      await load();
      setMessage("Camera metadata assigned to the selected site.");
    } catch (error) {
      setMessage(
        error instanceof Error ? error.message : "Camera update failed.",
      );
    } finally {
      setBusy(false);
    }
  };

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const hardware: PilotHardwareProfile = {
      profile: String(
        form.get("hardware_profile"),
      ) as PilotHardwareProfile["profile"],
      cpu: String(form.get("cpu")).trim(),
      accelerator: String(form.get("accelerator")).trim() || null,
      ram_gb: numberValue(form, "ram_gb") || null,
      operating_system: String(form.get("operating_system")).trim(),
    };
    const body: PilotWorkspaceUpsert = {
      name: String(form.get("name")).trim(),
      status: String(form.get("status")) as PilotWorkspaceUpsert["status"],
      conversion_state: String(
        form.get("conversion_state"),
      ) as PilotWorkspaceUpsert["conversion_state"],
      site_id: siteId,
      edge_device_id: edgeId,
      camera_ids: cameraIds,
      responsible_operator_ids: operatorIds,
      enabled_detection_packs: csv(form.get("packs")),
      retention_policy: {
        snapshot_days: numberValue(form, "snapshot_days"),
        clip_days: numberValue(form, "clip_days"),
        metadata_days: numberValue(form, "metadata_days"),
      },
      notification_policy: {
        channels: [
          "in_app",
          ...(form.get("email") ? (["email"] as const) : []),
        ],
        critical_events_immediate: true,
        response_target_minutes: numberValue(form, "response_target_minutes"),
      },
      hardware_profile: hardware,
      known_limitations: csv(form.get("known_limitations")),
      start_date: String(form.get("start_date")),
      end_date: String(form.get("end_date")),
    };

    setBusy(true);
    try {
      const saved = await pilotApi.upsertWorkspace(body);
      onSaved(saved);
      setMessage("Pilot workspace saved.");
    } catch (error) {
      setMessage(
        error instanceof Error ? error.message : "Pilot configuration failed.",
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <form
      className="space-y-5 rounded-lg border border-slate-200 bg-white p-6 shadow-sm"
      onSubmit={submit}
    >
      <div>
        <p className="text-xs font-semibold uppercase tracking-wide text-signal">
          Recorded configuration
        </p>
        <h2 className="mt-1 text-xl font-semibold text-ink">
          {existing
            ? "Update pilot workspace"
            : "Configure the pilot workspace"}
        </h2>
        <p className="mt-1 text-sm text-steel">
          Select only real organization resources. Nothing is seeded or
          inferred.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <Field label="Pilot name">
          <input
            className="input"
            defaultValue={existing?.name}
            name="name"
            required
          />
        </Field>
        <Field label="Pilot state">
          <select
            className="input"
            defaultValue={existing?.status ?? "draft"}
            name="status"
          >
            {[
              "draft",
              "scheduled",
              "active",
              "paused",
              "completed",
              "cancelled",
            ].map((value) => (
              <option key={value}>{value}</option>
            ))}
          </select>
        </Field>
        <Field label="Start date">
          <input
            className="input"
            defaultValue={existing?.start_date}
            name="start_date"
            required
            type="date"
          />
        </Field>
        <Field label="End date">
          <input
            className="input"
            defaultValue={existing?.end_date}
            name="end_date"
            required
            type="date"
          />
        </Field>
      </div>

      <section className="space-y-3">
        <h3 className="font-semibold text-ink">Site and Edge Agent</h3>
        <div className="grid gap-3 md:grid-cols-2">
          <select
            className="input"
            onChange={(e) => {
              setSiteId(e.target.value);
              setCameraIds([]);
            }}
            required
            value={siteId}
          >
            <option value="">Select a real site</option>
            {sites.map((site) => (
              <option key={site.id} value={site.id}>
                {site.name}
              </option>
            ))}
          </select>
          <select
            className="input"
            onChange={(e) => {
              setEdgeId(e.target.value);
              setCameraIds([]);
            }}
            required
            value={edgeId}
          >
            <option value="">Select the paired Edge Agent</option>
            {resources.edgeDevices
              .filter(
                (item) =>
                  item.pairing_status === "paired" && item.status !== "revoked",
              )
              .map((edge) => (
                <option key={edge.id} value={edge.id}>
                  {edge.display_name}
                </option>
              ))}
          </select>
        </div>
        <div className="flex gap-2">
          <input
            className="input flex-1"
            onChange={(e) => setNewSite(e.target.value)}
            placeholder="Create a real site"
            value={newSite}
          />
          <button
            className="button-secondary"
            disabled={busy || !newSite.trim()}
            onClick={() => void createSite()}
            type="button"
          >
            Create site
          </button>
        </div>
      </section>

      <Checklist
        label={`Pilot cameras (${cameraIds.length}/2–5)`}
        items={eligibleCameras.map((item) => ({
          id: item.id,
          label: `${item.name} · ${item.status}`,
        }))}
        selected={cameraIds}
        onToggle={(id) => toggle(id, cameraIds, setCameraIds, 5)}
      />
      {siteId &&
      edgeId &&
      edgeCameras.some((item) => item.site_id !== siteId) ? (
        <div className="rounded-md bg-amber-50 p-3 text-sm text-amber-900">
          <p className="font-semibold">Camera metadata needs this site</p>
          {edgeCameras
            .filter((item) => item.site_id !== siteId)
            .map((camera) => (
              <button
                className="mr-2 mt-2 underline"
                disabled={busy}
                key={camera.id}
                onClick={() => void assignCamera(camera.id)}
                type="button"
              >
                Assign {camera.name}
              </button>
            ))}
        </div>
      ) : null}
      <Checklist
        label="Responsible operators"
        items={resources.staff
          .filter((item) => item.status === "active")
          .map((item) => ({
            id: item.id,
            label: `${item.first_name} ${item.last_name} · ${item.role}`,
          }))}
        selected={operatorIds}
        onToggle={(id) => toggle(id, operatorIds, setOperatorIds)}
      />

      <div className="grid gap-4 md:grid-cols-2">
        <Field label="Detection packs (comma separated)">
          <input
            className="input"
            defaultValue={existing?.enabled_detection_packs.join(", ")}
            name="packs"
            required
          />
        </Field>
        <Field label="Response target (minutes)">
          <input
            className="input"
            defaultValue={
              existing?.notification_policy.response_target_minutes ?? 15
            }
            min="1"
            name="response_target_minutes"
            required
            type="number"
          />
        </Field>
        <Field label="Snapshot retention policy metadata (days)">
          <input
            className="input"
            defaultValue={existing?.retention_policy.snapshot_days ?? 30}
            min="1"
            name="snapshot_days"
            required
            type="number"
          />
        </Field>
        <Field label="Clip retention policy metadata (days)">
          <input
            className="input"
            defaultValue={existing?.retention_policy.clip_days ?? 14}
            min="1"
            name="clip_days"
            required
            type="number"
          />
        </Field>
        <Field label="Event metadata retention policy (days)">
          <input
            className="input"
            defaultValue={existing?.retention_policy.metadata_days ?? 90}
            min="1"
            name="metadata_days"
            required
            type="number"
          />
        </Field>
        <label className="flex items-center gap-2 self-end pb-2 text-sm text-ink">
          <input
            defaultChecked={existing?.notification_policy.channels.includes(
              "email",
            )}
            name="email"
            type="checkbox"
          />
          Email notifications (in-app is always enabled)
        </label>
      </div>

      <p className="text-xs leading-5 text-steel">
        Retention values above are recorded policy metadata only. They do not
        prove that automatic media deletion or retention enforcement is active.
      </p>

      <div className="grid gap-4 md:grid-cols-2">
        <Field label="Hardware profile">
          <select
            className="input"
            defaultValue={existing?.hardware_profile.profile ?? "cpu"}
            name="hardware_profile"
          >
            <option value="cpu">CPU</option>
            <option value="intel_openvino">Intel iGPU / OpenVINO</option>
            <option value="nvidia_cuda">
              NVIDIA CUDA (configuration only; unvalidated)
            </option>
            <option value="nvidia_tensorrt_future">TensorRT future path</option>
          </select>
          <span className="text-xs font-normal leading-5 text-steel">
            Hardware selections record intended configuration. They do not prove
            that an NVIDIA provider executed successfully on this deployment.
          </span>
        </Field>
        <Field label="CPU">
          <input
            className="input"
            defaultValue={existing?.hardware_profile.cpu}
            name="cpu"
            required
          />
        </Field>
        <Field label="Accelerator (optional)">
          <input
            className="input"
            defaultValue={existing?.hardware_profile.accelerator ?? ""}
            name="accelerator"
          />
        </Field>
        <Field label="RAM GB (optional)">
          <input
            className="input"
            defaultValue={existing?.hardware_profile.ram_gb ?? ""}
            min="1"
            name="ram_gb"
            type="number"
          />
        </Field>
        <Field label="Operating system">
          <input
            className="input"
            defaultValue={existing?.hardware_profile.operating_system}
            name="operating_system"
            required
          />
        </Field>
        <Field label="Conversion state">
          <select
            className="input"
            defaultValue={existing?.conversion_state ?? "not_assessed"}
            name="conversion_state"
          >
            {[
              "not_assessed",
              "evaluating",
              "extension_requested",
              "converted",
              "not_converted",
            ].map((value) => (
              <option key={value}>{value}</option>
            ))}
          </select>
        </Field>
      </div>
      <Field label="Known limitations (comma separated)">
        <input
          className="input"
          defaultValue={existing?.known_limitations.join(", ")}
          name="known_limitations"
        />
      </Field>

      {message ? (
        <p aria-live="polite" className="text-sm text-steel">
          {message}
        </p>
      ) : null}
      <button
        className="button-primary"
        disabled={busy || cameraIds.length < 2 || operatorIds.length < 1}
        type="submit"
      >
        {busy ? "Saving…" : "Save measured pilot"}
      </button>
    </form>
  );
}

function Field({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <label className="grid gap-1 text-sm font-medium text-ink">
      {label}
      {children}
    </label>
  );
}

function Checklist({
  label,
  items,
  selected,
  onToggle,
}: {
  label: string;
  items: { id: string; label: string }[];
  selected: string[];
  onToggle: (id: string) => void;
}) {
  return (
    <fieldset className="rounded-md border border-slate-200 p-3">
      <legend className="px-1 text-sm font-semibold text-ink">{label}</legend>
      {items.length ? (
        <div className="grid gap-2 sm:grid-cols-2">
          {items.map((item) => (
            <label
              className="flex items-center gap-2 text-sm text-steel"
              key={item.id}
            >
              <input
                checked={selected.includes(item.id)}
                onChange={() => onToggle(item.id)}
                type="checkbox"
              />
              {item.label}
            </label>
          ))}
        </div>
      ) : (
        <p className="text-sm text-steel">No eligible recorded resources.</p>
      )}
    </fieldset>
  );
}
