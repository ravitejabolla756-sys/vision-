import { requireServerSession } from "@/lib/server-session";
import { EventDetailView } from "@/components/event-detail-view";

export default async function EventDetailPage({
  params,
}: {
  params: Promise<{ eventId: string }>;
}) {
  const session = await requireServerSession();
  const resolvedParams = await params;
  return <EventDetailView eventId={resolvedParams.eventId} session={session} />;
}
