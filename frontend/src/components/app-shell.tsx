"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  ShieldAlert,
  Camera,
  Cpu,
  Activity,
  Users,
  Settings,
  Sparkles,
  Menu,
  X,
  Search,
  Bell,
  Building2,
  User,
  LogOut,
  ChevronLeft,
  ChevronRight,
  AlertTriangle,
  History,
  type LucideIcon,
} from "lucide-react";

import type { SessionUser } from "@/types/auth";
import { NavBreadcrumbs } from "@/components/nav-breadcrumbs";
import { SearchModal } from "@/components/search-modal";
import { visionguardApi } from "@/lib/visionguard-api";

type NavItem = {
  label: string;
  href: string;
  icon: LucideIcon;
  requiredRole?: Array<"owner" | "admin" | "operator" | "viewer">;
};

const sidebarNavItems: NavItem[] = [
  { label: "Overview", href: "/dashboard", icon: LayoutDashboard },
  { label: "Events", href: "/events", icon: ShieldAlert },
  { label: "Cameras", href: "/cameras", icon: Camera },
  { label: "Recordings", href: "/recordings", icon: History },
  { label: "Alert Rules", href: "/alert-rules", icon: ShieldAlert },
  { label: "Analytics", href: "/analytics", icon: Activity },
  { label: "Edge Devices", href: "/edge-devices", icon: Cpu },
  {
    label: "Staff",
    href: "/staff",
    icon: Users,
    requiredRole: ["owner", "admin"],
  },
  {
    label: "Settings",
    href: "/settings",
    icon: Settings,
    requiredRole: ["owner", "admin"],
  },
  { label: "Onboarding", href: "/onboarding", icon: Sparkles },
];

function roleBadgeClass(role: string): string {
  switch (role) {
    case "owner":
    case "admin":
      return "badge-info";
    case "operator":
      return "badge-success";
    default:
      return "badge-neutral";
  }
}

export function AppShell({
  session,
  children,
}: {
  session: SessionUser | null;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [unreadCount] = useState(0);
  const [organizationName, setOrganizationName] = useState("Vision OS Organization");

  useEffect(() => {
    if (!session) return;
    visionguardApi
      .me()
      .then((res) => {
        if (res.user?.organization?.name) {
          setOrganizationName(res.user.organization.name);
        }
      })
      .catch(() => {});
  }, [session]);

  useEffect(() => {
    setMobileOpen(false);
    setUserMenuOpen(false);
  }, [pathname]);

  if (!session) {
    return <>{children}</>;
  }

  const userRole = session.role || "viewer";
  const visibleNav = sidebarNavItems.filter((item) => {
    if (!item.requiredRole) return true;
    return item.requiredRole.includes(userRole);
  });

  const handleLogout = async () => {
    try {
      await visionguardApi.logout();
    } finally {
      window.location.href = "/login";
    }
  };

  return (
    <div className="app-shell flex min-h-screen">
      <SearchModal isOpen={searchOpen} onClose={() => setSearchOpen(false)} />

      <aside
        className={`hidden border-r border-slate-800 bg-sidebar text-slate-100 transition-all duration-200 md:flex md:flex-col ${
          collapsed ? "md:w-[84px]" : "md:w-[272px]"
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-800 px-4">
          <Link href="/dashboard" className="flex min-w-0 items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-slate-100 text-sm font-semibold text-slate-900">
              V
            </div>
            {!collapsed && (
              <div className="min-w-0">
                <div className="truncate text-sm font-semibold text-white">
                  Vision OS
                </div>
                <div className="truncate text-xs text-slate-400">
                  Enterprise Safety Command
                </div>
              </div>
            )}
          </Link>
          <button
            type="button"
            onClick={() => setCollapsed((value) => !value)}
            className="hidden rounded-lg p-2 text-slate-400 hover:bg-slate-800 hover:text-white lg:inline-flex"
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        <div className="border-b border-slate-800 px-4 py-4">
          <div className="flex items-start gap-3">
            <div className="mt-0.5 rounded-lg bg-slate-800 p-2 text-slate-300">
              <Building2 className="h-4 w-4" />
            </div>
            {!collapsed && (
              <div className="min-w-0 flex-1">
                <div className="truncate text-sm font-medium text-slate-100">
                  {organizationName}
                </div>
                <div className="mt-2">
                  <span className={roleBadgeClass(userRole)}>{userRole}</span>
                </div>
              </div>
            )}
          </div>
        </div>

        <nav className="flex-1 space-y-1 px-3 py-4">
          {visibleNav.map((item) => {
            const Icon = item.icon;
            const isActive =
              pathname === item.href || pathname?.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                title={collapsed ? item.label : undefined}
                className={`group relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-slate-800 text-white"
                    : "text-slate-300 hover:bg-slate-800/80 hover:text-white"
                }`}
              >
                <span
                  className={`absolute left-0 top-1.5 h-[calc(100%-12px)] w-[3px] rounded-r-full ${
                    isActive ? "bg-primary" : "bg-transparent"
                  }`}
                />
                <Icon
                  className={`h-4 w-4 flex-shrink-0 ${
                    collapsed ? "mx-auto" : ""
                  } ${isActive ? "text-white" : "text-slate-400 group-hover:text-slate-200"}`}
                />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </Link>
            );
          })}
        </nav>

        {!collapsed && (
          <div className="border-t border-slate-800 px-4 py-4 text-xs text-slate-400">
            Privacy-safe operations workspace
          </div>
        )}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 md:hidden">
          <div className="absolute inset-0 bg-slate-950/50" onClick={() => setMobileOpen(false)} />
          <aside className="relative flex h-full w-[280px] flex-col bg-sidebar text-slate-100 shadow-2xl">
            <div className="flex h-16 items-center justify-between border-b border-slate-800 px-4">
              <div>
                <div className="text-sm font-semibold text-white">Vision OS</div>
                <div className="text-xs text-slate-400">Enterprise Safety Command</div>
              </div>
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                className="rounded-lg p-2 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <nav className="flex-1 space-y-1 px-3 py-4">
              {visibleNav.map((item) => {
                const Icon = item.icon;
                const isActive =
                  pathname === item.href || pathname?.startsWith(`${item.href}/`);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={() => setMobileOpen(false)}
                    className={`relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium ${
                      isActive
                        ? "bg-slate-800 text-white"
                        : "text-slate-300 hover:bg-slate-800/80 hover:text-white"
                    }`}
                  >
                    <span
                      className={`absolute left-0 top-1.5 h-[calc(100%-12px)] w-[3px] rounded-r-full ${
                        isActive ? "bg-primary" : "bg-transparent"
                      }`}
                    />
                    <Icon className="h-4 w-4 text-slate-400" />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </nav>
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-40 border-b border-border bg-white/95 backdrop-blur">
          <div className="flex h-16 items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
            <div className="flex min-w-0 items-center gap-3">
              <button
                type="button"
                onClick={() => setMobileOpen(true)}
                className="icon-button md:hidden"
                aria-label="Open navigation"
              >
                <Menu className="h-4 w-4" />
              </button>
              <div className="min-w-0">
                <div className="truncate text-sm font-semibold text-slate-900">{organizationName}</div>
                <div className="truncate text-xs text-slate-500">Authenticated operational workspace</div>
              </div>
            </div>

            <div className="flex items-center gap-2 sm:gap-3">
              <button
                type="button"
                onClick={() => setSearchOpen(true)}
                className="hidden items-center gap-2 rounded-lg border border-border bg-white px-3 py-2 text-sm text-slate-500 hover:bg-slate-50 hover:text-slate-900 sm:inline-flex"
              >
                <Search className="h-4 w-4" />
                <span>Search</span>
                <kbd className="rounded border border-border bg-slate-50 px-1.5 py-0.5 text-[11px] text-slate-500">Ctrl+K</kbd>
              </button>
              <Link
                href="/events"
                className="icon-button relative"
                title="Notifications"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-critical px-1 text-[10px] font-semibold text-white">
                    {unreadCount}
                  </span>
                )}
              </Link>
              <Link href="/events" className="icon-button" title="Active alerts">
                <AlertTriangle className="h-4 w-4 text-warning" />
              </Link>

              <div className="relative">
                <button
                  type="button"
                  onClick={() => setUserMenuOpen((value) => !value)}
                  className="inline-flex items-center gap-2 rounded-lg border border-border bg-white px-2.5 py-1.5 text-sm hover:bg-slate-50"
                >
                  <div className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-900 text-xs font-semibold text-white">
                    {session.first_name?.[0] || session.email?.[0] || "U"}
                  </div>
                  <div className="hidden text-left md:block">
                    <div className="max-w-[140px] truncate text-sm font-medium text-slate-900">
                      {session.first_name || session.email}
                    </div>
                    <div className="text-xs text-slate-500">{session.email}</div>
                  </div>
                </button>

                {userMenuOpen && (
                  <div className="surface-modal absolute right-0 z-50 mt-2 w-56 overflow-hidden">
                    <div className="border-b border-border px-4 py-3">
                      <div className="text-sm font-semibold text-slate-900">
                        {session.first_name} {session.last_name}
                      </div>
                      <div className="truncate text-xs text-slate-500">{session.email}</div>
                    </div>
                    <div className="p-1.5">
                      <Link href="/profile" className="flex items-center gap-2 rounded-lg px-3 py-2 text-sm text-slate-700 hover:bg-slate-50">
                        <User className="h-4 w-4 text-slate-500" />
                        My Profile
                      </Link>
                      <Link href="/settings" className="flex items-center gap-2 rounded-lg px-3 py-2 text-sm text-slate-700 hover:bg-slate-50">
                        <Settings className="h-4 w-4 text-slate-500" />
                        Settings
                      </Link>
                      <button
                        type="button"
                        onClick={handleLogout}
                        className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm text-critical hover:bg-red-50"
                      >
                        <LogOut className="h-4 w-4" />
                        Sign Out
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </div>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto px-4 py-5 sm:px-6 lg:px-8 lg:py-6">
          <div className="mx-auto flex w-full max-w-7xl flex-col gap-4">
            <NavBreadcrumbs />
            {children}
          </div>
        </main>
      </div>
    </div>
  );
}
