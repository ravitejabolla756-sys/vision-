import { render, screen } from "@testing-library/react";

import { SiteNav } from "@/components/site-nav";
import { getServerSession } from "@/lib/server-session";

vi.mock("@/lib/server-session", () => ({
  getServerSession: vi.fn(),
}));

vi.mock("@/components/logout-button", () => ({
  LogoutButton: () => <button type="button">Logout</button>,
}));

describe("SiteNav", () => {
  beforeEach(() => {
    vi.mocked(getServerSession).mockResolvedValue(null);
  });

  it("renders public navigation when no session is present", async () => {
    render(await SiteNav());

    expect(
      screen.getByRole("navigation", { name: "Primary navigation" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Home" })).toHaveAttribute(
      "href",
      "/",
    );
    expect(screen.getByRole("link", { name: "Login" })).toHaveAttribute(
      "href",
      "/login",
    );
    expect(screen.getByRole("link", { name: "Sign up" })).toHaveAttribute(
      "href",
      "/signup",
    );
  });

  it("renders protected navigation when a session is present", async () => {
    vi.mocked(getServerSession).mockResolvedValue({
      id: "user-1",
      organization_id: "org-1",
      email: "owner@example.com",
      first_name: "Owner",
      last_name: "User",
      role: "owner",
      status: "active",
      organization: {
        id: "org-1",
        name: "Pilot School",
        slug: "pilot-school",
      },
    });

    render(await SiteNav());

    expect(screen.getByRole("link", { name: "Dashboard" })).toHaveAttribute(
      "href",
      "/dashboard",
    );
    expect(screen.getByRole("link", { name: "Profile" })).toHaveAttribute(
      "href",
      "/profile",
    );
    expect(screen.getByRole("button", { name: "Logout" })).toBeInTheDocument();
  });
});
