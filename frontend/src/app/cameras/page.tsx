import { OperationsDashboard } from "@/components/operations-dashboard";
import { requireServerSession } from "@/lib/server-session";

export default async function CamerasPage() {
  const session = await requireServerSession();
  return <OperationsDashboard initialView="cameras" session={session} />;
}
