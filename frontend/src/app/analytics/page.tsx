import { requireServerSession } from "@/lib/server-session";
import { AnalyticsDashboard } from "@/components/analytics-dashboard";

export default async function AnalyticsPage() {
  const session = await requireServerSession();
  return <AnalyticsDashboard session={session} />;
}
