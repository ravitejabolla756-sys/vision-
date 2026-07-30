import { requireServerSession } from "@/lib/server-session";
import { EdgeDevicesManager } from "@/components/edge-devices-manager";

export default async function EdgeDevicesPage() {
  const session = await requireServerSession();
  return <EdgeDevicesManager session={session} />;
}
