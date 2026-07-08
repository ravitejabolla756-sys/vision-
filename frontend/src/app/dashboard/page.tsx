import { DashboardShell } from "@/components/dashboard-shell";
import { requireServerSession } from "@/lib/server-session";

export default async function DashboardPage() {
  const session = await requireServerSession();
  return <DashboardShell session={session} />;
}
