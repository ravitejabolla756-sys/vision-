import { requireServerSession } from "@/lib/server-session";
import { ZoneEditor } from "@/components/zone-editor";

export default async function CameraZonesPage({
  params,
}: {
  params: Promise<{ cameraId: string }>;
}) {
  const session = await requireServerSession();
  const resolvedParams = await params;
  return <ZoneEditor cameraId={resolvedParams.cameraId} session={session} />;
}
