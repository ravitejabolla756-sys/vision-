import { PilotDashboard } from "@/components/pilot-dashboard";
import { requireServerSession } from "@/lib/server-session";

export default async function PilotPage() {
  const session = await requireServerSession();
  return (
    <PilotDashboard
      canManage={session.role === "owner" || session.role === "admin"}
      role={session.role}
    />
  );
}
