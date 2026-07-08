import { render, screen } from "@testing-library/react";

import { DashboardShell } from "@/components/dashboard-shell";

describe("DashboardShell", () => {
  it("renders the authenticated dashboard shell without fake operational data", () => {
    render(
      <DashboardShell
        session={{
          id: "user-1",
          organization_id: "org-1",
          email: "owner@example.com",
          first_name: "Pilot",
          last_name: "Owner",
          role: "owner",
          status: "active",
          organization: {
            id: "org-1",
            name: "Pilot School",
            slug: "pilot-school",
          },
        }}
      />,
    );

    expect(
      screen.getByRole("heading", { name: /pilot school dashboard shell/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        /intentionally stops at identity, protected navigation/i,
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("pilot-school")).toBeInTheDocument();
  });
});
