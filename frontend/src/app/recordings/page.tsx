import { cookies } from "next/headers";

import { RecordingsWorkspace } from "@/components/recordings-workspace";
import type { ApiEnvelope, PaginatedEnvelope } from "@/types/api";
import type { Camera } from "@/types/domain";
import { requireServerSession } from "@/lib/server-session";

const SERVER_API_BASE_URL =
  process.env.BACKEND_INTERNAL_API_BASE_URL ??
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  "http://localhost:8000";

async function loadRecordingCameras(): Promise<Camera[]> {
  const cookieHeader = (await cookies()).toString();
  const response = await fetch(
    `${SERVER_API_BASE_URL}/api/v1/cameras?limit=100`,
    {
      headers: cookieHeader ? { cookie: cookieHeader } : undefined,
      cache: "no-store",
    },
  );
  if (!response.ok) {
    return [];
  }
  const body = (await response.json()) as
    PaginatedEnvelope<Camera> | ApiEnvelope<Camera[]>;
  if (Array.isArray(body.data)) {
    return body.data;
  }
  return [];
}

export default async function RecordingsPage() {
  await requireServerSession();
  const cameras = await loadRecordingCameras();
  return <RecordingsWorkspace cameras={cameras} />;
}
