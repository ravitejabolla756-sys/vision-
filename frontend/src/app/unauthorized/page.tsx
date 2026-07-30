import Link from "next/link";
import { ShieldAlert, ArrowLeft } from "lucide-react";

export default function UnauthorizedPage() {
  return (
    <div className="flex min-h-[70vh] flex-col items-center justify-center p-6 text-center">
      <div className="mb-4 flex h-16 w-16 items-center justify-center rounded-full border border-red-500/20 bg-red-500/10 text-red-400">
        <ShieldAlert className="h-8 w-8" />
      </div>
      <h1 className="mb-2 text-2xl font-bold text-white">
        Access Unauthorized
      </h1>
      <p className="mb-6 max-w-md text-sm text-slate-400">
        You do not have the required security permissions or role to access this
        section of Vision OS.
      </p>
      <Link
        href="/dashboard"
        className="inline-flex items-center rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white shadow-lg shadow-indigo-600/20 transition-colors hover:bg-indigo-500"
      >
        <ArrowLeft className="mr-2 h-4 w-4" />
        Return to Overview Dashboard
      </Link>
    </div>
  );
}
