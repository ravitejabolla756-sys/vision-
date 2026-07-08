"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { ApiClientError, apiClient } from "@/lib/api-client";

export function LogoutButton() {
  const router = useRouter();
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  async function handleLogout() {
    setIsSubmitting(true);
    setErrorMessage(null);

    try {
      await apiClient.post<{ logged_out: boolean }>(
        "/api/v1/auth/logout",
        undefined,
        {
          csrf: true,
        },
      );
      router.push("/login");
      router.refresh();
    } catch (error) {
      if (error instanceof ApiClientError) {
        setErrorMessage(error.message);
      } else {
        setErrorMessage("Unable to end the current session.");
      }
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="flex items-center gap-2">
      <button
        className="rounded-md border border-slate-300 px-3 py-2 text-sm font-medium text-steel hover:bg-slate-100 hover:text-ink focus:outline-none focus:ring-2 focus:ring-signal"
        onClick={handleLogout}
        type="button"
      >
        {isSubmitting ? "Signing out..." : "Logout"}
      </button>
      {errorMessage ? (
        <p className="text-xs text-red-700">{errorMessage}</p>
      ) : null}
    </div>
  );
}
