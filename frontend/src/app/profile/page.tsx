import { requireServerSession } from "@/lib/server-session";

export default async function ProfilePage() {
  const session = await requireServerSession();

  return (
    <section className="mx-auto max-w-3xl rounded-lg border border-slate-200 bg-white/90 p-8 shadow-sm">
      <h1 className="text-3xl font-semibold text-ink">Profile</h1>
      <p className="mt-3 text-sm leading-6 text-steel">
        This page exposes the authenticated account and tenant context that
        later protected features will depend on.
      </p>

      <dl className="mt-6 grid gap-4 sm:grid-cols-2">
        <div className="rounded-md border border-slate-200 p-4">
          <dt className="text-xs font-semibold uppercase tracking-wide text-steel">
            Name
          </dt>
          <dd className="mt-2 text-sm text-ink">
            {session.first_name} {session.last_name}
          </dd>
        </div>
        <div className="rounded-md border border-slate-200 p-4">
          <dt className="text-xs font-semibold uppercase tracking-wide text-steel">
            Email
          </dt>
          <dd className="mt-2 text-sm text-ink">{session.email}</dd>
        </div>
        <div className="rounded-md border border-slate-200 p-4">
          <dt className="text-xs font-semibold uppercase tracking-wide text-steel">
            Role
          </dt>
          <dd className="mt-2 text-sm capitalize text-ink">{session.role}</dd>
        </div>
        <div className="rounded-md border border-slate-200 p-4">
          <dt className="text-xs font-semibold uppercase tracking-wide text-steel">
            Organization
          </dt>
          <dd className="mt-2 text-sm text-ink">{session.organization.name}</dd>
        </div>
      </dl>
    </section>
  );
}
