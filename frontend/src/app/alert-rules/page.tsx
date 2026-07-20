import { OperationsDashboard } from "@/components/operations-dashboard";
import { requireServerSession } from "@/lib/server-session";

export default async function AlertRulesPage() {
  const session = await requireServerSession();
  return <OperationsDashboard initialView="alerts" session={session} />;
}
