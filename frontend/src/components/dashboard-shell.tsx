import type { SessionUser } from "@/types/auth";

export function DashboardShell({ session }: { session: SessionUser }) {
  return (
    <section className="grid gap-6 lg:grid-cols-[1.35fr_0.9fr]">
      <div className="rounded-lg border border-slate-200 bg-white/90 p-8 shadow-sm">
        <p className="text-sm font-semibold uppercase tracking-wide text-signal">
          Authenticated workspace
        </p>
        <h1 className="mt-3 text-3xl font-semibold text-ink">
          {session.organization.name} dashboard shell
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-steel">
          This dashboard is now protected by the backend session contract. It
          intentionally stops at identity, protected navigation, and account
          context until the next feature phase is implemented.
        </p>
      </div>

      <aside className="rounded-lg border border-slate-200 bg-slate-900 p-8 text-slate-100 shadow-sm">
        <h2 className="text-lg font-semibold">Active session</h2>
        <dl className="mt-4 grid gap-3 text-sm text-slate-300">
          <div>
            <dt className="font-medium text-slate-100">Signed in as</dt>
            <dd>{session.first_name + " " + session.last_name}</dd>
          </div>
          <div>
            <dt className="font-medium text-slate-100">Role</dt>
            <dd className="capitalize">{session.role}</dd>
          </div>
          <div>
            <dt className="font-medium text-slate-100">Organization</dt>
            <dd>{session.organization.slug}</dd>
          </div>
        </dl>
      </aside>
    </section>
  );
}
