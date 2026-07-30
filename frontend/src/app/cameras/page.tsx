import { requireServerSession } from "@/lib/server-session";
import { CamerasManager } from "@/components/cameras-manager";

export default async function CamerasPage() {
  const session = await requireServerSession();
  return <CamerasManager session={session} />;
}
