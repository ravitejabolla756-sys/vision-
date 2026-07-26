"use client";

import { useState } from "react";

import { visionguardApi } from "@/lib/visionguard-api";
import type { EventFeedbackCategory } from "@/types/domain";

const categories: { value: EventFeedbackCategory; label: string }[] = [
  { value: "correct", label: "Correct" },
  { value: "false_positive", label: "False positive" },
  { value: "wrong_count", label: "Wrong count" },
  { value: "missed_context", label: "Missed context" },
  { value: "wrong_event_type", label: "Wrong event type" },
  { value: "uncertain", label: "Uncertain" },
  { value: "poor_media", label: "Poor media" },
  { value: "model_failure", label: "Model failure" },
];

export function EventFeedbackControls({
  eventId,
  disabled,
}: {
  eventId: string;
  disabled: boolean;
}) {
  const [category, setCategory] = useState<EventFeedbackCategory>("correct");
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const submit = async () => {
    setSaving(true);
    try {
      await visionguardApi.recordEventFeedback(eventId, { category });
      setMessage("Anonymous model feedback saved.");
    } catch (caught) {
      setMessage(
        caught instanceof Error
          ? caught.message
          : "Feedback could not be saved.",
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="flex flex-wrap items-center gap-2 rounded-md border border-slate-200 bg-slate-50 p-2">
      <label className="sr-only" htmlFor={`feedback-category-${eventId}`}>
        Feedback category
      </label>
      <select
        className="rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs"
        disabled={disabled || saving}
        id={`feedback-category-${eventId}`}
        onChange={(event) =>
          setCategory(event.target.value as EventFeedbackCategory)
        }
        value={category}
      >
        {categories.map((item) => (
          <option key={item.value} value={item.value}>
            {item.label}
          </option>
        ))}
      </select>
      <button
        className="rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs font-medium disabled:opacity-50"
        disabled={disabled || saving}
        onClick={() => void submit()}
        type="button"
      >
        {saving ? "Saving..." : "Save model feedback"}
      </button>
      {message ? (
        <span aria-live="polite" className="text-xs text-steel">
          {message}
        </span>
      ) : null}
    </div>
  );
}
