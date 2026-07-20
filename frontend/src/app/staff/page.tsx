import { OperationsDashboard } from "@/components/operations-dashboard";
import { requireServerSession } from "@/lib/server-session";

export default async function StaffPage() {
  const session = await requireServerSession();
  return <OperationsDashboard initialView="staff" session={session} />;
}
