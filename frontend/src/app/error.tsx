"use client";

type ErrorPageProps = {
  error: Error & { digest?: string };
  reset: () => void;
};

export default function ErrorPage({ error, reset }: ErrorPageProps) {
  return (
    <div className="mx-auto grid max-w-xl gap-4 rounded-lg border border-rose-200 bg-white/90 p-8 shadow-sm">
      <h2 className="text-2xl font-semibold text-ink">Application error</h2>
      <p className="text-sm leading-6 text-steel">
        {error.message ||
          "An unexpected error occurred while rendering the application."}
      </p>
      <button
        className="inline-flex w-fit items-center rounded-md bg-ink px-4 py-2 text-sm font-medium text-white"
        onClick={reset}
        type="button"
      >
        Try again
      </button>
    </div>
  );
}
