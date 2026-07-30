import { requireServerSession } from "@/lib/server-session";
import { SettingsView } from "@/components/settings-view";

export default async function SettingsPage() {
  const session = await requireServerSession();
  return <SettingsView session={session} />;
}
