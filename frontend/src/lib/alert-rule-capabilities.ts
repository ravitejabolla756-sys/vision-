import type { EventType } from "@/types/domain";

export const SUPPORTED_ALERT_RULE_EVENT_TYPES = [
  "person",
  "intrusion",
  "crowd",
] as const satisfies readonly EventType[];

export type SupportedAlertRuleEventType =
  (typeof SUPPORTED_ALERT_RULE_EVENT_TYPES)[number];

export type AlertRuleCapability =
  | {
      availability: "supported";
      canCreate: true;
      canManage: true;
      label: "Supported";
    }
  | {
      availability: "unavailable_unvalidated";
      canCreate: false;
      canManage: false;
      label: "Unavailable / unvalidated";
    };

const SUPPORTED_EVENT_TYPE_SET = new Set<EventType>(
  SUPPORTED_ALERT_RULE_EVENT_TYPES,
);

export function isSupportedAlertRuleEventType(
  eventType: EventType,
): eventType is SupportedAlertRuleEventType {
  return SUPPORTED_EVENT_TYPE_SET.has(eventType);
}

export function getAlertRuleCapability(
  eventType: EventType,
): AlertRuleCapability {
  if (isSupportedAlertRuleEventType(eventType)) {
    return {
      availability: "supported",
      canCreate: true,
      canManage: true,
      label: "Supported",
    };
  }

  return {
    availability: "unavailable_unvalidated",
    canCreate: false,
    canManage: false,
    label: "Unavailable / unvalidated",
  };
}
