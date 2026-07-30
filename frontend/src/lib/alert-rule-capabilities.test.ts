import { describe, expect, it } from "vitest";

import {
  getAlertRuleCapability,
  isSupportedAlertRuleEventType,
  SUPPORTED_ALERT_RULE_EVENT_TYPES,
} from "@/lib/alert-rule-capabilities";
import type { EventType } from "@/types/domain";

describe("alert rule capability contract", () => {
  it("allows creation only for the current MVP rule types", () => {
    expect(SUPPORTED_ALERT_RULE_EVENT_TYPES).toEqual([
      "person",
      "intrusion",
      "crowd",
    ]);

    for (const eventType of SUPPORTED_ALERT_RULE_EVENT_TYPES) {
      expect(isSupportedAlertRuleEventType(eventType)).toBe(true);
      expect(getAlertRuleCapability(eventType)).toEqual({
        availability: "supported",
        canCreate: true,
        canManage: true,
        label: "Supported",
      });
    }
  });

  it("freezes every other registered event type as unavailable and unvalidated", () => {
    const frozenEventTypes: EventType[] = [
      "boundary_crossing",
      "loitering",
      "fall",
      "fire",
      "smoke",
      "fight",
      "vehicle_count",
      "vehicle_count_threshold",
      "wrong_direction_candidate",
      "stopped_vehicle_candidate",
      "parking_occupancy",
      "congestion_candidate",
      "restricted_vehicle_candidate",
    ];

    for (const eventType of frozenEventTypes) {
      expect(isSupportedAlertRuleEventType(eventType)).toBe(false);
      expect(getAlertRuleCapability(eventType)).toEqual({
        availability: "unavailable_unvalidated",
        canCreate: false,
        canManage: false,
        label: "Unavailable / unvalidated",
      });
    }
  });
});
