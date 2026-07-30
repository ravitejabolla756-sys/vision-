"use client";

import { useEffect, useState, useCallback } from "react";
import {
  Building2,
  Shield,
  Bell,
  Cpu,
  Lock,
  Save,
  CheckCircle2,
  Loader2,
  AlertTriangle,
} from "lucide-react";

import { visionguardApi, loadDashboardData } from "@/lib/visionguard-api";
import type { Organization, DashboardData } from "@/types/domain";
import type { SessionUser } from "@/types/auth";

export function SettingsView({ session }: { session: SessionUser }) {
  const [activeTab, setActiveTab] = useState<
    "organization" | "security" | "notifications" | "integrations" | "privacy"
  >("organization");
  const [org, setOrg] = useState<Organization | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  // Form state
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [address, setAddress] = useState("");
  const [timezone, setTimezone] = useState("UTC");
  const [language, setLanguage] = useState("en");

  const isAdmin = session.role === "owner" || session.role === "admin";

  const refresh = useCallback(async () => {
    try {
      const res = await loadDashboardData(session.role);
      if (res.organization) {
        setOrg(res.organization);
        setName(res.organization.name);
        setEmail(res.organization.email);
        setPhone(res.organization.phone || "");
        setAddress(res.organization.address || "");
        setTimezone(res.organization.timezone || "UTC");
        setLanguage(res.organization.language || "en");
      }
      setLoading(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load settings.");
      setLoading(false);
    }
  }, [session.role]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const handleSaveOrg = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setSuccess(null);
    try {
      await visionguardApi.updateOrganization({
        name: name.trim(),
        phone: phone.trim() || null,
        address: address.trim() || null,
        timezone,
        language,
      });
      setSuccess("Organization settings updated successfully.");
      refresh();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to save organization changes.",
      );
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="flex min-h-[50vh] flex-col items-center justify-center p-8">
        <Loader2 className="mb-4 h-8 w-8 animate-spin text-primary" />
        <p className="text-sm text-slate-500">Loading system settings...</p>
      </div>
    );
  }

  return (
    <div className="space-y-8">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          System & Organization Settings
        </h1>
        <p className="mt-1 text-xs text-slate-500">
          Global Vision OS settings, organization profile, and safety controls.
        </p>
      </div>

      {error && (
        <div className="flex items-center justify-between rounded-xl border border-border bg-red-50 p-4 text-xs text-critical">
          <span>{error}</span>
          <button onClick={() => setError(null)} className="ml-2 underline">
            Dismiss
          </button>
        </div>
      )}

      {success && (
        <div className="flex items-center justify-between rounded-xl border border-border bg-emerald-50 p-4 text-xs text-success">
          <span>{success}</span>
          <button onClick={() => setSuccess(null)} className="ml-2 underline">
            Dismiss
          </button>
        </div>
      )}

      {/* Tabs Bar */}
      <div className="flex items-center space-x-2 overflow-x-auto border-b border-border pb-2 text-xs font-semibold">
        {[
          { id: "organization", label: "Organization", icon: Building2 },
          { id: "security", label: "Security & Access", icon: Shield },
          { id: "notifications", label: "Notification Channels", icon: Bell },
          { id: "integrations", label: "Edge Architecture", icon: Cpu },
          { id: "privacy", label: "Data Retention & Privacy", icon: Lock },
        ].map((tab) => {
          const Icon = tab.icon;
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id as any)}
              className={`flex items-center whitespace-nowrap rounded-lg px-4 py-2 transition-colors ${
                isActive
                  ? "bg-blue-50 text-primary"
                  : "text-slate-500 hover:bg-slate-50 hover:text-slate-900"
              }`}
            >
              <Icon className="mr-2 h-4 w-4" />
              {tab.label}
            </button>
          );
        })}
      </div>

      {/* Tab 1: Organization */}
      {activeTab === "organization" && (
        <form
          onSubmit={handleSaveOrg}
          className="max-w-3xl space-y-6 rounded-xl border border-border bg-white p-6 shadow-panel sm:p-8"
        >
          <h2 className="text-lg font-bold text-slate-900">Organization Profile</h2>

          <div className="space-y-4 text-xs">
            <div>
              <label className="mb-1 block font-medium text-slate-600">
                Organization Name *
              </label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                disabled={!isAdmin}
                className="w-full rounded-lg border border-border bg-slate-50 px-3 py-2 text-slate-900 focus:outline-none focus:ring-2 focus:ring-primary disabled:opacity-50"
                required
              />
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1 block font-medium text-slate-600">
                  Contact Email (Read-only)
                </label>
                <input
                  type="email"
                  value={email}
                  readOnly
                  disabled
                  className="w-full cursor-not-allowed rounded-lg border border-border bg-slate-50 px-3 py-2 text-slate-500 opacity-60 focus:outline-none"
                />
              </div>

              <div>
                <label className="mb-1 block font-medium text-slate-600">
                  Contact Phone
                </label>
                <input
                  type="text"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  disabled={!isAdmin}
                  className="w-full rounded-lg border border-border bg-slate-50 px-3 py-2 text-slate-900 focus:outline-none focus:ring-2 focus:ring-primary disabled:opacity-50"
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block font-medium text-slate-600">
                Campus Address
              </label>
              <input
                type="text"
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                disabled={!isAdmin}
                className="w-full rounded-lg border border-border bg-slate-50 px-3 py-2 text-slate-900 focus:outline-none focus:ring-2 focus:ring-primary disabled:opacity-50"
              />
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1 block font-medium text-slate-600">
                  Timezone
                </label>
                <select
                  value={timezone}
                  onChange={(e) => setTimezone(e.target.value)}
                  disabled={!isAdmin}
                  className="w-full rounded-lg border border-border bg-slate-50 px-3 py-2 text-slate-900 focus:outline-none disabled:opacity-50"
                >
                  <option value="UTC">UTC (Universal Time)</option>
                  <option value="America/New_York">
                    America/New_York (Eastern)
                  </option>
                  <option value="America/Chicago">
                    America/Chicago (Central)
                  </option>
                  <option value="America/Los_Angeles">
                    America/Los_Angeles (Pacific)
                  </option>
                  <option value="Asia/Kolkata">Asia/Kolkata (IST)</option>
                </select>
              </div>

              <div>
                <label className="mb-1 block font-medium text-slate-600">
                  Language
                </label>
                <select
                  value={language}
                  onChange={(e) => setLanguage(e.target.value)}
                  disabled={!isAdmin}
                  className="w-full rounded-lg border border-border bg-slate-50 px-3 py-2 text-slate-900 focus:outline-none disabled:opacity-50"
                >
                  <option value="en">English (US)</option>
                  <option value="es">Español</option>
                </select>
              </div>
            </div>
          </div>

          {isAdmin && (
            <div className="flex justify-end pt-4">
              <button
                type="submit"
                disabled={saving}
                className="flex items-center rounded-xl bg-primary px-5 py-2.5 text-xs font-semibold text-white shadow-panel hover:bg-primary-hover disabled:opacity-50"
              >
                {saving ? (
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                ) : (
                  <Save className="mr-2 h-4 w-4" />
                )}
                Save Changes
              </button>
            </div>
          )}
        </form>
      )}

      {/* Tab 2: Security */}
      {activeTab === "security" && (
        <div className="max-w-3xl space-y-6 rounded-xl border border-border bg-white p-6 text-xs shadow-panel sm:p-8">
          <h2 className="text-lg font-bold text-slate-900">
            Security & Access Controls
          </h2>

          <div className="space-y-4">
            <div className="flex items-center justify-between rounded-xl border border-border bg-slate-50 p-4">
              <div>
                <div className="font-semibold text-slate-900">
                  Session Security Policy
                </div>
                <div className="mt-0.5 text-[11px] text-slate-500">
                  HttpOnly CSRF-protected authentication tokens active.
                </div>
              </div>
              <span className="rounded bg-emerald-500/20 px-2.5 py-1 text-[10px] font-bold uppercase text-success">
                Active
              </span>
            </div>

            <div className="flex items-center justify-between rounded-xl border border-border bg-slate-50 p-4">
              <div>
                <div className="font-semibold text-slate-900">
                  Multi-Factor Authentication (2FA)
                </div>
                <div className="mt-0.5 text-[11px] text-slate-500">
                  Organisational 2FA enforcement configuration.
                </div>
              </div>
              <span className="rounded bg-slate-800 px-2.5 py-1 text-[10px] font-bold uppercase text-slate-500">
                Standard
              </span>
            </div>
          </div>
        </div>
      )}

      {/* Tab 3: Notifications */}
      {activeTab === "notifications" && (
        <div className="max-w-3xl space-y-6 rounded-xl border border-border bg-white p-6 text-xs shadow-panel sm:p-8">
          <h2 className="text-lg font-bold text-slate-900">
            Notification Channels
          </h2>
          <div className="space-y-3">
            <div className="flex items-center justify-between rounded-xl border border-border bg-slate-50 p-4">
              <div>
                <div className="font-semibold text-slate-900">
                  In-App Banner Notifications
                </div>
                <div className="text-[11px] text-slate-500">
                  Real-time WebSocket alerts
                </div>
              </div>
              <span className="font-bold text-success">Enabled</span>
            </div>
            <div className="flex items-center justify-between rounded-xl border border-border bg-slate-50 p-4">
              <div>
                <div className="font-semibold text-slate-900">
                  Email Digest Dispatch
                </div>
                <div className="text-[11px] text-slate-500">
                  Alert notification emails to staff
                </div>
              </div>
              <span className="font-bold text-success">Enabled</span>
            </div>
          </div>
        </div>
      )}

      {/* Tab 4: Integrations */}
      {activeTab === "integrations" && (
        <div className="max-w-3xl space-y-6 rounded-xl border border-border bg-white p-6 text-xs shadow-panel sm:p-8">
          <h2 className="text-lg font-bold text-slate-900">
            Edge Architecture Integrations
          </h2>
          <div className="space-y-2 rounded-xl border border-border bg-slate-50 p-4">
            <div className="font-semibold text-slate-900">
              On-Premise Edge Agent Stream Pipeline
            </div>
            <p className="text-[11px] leading-relaxed text-slate-500">
              Camera frames remain on the Edge Agent and pass through the
              provider-neutral local ONNX detector boundary. OpenVINO is an
              optional local provider where configured and runtime-validated.
              Only safe metadata and event records pass through secure HTTPS/WSS
              channels.
            </p>
          </div>
        </div>
      )}

      {/* Tab 5: Data Retention */}
      {activeTab === "privacy" && (
        <div className="max-w-3xl space-y-6 rounded-xl border border-border bg-white p-6 text-xs shadow-panel sm:p-8">
          <h2 className="text-lg font-bold text-slate-900">
            Data Retention & Privacy Controls
          </h2>
          <div className="space-y-2 rounded-xl border border-border bg-slate-50 p-4">
            <div className="font-semibold text-slate-900">
              Media Snapshot Retention
            </div>
            <p className="text-[11px] leading-relaxed text-slate-500">
              Snapshot, clip, and metadata retention values are recorded policy
              metadata. Automatic deletion and operational retention enforcement
              have not yet been validated. Each deployment remains responsible
              for approving and verifying its legal and privacy obligations.
            </p>
          </div>
        </div>
      )}
    </div>
  );
}



