import Link from "next/link";

export default function UnauthorizedPage() {
  return (
    <section className="mx-auto max-w-xl rounded-lg border border-red-200 bg-red-50 p-8 shadow-sm">
      <h1 className="text-3xl font-semibold text-red-950">Unauthorized</h1>
      <p className="mt-3 text-sm leading-6 text-red-900">
        Your account is signed in, but it does not have permission to access the
        requested route or operation.
      </p>
      <Link
        className="mt-5 inline-flex rounded-md bg-white px-4 py-2 text-sm font-semibold text-red-900 ring-1 ring-red-200 hover:bg-red-100"
        href="/dashboard"
      >
        Return to dashboard
      </Link>
    </section>
  );
}
