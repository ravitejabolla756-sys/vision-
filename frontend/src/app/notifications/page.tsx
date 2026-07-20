import { OperationsDashboard } from "@/components/operations-dashboard";
import { requireServerSession } from "@/lib/server-session";

export default async function NotificationsPage() {
  const session = await requireServerSession();
  return <OperationsDashboard initialView="notifications" session={session} />;
}
