"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useSearchParams } from "next/navigation";
import type { FormEvent } from "react";
import { useState } from "react";

import { ApiClientError, apiClient } from "@/lib/api-client";
import type { SessionResponse } from "@/types/auth";

type LoginState = {
  email: string;
  password: string;
  organizationSlug: string;
};

const initialState: LoginState = {
  email: "",
  password: "",
  organizationSlug: "",
};

export function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [formState, setFormState] = useState<LoginState>(initialState);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSubmitting(true);
    setErrorMessage(null);

    try {
      await apiClient.post<SessionResponse>("/api/v1/auth/login", {
        email: formState.email,
        password: formState.password,
        organization_slug: formState.organizationSlug || undefined,
      });
      setFormState(initialState);
      const returnTo = searchParams.get("returnTo");
      router.push(
        returnTo?.startsWith("/") && !returnTo.startsWith("//")
          ? returnTo
          : "/dashboard",
      );
      router.refresh();
    } catch (error) {
      if (error instanceof ApiClientError) {
        setErrorMessage(error.message);
        return;
      }
      setErrorMessage("Unable to sign in right now.");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <form
      className="mx-auto grid w-full max-w-md gap-4 rounded-lg border border-slate-200 bg-white/90 p-8 shadow-sm"
      onSubmit={handleSubmit}
    >
      <div className="space-y-2">
        <h1 className="text-3xl font-semibold text-ink">Login</h1>
        <p className="text-sm leading-6 text-steel">
          Sign in with your VisionGuard staff account.
        </p>
      </div>

      <label className="grid gap-2 text-sm text-ink">
        <span>Email</span>
        <input
          autoComplete="email"
          className="rounded-md border border-slate-300 px-3 py-2"
          name="email"
          onChange={(event) =>
            setFormState((current) => ({
              ...current,
              email: event.target.value,
            }))
          }
          required
          type="email"
          value={formState.email}
        />
      </label>

      <label className="grid gap-2 text-sm text-ink">
        <span>Password</span>
        <input
          autoComplete="current-password"
          className="rounded-md border border-slate-300 px-3 py-2"
          name="password"
          onChange={(event) =>
            setFormState((current) => ({
              ...current,
              password: event.target.value,
            }))
          }
          required
          type="password"
          value={formState.password}
        />
      </label>

      <label className="grid gap-2 text-sm text-ink">
        <span>Organization slug</span>
        <input
          autoCapitalize="off"
          autoComplete="organization"
          className="rounded-md border border-slate-300 px-3 py-2"
          name="organizationSlug"
          onChange={(event) =>
            setFormState((current) => ({
              ...current,
              organizationSlug: event.target.value,
            }))
          }
          placeholder="Required only when the same email exists in multiple organizations"
          value={formState.organizationSlug}
        />
      </label>

      {errorMessage ? (
        <p className="text-sm text-red-700">{errorMessage}</p>
      ) : null}

      <button
        className="rounded-md bg-signal px-4 py-2 text-sm font-semibold text-white hover:bg-sky-700 disabled:opacity-60"
        disabled={isSubmitting}
        type="submit"
      >
        {isSubmitting ? "Signing in..." : "Sign in"}
      </button>

      <p className="text-sm text-steel">
        Need an organization owner account?{" "}
        <Link
          className="font-medium text-signal hover:underline"
          href="/signup"
        >
          Create one
        </Link>
      </p>
    </form>
  );
}
