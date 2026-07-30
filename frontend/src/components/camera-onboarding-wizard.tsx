"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  Camera,
  Cpu,
  Shield,
  Activity,
  CheckCircle2,
  ArrowRight,
  ArrowLeft,
  Loader2,
  Info,
} from "lucide-react";

import { visionguardApi, loadDashboardData } from "@/lib/visionguard-api";
import type {
  DashboardData,
  EdgeDevice,
  Camera as CameraType,
} from "@/types/domain";
import type { SessionUser } from "@/types/auth";

export function CameraOnboardingWizard({ session }: { session: SessionUser }) {
  const [step, setStep] = useState(1);
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Form states
  const [selectedEdgeDeviceId, setSelectedEdgeDeviceId] = useState("");
  const [cameraName, setCameraName] = useState("");
  const [locationName, setLocationName] = useState("");
  const [manufacturer, setManufacturer] = useState("");
  const [model, setModel] = useState("");
  const [serialFingerprint, setSerialFingerprint] = useState("");

  const [createdCamera, setCreatedCamera] = useState<CameraType | null>(null);
  const [testingHealth, setTestingHealth] = useState(false);
  const [healthResult, setHealthResult] = useState<string | null>(null);

  useEffect(() => {
    loadDashboardData(session.role)
      .then((res) => {
        setData(res);
        if (res.edgeDevices.length > 0) {
          setSelectedEdgeDeviceId(res.edgeDevices[0].id);
        }
        setLoading(false);
      })
      .catch((err) => {
        setError(
          err instanceof Error ? err.message : "Failed to load setup context.",
        );
        setLoading(false);
      });
  }, [session.role]);

  const handleCreateMetadata = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedEdgeDeviceId || !cameraName.trim()) {
      setError("Please select an edge device and provide a camera name.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const created = await visionguardApi.createCamera({
        edge_device_id: selectedEdgeDeviceId,
        name: cameraName.trim(),
        location_name: locationName.trim() || undefined,
        manufacturer: manufacturer.trim() || undefined,
        model: model.trim() || undefined,
        serial_fingerprint: serialFingerprint.trim() || undefined,
      });
      setCreatedCamera(created);
      setSubmitting(false);
      setStep(3);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to register camera metadata.",
      );
      setSubmitting(false);
    }
  };

  const handleTestHealth = async () => {
    if (!createdCamera) return;
    setTestingHealth(true);
    setHealthResult(null);
    try {
      const history = await visionguardApi.cameraHealth(createdCamera.id);
      const latest = history.reports[0];
      if (latest) {
        setHealthResult(
          `Status: ${latest.status.toUpperCase()} (${latest.observed_fps || 0} FPS, Latency: ${latest.latency_ms || 0} ms)`,
        );
      } else {
        setHealthResult(
          "Status: PENDING EDGE DISCOVERY (Awaiting first edge heartbeat)",
        );
      }
    } catch {
      setHealthResult(
        "Status: UNREACHABLE (Edge device not reporting active RTSP frame stream)",
      );
    } finally {
      setTestingHealth(false);
    }
  };

  if (loading) {
    return (
      <div className="flex min-h-[50vh] flex-col items-center justify-center p-8 text-center">
        <Loader2 className="mb-4 h-8 w-8 animate-spin text-indigo-400" />
        <p className="text-sm text-slate-400">
          Loading camera onboarding flow...
        </p>
      </div>
    );
  }

  const edgeDevices = data?.edgeDevices || [];
  const selectedDevice = edgeDevices.find((d) => d.id === selectedEdgeDeviceId);

  return (
    <div className="mx-auto max-w-3xl space-y-8">
      {/* Step Progress Bar */}
      <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-950 p-4 sm:p-6">
        <div className="flex items-center justify-between text-xs font-semibold text-slate-400">
          <span>Step {step} of 5</span>
          <span className="capitalize text-indigo-400">
            {step === 1 && "Select Edge Device"}
            {step === 2 && "Camera Metadata"}
            {step === 3 && "RTSP Security Instructions"}
            {step === 4 && "Test Camera Telemetry"}
            {step === 5 && "Setup Complete"}
          </span>
        </div>
        <div className="grid grid-cols-5 gap-2">
          {[1, 2, 3, 4, 5].map((i) => (
            <div
              key={i}
              className={`h-2 rounded-full transition-all ${
                i <= step
                  ? "bg-indigo-500 shadow-sm shadow-indigo-500/50"
                  : "bg-slate-800"
              }`}
            />
          ))}
        </div>
      </div>

      {error && (
        <div className="flex items-center justify-between rounded-xl border border-red-500/20 bg-red-500/10 p-4 text-xs text-red-400">
          <span>{error}</span>
          <button onClick={() => setError(null)} className="ml-2 underline">
            Dismiss
          </button>
        </div>
      )}

      {/* Step 1: Select Edge Device */}
      {step === 1 && (
        <div className="space-y-6 rounded-2xl border border-slate-800 bg-slate-950 p-6 sm:p-8">
          <div>
            <h2 className="text-xl font-bold text-white">
              Step 1: Select Paired Edge Device
            </h2>
            <p className="mt-1 text-xs text-slate-400">
              Choose the on-premise hardware processing unit that will ingest
              and process this optical stream.
            </p>
          </div>

          {edgeDevices.length === 0 ? (
            <div className="space-y-3 rounded-xl border border-amber-500/20 bg-amber-500/10 p-6 text-xs text-amber-300">
              <p className="font-semibold">No paired edge devices detected.</p>
              <p>
                You must pair an edge processing unit before creating cameras.
              </p>
              <Link
                href="/edge-devices"
                className="inline-flex items-center rounded-lg bg-amber-600 px-4 py-2 font-semibold text-white"
              >
                Pair Edge Device First
              </Link>
            </div>
          ) : (
            <div className="space-y-3">
              {edgeDevices.map((device) => (
                <label
                  key={device.id}
                  className={`flex cursor-pointer items-center justify-between rounded-xl border p-4 transition-all ${
                    selectedEdgeDeviceId === device.id
                      ? "border-indigo-500 bg-indigo-600/10 text-white"
                      : "border-slate-800 bg-slate-900 text-slate-400 hover:border-slate-700"
                  }`}
                >
                  <div className="flex items-center space-x-3">
                    <input
                      type="radio"
                      name="edgeDevice"
                      value={device.id}
                      checked={selectedEdgeDeviceId === device.id}
                      onChange={() => setSelectedEdgeDeviceId(device.id)}
                      className="text-indigo-600 focus:ring-indigo-500"
                    />
                    <div>
                      <div className="text-sm font-bold text-white">
                        {device.display_name}
                      </div>
                      <div className="font-mono text-[10px] text-slate-500">
                        {device.device_identifier}
                      </div>
                    </div>
                  </div>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                      device.status === "online"
                        ? "bg-emerald-500/20 text-emerald-400"
                        : "bg-slate-800 text-slate-400"
                    }`}
                  >
                    {device.status}
                  </span>
                </label>
              ))}

              <div className="flex justify-end pt-4">
                <button
                  onClick={() => setStep(2)}
                  disabled={!selectedEdgeDeviceId}
                  className="flex items-center rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-semibold text-white shadow-lg shadow-indigo-600/20 hover:bg-indigo-500 disabled:opacity-50"
                >
                  Next Step <ArrowRight className="ml-2 h-4 w-4" />
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Step 2: Camera Safe Metadata Form */}
      {step === 2 && (
        <form
          onSubmit={handleCreateMetadata}
          className="space-y-6 rounded-2xl border border-slate-800 bg-slate-950 p-6 sm:p-8"
        >
          <div>
            <h2 className="text-xl font-bold text-white">
              Step 2: Camera Safe Metadata
            </h2>
            <p className="mt-1 text-xs text-slate-400">
              Provide organizational labels. Do NOT enter passwords or RTSP
              credentials here.
            </p>
          </div>

          <div className="space-y-4 text-xs">
            <div>
              <label className="mb-1 block font-medium text-slate-300">
                Camera Name *
              </label>
              <input
                type="text"
                value={cameraName}
                onChange={(e) => setCameraName(e.target.value)}
                placeholder="e.g. Main Entrance North Camera"
                className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                required
              />
            </div>
            <div>
              <label className="mb-1 block font-medium text-slate-300">
                Location Name / Zone Label
              </label>
              <input
                type="text"
                value={locationName}
                onChange={(e) => setLocationName(e.target.value)}
                placeholder="e.g. Building A - Front Gate"
                className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="mb-1 block font-medium text-slate-300">
                  Manufacturer
                </label>
                <input
                  type="text"
                  value={manufacturer}
                  onChange={(e) => setManufacturer(e.target.value)}
                  placeholder="e.g. Axis, Hikvision, Dahua"
                  className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              <div>
                <label className="mb-1 block font-medium text-slate-300">
                  Model Number
                </label>
                <input
                  type="text"
                  value={model}
                  onChange={(e) => setModel(e.target.value)}
                  placeholder="e.g. P3245-LV"
                  className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
            </div>
          </div>

          <div className="flex items-center justify-between pt-4">
            <button
              type="button"
              onClick={() => setStep(1)}
              className="flex items-center px-4 py-2 text-xs text-slate-400 hover:text-white"
            >
              <ArrowLeft className="mr-1 h-4 w-4" /> Back
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="flex items-center rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-semibold text-white shadow-lg shadow-indigo-600/20 hover:bg-indigo-500 disabled:opacity-50"
            >
              {submitting ? (
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              ) : null}
              Register Metadata <ArrowRight className="ml-2 h-4 w-4" />
            </button>
          </div>
        </form>
      )}

      {/* Step 3: Local RTSP Credential Instructions */}
      {step === 3 && (
        <div className="space-y-6 rounded-2xl border border-slate-800 bg-slate-950 p-6 sm:p-8">
          <div className="flex items-center space-x-3 text-emerald-400">
            <Shield className="h-6 w-6" />
            <h2 className="text-xl font-bold text-white">
              Step 3: Secure Local RTSP Setup
            </h2>
          </div>

          <div className="space-y-3 rounded-xl border border-indigo-500/30 bg-indigo-950/40 p-5 text-xs text-slate-300">
            <p className="font-semibold text-white">
              Camera metadata registered! Now configure RTSP stream credentials
              locally on your edge device:
            </p>
            <div className="rounded-lg border border-slate-800 bg-slate-900 p-3 font-mono text-[11px] text-indigo-300">
              visionguard-edge camera add --camera-id {createdCamera?.id}{" "}
              --rtsp-url rtsp://user:pass@192.168.1.100:554/stream
            </div>
            <div className="text-[11px] text-slate-400">
              <Info className="mr-1 inline h-4 w-4 text-indigo-400" />
              Credentials remain strictly on-premise inside encrypted edge
              keyrings. Cloud servers never receive raw RTSP passwords.
            </div>
          </div>

          <div className="flex justify-between pt-4">
            <button
              onClick={() => setStep(2)}
              className="flex items-center px-4 py-2 text-xs text-slate-400 hover:text-white"
            >
              <ArrowLeft className="mr-1 h-4 w-4" /> Back
            </button>
            <button
              onClick={() => setStep(4)}
              className="flex items-center rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-semibold text-white shadow-lg shadow-indigo-600/20 hover:bg-indigo-500"
            >
              I Have Configured Edge Stream{" "}
              <ArrowRight className="ml-2 h-4 w-4" />
            </button>
          </div>
        </div>
      )}

      {/* Step 4: Test Camera Health */}
      {step === 4 && (
        <div className="space-y-6 rounded-2xl border border-slate-800 bg-slate-950 p-6 sm:p-8">
          <div>
            <h2 className="text-xl font-bold text-white">
              Step 4: Verify Camera Frame Health
            </h2>
            <p className="mt-1 text-xs text-slate-400">
              Query safe health status telemetry reported by edge device agent
              for {createdCamera?.name}.
            </p>
          </div>

          <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900 p-6 text-center">
            <button
              onClick={handleTestHealth}
              disabled={testingHealth}
              className="mx-auto flex items-center justify-center rounded-xl bg-indigo-600 px-6 py-3 text-xs font-semibold text-white shadow-lg shadow-indigo-600/20 transition-colors hover:bg-indigo-500 disabled:opacity-50"
            >
              {testingHealth ? (
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              ) : (
                <Activity className="mr-2 h-4 w-4" />
              )}
              Test Camera Health Connection
            </button>

            {healthResult && (
              <div className="rounded-lg border border-slate-800 bg-slate-950 p-4 font-mono text-xs text-indigo-300">
                {healthResult}
              </div>
            )}
          </div>

          <div className="flex justify-between pt-4">
            <button
              onClick={() => setStep(3)}
              className="flex items-center px-4 py-2 text-xs text-slate-400 hover:text-white"
            >
              <ArrowLeft className="mr-1 h-4 w-4" /> Back
            </button>
            <button
              onClick={() => setStep(5)}
              className="flex items-center rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-semibold text-white shadow-lg shadow-indigo-600/20 hover:bg-indigo-500"
            >
              Proceed to Completion <ArrowRight className="ml-2 h-4 w-4" />
            </button>
          </div>
        </div>
      )}

      {/* Step 5: Finish & Next Actions */}
      {step === 5 && (
        <div className="space-y-6 rounded-2xl border border-slate-800 bg-slate-950 p-6 text-center sm:p-8">
          <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-full border border-emerald-500/20 bg-emerald-500/10 text-emerald-400">
            <CheckCircle2 className="h-8 w-8" />
          </div>
          <div>
            <h2 className="text-2xl font-extrabold text-white">
              Camera Onboarding Complete!
            </h2>
            <p className="mx-auto mt-2 max-w-md text-xs text-slate-400">
              <span className="font-semibold text-white">
                {createdCamera?.name}
              </span>{" "}
              is registered under edge device{" "}
              <span className="text-indigo-400">
                {selectedDevice?.display_name}
              </span>
              .
            </p>
          </div>

          <div className="grid grid-cols-1 gap-3 pt-4 sm:grid-cols-3">
            <Link
              href={`/cameras/${createdCamera?.id}/zones`}
              className="flex flex-col items-center justify-center space-y-2 rounded-xl border border-slate-800 bg-slate-900 p-4 text-xs font-semibold text-indigo-300 transition-colors hover:bg-slate-800"
            >
              <span>Configure Zones</span>
            </Link>
            <Link
              href="/alert-rules"
              className="flex flex-col items-center justify-center space-y-2 rounded-xl border border-slate-800 bg-slate-900 p-4 text-xs font-semibold text-indigo-300 transition-colors hover:bg-slate-800"
            >
              <span>Create Alert Rules</span>
            </Link>
            <Link
              href="/dashboard"
              className="flex flex-col items-center justify-center space-y-2 rounded-xl bg-indigo-600 p-4 text-xs font-semibold text-white shadow-lg shadow-indigo-600/20 transition-colors hover:bg-indigo-500"
            >
              <span>Go to Overview Dashboard</span>
            </Link>
          </div>
        </div>
      )}
    </div>
  );
}
