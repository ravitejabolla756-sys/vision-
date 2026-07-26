import { PilotOnboardingChecklist } from "@/components/pilot-onboarding";
import { requireServerSession } from "@/lib/server-session";

export default async function PilotOnboardingPage() {
  const session = await requireServerSession();
  return (
    <PilotOnboardingChecklist
      canManage={session.role === "owner" || session.role === "admin"}
    />
  );
}
