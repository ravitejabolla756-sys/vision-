"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { pilotApi } from "@/lib/pilot-api";
import type { OnboardingStep, PilotOnboarding } from "@/types/pilot";

const stepLinks: Partial<Record<OnboardingStep["key"], string>> = {
  organization: "/organization",
  site: "/pilot",
  edge_agent: "/edge-devices",
  camera_metadata: "/cameras",
  zones: "/cameras",
  detection_pack: "/pilot",
  alert_rule: "/alert-rules",
  first_verified_event: "/events",
};

export function PilotOnboardingChecklist({
  canManage,
}: {
  canManage: boolean;
}) {
  const [data, setData] = useState<PilotOnboarding | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setData(await pilotApi.onboarding());
      setError(null);
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "The pilot onboarding checklist could not be loaded.",
      );
    }
  }, []);

  useEffect(() => {
    void load();
    void pilotApi.recordActivity().catch(() => undefined);
  }, [load]);

  const attest = async (step: "credentials_local" | "stream_test") => {
    setBusy(step);
    try {
      setData(await pilotApi.attestOnboarding(step));
      setError(null);
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "Attestation failed.",
      );
    } finally {
      setBusy(null);
    }
  };

  return (
    <main className="space-y-6">
      <section className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
        <p className="text-xs font-semibold uppercase tracking-wide text-signal">
          Guided customer setup
        </p>
        <h1 className="mt-2 text-2xl font-semibold text-ink">
          Pilot onboarding
        </h1>
        <p className="mt-2 max-w-3xl text-sm text-steel">
          Complete the real customer configuration in order. RTSP credentials
          stay encrypted on the Edge Agent and are never entered into this
          dashboard.
        </p>
        {data ? (
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <span className="text-sm font-semibold text-ink">
              {data.completed_steps} of {data.total_steps} complete
            </span>
            <span
              className={`rounded-full px-3 py-1 text-xs font-semibold uppercase ${
                data.ready_for_live_pilot
                  ? "bg-emerald-100 text-emerald-800"
                  : "bg-amber-100 text-amber-900"
              }`}
            >
              {data.ready_for_live_pilot
                ? "Configuration checklist complete"
                : "Configuration checklist incomplete"}
            </span>
          </div>
        ) : null}
        <p className="mt-3 text-xs leading-5 text-steel">
          Checklist completion records configuration evidence only. It does not
          establish stream, detector, hardware, or live-pilot acceptance.
        </p>
      </section>

      {data ? (
        <ol className="space-y-3">
          {data.steps.map((step, index) => {
            const attested =
              step.key === "credentials_local" || step.key === "stream_test";
            return (
              <li
                className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm"
                key={step.key}
              >
                <div className="flex items-start gap-4">
                  <span
                    className={`grid h-8 w-8 shrink-0 place-items-center rounded-full text-sm font-semibold ${
                      step.complete
                        ? "bg-emerald-100 text-emerald-800"
                        : "bg-slate-100 text-steel"
                    }`}
                  >
                    {step.complete ? "✓" : index + 1}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="font-semibold text-ink">{step.label}</h2>
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs uppercase text-steel">
                        {step.source}
                      </span>
                    </div>
                    <p className="mt-1 text-sm text-steel">{step.guidance}</p>
                    {!step.complete ? (
                      <div className="mt-3">
                        {attested && canManage ? (
                          <button
                            className="button-secondary"
                            disabled={busy === step.key}
                            onClick={() =>
                              void attest(
                                step.key as "credentials_local" | "stream_test",
                              )
                            }
                            type="button"
                          >
                            {busy === step.key
                              ? "Recording…"
                              : "Confirm completed"}
                          </button>
                        ) : stepLinks[step.key] ? (
                          <Link
                            className="button-secondary inline-block"
                            href={stepLinks[step.key]!}
                          >
                            Open setup
                          </Link>
                        ) : null}
                      </div>
                    ) : null}
                  </div>
                </div>
              </li>
            );
          })}
        </ol>
      ) : (
        <p className="text-sm text-steel">Loading onboarding evidence…</p>
      )}
      {error ? (
        <p
          className="rounded-md bg-red-50 p-3 text-sm text-red-800"
          role="alert"
        >
          {error}{" "}
          <Link className="underline" href="/pilot">
            Open pilot configuration.
          </Link>
        </p>
      ) : null}
    </main>
  );
}
