"use client";

import { useCallback, useEffect, useState } from "react";

import { visionguardApi } from "@/lib/visionguard-api";
import type {
  EventFeedbackCategory,
  ModelDashboard,
  ModelDashboardItem,
  ModelDeploymentAssignment,
  ModelPerformanceReport,
} from "@/types/domain";

const feedbackLabels: Record<EventFeedbackCategory, string> = {
  correct: "Correct",
  false_positive: "False positive",
  wrong_count: "Wrong count",
  missed_context: "Missed context",
  wrong_event_type: "Wrong event type",
  uncertain: "Uncertain",
  poor_media: "Poor media",
  model_failure: "Model failure",
};

function measured(
  value: number | null,
  format?: (value: number) => string,
): string {
  if (value === null) return "Not measured";
  return format ? format(value) : value.toLocaleString();
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
      <dt className="text-xs font-semibold uppercase tracking-wide text-steel">
        {label}
      </dt>
      <dd className="mt-1 text-sm font-semibold text-ink">{value}</dd>
    </div>
  );
}

function ModelCard({ item }: { item: ModelDashboardItem }) {
  const report = item.latest_report;
  return (
    <article className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-signal">
            {item.model.model_type}
          </p>
          <h2 className="mt-1 text-lg font-semibold text-ink">
            {item.model.model_name}{" "}
            <span className="text-steel">v{item.model.version}</span>
          </h2>
          <p className="mt-1 text-sm text-steel">
            {item.model.runtime} / {item.model.license} /{" "}
            {item.model.dataset_version}
          </p>
        </div>
        <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold uppercase text-steel">
          {item.model.release_status}
        </span>
      </div>

      <dl className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        <Metric
          label="Precision"
          value={measured(
            report?.precision ?? null,
            (v) => `${(v * 100).toFixed(1)}%`,
          )}
        />
        <Metric
          label="Recall"
          value={measured(
            report?.recall ?? null,
            (v) => `${(v * 100).toFixed(1)}%`,
          )}
        />
        <Metric
          label="Count MAE"
          value={measured(report?.count_mae ?? null, (v) => v.toFixed(2))}
        />
        <Metric
          label="False alerts / camera-hour"
          value={measured(report?.false_alerts_per_camera_hour ?? null, (v) =>
            v.toFixed(3),
          )}
        />
        <Metric
          label="Event delay"
          value={measured(
            report?.event_delay_ms ?? null,
            (v) => `${v.toFixed(0)} ms`,
          )}
        />
        <Metric
          label="Inference latency"
          value={measured(
            report?.inference_latency_ms ?? null,
            (v) => `${v.toFixed(1)} ms`,
          )}
        />
        <Metric
          label="Camera count"
          value={report ? report.camera_count.toLocaleString() : "Not measured"}
        />
        <Metric
          label="Active cameras"
          value={item.active_camera_count.toLocaleString()}
        />
      </dl>

      <div className="mt-4 grid gap-3 text-sm md:grid-cols-3">
        <div>
          <p className="font-semibold text-ink">Model contract</p>
          <p className="mt-1 break-all text-steel">
            SHA-256 {item.model.sha256}
          </p>
          <p className="mt-1 text-steel">
            Input {item.model.input_shape.join(" x ")}
          </p>
          <p className="mt-1 text-steel">
            Classes {item.model.supported_classes.join(", ")}
          </p>
        </div>
        <div>
          <p className="font-semibold text-ink">Hardware and evidence</p>
          <p className="mt-1 text-steel">
            Targets {item.model.target_hardware.join(", ")}
          </p>
          <p className="mt-1 text-steel">
            Observed hardware{" "}
            {report
              ? Object.entries(report.hardware)
                  .map(([name, value]) => `${name}: ${String(value)}`)
                  .join(", ") || "Not measured"
              : "Not measured"}
          </p>
          <p className="mt-1 text-steel">
            Evaluation {item.model.evaluation_report_version ?? "Not evaluated"}
          </p>
          <p className="mt-1 text-steel">
            Labelled samples {report?.labelled_sample_count ?? "Not measured"}
          </p>
        </div>
        <div>
          <p className="font-semibold text-ink">Operator feedback</p>
          {Object.keys(item.feedback_distribution).length ? (
            <ul className="mt-1 text-steel">
              {Object.entries(item.feedback_distribution).map(
                ([category, count]) => (
                  <li key={category}>
                    {feedbackLabels[category as EventFeedbackCategory]}: {count}
                  </li>
                ),
              )}
            </ul>
          ) : (
            <p className="mt-1 text-steel">No labelled feedback</p>
          )}
          <p className="mt-2 font-semibold text-ink">Regressions</p>
          {item.regressions ? (
            <ul className="mt-1 text-steel">
              {Object.entries(item.regressions).map(([name, value]) => (
                <li key={name}>
                  {name}: {value}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-1 text-steel">None reported</p>
          )}
        </div>
      </div>
    </article>
  );
}

function assignmentTarget(item: ModelDeploymentAssignment): string {
  return (
    item.site_id ??
    item.edge_device_id ??
    item.camera_id ??
    "Entire organization"
  );
}

function AssignmentTable({
  assignments,
  canManage,
  onRollback,
  busyId,
}: {
  assignments: ModelDeploymentAssignment[];
  canManage: boolean;
  onRollback: (item: ModelDeploymentAssignment) => Promise<void>;
  busyId: string | null;
}) {
  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm">
      <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
        <thead className="bg-slate-50 text-xs uppercase tracking-wide text-steel">
          <tr>
            <th className="px-4 py-3">Detection pack</th>
            <th className="px-4 py-3">Mode</th>
            <th className="px-4 py-3">Scope</th>
            <th className="px-4 py-3">Alert path</th>
            <th className="px-4 py-3">State</th>
            <th className="px-4 py-3">Control</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {assignments.map((item) => (
            <tr key={item.id}>
              <td className="px-4 py-3 font-medium text-ink">
                {item.detection_pack}
              </td>
              <td className="px-4 py-3 capitalize text-steel">
                {item.rollout_mode}
              </td>
              <td className="px-4 py-3 text-steel">
                <span className="capitalize">
                  {item.scope.replace("_", " ")}
                </span>
                <span className="block max-w-48 truncate text-xs">
                  {assignmentTarget(item)}
                </span>
              </td>
              <td className="px-4 py-3">
                <span
                  className={
                    item.alerts_enabled ? "text-emerald-700" : "text-amber-700"
                  }
                >
                  {item.alerts_enabled ? "Enabled" : "Suppressed (shadow)"}
                </span>
              </td>
              <td className="px-4 py-3 text-steel">
                {item.is_active ? "Active" : "Historical"}
              </td>
              <td className="px-4 py-3">
                {canManage && item.is_active ? (
                  <button
                    className="rounded-md border border-slate-300 px-3 py-1.5 font-medium text-ink hover:bg-slate-50 disabled:opacity-50"
                    disabled={busyId === item.id}
                    onClick={() => void onRollback(item)}
                    type="button"
                  >
                    {busyId === item.id ? "Rolling back..." : "Rollback"}
                  </button>
                ) : (
                  <span className="text-xs text-steel">-</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ModelRegistryDashboard({ canManage }: { canManage: boolean }) {
  const [dashboard, setDashboard] = useState<ModelDashboard | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setDashboard(await visionguardApi.modelDashboard());
      setError(null);
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "Model registry could not be loaded.",
      );
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const rollback = async (item: ModelDeploymentAssignment) => {
    setBusyId(item.id);
    try {
      await visionguardApi.rollbackModelAssignment(item.id);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Rollback failed.");
    } finally {
      setBusyId(null);
    }
  };

  if (!dashboard && !error)
    return <p className="text-sm text-steel">Loading model registry...</p>;
  if (!dashboard)
    return (
      <p role="alert" className="text-sm text-red-700">
        {error}
      </p>
    );

  const latestReports = dashboard.models
    .map((item) => item.latest_report)
    .filter((report): report is ModelPerformanceReport => report !== null);
  const labelledReports = latestReports.filter(
    (report) => (report.labelled_sample_count ?? 0) > 0,
  );

  return (
    <main className="space-y-6">
      <section className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
        <p className="text-xs font-semibold uppercase tracking-wide text-signal">
          Controlled MLOps
        </p>
        <h1 className="mt-2 text-2xl font-semibold text-ink">
          Model registry and rollouts
        </h1>
        <p className="mt-2 max-w-3xl text-sm text-steel">
          Registry metadata, release evidence, scoped Edge assignments, shadow
          isolation, canary exposure, and measured performance. Model weights
          are never stored here.
        </p>
        <p className="mt-3 rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {dashboard.unmeasured_notice}
        </p>
      </section>

      <dl className="grid gap-3 sm:grid-cols-4">
        <Metric
          label="Registered models"
          value={dashboard.models.length.toLocaleString()}
        />
        <Metric
          label="Measured reports"
          value={dashboard.measured_report_count.toLocaleString()}
        />
        <Metric
          label="Labelled reports"
          value={labelledReports.length.toLocaleString()}
        />
        <Metric
          label="Active assignments"
          value={dashboard.assignments
            .filter((item) => item.is_active)
            .length.toLocaleString()}
        />
      </dl>

      {error ? (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      ) : null}
      <section aria-labelledby="models-title" className="space-y-4">
        <h2 id="models-title" className="text-lg font-semibold text-ink">
          Model performance
        </h2>
        {dashboard.models.length ? (
          dashboard.models.map((item) => (
            <ModelCard item={item} key={item.model.id} />
          ))
        ) : (
          <p className="text-sm text-steel">
            No models are registered for this organization.
          </p>
        )}
      </section>

      <section aria-labelledby="assignments-title" className="space-y-3">
        <div>
          <h2 id="assignments-title" className="text-lg font-semibold text-ink">
            Deployment assignments
          </h2>
          <p className="text-sm text-steel">
            Camera overrides Edge, Site, and Organization assignments. Shadow is
            a separate non-alerting lane.
          </p>
        </div>
        <AssignmentTable
          assignments={dashboard.assignments}
          canManage={canManage}
          onRollback={rollback}
          busyId={busyId}
        />
      </section>
    </main>
  );
}
