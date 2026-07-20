import { OperationsDashboard } from "@/components/operations-dashboard";
import { requireServerSession } from "@/lib/server-session";

export default async function OrganizationPage() {
  const session = await requireServerSession();
  return <OperationsDashboard initialView="organization" session={session} />;
}
