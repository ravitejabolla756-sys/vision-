"use client";

import { useState } from "react";
import {
  User,
  Mail,
  Shield,
  Building2,
  Phone,
  LogOut,
  Lock,
  Moon,
  Sun,
  Globe,
} from "lucide-react";
import type { SessionUser } from "@/types/auth";
import { visionguardApi } from "@/lib/visionguard-api";

export function ProfileView({ session }: { session: SessionUser }) {
  const [firstName, setFirstName] = useState(session.first_name || "");
  const [lastName, setLastName] = useState(session.last_name || "");
  const [phone, setPhone] = useState("");
  const [theme, setTheme] = useState("dark");
  const [language, setLanguage] = useState("en");

  const handleLogout = async () => {
    try {
      await visionguardApi.logout();
      window.location.href = "/login";
    } catch {
      window.location.href = "/login";
    }
  };

  return (
    <div className="max-w-3xl space-y-8">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-white">
          User Account Profile
        </h1>
        <p className="mt-1 text-xs text-slate-400">
          Manage your personal account details, notification contact
          preferences, and UI themes.
        </p>
      </div>

      {/* Profile Card */}
      <div className="space-y-6 rounded-2xl border border-slate-800 bg-slate-950 p-6 text-xs shadow-xl sm:p-8">
        <div className="flex items-center space-x-4 border-b border-slate-800 pb-6">
          <div className="flex h-16 w-16 items-center justify-center rounded-2xl border border-indigo-500/40 bg-indigo-600/30 text-xl font-bold text-indigo-300">
            {session.first_name?.[0] || session.email[0]}
          </div>
          <div>
            <h2 className="text-lg font-bold text-white">
              {session.first_name} {session.last_name}
            </h2>
            <div className="mt-0.5 text-slate-400">{session.email}</div>
            <div className="mt-2 flex items-center space-x-2">
              <span className="rounded border border-indigo-500/30 bg-indigo-500/20 px-2 py-0.5 text-[10px] font-bold uppercase text-indigo-300">
                Role: {session.role}
              </span>
              <span className="rounded border border-slate-800 bg-slate-900 px-2 py-0.5 text-[10px] font-medium text-slate-400">
                Org: {session.organization_id.slice(0, 8)}
              </span>
            </div>
          </div>
        </div>

        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block font-medium text-slate-300">
                First Name
              </label>
              <input
                type="text"
                value={firstName}
                onChange={(e) => setFirstName(e.target.value)}
                className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-white focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block font-medium text-slate-300">
                Last Name
              </label>
              <input
                type="text"
                value={lastName}
                onChange={(e) => setLastName(e.target.value)}
                className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-white focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block font-medium text-slate-300">
              Alert Contact Phone
            </label>
            <input
              type="text"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="+1 (555) 000-0000"
              className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-white focus:outline-none"
            />
          </div>
        </div>
      </div>

      {/* Preferences */}
      <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-950 p-6 text-xs shadow-xl sm:p-8">
        <h3 className="text-sm font-bold text-white">
          Application Preferences
        </h3>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block flex items-center font-medium text-slate-300">
              <Moon className="mr-1.5 h-3.5 w-3.5 text-indigo-400" /> Interface
              Theme
            </label>
            <select
              value={theme}
              onChange={(e) => setTheme(e.target.value)}
              className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-white focus:outline-none"
            >
              <option value="dark">Dark Theme (Default)</option>
              <option value="system">System Preference</option>
            </select>
          </div>

          <div>
            <label className="mb-1 block flex items-center font-medium text-slate-300">
              <Globe className="mr-1.5 h-3.5 w-3.5 text-indigo-400" /> Preferred
              Language
            </label>
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-white focus:outline-none"
            >
              <option value="en">English (US)</option>
            </select>
          </div>
        </div>
      </div>

      {/* Account Actions */}
      <div className="flex items-center justify-between rounded-2xl border border-slate-800 bg-slate-950 p-6 shadow-xl">
        <div>
          <div className="text-xs font-bold text-white">
            Sign Out of Session
          </div>
          <div className="text-[11px] text-slate-400">
            Safely log out of your current Vision OS session.
          </div>
        </div>
        <button
          onClick={handleLogout}
          className="flex items-center rounded-lg bg-red-600 px-4 py-2 text-xs font-semibold text-white shadow-md transition-colors hover:bg-red-500"
        >
          <LogOut className="mr-2 h-4 w-4" /> Sign Out
        </button>
      </div>
    </div>
  );
}
