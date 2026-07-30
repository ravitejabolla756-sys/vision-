import Link from "next/link";

import { getServerSession } from "@/lib/server-session";

export default async function HomePage() {
  const session = await getServerSession();
  return (
    <section className="grid gap-6 lg:grid-cols-[1.4fr_0.9fr]">
      <div className="space-y-4 rounded-lg border border-slate-200 bg-white/90 p-8 shadow-sm">
        <p className="text-sm font-semibold uppercase tracking-wide text-signal">
          Operations workspace
        </p>
        <h1 className="text-4xl font-semibold text-ink">
          VisionGuard AI operations dashboard
        </h1>
        <p className="max-w-2xl text-base leading-7 text-steel">
          The application connects authenticated staff to the backend for camera
          health, Edge devices, events, alert rules, notifications, and
          anonymous operational metrics.
        </p>
        <div className="flex flex-wrap gap-3 pt-2">
          <Link
            className="rounded-md bg-signal px-4 py-2 text-sm font-semibold text-white hover:bg-sky-700"
            href={session ? "/dashboard" : "/login"}
          >
            {session ? "Open dashboard" : "Sign in"}
          </Link>
          {!session ? (
            <Link
              className="rounded-md border border-slate-300 px-4 py-2 text-sm font-semibold text-steel hover:bg-slate-100"
              href="/signup"
            >
              Create owner account
            </Link>
          ) : null}
        </div>
      </div>
      <div className="rounded-lg border border-slate-200 bg-slate-900 p-8 text-slate-100 shadow-sm">
        <h2 className="text-lg font-semibold">Current status</h2>
        <p className="mt-3 text-sm leading-6 text-slate-300">
          The authenticated dashboard reads tenant-scoped metadata and recorded
          Edge events from cloud APIs. The separate local analyzer at /demo
          sends user-selected frames only to a service on 127.0.0.1; it does not
          make this dashboard a cloud-video, recording, or playback surface.
          RTSP credentials and raw camera frames remain Edge-local.
        </p>
      </div>
    </section>
  );
}
