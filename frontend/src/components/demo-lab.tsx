"use client";

import { useCallback, useEffect, useState } from "react";

import { ApiClientError } from "@/lib/api-client";
import { pilotApi } from "@/lib/pilot-api";
import { visionguardApi } from "@/lib/visionguard-api";
import type { CopilotSummaryData, SafetyEvent } from "@/types/domain";
import type { DemoDashboard, PilotWorkspace } from "@/types/pilot";

export function DemoLab({ canManage }: { canManage: boolean }) {
  const [workspace, setWorkspace] = useState<PilotWorkspace | null>(null);
  const [demo, setDemo] = useState<DemoDashboard | null>(null);
  const [assetId, setAssetId] = useState("");
  const [cameraId, setCameraId] = useState("");
  const [summary, setSummary] = useState<CopilotSummaryData | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [pilot, dashboard] = await Promise.all([
        pilotApi.workspace(),
        pilotApi.demoDashboard(),
      ]);
      setWorkspace(pilot);
      setDemo(dashboard);
      setCameraId((current) => current || pilot.camera_ids[0] || "");
      setError(null);
    } catch (caught) {
      if (caught instanceof ApiClientError && caught.status === 404) {
        try {
          const pilot = await pilotApi.workspace();
          setWorkspace(pilot);
          setCameraId((current) => current || pilot.camera_ids[0] || "");
          setDemo(null);
          return;
        } catch (workspaceError) {
          setError(
            workspaceError instanceof Error
              ? workspaceError.message
              : "Configure a pilot workspace before Demo mode.",
          );
          return;
        }
      }
      setError(
        caught instanceof Error ? caught.message : "Demo failed to load.",
      );
    }
  }, []);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => void load(), 5000);
    return () => window.clearInterval(timer);
  }, [load]);

  const run = async (key: string, action: () => Promise<unknown>) => {
    setBusy(key);
    try {
      await action();
      await load();
      setError(null);
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "Demo action failed.",
      );
    } finally {
      setBusy(null);
    }
  };

  const start = () =>
    run("start", async () => {
      await pilotApi.createDemoSession({
        approved_asset_id: assetId.trim(),
        camera_id: cameraId,
      });
      setSummary(null);
    });

  const generateSummary = async (event: SafetyEvent) => {
    setBusy(`summary-${event.id}`);
    try {
      setSummary(await visionguardApi.generateCopilotSummary(event.id));
      setError(null);
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "Copilot summary was unavailable.",
      );
    } finally {
      setBusy(null);
    }
  };

  return (
    <main className="space-y-6">
      <section className="rounded-lg border-2 border-violet-500 bg-violet-50 p-6 shadow-sm">
        <div className="flex flex-wrap items-center gap-3">
          <span className="rounded-md bg-violet-700 px-4 py-2 text-sm font-bold uppercase tracking-widest text-white">
            Demo
          </span>
          <span className="text-sm font-semibold text-violet-900">
            Approved local test video only
          </span>
        </div>
        <h1 className="mt-4 text-2xl font-semibold text-ink">
          Isolated event workflow lab
        </h1>
        <p className="mt-2 max-w-3xl text-sm text-violet-950">
          Demo events never create live alerts and never enter pilot or founder
          metrics. The Edge Agent must validate the configured local asset
          before it submits events.
        </p>
      </section>

      {!demo || demo.session.status === "reset" ? (
        <section className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-ink">
            Start an approved Demo
          </h2>
          <p className="mt-1 text-sm text-steel">
            Enter the exact asset identifier configured in the backend
            allowlist. No video path or camera credential is sent to the cloud.
          </p>
          <div className="mt-4 grid gap-3 md:grid-cols-2">
            <label className="grid gap-1 text-sm font-medium text-ink">
              Approved asset ID
              <input
                className="input"
                onChange={(event) => setAssetId(event.target.value)}
                placeholder="Exact configured ID"
                value={assetId}
              />
            </label>
            <label className="grid gap-1 text-sm font-medium text-ink">
              Pilot camera context
              <select
                className="input"
                onChange={(event) => setCameraId(event.target.value)}
                value={cameraId}
              >
                {(workspace?.cameras ?? []).map((camera) => (
                  <option key={camera.id} value={camera.id}>
                    {camera.name}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {canManage ? (
            <button
              className="button-primary mt-4"
              disabled={busy === "start" || !assetId.trim() || !cameraId}
              onClick={() => void start()}
              type="button"
            >
              {busy === "start" ? "Starting…" : "Start Demo session"}
            </button>
          ) : (
            <p className="mt-4 text-sm text-amber-800">
              An owner or admin must start the Demo session.
            </p>
          )}
        </section>
      ) : (
        <>
          <section className="rounded-lg border border-violet-200 bg-white p-5 shadow-sm">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-violet-700">
                  Demo session · {demo.session.status}
                </p>
                <h2 className="mt-1 text-lg font-semibold text-ink">
                  {demo.session.approved_asset_id}
                </h2>
                <p className="mt-1 text-sm text-steel">{demo.workflow_note}</p>
                <p className="mt-2 break-all font-mono text-xs text-steel">
                  Session {demo.session.id} ? Camera {demo.session.camera_id}
                </p>
                <p className="mt-2 rounded-md bg-slate-950 p-3 font-mono text-xs text-slate-100">
                  visionguard-edge run-demo --session-id {demo.session.id}{" "}
                  --camera-id {demo.session.camera_id} --manifest
                  &lt;local-path&gt; --confirm-approved-local-asset
                </p>
              </div>
              {canManage ? (
                <div className="flex gap-2">
                  {demo.session.status === "running" ? (
                    <button
                      className="button-secondary"
                      disabled={busy === "complete"}
                      onClick={() =>
                        void run("complete", () =>
                          pilotApi.completeDemoSession(demo.session.id),
                        )
                      }
                      type="button"
                    >
                      Complete
                    </button>
                  ) : null}
                  <button
                    className="button-secondary border-red-300 text-red-700"
                    disabled={busy === "reset"}
                    onClick={() =>
                      void run("reset", () =>
                        pilotApi.resetDemoSession(demo.session.id),
                      )
                    }
                    type="button"
                  >
                    Reset Demo
                  </button>
                </div>
              ) : null}
            </div>
            <dl className="mt-4 grid gap-3 sm:grid-cols-3">
              <DemoCount label="People counted" value={demo.person_count} />
              <DemoCount label="Vehicles counted" value={demo.vehicle_count} />
              <DemoCount label="Demo events" value={demo.events.length} />
            </dl>
          </section>

          <section className="space-y-3">
            <h2 className="text-lg font-semibold text-ink">
              Demo event workflow
            </h2>
            {demo.events.length ? (
              demo.events.map((event) => (
                <article
                  className="rounded-lg border border-violet-200 bg-white p-5 shadow-sm"
                  key={event.id}
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <p className="text-xs font-bold uppercase tracking-widest text-violet-700">
                        Demo · {event.event_type.replaceAll("_", " ")}
                      </p>
                      <p className="mt-1 text-sm text-steel">
                        {new Date(event.occurred_at).toLocaleString()} ·{" "}
                        {event.status}
                      </p>
                      <p className="mt-1 text-sm text-steel">
                        The local detector reported score{" "}
                        {event.confidence.toFixed(2)}. This model-specific score
                        does not guarantee real-world accuracy.
                      </p>
                    </div>
                    <span className="rounded-full bg-violet-100 px-3 py-1 text-xs font-semibold uppercase text-violet-800">
                      {event.data_origin}
                    </span>
                  </div>
                  <div className="mt-4 flex flex-wrap gap-2">
                    <button
                      className="button-secondary"
                      onClick={() =>
                        void run(`ack-${event.id}`, () =>
                          visionguardApi.acknowledgeEvent(
                            event.id,
                            "Demo workflow",
                          ),
                        )
                      }
                      type="button"
                    >
                      Acknowledge
                    </button>
                    <button
                      className="button-secondary"
                      onClick={() =>
                        void run(`correct-${event.id}`, () =>
                          visionguardApi.recordEventFeedback(event.id, {
                            category: "correct",
                          }),
                        )
                      }
                      type="button"
                    >
                      Mark correct
                    </button>
                    <button
                      className="button-secondary"
                      onClick={() =>
                        void run(`false-${event.id}`, () =>
                          visionguardApi.recordEventFeedback(event.id, {
                            category: "false_positive",
                          }),
                        )
                      }
                      type="button"
                    >
                      Mark false positive
                    </button>
                    <button
                      className="button-secondary"
                      onClick={() =>
                        void run(`resolve-${event.id}`, () =>
                          visionguardApi.resolveEvent(
                            event.id,
                            "Demo workflow complete",
                          ),
                        )
                      }
                      type="button"
                    >
                      Resolve
                    </button>
                    <button
                      className="button-primary"
                      disabled={busy === `summary-${event.id}`}
                      onClick={() => void generateSummary(event)}
                      type="button"
                    >
                      Generate Copilot summary
                    </button>
                  </div>
                </article>
              ))
            ) : (
              <p className="rounded-md bg-slate-50 p-4 text-sm text-steel">
                Waiting for the Edge Agent to process the approved local video.
              </p>
            )}
          </section>
        </>
      )}

      {summary ? (
        <section className="rounded-lg border border-violet-200 bg-white p-5 shadow-sm">
          <p className="text-xs font-bold uppercase tracking-widest text-violet-700">
            Demo · Copilot advisory
          </p>
          <h2 className="mt-2 text-lg font-semibold text-ink">Event summary</h2>
          <p className="mt-2 text-sm text-steel">{summary.summary}</p>
          <p className="mt-3 rounded-md bg-amber-50 p-3 text-sm text-amber-900">
            {summary.confidence_note} Human review is required.
          </p>
        </section>
      ) : null}
      {error ? (
        <p
          className="rounded-md bg-red-50 p-3 text-sm text-red-800"
          role="alert"
        >
          {error}
        </p>
      ) : null}
    </main>
  );
}

function DemoCount({ label, value }: { label: string; value: number | null }) {
  return (
    <div className="rounded-md bg-violet-50 p-3">
      <dt className="text-xs font-semibold uppercase text-violet-700">
        {label}
      </dt>
      <dd className="mt-1 text-xl font-semibold text-ink">
        {value === null ? "Not observed" : value.toLocaleString()}
      </dd>
    </div>
  );
}
