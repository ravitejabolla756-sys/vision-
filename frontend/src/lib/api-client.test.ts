import { ApiClient, ApiClientError } from "@/lib/api-client";

describe("ApiClient", () => {
  beforeEach(() => {
    document.cookie = "visionguard_csrf=csrf-test";
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("sends credentials and CSRF on state-changing requests", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({ data: { ok: true }, meta: { request_id: "req" } }),
        {
          status: 200,
        },
      ),
    );
    const client = new ApiClient({ baseUrl: "http://localhost:8000" });

    await client.post<{ ok: boolean }>(
      "/api/v1/test",
      { ok: true },
      { csrf: true },
    );

    const [, init] = fetchMock.mock.calls[0];
    expect(init?.credentials).toBe("include");
    expect(new Headers(init?.headers).get("X-CSRF-Token")).toBe("csrf-test");
  });

  it("throws safe API errors without exposing raw response text", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          error: {
            code: "FORBIDDEN",
            details: {},
            message: "Not permitted.",
            request_id: "req",
          },
        }),
        { status: 403 },
      ),
    );
    const client = new ApiClient({ baseUrl: "http://localhost:8000" });

    await expect(client.get("/api/v1/staff")).rejects.toMatchObject({
      code: "FORBIDDEN",
      message: "Not permitted.",
      status: 403,
    });
  });
});
