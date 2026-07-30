import "server-only";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import type { ApiEnvelope } from "@/types/api";
import type { SessionResponse, SessionUser } from "@/types/auth";

const SERVER_API_BASE_URL =
  process.env.BACKEND_INTERNAL_API_BASE_URL ??
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  "http://localhost:8000";

export async function getServerSession(): Promise<SessionUser | null> {
  const cookieStore = await cookies();
  const cookieHeader = cookieStore.toString();
  if (!cookieHeader) {
    return null;
  }

  let response: Response;
  try {
    response = await fetch(`${SERVER_API_BASE_URL}/api/v1/auth/me`, {
      headers: {
        cookie: cookieHeader,
      },
      cache: "no-store",
    });
  } catch {
    // Public and local-only routes must remain available during a backend outage.
    // Protected routes still redirect because requireServerSession receives null.
    return null;
  }

  if (!response.ok) {
    return null;
  }

  const body = (await response.json()) as ApiEnvelope<SessionResponse>;
  return body.data.user;
}

export async function requireServerSession(): Promise<SessionUser> {
  const session = await getServerSession();
  if (session === null) {
    redirect("/login");
  }
  return session;
}
