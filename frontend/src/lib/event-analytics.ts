export type TimestampedEvent = {
  occurred_at: string;
};

export type EventHourBucket = {
  hour: string;
  events: number;
};

export function groupLoadedEventsByUtcHour(
  events: TimestampedEvent[],
): EventHourBucket[] {
  const counts = new Map<number, number>();
  for (const event of events) {
    const timestamp = new Date(event.occurred_at);
    if (Number.isNaN(timestamp.getTime())) continue;
    const hour = timestamp.getUTCHours();
    counts.set(hour, (counts.get(hour) ?? 0) + 1);
  }

  return [...counts.entries()]
    .sort(([left], [right]) => left - right)
    .map(([hour, count]) => ({
      hour: `${String(hour).padStart(2, "0")}:00`,
      events: count,
    }));
}
