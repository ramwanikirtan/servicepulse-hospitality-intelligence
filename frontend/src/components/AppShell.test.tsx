import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it } from "vitest";

import { AppShell } from "@/components/AppShell";
import { mockApi } from "@/test/render";

describe("AppShell", () => {
  beforeEach(() => {
    mockApi({});
  });

  it("renders the page content, demo label and skip link", () => {
    render(
      <MemoryRouter>
        <AppShell>
          <p>Page content</p>
        </AppShell>
      </MemoryRouter>,
    );

    expect(screen.getByText("Page content")).toBeInTheDocument();
    expect(screen.getByText("Demo data")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Skip to main content" })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Primary" })).toBeInTheDocument();
  });

  it("opens and closes the mobile navigation menu", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <AppShell>
          <p>Page content</p>
        </AppShell>
      </MemoryRouter>,
    );

    const openButton = screen.getByRole("button", { name: "Open navigation menu" });
    expect(openButton).toHaveAttribute("aria-expanded", "false");

    await user.click(openButton);
    expect(openButton).toHaveAttribute("aria-expanded", "true");

    await user.click(screen.getByRole("button", { name: "Close navigation menu" }));
    expect(openButton).toHaveAttribute("aria-expanded", "false");
  });
});
