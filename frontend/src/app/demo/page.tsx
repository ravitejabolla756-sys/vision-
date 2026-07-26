import { DemoLab } from "@/components/demo-lab";
import { requireServerSession } from "@/lib/server-session";

export default async function DemoPage() {
  const session = await requireServerSession();
  return (
    <DemoLab canManage={session.role === "owner" || session.role === "admin"} />
  );
}
