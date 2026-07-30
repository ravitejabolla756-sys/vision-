import { requireServerSession } from "@/lib/server-session";
import { ProfileView } from "@/components/profile-view";

export default async function ProfilePage() {
  const session = await requireServerSession();
  return <ProfileView session={session} />;
}
