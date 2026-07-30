import { beforeEach, describe, expect, it, vi } from "vitest";

import { localAnalyzerClient } from "@/lib/local-analyzer-client";

describe("localAnalyzerClient", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            running: true,
            source: "rtsp",
            visible_people: 0,
            visible_vehicles: 0,
            entries: 0,
            exits: 0,
            line: null,
            tracks: [],
            model: { name: "local", version: "1", score_note: "local" },
            inference_duration_ms: null,
            observed_at: null,
            last_error: null,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );
  });

  it("sends RTSP credentials only to the fixed localhost service", async () => {
    await localAnalyzerClient.startRtsp({
      url: "rtsp://camera.local/live",
      username: "operator",
      password: "private",
    });

    expect(fetch).toHaveBeenCalledTimes(1);
    const [url, request] = vi.mocked(fetch).mock.calls[0];
    expect(url).toBe("http://127.0.0.1:8766/v1/analyzer/rtsp/start");
    expect(request?.headers).toMatchObject({
      "Content-Type": "application/json",
      "X-VisionGuard-Local": "1",
    });
    expect(String(request?.body)).toContain("private");
  });
});
