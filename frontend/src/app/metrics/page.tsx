import { OperationsDashboard } from "@/components/operations-dashboard";
import { requireServerSession } from "@/lib/server-session";

export default async function MetricsPage() {
  const session = await requireServerSession();
  return <OperationsDashboard initialView="metrics" session={session} />;
}
