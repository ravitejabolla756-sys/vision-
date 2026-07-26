import { FounderMetrics } from "@/components/founder-metrics";
import { requireServerSession } from "@/lib/server-session";

export default async function FounderMetricsPage() {
  await requireServerSession();
  return <FounderMetrics />;
}
