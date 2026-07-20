"use client";

import { useRouter, useSearchParams } from "next/navigation";
import type { FormEvent } from "react";
import { useEffect, useState } from "react";

import { ApiClientError } from "@/lib/api-client";
import { visionguardApi } from "@/lib/visionguard-api";

type FormState = {
  firstName: string;
  lastName: string;
  phone: string;
  password: string;
};

export function InvitationAcceptanceForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [token, setToken] = useState<string | null>(null);
  const [state, setState] = useState<FormState>({
    firstName: "",
    lastName: "",
    password: "",
    phone: "",
  });
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    setToken(searchParams.get("token"));
  }, [searchParams]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token) {
      setError("Invitation token is missing or expired.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await visionguardApi.acceptInvitation({
        first_name: state.firstName,
        last_name: state.lastName,
        password: state.password,
        phone: state.phone || undefined,
        token,
      });
      window.history.replaceState(null, "", "/login");
      router.push("/login");
    } catch (caught) {
      setError(
        caught instanceof ApiClientError
          ? caught.message
          : "Unable to accept invitation.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form
      className="mx-auto grid w-full max-w-2xl gap-4 rounded-lg border border-slate-200 bg-white/90 p-8 shadow-sm"
      onSubmit={handleSubmit}
    >
      <div>
        <h1 className="text-3xl font-semibold text-ink">Accept invitation</h1>
        <p className="mt-2 text-sm leading-6 text-steel">
          Create your staff account for the invited organization.
        </p>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <TextInput
          label="First name"
          onChange={(value) =>
            setState((current) => ({ ...current, firstName: value }))
          }
          value={state.firstName}
        />
        <TextInput
          label="Last name"
          onChange={(value) =>
            setState((current) => ({ ...current, lastName: value }))
          }
          value={state.lastName}
        />
        <TextInput
          label="Phone"
          onChange={(value) =>
            setState((current) => ({ ...current, phone: value }))
          }
          required={false}
          value={state.phone}
        />
        <TextInput
          label="Password"
          onChange={(value) =>
            setState((current) => ({ ...current, password: value }))
          }
          type="password"
          value={state.password}
        />
      </div>
      {error ? <p className="text-sm text-red-700">{error}</p> : null}
      <button
        className="rounded-md bg-slate-900 px-4 py-2 text-sm font-semibold text-white disabled:opacity-60"
        disabled={submitting}
        type="submit"
      >
        {submitting ? "Accepting..." : "Accept invitation"}
      </button>
    </form>
  );
}

function TextInput({
  label,
  onChange,
  value,
  required = true,
  type = "text",
}: {
  label: string;
  onChange: (value: string) => void;
  value: string;
  required?: boolean;
  type?: "text" | "password";
}) {
  return (
    <label className="grid gap-2 text-sm text-ink">
      <span>{label}</span>
      <input
        className="rounded-md border border-slate-300 px-3 py-2"
        onChange={(event) => onChange(event.target.value)}
        required={required}
        type={type}
        value={value}
      />
    </label>
  );
}
