"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ChevronRight, Home } from "lucide-react";

const labelMap: Record<string, string> = {
  dashboard: "Overview",
  events: "Events",
  cameras: "Cameras",
  "edge-devices": "Edge Devices",
  "alert-rules": "Alert Rules",
  analytics: "Analytics",
  metrics: "Metrics",
  staff: "Staff",
  settings: "Settings",
  organization: "Organization",
  profile: "Profile",
  onboarding: "Onboarding",
  zones: "Zones",
  models: "Models",
  notifications: "Notifications",
  demo: "Demo Lab",
  pilot: "Pilot",
  recordings: "Recordings",
};

export function NavBreadcrumbs() {
  const pathname = usePathname();
  if (!pathname || pathname === "/") return null;

  const segments = pathname.split("/").filter(Boolean);

  return (
    <nav aria-label="Breadcrumb" className="flex items-center gap-1 py-1 text-xs text-slate-500">
      <Link
        href="/dashboard"
        className="inline-flex items-center gap-1 rounded-md px-1.5 py-1 hover:bg-slate-100 hover:text-slate-900"
      >
        <Home className="h-3.5 w-3.5" />
        <span>Home</span>
      </Link>
      {segments.map((segment, index) => {
        const href = `/${segments.slice(0, index + 1).join("/")}`;
        const isLast = index === segments.length - 1;
        const formatted =
          labelMap[segment] ||
          (segment.length > 16 ? `${segment.slice(0, 12)}...` : segment);

        return (
          <div key={href} className="flex items-center gap-1">
            <ChevronRight className="h-3.5 w-3.5 text-slate-400" />
            {isLast ? (
              <span className="rounded-md px-1.5 py-1 font-medium capitalize text-slate-900">
                {formatted}
              </span>
            ) : (
              <Link
                href={href}
                className="rounded-md px-1.5 py-1 capitalize hover:bg-slate-100 hover:text-slate-900"
              >
                {formatted}
              </Link>
            )}
          </div>
        );
      })}
    </nav>
  );
}
