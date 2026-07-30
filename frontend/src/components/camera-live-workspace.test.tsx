import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { CameraLiveWorkspace } from "@/components/camera-live-workspace";
import { visionguardApi } from "@/lib/visionguard-api";
import type { Camera } from "@/types/domain";

vi.mock("@/lib/visionguard-api", () => ({
  visionguardApi: {
    cameraCountingConfig: vi
      .fn()
      .mockResolvedValue({ camera_id: "camera-1", lines: [] }),
    updateCameraCountingConfig: vi
      .fn()
      .mockImplementation((cameraId, lines) =>
        Promise.resolve({ camera_id: cameraId, lines }),
      ),
  },
}));

const camera: Camera = {
  id: "camera-1",
  organization_id: "organization-1",
  edge_device_id: "edge-1",
  site_id: null,
  name: "Gate camera",
  location_name: "Gate",
  manufacturer: null,
  model: null,
  serial_fingerprint: null,
  enabled: true,
  status: "online",
  last_health_report_at: null,
  last_error_code: null,
  last_error_summary: null,
  latest_observed_fps: 2,
  latest_latency_ms: 20,
  latest_packet_loss_percent: 0,
  created_at: "2026-07-26T00:00:00Z",
  updated_at: "2026-07-26T00:00:00Z",
  deactivated_at: null,
};

describe("CameraLiveWorkspace", () => {
  it("keeps credentials local and saves a two-click people counting line", async () => {
    render(<CameraLiveWorkspace camera={camera} canEdit />);
    fireEvent.click(
      screen.getByRole("button", { name: "Open live counting workspace" }),
    );

    expect(
      await screen.findByText(/never sent to Vision OS cloud APIs/i),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Camera password")).toHaveAttribute(
      "type",
      "password",
    );

    const editor = screen.getByLabelText("Counting line editor");
    vi.spyOn(editor, "getBoundingClientRect").mockReturnValue({
      left: 0,
      top: 0,
      width: 1000,
      height: 1000,
      right: 1000,
      bottom: 1000,
      x: 0,
      y: 0,
      toJSON: () => ({}),
    });
    fireEvent.click(editor, { clientX: 100, clientY: 500 });
    fireEvent.click(editor, { clientX: 900, clientY: 500 });
    fireEvent.click(
      screen.getByRole("button", { name: "Save counting configuration" }),
    );

    await waitFor(() =>
      expect(visionguardApi.updateCameraCountingConfig).toHaveBeenCalledWith(
        "camera-1",
        expect.arrayContaining([
          expect.objectContaining({
            target: "people",
            direction: "entry",
            start: { x: 0.1, y: 0.5 },
            end: { x: 0.9, y: 0.5 },
          }),
        ]),
      ),
    );
  });

  it("renders the native object class and anonymous track id from Edge telemetry", async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const resource = input.toString();
      if (resource.endsWith("/status")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              status: "online",
              credentials_configured: true,
              people: { visible: 0, entries: 0, exits: 0, occupancy: 0 },
              vehicles: {
                visible: 1,
                by_class: { bus: 1 },
                by_class_direction: {},
              },
              boxes: [
                {
                  class_name: "bus",
                  original_model_class: "bus",
                  track_id: 41,
                  confidence: 0.87,
                  box: { x1: 0.1, y1: 0.2, x2: 0.4, y2: 0.8 },
                },
              ],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      return Promise.resolve(new Response(null, { status: 404 }));
    });
    vi.stubGlobal("fetch", fetchMock);

    try {
      render(<CameraLiveWorkspace camera={camera} canEdit />);
      fireEvent.click(
        screen.getByRole("button", { name: "Open live counting workspace" }),
      );
      fireEvent.change(screen.getByLabelText("Local Edge token"), {
        target: { value: "local-test-token" },
      });
      fireEvent.click(screen.getByRole("button", { name: "Connect preview" }));

      expect(await screen.findByText(/BUS · B-41 · 87%/)).toBeInTheDocument();
      expect(
        screen.getByText("Vehicles visible").nextSibling,
      ).toHaveTextContent("1");
    } finally {
      vi.unstubAllGlobals();
    }
  });
});
