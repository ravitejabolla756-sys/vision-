"use client";

import { useEffect, useState, useCallback } from "react";
import { ShieldAlert, Plus, Search, Loader2 } from "lucide-react";

import {
  getAlertRuleCapability,
  isSupportedAlertRuleEventType,
  SUPPORTED_ALERT_RULE_EVENT_TYPES,
} from "@/lib/alert-rule-capabilities";
import { visionguardApi, loadDashboardData } from "@/lib/visionguard-api";
import type { SupportedAlertRuleEventType } from "@/lib/alert-rule-capabilities";
import type { DashboardData, AlertRule } from "@/types/domain";
import type { SessionUser } from "@/types/auth";

export function AlertRulesManager({ session }: { session: SessionUser }) {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filters state
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");

  // Create / Edit modal state
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingRule, setEditingRule] = useState<AlertRule | null>(null);
  const [name, setName] = useState("");
  const [eventType, setEventType] =
    useState<SupportedAlertRuleEventType>("intrusion");
  const [confidenceThreshold, setConfidenceThreshold] = useState<number>(0.7);
  const [cooldownSeconds, setCooldownSeconds] = useState<number>(300);
  const [selectedRecipientIds, setSelectedRecipientIds] = useState<string[]>(
    [],
  );
  const [selectedChannels, setSelectedChannels] = useState<
    ("in_app" | "email")[]
  >(["in_app"]);

  const isAdmin = session.role === "owner" || session.role === "admin";

  const refresh = useCallback(async () => {
    try {
      const res = await loadDashboardData(session.role);
      setData(res);
      if (res.staff.length > 0 && selectedRecipientIds.length === 0) {
        setSelectedRecipientIds([res.staff[0].id]);
      }
      setLoading(false);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load alert rules.",
      );
      setLoading(false);
    }
  }, [session.role, selectedRecipientIds.length]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const handleSaveRule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!isSupportedAlertRuleEventType(eventType)) {
      setError("This alert-rule event type is unavailable and unvalidated.");
      return;
    }
    if (!name.trim()) {
      setError("Please enter a rule name.");
      return;
    }
    if (selectedRecipientIds.length === 0) {
      setError("Please select at least one staff recipient.");
      return;
    }
    if (selectedChannels.length === 0) {
      setError("Please select at least one notification channel.");
      return;
    }

    setError(null);
    try {
      if (editingRule) {
        await visionguardApi.updateAlertRule(editingRule.id, {
          name: name.trim(),
          minimum_confidence: confidenceThreshold,
          cooldown_seconds: cooldownSeconds,
          recipient_user_ids: selectedRecipientIds,
          channels: selectedChannels,
        });
      } else {
        await visionguardApi.createAlertRule({
          name: name.trim(),
          event_type: eventType,
          minimum_confidence: confidenceThreshold,
          cooldown_seconds: cooldownSeconds,
          recipient_user_ids: selectedRecipientIds,
          channels: selectedChannels,
        });
      }
      setIsModalOpen(false);
      setEditingRule(null);
      setName("");
      refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to save alert rule.",
      );
    }
  };

  const handleEditRule = (rule: AlertRule) => {
    if (!isSupportedAlertRuleEventType(rule.event_type)) {
      setError(
        "This stored rule uses an unavailable or unvalidated event type and cannot be edited.",
      );
      return;
    }

    setEditingRule(rule);
    setName(rule.name);
    setEventType(rule.event_type);
    setConfidenceThreshold(rule.minimum_confidence ?? 0.7);
    setCooldownSeconds(rule.cooldown_seconds);
    setSelectedRecipientIds(rule.recipient_user_ids || []);
    setSelectedChannels(rule.channels || ["in_app"]);
    setIsModalOpen(true);
  };

  const handleToggleRule = async (rule: AlertRule) => {
    if (!getAlertRuleCapability(rule.event_type).canManage) {
      setError(
        "This stored rule uses an unavailable or unvalidated event type and cannot be enabled or toggled.",
      );
      return;
    }
    try {
      await visionguardApi.setAlertRuleEnabled(rule.id, !rule.enabled);
      refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to toggle rule state.",
      );
    }
  };

  if (loading) {
    return (
      <div className="flex min-h-[50vh] flex-col items-center justify-center p-8">
        <Loader2 className="mb-4 h-8 w-8 animate-spin text-primary" />
        <p className="text-sm text-slate-500">
          Loading safety alert trigger rules...
        </p>
      </div>
    );
  }

  const rules = data?.alertRules || [];
  const staff = data?.staff || [];

  const enabledCount = rules.filter(
    (rule) => rule.enabled && getAlertRuleCapability(rule.event_type).canManage,
  ).length;
  const unavailableCount = rules.filter(
    (rule) => !getAlertRuleCapability(rule.event_type).canManage,
  ).length;

  const filteredRules = rules.filter((r) => {
    const matchesSearch = r.name.toLowerCase().includes(search.toLowerCase());
    const matchesStatus =
      statusFilter === "all" ||
      (statusFilter === "enabled" && r.enabled) ||
      (statusFilter === "disabled" && !r.enabled);
    return matchesSearch && matchesStatus;
  });

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Alert Trigger Rules
          </h1>
          <p className="mt-1 text-xs text-slate-500">
            Notification dispatch rules for the currently supported person,
            intrusion, and crowd event contracts. Detector scores require human
            review.
          </p>
        </div>
        {isAdmin && (
          <button
            onClick={() => setIsModalOpen(true)}
            className="flex items-center rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-white shadow-panel transition-all hover:bg-primary-hover"
          >
            <Plus className="mr-2 h-4 w-4" /> Create Alert Rule
          </button>
        )}
      </div>

      {error && (
        <div className="flex items-center justify-between rounded-xl border border-border bg-red-50 p-4 text-xs text-critical">
          <span>{error}</span>
          <button onClick={() => setError(null)} className="ml-2 underline">
            Dismiss
          </button>
        </div>
      )}

      {/* Summary Grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-border bg-white p-4">
          <span className="text-xs font-medium text-slate-500">
            Total Alert Rules
          </span>
          <div className="mt-1 text-2xl font-extrabold text-slate-900">
            {rules.length}
          </div>
        </div>
        <div className="rounded-xl border border-border bg-white p-4">
          <span className="text-xs font-medium text-success">
            Supported / Enabled
          </span>
          <div className="mt-1 text-2xl font-extrabold text-success">
            {enabledCount}
          </div>
        </div>
        <div className="rounded-xl border border-border bg-white p-4">
          <span className="text-xs font-medium text-slate-500">
            Unavailable / Unvalidated
          </span>
          <div className="mt-1 text-2xl font-extrabold text-slate-500">
            {unavailableCount}
          </div>
        </div>
      </div>

      {/* Rules Table */}
      <div className="overflow-hidden rounded-xl border border-border bg-white shadow-panel">
        {filteredRules.length === 0 ? (
          <div className="p-12 text-center text-sm text-slate-500">
            <ShieldAlert className="mx-auto mb-3 h-10 w-10 text-slate-600" />
            No alert rules configured yet. Click &quot;Create Alert Rule&quot;
            to define event trigger thresholds.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border bg-slate-50 font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-3.5">Rule Name</th>
                  <th className="px-5 py-3.5">Event Type</th>
                  <th className="px-5 py-3.5">Min Confidence</th>
                  <th className="px-5 py-3.5">Cooldown</th>
                  <th className="px-5 py-3.5">Status</th>
                  <th className="px-5 py-3.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 text-slate-600">
                {filteredRules.map((rule) => (
                  <tr
                    key={rule.id}
                    className="transition-colors hover:bg-slate-50/40"
                  >
                    <td className="px-5 py-4 font-semibold text-slate-900">
                      {rule.name}
                    </td>
                    <td className="px-5 py-4">
                      <div className="font-mono capitalize text-primary">
                        {rule.event_type.replace("_", " ")}
                      </div>
                      <div
                        className={`mt-1 text-[10px] font-semibold uppercase ${
                          getAlertRuleCapability(rule.event_type).canManage
                            ? "text-success"
                            : "text-warning"
                        }`}
                      >
                        {getAlertRuleCapability(rule.event_type).label}
                      </div>
                    </td>
                    <td className="px-5 py-4 font-bold text-slate-700">
                      {((rule.minimum_confidence ?? 0.7) * 100).toFixed(0)}%
                    </td>
                    <td className="px-5 py-4 text-slate-500">
                      {rule.cooldown_seconds}s
                    </td>
                    <td className="px-5 py-4">
                      {getAlertRuleCapability(rule.event_type).canManage ? (
                        <button
                          disabled={!isAdmin}
                          onClick={() => handleToggleRule(rule)}
                          className={`rounded-full px-3 py-1 text-[10px] font-bold uppercase transition-colors disabled:cursor-not-allowed disabled:opacity-60 ${
                            rule.enabled
                              ? "border border-emerald-500/30 bg-emerald-500/20 text-success"
                              : "border border-border bg-slate-50 text-slate-600"
                          }`}
                          type="button"
                        >
                          {rule.enabled ? "Enabled" : "Disabled"}
                        </button>
                      ) : (
                        <div>
                          <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-3 py-1 text-[10px] font-bold uppercase text-warning">
                            Controls disabled
                          </span>
                          <div className="mt-2 text-[10px] text-slate-500">
                            Stored state:{" "}
                            {rule.enabled ? "enabled" : "disabled"}
                          </div>
                        </div>
                      )}
                    </td>
                    <td className="space-x-2 px-5 py-4 text-right">
                      {isAdmin &&
                        getAlertRuleCapability(rule.event_type).canManage && (
                          <>
                            <button
                              onClick={() => handleEditRule(rule)}
                              className="text-xs text-primary underline hover:text-primary"
                              type="button"
                            >
                              Edit
                            </button>
                            <button
                              onClick={() => handleToggleRule(rule)}
                              className="text-xs text-slate-500 underline hover:text-slate-900"
                              type="button"
                            >
                              Toggle State
                            </button>
                          </>
                        )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Create Rule Modal */}
      {isModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-white/80 p-4 backdrop-blur-sm">
          <form
            onSubmit={handleSaveRule}
            className="w-full max-w-lg space-y-4 rounded-xl border border-border bg-slate-50 p-6"
          >
            <h3 className="text-base font-bold text-slate-900">
              {editingRule
                ? "Edit Safety Alert Rule"
                : "Create Safety Alert Rule"}
            </h3>

            <div className="space-y-4 text-xs">
              <div>
                <label className="mb-1 block font-medium text-slate-600">
                  Rule Name *
                </label>
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Critical Intrusion Alert"
                  className="w-full rounded-lg border border-border bg-white px-3 py-2 text-slate-900 focus:outline-none"
                  required
                />
              </div>

              <div>
                <label className="mb-1 block font-medium text-slate-600">
                  Trigger Event Type
                </label>
                <select
                  value={eventType}
                  disabled={Boolean(editingRule)}
                  onChange={(e) =>
                    setEventType(e.target.value as SupportedAlertRuleEventType)
                  }
                  className="w-full rounded-lg border border-border bg-white px-3 py-2 capitalize text-slate-900 focus:outline-none disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {SUPPORTED_ALERT_RULE_EVENT_TYPES.map((t) => (
                    <option key={t} value={t}>
                      {t.replace("_", " ")}
                    </option>
                  ))}
                </select>
                <p className="mt-1 text-[10px] text-slate-500">
                  Creation is limited to currently supported MVP event
                  contracts.
                </p>
              </div>

              <div>
                <label className="mb-1 block font-medium text-slate-600">
                  Detector Confidence Threshold:{" "}
                  {(confidenceThreshold * 100).toFixed(0)}%
                </label>
                <input
                  type="range"
                  min="0.1"
                  max="0.99"
                  step="0.05"
                  value={confidenceThreshold}
                  onChange={(e) =>
                    setConfidenceThreshold(parseFloat(e.target.value))
                  }
                  className="w-full accent-indigo-500"
                />
              </div>

              <div>
                <label className="mb-1 block font-medium text-slate-600">
                  Cooldown Seconds
                </label>
                <input
                  type="number"
                  value={cooldownSeconds}
                  onChange={(e) =>
                    setCooldownSeconds(parseInt(e.target.value) || 60)
                  }
                  className="w-full rounded-lg border border-border bg-white px-3 py-2 text-slate-900 focus:outline-none"
                />
              </div>
            </div>

            <div className="flex justify-end space-x-2 pt-2">
              <button
                type="button"
                onClick={() => setIsModalOpen(false)}
                className="px-4 py-2 text-xs text-slate-500 hover:text-slate-900"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-white hover:bg-primary-hover"
              >
                Save Rule
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}



