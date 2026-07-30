import { requireServerSession } from "@/lib/server-session";
import { StaffManager } from "@/components/staff-manager";

export default async function StaffPage() {
  const session = await requireServerSession();
  return <StaffManager session={session} />;
}
