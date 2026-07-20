import { OperationsDashboard } from "@/components/operations-dashboard";
import { requireServerSession } from "@/lib/server-session";

export default async function EventsPage() {
  const session = await requireServerSession();
  return <OperationsDashboard initialView="events" session={session} />;
}
