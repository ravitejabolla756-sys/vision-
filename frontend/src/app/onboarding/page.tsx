import { requireServerSession } from "@/lib/server-session";
import { OnboardingChecklist } from "@/components/onboarding-checklist";

export default async function OnboardingPage() {
  const session = await requireServerSession();
  return <OnboardingChecklist session={session} />;
}
