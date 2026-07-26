export function measured(
  value: number | null,
  format?: (value: number) => string,
): string {
  if (value === null) return "Not measured";
  return format ? format(value) : value.toLocaleString();
}

export function PilotMetric({
  label,
  value,
  note,
}: {
  label: string;
  value: string;
  note?: string;
}) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <dt className="text-xs font-semibold uppercase tracking-wide text-steel">
        {label}
      </dt>
      <dd className="mt-2 text-xl font-semibold text-ink">{value}</dd>
      {note ? <p className="mt-1 text-xs text-steel">{note}</p> : null}
    </div>
  );
}
