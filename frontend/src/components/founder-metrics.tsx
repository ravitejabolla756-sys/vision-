"use client";

import { useEffect, useState } from "react";

import { pilotApi } from "@/lib/pilot-api";
import { measured, PilotMetric } from "@/components/pilot-metric";
import type { FounderMetrics as FounderMetricsData } from "@/types/pilot";

export function FounderMetrics() {
  const [data, setData] = useState<FounderMetricsData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void pilotApi
      .founderMetrics()
      .then(setData)
      .catch((caught: unknown) =>
        setError(
          caught instanceof Error
            ? caught.message
            : "Internal metrics are unavailable.",
        ),
      );
  }, []);

  if (!data) {
    return (
      <p
        className={
          error
            ? "rounded-md bg-red-50 p-3 text-sm text-red-800"
            : "text-sm text-steel"
        }
        role={error ? "alert" : undefined}
      >
        {error ?? "Loading recorded founder metrics…"}
      </p>
    );
  }

  return (
    <main className="space-y-6">
      <section className="rounded-lg border border-slate-800 bg-slate-950 p-6 text-white shadow-sm">
        <p className="text-xs font-semibold uppercase tracking-wide text-amber-400">
          Founder only · internal
        </p>
        <h1 className="mt-2 text-2xl font-semibold">YC pilot summary</h1>
        <p className="mt-2 max-w-3xl text-sm text-slate-300">
          Cross-tenant aggregates derived from recorded pilot operations. This
          route is feature-gated and email-allowlisted; it is not linked from
          customer navigation.
        </p>
      </section>
      <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <PilotMetric
          label="Organizations"
          value={data.organizations.toLocaleString()}
        />
        <PilotMetric
          label="Active pilots"
          value={data.active_pilots.toLocaleString()}
        />
        <PilotMetric
          label="Connected cameras"
          value={data.cameras_connected.toLocaleString()}
        />
        <PilotMetric
          label="Weekly processing hours"
          value={measured(data.weekly_processing_hours, (value) =>
            value.toFixed(2),
          )}
        />
        <PilotMetric
          label="Weekly active users"
          value={data.weekly_active_users.toLocaleString()}
        />
        <PilotMetric
          label="Verified events"
          value={data.verified_events.toLocaleString()}
        />
        <PilotMetric
          label="False alerts"
          value={data.false_alerts.toLocaleString()}
        />
      </dl>
      <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="font-semibold text-ink">Pilot conversion state</h2>
        {Object.keys(data.pilot_conversion_state).length ? (
          <dl className="mt-3 divide-y divide-slate-100">
            {Object.entries(data.pilot_conversion_state).map(
              ([state, count]) => (
                <div className="flex justify-between py-2 text-sm" key={state}>
                  <dt className="capitalize text-steel">
                    {state.replaceAll("_", " ")}
                  </dt>
                  <dd className="font-semibold text-ink">{count}</dd>
                </div>
              ),
            )}
          </dl>
        ) : (
          <p className="mt-2 text-sm text-steel">
            No pilot conversion states recorded.
          </p>
        )}
      </section>
      <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="font-semibold text-ink">Measurement notes</h2>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-steel">
          {data.measurement_notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
        <p className="mt-3 text-xs text-steel">
          Range: {new Date(data.range_start).toLocaleString()} to{" "}
          {new Date(data.range_end).toLocaleString()}.
        </p>
      </section>
    </main>
  );
}
