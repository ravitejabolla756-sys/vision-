import { describe, expect, it } from "vitest";

import { groupLoadedEventsByUtcHour } from "@/lib/event-analytics";

describe("groupLoadedEventsByUtcHour", () => {
  it("groups only recorded timestamps without inventing empty-hour values", () => {
    expect(
      groupLoadedEventsByUtcHour([
        { occurred_at: "2026-07-29T10:05:00Z" },
        { occurred_at: "2026-07-29T10:55:00Z" },
        { occurred_at: "2026-07-29T14:00:00Z" },
        { occurred_at: "not-a-timestamp" },
      ]),
    ).toEqual([
      { hour: "10:00", events: 2 },
      { hour: "14:00", events: 1 },
    ]);
  });

  it("returns no buckets when no timestamped events are loaded", () => {
    expect(groupLoadedEventsByUtcHour([])).toEqual([]);
  });
});
