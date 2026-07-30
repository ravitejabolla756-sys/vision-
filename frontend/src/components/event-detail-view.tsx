"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import {
  ShieldAlert,
  ArrowLeft,
  Camera,
  Clock,
  UserCheck,
  CheckCircle2,
  XCircle,
  Sparkles,
  Loader2,
  Maximize2,
  FileText,
  AlertTriangle,
} from "lucide-react";

import { visionguardApi, loadDashboardData } from "@/lib/visionguard-api";
import type {
  SafetyEvent,
  MediaAccess,
  CopilotSummaryData,
  DashboardData,
} from "@/types/domain";
import type { SessionUser } from "@/types/auth";

export function EventDetailView({
  eventId,
  session,
}: {
  eventId: string;
  session: SessionUser;
}) {
  const [eventData, setEventData] = useState<SafetyEvent | null>(null);
  const [dashboardData, setDashboardData] = useState<DashboardData | null>(
    null,
  );
  const [mediaAccess, setMediaAccess] = useState<MediaAccess | null>(null);
  const [copilotSummary, setCopilotSummary] =
    useState<CopilotSummaryData | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingCopilot, setLoadingCopilot] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Modal / Action states
  const [note, setNote] = useState("");
  const [actionNotice, setActionNotice] = useState<string | null>(null);

  const canOperate =
    session.role === "owner" ||
    session.role === "admin" ||
    session.role === "operator";

  const fetchEvent = useCallback(async () => {
    try {
      const res = await loadDashboardData(session.role);
      setDashboardData(res);
      const found = res.events.find((e) => e.id === eventId);
      if (found) {
        setEventData(found);
        // Try fetching media access if media exists
        if (found.media && found.media.length > 0) {
          try {
            const access = await visionguardApi.mediaAccess(
              found.id,
              found.media[0].id,
            );
            setMediaAccess(access);
          } catch {
            // Media access link expired or unconfigured
          }
        }
      } else {
        setError("Event record not found or access unauthorized.");
      }
      setLoading(false);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load event details.",
      );
      setLoading(false);
    }
  }, [eventId, session.role]);

  useEffect(() => {
    fetchEvent();
  }, [fetchEvent]);

  const handleGenerateCopilot = async () => {
    if (!eventData) return;
    setLoadingCopilot(true);
    try {
      const summary = await visionguardApi.generateCopilotSummary(eventData.id);
      setCopilotSummary(summary);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to generate Copilot AI summary.",
      );
    } finally {
      setLoadingCopilot(false);
    }
  };

  const handleAcknowledge = async () => {
    if (!eventData) return;
    try {
      await visionguardApi.acknowledgeEvent(eventData.id, note || undefined);
      setActionNotice("Event acknowledged successfully.");
      fetchEvent();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to acknowledge.");
    }
  };

  const handleResolve = async () => {
    if (!eventData) return;
    try {
      await visionguardApi.resolveEvent(eventData.id, note || undefined);
      setActionNotice("Event resolved successfully.");
      fetchEvent();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to resolve.");
    }
  };

  if (loading) {
    return (
      <div className="flex min-h-[50vh] flex-col items-center justify-center p-8">
        <Loader2 className="mb-4 h-8 w-8 animate-spin text-indigo-400" />
        <p className="text-sm text-slate-400">
          Loading safety event telemetry...
        </p>
      </div>
    );
  }

  if (error || !eventData) {
    return (
      <div className="space-y-4 rounded-2xl border border-red-500/20 bg-red-500/10 p-8 text-center text-red-400">
        <AlertTriangle className="mx-auto h-10 w-10" />
        <h2 className="text-lg font-bold text-white">Event Unavailable</h2>
        <p className="text-xs text-slate-400">
          {error || "Event record not found."}
        </p>
        <Link
          href="/events"
          className="inline-flex items-center rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800"
        >
          <ArrowLeft className="mr-2 h-4 w-4" /> Return to Events Log
        </Link>
      </div>
    );
  }

  const camera = dashboardData?.cameras.find(
    (c) => c.id === eventData.camera_id,
  );

  return (
    <div className="space-y-8">
      {/* Back Button & Header */}
      <div>
        <Link
          href="/events"
          className="mb-4 inline-flex items-center text-xs text-slate-400 transition-colors hover:text-white"
        >
          <ArrowLeft className="mr-1 h-4 w-4" /> Back to Events Log
        </Link>
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <div className="flex items-center space-x-3">
              <span className="rounded-full border border-red-500/30 bg-red-500/20 px-3 py-1 text-xs font-extrabold uppercase text-red-300">
                {eventData.event_type.replace("_", " ")}
              </span>
              <span
                className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                  eventData.status === "resolved"
                    ? "bg-emerald-500/20 text-emerald-400"
                    : eventData.status === "acknowledged"
                      ? "bg-amber-500/20 text-amber-400"
                      : "bg-red-500/20 text-red-400"
                }`}
              >
                {eventData.status}
              </span>
            </div>
            <h1 className="mt-2 text-2xl font-bold text-white">
              Safety Event {eventData.id.slice(0, 8)}
            </h1>
            <p className="mt-1 text-xs text-slate-400">
              Detected by camera{" "}
              <span className="font-semibold text-white">
                {camera?.name || eventData.camera_id}
              </span>
            </p>
          </div>

          <div className="flex items-center space-x-2">
            <button
              onClick={handleGenerateCopilot}
              disabled={loadingCopilot}
              className="flex items-center rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 px-4 py-2 text-xs font-semibold text-white shadow-lg shadow-indigo-600/30 transition-all hover:from-indigo-500 hover:to-violet-500 disabled:opacity-50"
            >
              {loadingCopilot ? (
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              ) : (
                <Sparkles className="mr-2 h-4 w-4" />
              )}
              Generate Copilot AI Summary
            </button>
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-xs leading-relaxed text-amber-100">
        Copilot summaries are advisory text only. They are not detections,
        diagnoses, or authorization to act. A human operator must review the
        original event evidence before escalation or resolution.
      </div>

      {actionNotice && (
        <div className="flex items-center justify-between rounded-xl border border-emerald-500/20 bg-emerald-500/10 p-4 text-xs text-emerald-300">
          <span>{actionNotice}</span>
          <button
            onClick={() => setActionNotice(null)}
            className="ml-2 underline"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Copilot Summary Box */}
      {copilotSummary && (
        <div className="space-y-3 rounded-2xl border border-indigo-500/30 bg-gradient-to-r from-indigo-950 via-slate-950 to-violet-950/60 p-6 shadow-2xl">
          <div className="flex items-center space-x-2 text-sm font-bold text-indigo-300">
            <Sparkles className="h-5 w-5 text-indigo-400" />
            <span>Copilot Safety Assessment</span>
          </div>
          <p className="text-xs leading-relaxed text-slate-200">
            {copilotSummary.summary}
          </p>
          <div className="flex flex-wrap gap-2 pt-2 text-[10px]">
            {copilotSummary.recommended_actions?.map((act, i) => (
              <span
                key={i}
                className="rounded-lg border border-indigo-500/30 bg-indigo-500/20 px-2.5 py-1 text-indigo-200"
              >
                Recommended: {act}
              </span>
            ))}
          </div>
          <div className="pt-1 text-[10px] italic text-slate-400">
            {copilotSummary.confidence_note}
          </div>
        </div>
      )}

      {/* Main Content Grid: Media Frame & Metadata */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Media Frame Container */}
        <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-950 p-6 shadow-xl lg:col-span-2">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center text-sm font-bold text-white">
              <Camera className="mr-2 h-4 w-4 text-indigo-400" /> Frame Snapshot
              / Video Frame
            </h3>
            {mediaAccess && (
              <a
                href={mediaAccess.access_url}
                target="_blank"
                rel="noreferrer"
                className="flex items-center text-xs text-indigo-400 hover:text-indigo-300"
              >
                <Maximize2 className="mr-1 h-3.5 w-3.5" /> View Fullscreen
              </a>
            )}
          </div>

          <div className="relative flex aspect-video items-center justify-center overflow-hidden rounded-xl border border-slate-800 bg-slate-900">
            {mediaAccess?.access_url ? (
              <img
                src={mediaAccess.access_url}
                alt="Event snapshot"
                className="h-full w-full object-cover"
              />
            ) : (
              <div className="space-y-2 p-8 text-center text-slate-500">
                <Camera className="mx-auto h-10 w-10 text-slate-600" />
                <p className="text-xs">
                  Media snapshot access URL expired or upload pending from edge
                  agent.
                </p>
              </div>
            )}
          </div>

          {/* Mandated Confidence Disclaimer */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 text-xs leading-relaxed text-slate-300">
            <span className="font-semibold text-amber-300">
              Model Score Notice:{" "}
            </span>
            The local detector reported confidence{" "}
            <span className="font-mono font-bold text-indigo-300">
              {eventData.confidence.toFixed(2)}
            </span>
            . This is a model-specific score and does not guarantee real-world
            accuracy. Human operator verification required before safety
            escalation.
          </div>
        </div>

        {/* Sidebar: Detection Info & Response Actions */}
        <div className="space-y-6">
          {/* Metadata Card */}
          <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-950 p-6 shadow-xl">
            <h3 className="text-sm font-bold text-white">
              Detection Information
            </h3>
            <div className="space-y-3 divide-y divide-slate-800/60 text-xs">
              <div className="flex justify-between pt-1">
                <span className="text-slate-400">Person Count</span>
                <span className="font-semibold text-white">
                  {eventData.person_count ?? "Not reported"}
                </span>
              </div>
              <div className="flex justify-between pt-2">
                <span className="text-slate-400">Edge Detected At</span>
                <span className="text-slate-300">
                  {eventData.edge_detected_at
                    ? new Date(eventData.edge_detected_at).toLocaleString()
                    : "Syncing"}
                </span>
              </div>
              <div className="flex justify-between pt-2">
                <span className="text-slate-400">Cloud Received At</span>
                <span className="text-slate-300">
                  {new Date(eventData.cloud_received_at).toLocaleString()}
                </span>
              </div>
              <div className="flex justify-between pt-2">
                <span className="text-slate-400">Data Origin</span>
                <span className="font-mono uppercase text-indigo-300">
                  {eventData.data_origin}
                </span>
              </div>
            </div>
          </div>

          {/* Response Actions Form */}
          {canOperate && (
            <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-950 p-6 shadow-xl">
              <h3 className="text-sm font-bold text-white">
                Operator Response
              </h3>
              <textarea
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Add operator response note..."
                className="h-20 w-full rounded-lg border border-slate-800 bg-slate-900 p-3 text-xs text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
              <div className="grid grid-cols-2 gap-2">
                <button
                  onClick={handleAcknowledge}
                  className="rounded-lg border border-amber-500/30 bg-amber-600/20 px-3 py-2 text-xs font-semibold text-amber-300 transition-colors hover:bg-amber-600 hover:text-white"
                >
                  Acknowledge
                </button>
                <button
                  onClick={handleResolve}
                  className="rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white shadow-sm transition-colors hover:bg-emerald-500"
                >
                  Resolve Event
                </button>
              </div>
            </div>
          )}

          {/* History Log */}
          <div className="space-y-3 rounded-2xl border border-slate-800 bg-slate-950 p-6 text-xs shadow-xl">
            <h3 className="text-sm font-bold text-white">
              Lifecycle Audit History
            </h3>
            <div className="space-y-2">
              <div className="flex items-center space-x-2 text-slate-300">
                <Clock className="h-3.5 w-3.5 text-indigo-400" />
                <span>
                  Detected:{" "}
                  {new Date(eventData.occurred_at).toLocaleTimeString()}
                </span>
              </div>
              {eventData.actions?.map((act) => (
                <div
                  key={act.id}
                  className="flex items-center space-x-2 text-slate-400"
                >
                  <UserCheck className="h-3.5 w-3.5 text-emerald-400" />
                  <span className="capitalize">
                    {act.action}:{" "}
                    {new Date(act.created_at).toLocaleTimeString()}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
