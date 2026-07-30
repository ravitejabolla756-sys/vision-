"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  CheckCircle2,
  Circle,
  ShieldCheck,
  Building2,
  Cpu,
  Camera,
  Activity,
  Bell,
  UserPlus,
  ArrowRight,
  Shield,
  Loader2,
  Sparkles,
} from "lucide-react";

import { loadDashboardData } from "@/lib/visionguard-api";
import type { DashboardData } from "@/types/domain";
import type { SessionUser } from "@/types/auth";

export function OnboardingChecklist({ session }: { session: SessionUser }) {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    loadDashboardData(session.role)
      .then((res) => {
        setData(res);
        setLoading(false);
      })
      .catch((err) => {
        setError(
          err instanceof Error
            ? err.message
            : "Failed to load onboarding status.",
        );
        setLoading(false);
      });
  }, [session.role]);

  if (loading) {
    return (
      <div className="flex min-h-[50vh] flex-col items-center justify-center p-8 text-center">
        <Loader2 className="mb-4 h-8 w-8 animate-spin text-primary" />
        <p className="text-sm text-slate-500">
          Evaluating organization setup progress...
        </p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-xl border border-border bg-red-50 p-6 text-center text-critical">
        <p className="text-sm font-medium">{error}</p>
        <button
          onClick={() => window.location.reload()}
          className="mt-4 button-secondary px-4 py-2 text-xs"
        >
          Retry
        </button>
      </div>
    );
  }

  const hasOrg = Boolean(data?.organization?.name);
  const hasEdgeDevices = (data?.edgeDevices.length || 0) > 0;
  const hasCameras = (data?.cameras.length || 0) > 0;
  const hasOnlineCameras =
    data?.cameras.some((c) => c.status === "online") || false;
  const hasAlertRules = (data?.alertRules.length || 0) > 0;
  const hasStaff =
    (data?.staff.length || 0) > 1 || (data?.invitations.length || 0) > 0;

  const isViewer = session.role === "viewer";

  const steps = [
    {
      id: 1,
      title: "Confirm Organization Information",
      description:
        "Verify campus name, address, primary contacts, and local timezone.",
      completed: hasOrg,
      icon: Building2,
      actionHref: "/settings",
      actionText: isViewer ? "View Settings" : "Manage Settings",
    },
    {
      id: 2,
      title: "Pair an Edge Device",
      description:
        "Generate a secure pairing code and connect your local Vision OS edge processing unit.",
      completed: hasEdgeDevices,
      icon: Cpu,
      actionHref: "/edge-devices",
      actionText: isViewer ? "View Edge Devices" : "Pair Edge Device",
    },
    {
      id: 3,
      title: "Add or Synchronize Cameras",
      description: "Register safe camera metadata to your edge device scope.",
      completed: hasCameras,
      icon: Camera,
      actionHref: "/cameras",
      actionText: isViewer ? "View Cameras" : "Add Camera Metadata",
    },
    {
      id: 4,
      title: "Verify Camera Health",
      description:
        "Ensure RTSP feeds are reporting live frame rates and health telemetry to the edge agent.",
      completed: hasOnlineCameras,
      icon: Activity,
      actionHref: "/cameras",
      actionText: "Check Health Status",
    },
    {
      id: 5,
      title: "Create an Alert Rule",
      description:
        "Configure safety detection rules, minimum confidence thresholds, and notification channels.",
      completed: hasAlertRules,
      icon: Bell,
      actionHref: "/alert-rules",
      actionText: isViewer ? "View Alert Rules" : "Create Alert Rule",
    },
    {
      id: 6,
      title: "Invite Staff Members",
      description:
        "Grant safety operators and administrative staff secure role-based access.",
      completed: hasStaff,
      icon: UserPlus,
      actionHref: "/staff",
      actionText: isViewer ? "View Staff" : "Invite Team Members",
    },
    {
      id: 7,
      title: "Complete Setup",
      description:
        "Review system status and enter real-time safety monitoring mode.",
      completed: hasOrg && hasEdgeDevices && hasCameras && hasAlertRules,
      icon: ShieldCheck,
      actionHref: "/dashboard",
      actionText: "Go to Dashboard",
    },
  ];

  const completedCount = steps.filter((s) => s.completed).length;
  const progressPercent = Math.round((completedCount / steps.length) * 100);

  const currentStep =
    steps.find((s) => !s.completed) || steps[steps.length - 1];

  return (
    <div className="space-y-8">
      {/* Intro Section */}
      <div className="relative overflow-hidden rounded-xl border border-border bg-white p-6 shadow-panel sm:p-8">
        <div className="max-w-3xl space-y-4">
          <div className="inline-flex items-center space-x-2 rounded-full border border-border bg-blue-50 px-3 py-1 text-xs font-medium text-primary">
            <Sparkles className="h-3.5 w-3.5" />
            <span>Vision OS Onboarding</span>
          </div>
          <h1 className="text-3xl font-extrabold tracking-tight text-slate-900">
            Let’s Set Up Vision OS
          </h1>
          <p className="text-sm leading-relaxed text-slate-600">
            Follow this setup guide to connect your on-premise edge architecture
            and establish safety monitoring for your organization.
          </p>

          {/* RTSP Security Copy Callout */}
          <div className="flex items-start space-x-3 rounded-xl border border-amber-500/30 bg-slate-50/90 p-4 text-xs leading-relaxed text-amber-200/90">
            <Shield className="mt-0.5 h-5 w-5 flex-shrink-0 text-warning" />
            <div>
              <span className="font-semibold text-warning">
                Security Architecture Notice:{" "}
              </span>
              Camera RTSP credentials, passwords, and local network addresses
              are handled strictly through your local edge device agent. Cloud
              forms store only safe metadata (camera name, site location, serial
              ID) for tenant safety.
            </div>
          </div>
        </div>
      </div>

      {/* Progress Bar */}
      <div className="space-y-3 rounded-xl border border-border bg-white p-6">
        <div className="flex items-center justify-between text-sm">
          <span className="font-semibold text-slate-900">
            Overall Setup Progress
          </span>
          <span className="font-bold text-primary">{progressPercent}%</span>
        </div>
        <div className="h-3 w-full overflow-hidden rounded-full border border-border bg-slate-50">
          <div
            className="h-full rounded-full bg-primary transition-all duration-500"
            style={{ width: `${progressPercent}%` }}
          />
        </div>
        <div className="flex justify-between text-xs text-slate-500">
          <span>{completedCount} of 7 steps completed</span>
          <span>You can safely leave and return at any time</span>
        </div>
      </div>

      {/* Recommended Next Action */}
      {currentStep && (
        <div className="flex flex-col items-start justify-between gap-4 rounded-xl border border-border bg-blue-50 p-6 sm:flex-row sm:items-center">
          <div className="space-y-1">
            <span className="text-[11px] font-bold uppercase tracking-wider text-primary">
              Recommended Next Action
            </span>
            <h3 className="text-base font-semibold text-slate-900">
              {currentStep.title}
            </h3>
            <p className="text-xs text-slate-600">{currentStep.description}</p>
          </div>
          <Link
            href={currentStep.actionHref}
            className="flex flex-shrink-0 items-center rounded-xl bg-primary px-5 py-2.5 text-xs font-semibold text-white shadow-panel transition-colors hover:bg-primary-hover"
          >
            <span>{currentStep.actionText}</span>
            <ArrowRight className="ml-2 h-4 w-4" />
          </Link>
        </div>
      )}

      {/* Checklist Grid */}
      <div className="space-y-4">
        <h2 className="text-lg font-bold tracking-tight text-slate-900">
          Onboarding Checklist
        </h2>
        <div className="grid gap-4">
          {steps.map((step) => {
            const Icon = step.icon;
            return (
              <div
                key={step.id}
                className={`flex items-start justify-between gap-4 rounded-xl border p-5 transition-all sm:items-center ${
                  step.completed
                    ? "border-border bg-white/60 text-slate-600"
                    : "border-border bg-white text-slate-900"
                }`}
              >
                <div className="flex items-start space-x-4 sm:items-center">
                  {step.completed ? (
                    <CheckCircle2 className="mt-0.5 h-6 w-6 flex-shrink-0 text-success sm:mt-0" />
                  ) : (
                    <Circle className="mt-0.5 h-6 w-6 flex-shrink-0 text-slate-600 sm:mt-0" />
                  )}
                  <div className="hidden rounded-lg bg-slate-50 p-2 text-primary sm:block">
                    <Icon className="h-5 w-5" />
                  </div>
                  <div>
                    <div className="flex items-center space-x-2">
                      <span className="text-xs font-bold text-slate-500">
                        Step {step.id}
                      </span>
                      <h4
                        className={`text-sm font-semibold ${
                          step.completed
                            ? "text-slate-600 line-through decoration-slate-600"
                            : "text-slate-900"
                        }`}
                      >
                        {step.title}
                      </h4>
                    </div>
                    <p className="mt-0.5 text-xs text-slate-500">
                      {step.description}
                    </p>
                  </div>
                </div>

                <Link
                  href={step.actionHref}
                  className={`flex-shrink-0 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                    step.completed
                      ? "bg-slate-50 text-slate-500 hover:text-slate-900"
                      : "border border-border bg-primary/20 text-primary hover:bg-primary hover:text-slate-900"
                  }`}
                >
                  {step.completed ? "Review" : step.actionText}
                </Link>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}



