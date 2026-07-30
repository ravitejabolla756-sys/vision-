import { requireServerSession } from "@/lib/server-session";
import { DashboardOverview } from "@/components/dashboard-overview";

export default async function DashboardPage() {
  const session = await requireServerSession();
  return <DashboardOverview session={session} />;
}
