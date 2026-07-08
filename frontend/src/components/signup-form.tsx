"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import type { FormEvent } from "react";
import { useState } from "react";

import { ApiClientError, apiClient } from "@/lib/api-client";
import type { SessionResponse } from "@/types/auth";

type SignupState = {
  organizationName: string;
  organizationSlug: string;
  firstName: string;
  lastName: string;
  email: string;
  password: string;
};

const initialState: SignupState = {
  organizationName: "",
  organizationSlug: "",
  firstName: "",
  lastName: "",
  email: "",
  password: "",
};

export function SignupForm() {
  const router = useRouter();
  const [formState, setFormState] = useState<SignupState>(initialState);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSubmitting(true);
    setErrorMessage(null);

    try {
      await apiClient.post<SessionResponse>("/api/v1/auth/register", {
        organization_name: formState.organizationName,
        organization_slug: formState.organizationSlug || undefined,
        first_name: formState.firstName,
        last_name: formState.lastName,
        email: formState.email,
        password: formState.password,
      });
      setFormState(initialState);
      router.push("/dashboard");
      router.refresh();
    } catch (error) {
      if (error instanceof ApiClientError) {
        setErrorMessage(error.message);
        return;
      }
      setErrorMessage("Unable to create the owner account right now.");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <form
      className="mx-auto grid w-full max-w-2xl gap-4 rounded-lg border border-slate-200 bg-white/90 p-8 shadow-sm"
      onSubmit={handleSubmit}
    >
      <div className="space-y-2">
        <h1 className="text-3xl font-semibold text-ink">
          Create owner account
        </h1>
        <p className="text-sm leading-6 text-steel">
          This creates the first organization and staff owner account for a new
          school tenant.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <label className="grid gap-2 text-sm text-ink sm:col-span-2">
          <span>Organization name</span>
          <input
            className="rounded-md border border-slate-300 px-3 py-2"
            name="organizationName"
            onChange={(event) =>
              setFormState((current) => ({
                ...current,
                organizationName: event.target.value,
              }))
            }
            required
            value={formState.organizationName}
          />
        </label>

        <label className="grid gap-2 text-sm text-ink sm:col-span-2">
          <span>Organization slug</span>
          <input
            autoCapitalize="off"
            className="rounded-md border border-slate-300 px-3 py-2"
            name="organizationSlug"
            onChange={(event) =>
              setFormState((current) => ({
                ...current,
                organizationSlug: event.target.value,
              }))
            }
            placeholder="Optional. Leave blank to auto-generate."
            value={formState.organizationSlug}
          />
        </label>

        <label className="grid gap-2 text-sm text-ink">
          <span>First name</span>
          <input
            className="rounded-md border border-slate-300 px-3 py-2"
            name="firstName"
            onChange={(event) =>
              setFormState((current) => ({
                ...current,
                firstName: event.target.value,
              }))
            }
            required
            value={formState.firstName}
          />
        </label>

        <label className="grid gap-2 text-sm text-ink">
          <span>Last name</span>
          <input
            className="rounded-md border border-slate-300 px-3 py-2"
            name="lastName"
            onChange={(event) =>
              setFormState((current) => ({
                ...current,
                lastName: event.target.value,
              }))
            }
            required
            value={formState.lastName}
          />
        </label>

        <label className="grid gap-2 text-sm text-ink sm:col-span-2">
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

        <label className="grid gap-2 text-sm text-ink sm:col-span-2">
          <span>Password</span>
          <input
            autoComplete="new-password"
            className="rounded-md border border-slate-300 px-3 py-2"
            minLength={8}
            name="password"
            onChange={(event) =>
              setFormState((current) => ({
                ...current,
                password: event.target.value,
              }))
            }
            pattern="(?=.*[A-Z])(?=.*[0-9]).{8,}"
            required
            type="password"
            value={formState.password}
          />
        </label>
      </div>

      {errorMessage ? (
        <p className="text-sm text-red-700">{errorMessage}</p>
      ) : null}

      <button
        className="rounded-md bg-signal px-4 py-2 text-sm font-semibold text-white hover:bg-sky-700 disabled:opacity-60"
        disabled={isSubmitting}
        type="submit"
      >
        {isSubmitting ? "Creating account..." : "Create account"}
      </button>

      <p className="text-sm text-steel">
        Already have an account?{" "}
        <Link className="font-medium text-signal hover:underline" href="/login">
          Sign in
        </Link>
      </p>
    </form>
  );
}
