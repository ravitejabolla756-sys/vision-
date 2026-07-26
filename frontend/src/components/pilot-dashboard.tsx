"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { ApiClientError } from "@/lib/api-client";
import { pilotApi } from "@/lib/pilot-api";
import type {
  PilotDashboard as PilotDashboardData,
  PilotWorkspace,
} from "@/types/pilot";
import { PilotConfigurationForm } from "@/components/pilot-configuration-form";
import { measured, PilotMetric } from "@/components/pilot-metric";

function endOfDay(value: string): string | undefined {
  return value ? new Date(`${value}T23:59:59.999Z`).toISOString() : undefined;
}

function startOfDay(value: string): string | undefined {
  return value ? new Date(`${value}T00:00:00.000Z`).toISOString() : undefined;
}

export function PilotDashboard({
  role,
  canManage,
}: {
  role: string;
  canManage: boolean;
}) {
  const [dashboard, setDashboard] = useState<PilotDashboardData | null>(null);
  const [workspace, setWorkspace] = useState<PilotWorkspace | null>(null);
  const [needsSetup, setNeedsSetup] = useState(false);
  const [showConfiguration, setShowConfiguration] = useState(false);
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [error, setError] = useState<string | null>(null);

  const range = useMemo(
    () => ({ from: startOfDay(from), to: endOfDay(to) }),
    [from, to],
  );

  const load = useCallback(async () => {
    try {
      const item = await pilotApi.dashboard(range);
      setDashboard(item);
      setWorkspace(item.workspace);
      setNeedsSetup(false);
      setError(null);
    } catch (caught) {
      if (caught instanceof ApiClientError && caught.status === 404) {
        setDashboard(null);
        setWorkspace(null);
        setNeedsSetup(true);
        return;
      }
      setError(
        caught instanceof Error
          ? caught.message
          : "Pilot dashboard failed to load.",
      );
    }
  }, [range]);

  useEffect(() => {
    void load();
    void pilotApi.recordActivity().catch(() => undefined);
  }, [load]);

  const reportUrl = useMemo(() => {
    const base =
      process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
    const query = new URLSearchParams();
    if (range.from) query.set("from", range.from);
    if (range.to) query.set("to", range.to);
    return `${base}/api/v1/pilot/report.csv${query.size ? `?${query}` : ""}`;
  }, [range]);

  if (needsSetup) {
    return (
      <main className="space-y-6">
        <Hero />
        {canManage ? (
          <PilotConfigurationForm
            existing={null}
            onSaved={(saved) => {
              setWorkspace(saved);
              setNeedsSetup(false);
              void load();
            }}
            role={role}
          />
        ) : (
          <p className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
            An owner or admin must configure the real pilot workspace first.
          </p>
        )}
      </main>
    );
  }

  if (!dashboard) {
    return (
      <p aria-live="polite" className="text-sm text-steel">
        {error ?? "Loading measured pilot data…"}
      </p>
    );
  }

  const metrics = dashboard.metrics;
  return (
    <main className="space-y-6">
      <Hero />
      <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-xl font-semibold text-ink">
                {dashboard.workspace.name}
              </h2>
              <Status value={dashboard.workspace.status} />
              <Status value={dashboard.pilot_health} />
            </div>
            <p className="mt-2 text-sm text-steel">
              {dashboard.workspace.site_name} ·{" "}
              {dashboard.workspace.edge_device_name} ·{" "}
              {dashboard.workspace.start_date} to {dashboard.workspace.end_date}
            </p>
            <p className="mt-1 text-sm text-steel">
              Packs: {dashboard.workspace.enabled_detection_packs.join(", ")}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Link className="button-secondary" href="/pilot/onboarding">
              Onboarding
            </Link>
            <Link className="button-secondary" href="/demo">
              Open Demo lab
            </Link>
            {canManage ? (
              <button
                className="button-secondary"
                onClick={() => setShowConfiguration((value) => !value)}
                type="button"
              >
                {showConfiguration ? "Close configuration" : "Configure"}
              </button>
            ) : null}
          </div>
        </div>
      </section>

      {showConfiguration && canManage ? (
        <PilotConfigurationForm
          existing={workspace}
          onSaved={(saved) => {
            setWorkspace(saved);
            setShowConfiguration(false);
            void load();
          }}
          role={role}
        />
      ) : null}

      <section className="space-y-3" aria-labelledby="range-title">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="font-semibold text-ink" id="range-title">
              Pilot success metrics
            </h2>
            <p className="text-sm text-steel">
              Live data only. Missing telemetry is shown as “Not measured.”
            </p>
          </div>
          <div className="flex flex-wrap items-end gap-2">
            <label className="grid gap-1 text-xs font-semibold text-steel">
              From
              <input
                className="input"
                onChange={(event) => setFrom(event.target.value)}
                type="date"
                value={from}
              />
            </label>
            <label className="grid gap-1 text-xs font-semibold text-steel">
              To
              <input
                className="input"
                onChange={(event) => setTo(event.target.value)}
                type="date"
                value={to}
              />
            </label>
            <a className="button-primary" href={reportUrl}>
              Export measured CSV
            </a>
          </div>
        </div>
        <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <PilotMetric
            label="Connected cameras"
            value={`${metrics.cameras_connected} / ${metrics.camera_count}`}
          />
          <PilotMetric
            label="Processing hours"
            value={measured(metrics.processing_hours, (value) =>
              value.toFixed(2),
            )}
          />
          <PilotMetric
            label="Verified events"
            value={metrics.verified_events.toLocaleString()}
          />
          <PilotMetric
            label="False alerts / camera-day"
            value={measured(metrics.false_alerts_per_camera_day, (value) =>
              value.toFixed(3),
            )}
          />
          <PilotMetric
            label="Operator response"
            value={measured(
              metrics.average_response_seconds,
              (value) => `${(value / 60).toFixed(1)} min`,
            )}
          />
          <PilotMetric
            label="Camera uptime"
            value={measured(
              metrics.camera_uptime_percent,
              (value) => `${value.toFixed(1)}%`,
            )}
          />
          <PilotMetric
            label="Weekly active operators"
            value={metrics.weekly_active_operators.toLocaleString()}
          />
          <PilotMetric
            label="Edge Agent uptime"
            value={measured(
              metrics.edge_agent_uptime_percent,
              (value) => `${value.toFixed(1)}%`,
            )}
          />
        </dl>
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <DetailCard title="Review and response">
          <Detail label="Events detected" value={metrics.events_detected} />
          <Detail label="Events reviewed" value={metrics.events_reviewed} />
          <Detail
            label="Correct detections"
            value={metrics.correct_detections}
          />
          <Detail label="False positives" value={metrics.false_positives} />
          <Detail label="Wrong counts" value={metrics.wrong_counts} />
          <Detail
            label="Missed-event feedback"
            value={metrics.missed_event_feedback}
          />
          <Detail
            label="Copilot summaries"
            value={metrics.copilot_summaries_generated}
          />
          <Detail
            label="Resolution time"
            value={measured(
              metrics.average_resolution_seconds,
              (value) => `${(value / 60).toFixed(1)} min`,
            )}
          />
        </DetailCard>
        <DetailCard title="Detection-pack usage">
          {Object.keys(metrics.detection_pack_usage).length ? (
            Object.entries(metrics.detection_pack_usage).map(
              ([pack, count]) => (
                <Detail
                  key={pack}
                  label={pack.replaceAll("_", " ")}
                  value={count}
                />
              ),
            )
          ) : (
            <p className="text-sm text-steel">
              No live pack activity in this range.
            </p>
          )}
          <Detail
            label="Count MAE"
            value={measured(metrics.count_mae, (value) => value.toFixed(2))}
          />
        </DetailCard>
      </div>

      <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="font-semibold text-ink">Measurement notes</h2>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-steel">
          {metrics.measurement_notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
        <p className="mt-3 text-xs text-steel">
          Measured at {new Date(dashboard.measured_at).toLocaleString()}.
        </p>
      </section>
      {error ? (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      ) : null}
    </main>
  );
}

function Hero() {
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
      <p className="text-xs font-semibold uppercase tracking-wide text-signal">
        Customer pilot operations
      </p>
      <h1 className="mt-2 text-2xl font-semibold text-ink">
        One pilot, measured end to end
      </h1>
      <p className="mt-2 max-w-3xl text-sm text-steel">
        Operate real cameras and review outcomes without collecting identity
        from video. Demo sessions and tests never enter these metrics.
      </p>
    </section>
  );
}

function Status({ value }: { value: string }) {
  return (
    <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold uppercase text-steel">
      {value.replaceAll("_", " ")}
    </span>
  );
}

function DetailCard({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="font-semibold text-ink">{title}</h2>
      <dl className="mt-3 divide-y divide-slate-100">{children}</dl>
    </section>
  );
}

function Detail({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="flex items-center justify-between gap-4 py-2 text-sm">
      <dt className="capitalize text-steel">{label}</dt>
      <dd className="font-semibold text-ink">{value}</dd>
    </div>
  );
}
