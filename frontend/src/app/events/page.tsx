import { requireServerSession } from "@/lib/server-session";
import { EventsManager } from "@/components/events-manager";

export default async function EventsPage() {
  const session = await requireServerSession();
  return <EventsManager session={session} />;
}
