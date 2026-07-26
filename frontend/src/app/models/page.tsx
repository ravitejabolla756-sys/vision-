import { ModelRegistryDashboard } from "@/components/model-registry-dashboard";
import { requireServerSession } from "@/lib/server-session";

export default async function ModelsPage() {
  const session = await requireServerSession();
  const canManage = session.role === "owner" || session.role === "admin";
  return <ModelRegistryDashboard canManage={canManage} />;
}
