import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";

import { AlertRulesManager } from "@/components/alert-rules-manager";
import { loadDashboardData } from "@/lib/visionguard-api";
import type { SessionUser } from "@/types/auth";
import type { AlertRule, DashboardData } from "@/types/domain";

vi.mock("@/lib/visionguard-api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/visionguard-api")>(
    "@/lib/visionguard-api",
  );
  return {
    ...actual,
    loadDashboardData: vi.fn(),
  };
});

const session: SessionUser = {
  email: "owner@example.com",
  first_name: "Pilot",
  id: "user-1",
  last_name: "Owner",
  organization: { id: "org-1", name: "Pilot School", slug: "pilot" },
  organization_id: "org-1",
  role: "owner" as const,
  status: "active",
};

function rule(
  id: string,
  name: string,
  eventType: AlertRule["event_type"],
): AlertRule {
  return {
    camera_ids: [],
    channels: ["in_app"],
    cooldown_seconds: 300,
    created_at: "2026-07-29T00:00:00Z",
    created_by_user_id: "user-1",
    deactivated_at: null,
    enabled: true,
    event_type: eventType,
    id,
    minimum_confidence: 0.7,
    minimum_severity: null,
    name,
    recipient_user_ids: ["user-1"],
    updated_at: "2026-07-29T00:00:00Z",
    updated_by_user_id: null,
    zone_ids: [],
  };
}

const dashboardData: DashboardData = {
  alertRules: [
    rule("rule-supported", "Supported intrusion rule", "intrusion"),
    rule("rule-frozen", "Legacy fall rule", "fall"),
  ],
  cameras: [],
  edgeDevices: [],
  events: [],
  healthByCamera: {},
  invitations: [],
  metricsBreakdown: null,
  metricsCurrent: null,
  metricsSummary: null,
  metricsTimeseries: null,
  notifications: [],
  organization: null,
  pairingCodes: [],
  staff: [
    {
      created_at: "2026-07-29T00:00:00Z",
      email: session.email,
      first_name: session.first_name,
      id: session.id,
      last_login_at: null,
      last_name: session.last_name,
      organization_id: session.organization_id,
      phone: null,
      role: session.role,
      status: "active",
      updated_at: "2026-07-29T00:00:00Z",
    },
  ],
  unreadCount: 0,
  zonesByCamera: {},
};

describe("AlertRulesManager capability freeze", () => {
  beforeEach(() => {
    vi.mocked(loadDashboardData).mockResolvedValue(dashboardData);
  });

  it("labels legacy unsupported rules and exposes no management controls", async () => {
    render(<AlertRulesManager session={session} />);

    const legacyName = await screen.findByText("Legacy fall rule");
    const legacyRow = legacyName.closest("tr");

    expect(legacyRow).not.toBeNull();
    expect(
      within(legacyRow!).getByText("Unavailable / unvalidated"),
    ).toBeInTheDocument();
    expect(
      within(legacyRow!).getByText("Controls disabled"),
    ).toBeInTheDocument();
    expect(within(legacyRow!).queryByRole("button")).not.toBeInTheDocument();
  });

  it("offers only person, intrusion, and crowd when creating a rule", async () => {
    render(<AlertRulesManager session={session} />);

    await waitFor(() =>
      expect(screen.getByText("Supported intrusion rule")).toBeInTheDocument(),
    );
    fireEvent.click(screen.getByRole("button", { name: "Create Alert Rule" }));

    const values = within(screen.getByRole("combobox"))
      .getAllByRole("option")
      .map((option) => (option as HTMLOptionElement).value);

    expect(values).toEqual(["person", "intrusion", "crowd"]);
  });
});
