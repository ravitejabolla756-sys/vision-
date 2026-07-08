import Link from "next/link";

import { getServerSession } from "@/lib/server-session";
import { LogoutButton } from "@/components/logout-button";

export async function SiteNav() {
  const session = await getServerSession();
  return (
    <header className="rounded-lg border border-slate-200 bg-white/90 shadow-sm">
      <div className="flex flex-col gap-4 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-signal">
            VisionGuard AI
          </p>
          <p className="text-sm text-steel">Secure staff session shell</p>
        </div>
        <nav aria-label="Primary navigation" className="flex flex-wrap gap-2">
          <Link
            className="rounded-md px-3 py-2 text-sm font-medium text-steel hover:bg-slate-100 hover:text-ink focus:outline-none focus:ring-2 focus:ring-signal"
            href="/"
          >
            Home
          </Link>
          {session ? (
            <>
              <Link
                className="rounded-md px-3 py-2 text-sm font-medium text-steel hover:bg-slate-100 hover:text-ink focus:outline-none focus:ring-2 focus:ring-signal"
                href="/dashboard"
              >
                Dashboard
              </Link>
              <Link
                className="rounded-md px-3 py-2 text-sm font-medium text-steel hover:bg-slate-100 hover:text-ink focus:outline-none focus:ring-2 focus:ring-signal"
                href="/profile"
              >
                Profile
              </Link>
              <LogoutButton />
            </>
          ) : (
            <>
              <Link
                className="rounded-md px-3 py-2 text-sm font-medium text-steel hover:bg-slate-100 hover:text-ink focus:outline-none focus:ring-2 focus:ring-signal"
                href="/login"
              >
                Login
              </Link>
              <Link
                className="rounded-md px-3 py-2 text-sm font-medium text-steel hover:bg-slate-100 hover:text-ink focus:outline-none focus:ring-2 focus:ring-signal"
                href="/signup"
              >
                Sign up
              </Link>
            </>
          )}
        </nav>
      </div>
    </header>
  );
}
