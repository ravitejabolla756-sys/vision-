import type {
  ApiEnvelope,
  ApiErrorEnvelope,
  PaginatedEnvelope,
} from "@/types/api";

export type ApiClientOptions = {
  baseUrl?: string;
  headers?: HeadersInit;
  onUnauthorized?: () => void;
  timeoutMs?: number;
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

export type RequestOptions = {
  csrf?: boolean;
  signal?: AbortSignal;
  timeoutMs?: number;
  headers?: HeadersInit;
};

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
  private readonly timeoutMs: number;
  private hasRedirectedAfterUnauthorized = false;
  private readonly onUnauthorized?: () => void;

  constructor(options: ApiClientOptions = {}) {
    this.baseUrl =
      options.baseUrl ??
      process.env.NEXT_PUBLIC_API_BASE_URL ??
      "http://localhost:8000";
    this.timeoutMs = options.timeoutMs ?? 15000;
    this.onUnauthorized = options.onUnauthorized;
    this.headers = {
      "Content-Type": "application/json",
      ...options.headers,
    };
  }

  async put<T>(
    path: string,
    body: unknown,
    options?: RequestOptions,
  ): Promise<T> {
    return this.request<T>(
      path,
      { method: "PUT", body: JSON.stringify(body) },
      options,
    );
  }

  async get<T>(path: string, options?: RequestOptions): Promise<T> {
    return this.request<T>(path, { method: "GET" }, options);
  }

  async post<T>(
    path: string,
    body?: unknown,
    options?: RequestOptions,
  ): Promise<T> {
    return this.request<T>(
      path,
      {
        method: "POST",
        body: body === undefined ? undefined : JSON.stringify(body),
      },
      options,
    );
  }

  async patch<T>(
    path: string,
    body: unknown,
    options?: RequestOptions,
  ): Promise<T> {
    return this.request<T>(
      path,
      { method: "PATCH", body: JSON.stringify(body) },
      options,
    );
  }

  async delete<T>(path: string, options?: RequestOptions): Promise<T> {
    return this.request<T>(path, { method: "DELETE" }, options);
  }

  async getPage<T>(
    path: string,
    options?: RequestOptions,
  ): Promise<PaginatedEnvelope<T>> {
    return this.requestEnvelope<PaginatedEnvelope<T>>(
      path,
      { method: "GET" },
      options,
    );
  }

  private async request<T>(
    path: string,
    init: RequestInit,
    options?: RequestOptions,
    hasRetried = false,
  ): Promise<T> {
    const body = await this.requestEnvelope<ApiEnvelope<T>>(
      path,
      init,
      options,
      hasRetried,
    );
    return body.data;
  }

  private async requestEnvelope<TEnvelope>(
    path: string,
    init: RequestInit,
    options?: RequestOptions,
    hasRetried = false,
  ): Promise<TEnvelope> {
    const abortController = new AbortController();
    const timeout = window.setTimeout(
      () => abortController.abort(),
      options?.timeoutMs ?? this.timeoutMs,
    );
    const callerSignal = options?.signal;
    if (callerSignal?.aborted) {
      abortController.abort();
    }
    const abortListener = () => abortController.abort();
    callerSignal?.addEventListener("abort", abortListener, { once: true });

    const headers = this.buildHeaders(options);
    let response: Response;
    try {
      response = await fetch(`${this.baseUrl}${path}`, {
        ...init,
        headers,
        credentials: "include",
        cache: "no-store",
        signal: abortController.signal,
      });
    } finally {
      window.clearTimeout(timeout);
      callerSignal?.removeEventListener("abort", abortListener);
    }

    if (
      response.status === 401 &&
      !hasRetried &&
      typeof window !== "undefined"
    ) {
      const refreshed = await this.tryRefresh();
      if (refreshed) {
        return this.requestEnvelope<TEnvelope>(path, init, options, true);
      }
    }

    if (response.status === 401) {
      this.handleUnauthorized();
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

    return (await response.json()) as TEnvelope;
  }

  private buildHeaders(options?: RequestOptions): Headers {
    const headers = new Headers(this.headers);
    const extra = new Headers(options?.headers);
    extra.forEach((value, key) => headers.set(key, value));
    if (options?.csrf) {
      const csrfToken = getCookie("visionguard_csrf");
      if (csrfToken) {
        headers.set("X-CSRF-Token", csrfToken);
      }
    }
    return headers;
  }

  private async tryRefresh(): Promise<boolean> {
    const csrfToken = getCookie("visionguard_csrf");
    if (!csrfToken) {
      return false;
    }
    const response = await fetch(`${this.baseUrl}/api/v1/auth/refresh`, {
      method: "POST",
      credentials: "include",
      cache: "no-store",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": csrfToken,
      },
    });
    return response.ok;
  }

  private handleUnauthorized(): void {
    if (typeof window === "undefined" || this.hasRedirectedAfterUnauthorized) {
      return;
    }
    this.hasRedirectedAfterUnauthorized = true;
    if (this.onUnauthorized) {
      this.onUnauthorized();
      return;
    }
    const current = `${window.location.pathname}${window.location.search}`;
    const login = new URL("/login", window.location.origin);
    if (current !== "/login") {
      login.searchParams.set("returnTo", current);
    }
    window.location.assign(login.toString());
  }
}

export const apiClient = new ApiClient();
