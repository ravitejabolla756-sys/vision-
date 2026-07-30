import { readFileSync } from "node:fs";

import { expect, test } from "@playwright/test";
import type { APIRequestContext, Page } from "@playwright/test";

const API_BASE_URL =
  process.env.E2E_API_BASE_URL || "http://localhost:8000/api/v1";
const ORGANIZATION_SLUG = "vision-os-gate-1-e2e";
const OWNER_EMAIL = "owner.gate1@visionos.example.com";
const VIEWER_EMAIL = "viewer.gate1@visionos.example.com";
const TEST_PASSWORD = "Gate1Password1";
const LEGACY_RULE_NAME = "Gate 1 Existing Fire Rule";
const GATE2B_STATE_PATH =
  process.env.E2E_GATE2B_STATE_FILE ||
  process.env.E2E_GATE2B_STATE_PATH ||
  `${process.env.TEMP}\gate2b-20260730151624-e1ad342b\state.json`;

type Gate2BState = {
  owner_email: string;
  viewer_email: string;
  password: string;
  org_slug: string;
  playback_camera_id: string;
};

function loadGate2BState(): Gate2BState | null {
  try {
    return JSON.parse(readFileSync(GATE2B_STATE_PATH, "utf-8")) as Gate2BState;
  } catch {
    return null;
  }
}

const GATE2B_STATE = loadGate2BState();

type SessionPayload = {
  data: {
    csrf_token: string;
    user: {
      id: string;
    };
  };
};

type PagePayload<T> = {
  data: T[];
};

type InvitationPayload = {
  data: {
    invitation_url?: string;
  };
};

function localInputValue(isoValue: string): string {
  const value = new Date(isoValue);
  const pad = (input: number) => String(input).padStart(2, "0");
  return `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(value.getDate())}T${pad(value.getHours())}:${pad(value.getMinutes())}:${pad(value.getSeconds())}`;
}

function containedSecondRange(interval: {
  started_at: string;
  ended_at: string;
}): {
  started_at: string;
  ended_at: string;
} {
  const startedAtMs = new Date(interval.started_at).getTime();
  const endedAtMs = new Date(interval.ended_at).getTime();
  const startedAt = new Date(Math.ceil(startedAtMs / 1000) * 1000);
  const endedAt = new Date(Math.floor(endedAtMs / 1000) * 1000);
  if (endedAt.getTime() <= startedAt.getTime()) {
    throw new Error(
      `Interval ${interval.started_at}..${interval.ended_at} has no whole-second playback range.`,
    );
  }
  return {
    started_at: startedAt.toISOString(),
    ended_at: endedAt.toISOString(),
  };
}

async function authenticate(
  request: APIRequestContext,
  email: string,
  password = TEST_PASSWORD,
  organizationSlug = ORGANIZATION_SLUG,
): Promise<SessionPayload> {
  const response = await request.post(`${API_BASE_URL}/auth/login`, {
    data: {
      email,
      password,
      organization_slug: organizationSlug,
    },
  });
  expect(response.ok(), await response.text()).toBeTruthy();
  return (await response.json()) as SessionPayload;
}

async function provisionAcceptanceAccounts(
  request: APIRequestContext,
): Promise<void> {
  let ownerResponse = await request.post(`${API_BASE_URL}/auth/register`, {
    data: {
      organization_name: "Vision OS Gate 1 E2E",
      organization_slug: ORGANIZATION_SLUG,
      email: OWNER_EMAIL,
      password: TEST_PASSWORD,
      first_name: "Gate",
      last_name: "Owner",
    },
  });
  if (ownerResponse.status() === 409) {
    ownerResponse = await request.post(`${API_BASE_URL}/auth/login`, {
      data: {
        email: OWNER_EMAIL,
        password: TEST_PASSWORD,
        organization_slug: ORGANIZATION_SLUG,
      },
    });
  }
  expect(ownerResponse.ok(), await ownerResponse.text()).toBeTruthy();
  const ownerSession = (await ownerResponse.json()) as SessionPayload;
  const csrfHeaders = {
    "X-CSRF-Token": ownerSession.data.csrf_token,
  };

  const staffResponse = await request.get(`${API_BASE_URL}/staff?limit=100`);
  expect(staffResponse.ok(), await staffResponse.text()).toBeTruthy();
  const staff = (await staffResponse.json()) as PagePayload<{ email: string }>;
  if (!staff.data.some((member) => member.email === VIEWER_EMAIL)) {
    const invitationResponse = await request.post(
      `${API_BASE_URL}/staff/invitations`,
      {
        data: { email: VIEWER_EMAIL, role: "viewer" },
        headers: csrfHeaders,
      },
    );
    expect(
      invitationResponse.ok(),
      await invitationResponse.text(),
    ).toBeTruthy();
    const invitation = (await invitationResponse.json()) as InvitationPayload;
    expect(invitation.data.invitation_url).toBeTruthy();
    const token = new URL(invitation.data.invitation_url!).searchParams.get(
      "invitation_token",
    );
    expect(token).toBeTruthy();
    const acceptanceResponse = await request.post(
      `${API_BASE_URL}/auth/invitations/accept`,
      {
        data: {
          token,
          password: TEST_PASSWORD,
          first_name: "Gate",
          last_name: "Viewer",
        },
      },
    );
    expect(
      acceptanceResponse.ok(),
      await acceptanceResponse.text(),
    ).toBeTruthy();
  }

  const rulesResponse = await request.get(
    `${API_BASE_URL}/alert-rules?limit=100`,
  );
  expect(rulesResponse.ok(), await rulesResponse.text()).toBeTruthy();
  const rules = (await rulesResponse.json()) as PagePayload<{ name: string }>;
  if (!rules.data.some((rule) => rule.name === LEGACY_RULE_NAME)) {
    const createRuleResponse = await request.post(
      `${API_BASE_URL}/alert-rules`,
      {
        data: {
          name: LEGACY_RULE_NAME,
          event_type: "fire",
          minimum_confidence: 0.7,
          cooldown_seconds: 60,
          recipient_user_ids: [ownerSession.data.user.id],
          channels: ["in_app"],
          enabled: true,
        },
        headers: csrfHeaders,
      },
    );
    expect(
      createRuleResponse.ok(),
      await createRuleResponse.text(),
    ).toBeTruthy();
  }
}

async function loginPage(page: Page, email: string): Promise<SessionPayload> {
  await page.context().clearCookies();
  return authenticate(page.request, email);
}

test.describe("Vision OS V2 Gate 1 authenticated acceptance", () => {
  test.beforeAll(async ({ request }) => {
    await provisionAcceptanceAccounts(request);
  });

  test("anonymous users are redirected to the real login flow", async ({
    page,
  }) => {
    await page.goto("/dashboard");
    await expect(page).toHaveURL(/\/login/);
    await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  });

  test("supported dashboard, event, camera, and edge pages render", async ({
    page,
  }) => {
    await loginPage(page, OWNER_EMAIL);

    await page.goto("/dashboard");
    await expect(
      page.getByRole("heading", { name: "Safety Operations Dashboard" }),
    ).toBeVisible();

    await page.goto("/events");
    await expect(
      page.getByRole("heading", { name: "Safety Events Log" }),
    ).toBeVisible();

    await page.goto("/cameras");
    await expect(
      page.getByRole("heading", { name: /camera management/i }),
    ).toBeVisible();

    await page.goto("/edge-devices");
    await expect(
      page.getByRole("heading", { name: "Edge Devices", exact: true }),
    ).toBeVisible();
  });

  test("alert-rule creation exposes only supported event contracts", async ({
    page,
  }) => {
    await loginPage(page, OWNER_EMAIL);
    await page.goto("/alert-rules");
    await page.getByRole("button", { name: "Create Alert Rule" }).click();

    const triggerSelect = page.getByRole("combobox");
    await expect(triggerSelect.locator("option")).toHaveText([
      "person",
      "intrusion",
      "crowd",
    ]);
    await expect(triggerSelect.locator('option[value="fire"]')).toHaveCount(0);
    await expect(
      page.getByText(
        "Creation is limited to currently supported MVP event contracts.",
      ),
    ).toBeVisible();
  });

  test("unsupported stored rules are labelled and cannot be managed", async ({
    page,
  }) => {
    await loginPage(page, OWNER_EMAIL);
    await page.goto("/alert-rules");

    const legacyRow = page
      .getByRole("row")
      .filter({ hasText: LEGACY_RULE_NAME });
    await expect(
      legacyRow.getByText("Unavailable / unvalidated"),
    ).toBeVisible();
    await expect(legacyRow.getByText("Controls disabled")).toBeVisible();
    await expect(legacyRow.getByRole("button", { name: "Edit" })).toHaveCount(
      0,
    );
    await expect(
      legacyRow.getByRole("button", { name: "Toggle State" }),
    ).toHaveCount(0);
  });

  test("gate 2b recordings page uses real timeline, playback, thumbnails, export, and evidence", async ({
    page,
  }) => {
    test.setTimeout(180000);
    test.skip(!GATE2B_STATE, "Gate 2B disposable lab state is not available.");
    const gate2b = GATE2B_STATE!;
    const ownerSession = await authenticate(
      page.request,
      gate2b.owner_email,
      gate2b.password,
      gate2b.org_slug,
    );

    const timelineResponse = await page.request.get(
      `${API_BASE_URL}/cameras/${gate2b.playback_camera_id}/timeline-availability`,
      {
        params: {
          from_time: "2026-07-30T16:36:00Z",
          to_time: "2026-07-30T16:42:00Z",
        },
      },
    );
    expect(timelineResponse.ok(), await timelineResponse.text()).toBeTruthy();
    const timelinePayload = (await timelineResponse.json()) as {
      data: {
        intervals: Array<{ started_at: string; ended_at: string }>;
        gaps: Array<{ reason: string }>;
      };
    };
    const playbackInterval = timelinePayload.data.intervals.at(-3);
    const playbackRange = playbackInterval
      ? containedSecondRange(playbackInterval)
      : null;
    const exportInterval = timelinePayload.data.intervals.at(-2);
    expect(playbackInterval).toBeTruthy();
    expect(playbackRange).toBeTruthy();
    expect(exportInterval).toBeTruthy();
    expect(timelinePayload.data.gaps.length).toBeGreaterThan(0);

    await page.goto("/recordings");
    await expect(
      page.getByRole("heading", { name: "Recordings" }),
    ).toBeVisible();
    await page.getByRole("combobox").selectOption(gate2b.playback_camera_id);

    const startInput = page.locator('input[type="datetime-local"]').nth(0);
    const endInput = page.locator('input[type="datetime-local"]').nth(1);

    await startInput.fill(localInputValue(playbackInterval!.started_at));
    await endInput.fill(localInputValue(exportInterval!.ended_at));
    await page.getByRole("button", { name: /^Refresh$/ }).click();

    await expect(page.getByText("Coverage timeline")).toBeVisible();
    await expect(page.getByText(/Gap .* not_recorded/i).first()).toBeVisible();
    await expect(
      page.getByText(/Available .* segments/i).first(),
    ).toBeVisible();

    await page.getByRole("button", { name: /Thumbnails/i }).click();
    const thumbnailImage = page.getByAltText("Recording thumbnail").first();
    await expect(thumbnailImage).toBeVisible({
      timeout: 120000,
    });
    await expect(page.getByAltText("Recording thumbnail")).toHaveCount(1);
    const thumbnailStats = await thumbnailImage.evaluate((element) => {
      const image = element as HTMLImageElement;
      return {
        naturalWidth: image.naturalWidth,
        naturalHeight: image.naturalHeight,
      };
    });
    expect(thumbnailStats.naturalWidth).toBeGreaterThan(0);
    expect(thumbnailStats.naturalHeight).toBeGreaterThan(0);

    await startInput.fill(localInputValue(playbackRange!.started_at));
    await endInput.fill(localInputValue(playbackRange!.ended_at));
    await page.getByRole("button", { name: /Prepare playback/i }).click();
    const playbackVideo = page.locator("video").first();
    await expect
      .poll(
        async () => {
          const refreshButton = page.getByRole("button", {
            name: /Refresh job/i,
          });
          if (await refreshButton.isVisible()) {
            await refreshButton.click();
          }
          return playbackVideo.count();
        },
        { timeout: 120000 },
      )
      .toBe(1);
    await expect(playbackVideo).toBeVisible({ timeout: 120000 });
    await expect
      .poll(async () =>
        playbackVideo.evaluate((element) => {
          const video = element as HTMLVideoElement;
          return {
            readyState: video.readyState,
            duration: video.duration,
          };
        }),
      )
      .toMatchObject({ readyState: 4 });

    const playbackStats = await playbackVideo.evaluate((element) => {
      const video = element as HTMLVideoElement;
      video.muted = true;
      return {
        readyState: video.readyState,
        duration: video.duration,
        before: video.currentTime,
      };
    });
    expect(playbackStats.readyState).toBeGreaterThanOrEqual(2);
    expect(playbackStats.duration).toBeGreaterThan(0);

    await playbackVideo.evaluate(async (element) => {
      const video = element as HTMLVideoElement;
      video.muted = true;
      await video.play();
    });
    const advancedTime = await expect
      .poll(
        () =>
          playbackVideo.evaluate(
            (element) => (element as HTMLVideoElement).currentTime,
          ),
        { timeout: 5000 },
      )
      .toBeGreaterThan(playbackStats.before);

    await playbackVideo.evaluate((element) => {
      const video = element as HTMLVideoElement;
      video.pause();
      video.currentTime = Math.min(
        video.duration - 0.1,
        Math.max(0.1, video.currentTime + 0.1),
      );
    });
    const afterSeek = await playbackVideo.evaluate(
      (element) => (element as HTMLVideoElement).currentTime,
    );
    expect(afterSeek).toBeGreaterThan(0);

    await endInput.fill(localInputValue(exportInterval!.ended_at));
    await page.getByRole("button", { name: /Export clip/i }).click();
    await expect
      .poll(
        async () => {
          const refreshButton = page.getByRole("button", {
            name: /Refresh export/i,
          });
          if (await refreshButton.isVisible()) {
            await refreshButton.click();
          }
          return page.getByText(/Clip export job: completed/i).count();
        },
        { timeout: 120000 },
      )
      .toBe(1);
    await expect(page.getByText(/Clip export job: completed/i)).toBeVisible({
      timeout: 120000,
    });
    await expect(
      page.getByRole("button", { name: /Preserve as evidence/i }),
    ).toBeVisible();
    await page.getByRole("button", { name: /Preserve as evidence/i }).click();
    await expect(page.getByText(/Evidence archive AVAILABLE/i)).toBeVisible({
      timeout: 120000,
    });

    const repeatPlayback = await page.request.post(
      `${API_BASE_URL}/cameras/${gate2b.playback_camera_id}/playback-jobs`,
      {
        data: {
          camera_id: gate2b.playback_camera_id,
          idempotency_key:
            `playback-${gate2b.playback_camera_id}-${playbackRange!.started_at}-${playbackRange!.ended_at}`.replace(
              /[^A-Za-z0-9_.:-]/g,
              ":",
            ),
          started_at: playbackRange!.started_at,
          ended_at: playbackRange!.ended_at,
          package_format: "mp4",
        },
        headers: { "X-CSRF-Token": ownerSession.data.csrf_token },
      },
    );
    expect(repeatPlayback.ok(), await repeatPlayback.text()).toBeTruthy();

    await page.reload();
    await expect(
      page.getByRole("heading", { name: "Recordings" }),
    ).toBeVisible();

    const viewerSession = await authenticate(
      page.request,
      gate2b.viewer_email,
      gate2b.password,
      gate2b.org_slug,
    );
    const viewerExport = await page.request.post(
      `${API_BASE_URL}/cameras/${gate2b.playback_camera_id}/clip-export-jobs`,
      {
        data: {
          camera_id: gate2b.playback_camera_id,
          idempotency_key: `viewer-${Date.now()}`,
          started_at: playbackInterval!.started_at,
          ended_at: exportInterval!.ended_at,
        },
        headers: { "X-CSRF-Token": viewerSession.data.csrf_token },
      },
    );
    expect(viewerExport.status()).toBe(403);
  });

  test("unvalidated NVIDIA stack claims are absent from active operations pages", async ({
    page,
  }) => {
    await loginPage(page, OWNER_EMAIL);
    for (const path of ["/dashboard", "/cameras", "/settings"]) {
      await page.goto(path);
      await expect(
        page.getByText(/\bNVIDIA\b|TensorRT|DeepStream|NvDCF/i),
      ).toHaveCount(0);
    }

    await page.goto("/settings");
    await page.getByRole("button", { name: "Edge Architecture" }).click();
    await expect(
      page.getByText(/provider-neutral local ONNX detector boundary/i),
    ).toBeVisible();
  });

  test("viewer sessions cannot perform restricted setup mutations", async ({
    page,
  }) => {
    const viewerSession = await loginPage(page, VIEWER_EMAIL);

    await page.goto("/edge-devices");
    await expect(
      page.getByRole("button", { name: "Pair New Device" }),
    ).toHaveCount(0);

    await page.goto("/alert-rules");
    await expect(
      page.getByRole("button", { name: "Create Alert Rule" }),
    ).toHaveCount(0);

    const pairingResponse = await page.request.post(
      `${API_BASE_URL}/edge-devices/pairing-codes`,
      {
        headers: { "X-CSRF-Token": viewerSession.data.csrf_token },
      },
    );
    expect(pairingResponse.status()).toBe(403);

    const cameraResponse = await page.request.post(`${API_BASE_URL}/cameras`, {
      data: {
        edge_device_id: "00000000-0000-0000-0000-000000000001",
        name: "Viewer Must Not Create",
      },
      headers: { "X-CSRF-Token": viewerSession.data.csrf_token },
    });
    expect(cameraResponse.status()).toBe(403);
  });

  test("the public local analyzer remains available without authentication", async ({
    page,
  }) => {
    await page.context().clearCookies();
    await page.goto("/demo");
    await expect(
      page.getByRole("heading", {
        name: "Detect, track, and count from your own video",
      }),
    ).toBeVisible();
  });
});
