"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Search,
  X,
  Camera,
  ShieldAlert,
  Cpu,
  Users,
  Settings,
  Activity,
  LayoutDashboard,
  type LucideIcon,
} from "lucide-react";

type SearchResult = {
  title: string;
  category: "Pages" | "Navigation";
  href: string;
  icon: LucideIcon;
  description: string;
};

const navigationItems: SearchResult[] = [
  {
    title: "Overview Dashboard",
    category: "Pages",
    href: "/dashboard",
    icon: LayoutDashboard,
    description: "Open the loaded operations summary",
  },
  {
    title: "Safety Events",
    category: "Pages",
    href: "/events",
    icon: ShieldAlert,
    description: "Open recorded event records for this organization",
  },
  {
    title: "Camera Management",
    category: "Pages",
    href: "/cameras",
    icon: Camera,
    description: "Open registered camera metadata and health records",
  },
  {
    title: "Edge Devices",
    category: "Pages",
    href: "/edge-devices",
    icon: Cpu,
    description: "Paired on-premise hardware processing units",
  },
  {
    title: "Alert Rules",
    category: "Pages",
    href: "/alert-rules",
    icon: ShieldAlert,
    description: "Rule triggers and recipient channel setups",
  },
  {
    title: "Analytics & Reports",
    category: "Pages",
    href: "/analytics",
    icon: Activity,
    description: "Open aggregate metrics returned by current APIs",
  },
  {
    title: "Staff & Users",
    category: "Pages",
    href: "/staff",
    icon: Users,
    description: "Organization team members and active invitations",
  },
  {
    title: "System Settings",
    category: "Pages",
    href: "/settings",
    icon: Settings,
    description: "Organization details and security options",
  },
  {
    title: "Setup Onboarding",
    category: "Navigation",
    href: "/onboarding",
    icon: LayoutDashboard,
    description: "Guided 7-step Vision OS setup checklist",
  },
];

export function SearchModal({
  isOpen,
  onClose,
}: {
  isOpen: boolean;
  onClose: () => void;
}) {
  const [query, setQuery] = useState("");
  const router = useRouter();

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "k") {
        e.preventDefault();
        if (isOpen) onClose();
        else setQuery("");
      }
      if (e.key === "Escape" && isOpen) {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const filtered = navigationItems.filter(
    (item) =>
      item.title.toLowerCase().includes(query.toLowerCase()) ||
      item.description.toLowerCase().includes(query.toLowerCase()),
  );

  const handleSelect = (href: string) => {
    router.push(href);
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-slate-950/30 p-4 pt-20 backdrop-blur-sm">
      <div className="surface-modal flex w-full max-w-2xl flex-col overflow-hidden">
        <div className="flex items-center gap-3 border-b border-border px-4 py-3">
          <Search className="h-5 w-5 flex-shrink-0 text-slate-400" />
          <input
            type="text"
            className="w-full bg-transparent text-sm text-slate-900 placeholder-slate-400 focus:outline-none"
            placeholder="Search navigation pages"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            autoFocus
          />
          <button
            type="button"
            onClick={onClose}
            className="icon-button border-0 bg-transparent p-1 shadow-none"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <p className="border-b border-border px-4 py-2 text-xs leading-5 text-slate-500">
          Navigation labels only. This does not search video, people, objects, recordings, or camera history.
        </p>

        <div className="max-h-96 overflow-y-auto p-2">
          {filtered.length === 0 ? (
            <div className="compact-empty-state min-h-[120px] py-6 text-sm">
              No matching navigation page found.
            </div>
          ) : (
            <div className="space-y-1">
              {filtered.map((item) => {
                const Icon = item.icon;
                return (
                  <button
                    key={item.href}
                    type="button"
                    onClick={() => handleSelect(item.href)}
                    className="group flex w-full items-start gap-3 rounded-lg px-3 py-3 text-left hover:bg-slate-50"
                  >
                    <div className="rounded-lg bg-slate-100 p-2 text-slate-600 group-hover:bg-slate-900 group-hover:text-white">
                      <Icon className="h-4 w-4" />
                    </div>
                    <div className="min-w-0">
                      <div className="text-sm font-medium text-slate-900">{item.title}</div>
                      <div className="text-xs text-slate-500">{item.description}</div>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        <div className="flex items-center justify-between border-t border-border bg-slate-50 px-4 py-2 text-xs text-slate-500">
          <span>
            Use <kbd className="rounded border border-border bg-white px-1.5 py-0.5 font-mono text-slate-600">Ctrl+K</kbd> anytime
          </span>
          <span>Vision OS Navigation</span>
        </div>
      </div>
    </div>
  );
}
