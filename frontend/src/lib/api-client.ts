import type { ApiEnvelope, ApiErrorEnvelope } from "@/types/api";

export type ApiClientOptions = {
  baseUrl?: string;
  headers?: HeadersInit;
};

export class ApiClientError extends Error {
  status: number;
  code: string;
  details: Record<string, unknown>;

  constructor({
    status,
    code,
    message,
    details,
  }: {
    status: number;
    code: string;
    message: string;
    details?: Record<string, unknown>;
  }) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.details = details ?? {};
  }
}

function getCookie(name: string): string | null {
  if (typeof document === "undefined") {
    return null;
  }

  const cookie = document.cookie
    .split("; ")
    .find((entry) => entry.startsWith(`${name}=`));
  return cookie ? decodeURIComponent(cookie.split("=")[1] ?? "") : null;
}

export class ApiClient {
  private readonly baseUrl: string;
  private readonly headers: HeadersInit;

  constructor(options: ApiClientOptions = {}) {
    this.baseUrl =
      options.baseUrl ??
      process.env.NEXT_PUBLIC_API_BASE_URL ??
      "http://localhost:8000";
    this.headers = {
      "Content-Type": "application/json",
      ...options.headers,
    };
  }

  async get<T>(path: string): Promise<T> {
    return this.request<T>(path, { method: "GET" });
  }

  async post<T>(
    path: string,
    body?: unknown,
    options?: {
      csrf?: boolean;
    },
  ): Promise<T> {
    const headers = new Headers(this.headers);
    if (options?.csrf) {
      const csrfToken = getCookie("visionguard_csrf");
      if (csrfToken) {
        headers.set("X-CSRF-Token", csrfToken);
      }
    }

    return this.request<T>(path, {
      method: "POST",
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  }

  private async request<T>(
    path: string,
    init: RequestInit,
    hasRetried = false,
  ): Promise<T> {
    const response = await fetch(`${this.baseUrl}${path}`, {
      ...init,
      headers: init.headers ?? this.headers,
      credentials: "include",
      cache: "no-store",
    });

    if (
      response.status === 401 &&
      !hasRetried &&
      typeof window !== "undefined"
    ) {
      const csrfToken = getCookie("visionguard_csrf");
      if (csrfToken) {
        const refreshResponse = await fetch(
          `${this.baseUrl}/api/v1/auth/refresh`,
          {
            method: "POST",
            credentials: "include",
            cache: "no-store",
            headers: {
              "Content-Type": "application/json",
              "X-CSRF-Token": csrfToken,
            },
          },
        );

        if (refreshResponse.ok) {
          return this.request<T>(path, init, true);
        }
      }
    }

    if (!response.ok) {
      const errorBody = (await response
        .json()
        .catch(() => null)) as ApiErrorEnvelope | null;
      throw new ApiClientError({
        status: response.status,
        code: errorBody?.error.code ?? "REQUEST_FAILED",
        message:
          errorBody?.error.message ??
          `Request failed with status ${response.status}`,
        details: errorBody?.error.details,
      });
    }

    const body = (await response.json()) as ApiEnvelope<T>;
    return body.data;
  }
}

export const apiClient = new ApiClient();
