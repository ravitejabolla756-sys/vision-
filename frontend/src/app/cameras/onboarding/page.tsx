import { requireServerSession } from "@/lib/server-session";
import { CameraOnboardingWizard } from "@/components/camera-onboarding-wizard";

export default async function CameraOnboardingPage() {
  const session = await requireServerSession();
  return <CameraOnboardingWizard session={session} />;
}
