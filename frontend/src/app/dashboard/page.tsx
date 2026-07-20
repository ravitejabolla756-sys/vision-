import { OperationsDashboard } from "@/components/operations-dashboard";
import { requireServerSession } from "@/lib/server-session";

export default async function DashboardPage() {
  const session = await requireServerSession();
  return <OperationsDashboard initialView="overview" session={session} />;
}
