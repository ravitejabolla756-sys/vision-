import { OperationsDashboard } from "@/components/operations-dashboard";
import { requireServerSession } from "@/lib/server-session";

export default async function EdgeDevicesPage() {
  const session = await requireServerSession();
  return <OperationsDashboard initialView="edge" session={session} />;
}
