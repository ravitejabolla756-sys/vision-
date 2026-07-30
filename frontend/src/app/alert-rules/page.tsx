import { requireServerSession } from "@/lib/server-session";
import { AlertRulesManager } from "@/components/alert-rules-manager";

export default async function AlertRulesPage() {
  const session = await requireServerSession();
  return <AlertRulesManager session={session} />;
}
