import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { HttpError, mockApi, renderApp } from "@/test/render";
import type { AlertItem, DailyReport, ReservationResponse, SyncRun } from "@/types/api";

function reservations(overrides: Partial<ReservationResponse> = {}): ReservationResponse {
  return {
    business_date: "2026-03-28",
    location: null,
    has_data: true,
    summary: {
      total_reservations: 10,
      total_covers: 40,
      expected_covers: 36,
      eligible_reservations: 9,
      no_shows: 1,
      cancelled: 1,
      no_show_rate: 11.11,
      cancellation_rate: 10,
    },
    statuses: [{ status: "no_show", reservations: 1, covers: 4, no_shows: 1 }],
    services: [],
    time_slots: [{ time_slot: "19:00", reservations: 10, covers: 40, no_shows: 1 }],
    sources: [{ source: "website", reservations: 10, covers: 40, no_shows: 1 }],
    ...overrides,
  };
}

const alert: AlertItem = {
  id: 7,
  rule_key: "high_no_show_rate",
  scope_key: "soho",
  location: "soho",
  location_name: "Soho",
  business_date: "2026-03-28",
  severity: "warning",
  metric: "no_show_rate",
  observed_value: "18.1800",
  threshold: "5.0000",
  unit: "%",
  explanation: "Soho no-show rate is 18.2%.",
  acknowledged: false,
  acknowledged_at: null,
};

const report: DailyReport = {
  id: 1,
  business_date: "2026-03-28",
  generated_at: "2026-03-29T04:00:00Z",
  status: "complete",
  required_sources: ["toast"],
  successful_sources: ["toast"],
  missing_sources: [],
  statements: [
    ["group_net_revenue", "Group revenue text.", "100.0000", "GBP"],
    ["location_mayfair_net_revenue", "Mayfair revenue text.", "60.0000", "GBP"],
    ["location_soho_net_revenue", "Soho revenue text.", "40.0000", "GBP"],
    ["expected_covers", "Expected covers text.", "300.0000", "covers"],
    ["action_high_no_show_rate_soho", "Confirm bookings at Soho.", null, null],
  ].map(([metric_key, text, metric_value, metric_unit], position) => ({
    position,
    metric_key: metric_key as string,
    text: text as string,
    metric_value,
    metric_unit,
  })),
};

describe("global filters", () => {
  it("sends the chosen location and keeps it when changing page", async () => {
    const user = userEvent.setup();
    const fetchMock = mockApi({
      "/api/v1/reservations": (url: URL) =>
        reservations({ location: url.searchParams.get("location") }),
      "/api/v1/alerts": [],
    });
    renderApp("/reservations?date=2026-03-20");
    await screen.findByText("36");
    await user.selectOptions(await screen.findByLabelText("Location"), "soho");
    await waitFor(() =>
      expect(fetchMock.mock.calls.map(([url]) => url)).toContain(
        "/api/v1/reservations?business_date=2026-03-20&location=soho",
      ),
    );

    await user.click(screen.getByRole("link", { name: "Alerts" }));
    await screen.findByText("No alerts match this selection");
    expect(fetchMock.mock.calls.map(([url]) => url)).toContain(
      "/api/v1/alerts?business_date=2026-03-20&location=soho",
    );
  });
});

describe("page states", () => {
  it("shows a skeleton while loading, then an empty state instead of zeros", async () => {
    let finish: (value: unknown) => void = () => undefined;
    mockApi({
      "/api/v1/reservations": () => new Promise((resolve) => (finish = resolve)),
    });
    renderApp("/reservations");
    expect(await screen.findByRole("status", { name: "Loading page" })).toBeInTheDocument();
    finish(reservations({ has_data: false }));
    expect(await screen.findByText("No reservations for this selection")).toBeInTheDocument();
    expect(screen.queryByText("Expected covers")).not.toBeInTheDocument();
  });

  it("shows the API error and recovers when retried", async () => {
    const user = userEvent.setup();
    let healthy = false;
    mockApi({
      "/api/v1/reservations": () =>
        healthy ? reservations() : new HttpError(503, "database unavailable"),
    });
    renderApp("/reservations");
    expect(await screen.findByText("database unavailable")).toBeInTheDocument();
    healthy = true;
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("36")).toBeInTheDocument();
  });

  it("keeps loaded figures when a refresh fails, and says so", async () => {
    const user = userEvent.setup();
    let healthy = true;
    mockApi({
      "/api/v1/reservations": () =>
        healthy ? reservations() : new HttpError(500, "Sync database is down"),
    });
    renderApp("/reservations");
    await screen.findByText("36");
    healthy = false;
    await user.click(screen.getByRole("button", { name: "Refresh" }));
    expect(await screen.findByText("Couldn't refresh this page")).toBeInTheDocument();
    expect(screen.getByText("36")).toBeInTheDocument();
  });

  it("does not show the old date's figures when a new date fails to load", async () => {
    const user = userEvent.setup();
    mockApi({
      "/api/v1/reservations": (url: URL) =>
        url.searchParams.get("location") ? new HttpError(500, "Broken") : reservations(),
    });
    renderApp("/reservations");
    await screen.findByText("36");
    await user.selectOptions(await screen.findByLabelText("Location"), "soho");
    expect(await screen.findByText("Broken")).toBeInTheDocument();
    expect(screen.queryByText("36")).not.toBeInTheDocument();
  });

  it("warns on every page when a required source is missing", async () => {
    mockApi({
      "/api/v1/reservations": reservations(),
      "/api/v1/integrations": {
        business_date: "2026-03-22",
        required_sources: ["google_ads"],
        successful_sources: [],
        missing_sources: ["google_ads"],
        report_status: "incomplete",
        latest_successful_sync: null,
        providers: [],
      },
    });
    renderApp("/reservations");
    expect(
      await screen.findByText(/Incomplete data for Sunday,? 22 March 2026/),
    ).toBeInTheDocument();
    expect(screen.getByText(/No successful sync from Google Ads/)).toBeInTheDocument();
  });
});

describe("alerts page", () => {
  it("acknowledges an alert through the API and shows the saved state", async () => {
    const user = userEvent.setup();
    let saved = false;
    mockApi({
      "/api/v1/alerts": () => [
        { ...alert, acknowledged: saved, acknowledged_at: saved ? "2026-03-29T08:00:00Z" : null },
      ],
      "/api/v1/alerts/7/acknowledge": (_url: URL, init?: RequestInit) => {
        saved = init?.method === "POST";
        return alert;
      },
    });
    renderApp("/alerts");
    const table = await screen.findByRole("table");
    expect(within(table).getByText("18.2%")).toBeInTheDocument();
    expect(within(table).getByText("5.0%")).toBeInTheDocument();
    await user.click(
      screen.getByRole("button", { name: "Acknowledge High No Show Rate for Soho" }),
    );
    expect(await screen.findByText(/Acknowledged 29 Mar 2026/)).toBeInTheDocument();
  });

  it("reports a failed acknowledgement", async () => {
    const user = userEvent.setup();
    mockApi({
      "/api/v1/alerts": [alert],
      "/api/v1/alerts/7/acknowledge": new HttpError(500, "Write failed"),
    });
    renderApp("/alerts");
    await user.click(await screen.findByRole("button", { name: /^Acknowledge High/ }));
    expect(await screen.findByText(/not acknowledged. Write failed/)).toBeInTheDocument();
  });
});

describe("morning briefing", () => {
  it("shows each statement with its metric and hides other locations", async () => {
    mockApi({ "/api/v1/reports/daily": report });
    renderApp("/briefing?location=soho");
    expect(await screen.findByText("Group revenue text.")).toBeInTheDocument();
    expect(screen.getByText("group_net_revenue")).toBeInTheDocument();
    expect(screen.getByText("Value: £100.00")).toBeInTheDocument();
    expect(screen.getByText("Soho revenue text.")).toBeInTheDocument();
    expect(screen.getByText("Confirm bookings at Soho.")).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.queryByText("Mayfair revenue text.")).not.toBeInTheDocument(),
    );
  });

  it("links each statement to the date its figure belongs to", async () => {
    mockApi({ "/api/v1/reports/daily": report });
    renderApp("/briefing?date=2026-03-28");
    const linkFor = async (text: string) =>
      within((await screen.findByText(text)).closest("li") as HTMLElement).getByRole("link");
    expect(await linkFor("Group revenue text.")).toHaveAttribute(
      "href",
      "/revenue?date=2026-03-28",
    );
    expect(await linkFor("Expected covers text.")).toHaveAttribute(
      "href",
      "/reservations?date=2026-03-29",
    );
  });

  it("offers to generate a missing briefing", async () => {
    const user = userEvent.setup();
    let generated = false;
    mockApi({
      "/api/v1/reports/daily": () =>
        generated ? report : new HttpError(404, "No daily report generated for 2026-03-28"),
      "/api/v1/reports/generate": () => {
        generated = true;
        return report;
      },
    });
    renderApp("/briefing");
    await screen.findByText("No briefing has been generated for this date");
    await user.click(screen.getByRole("button", { name: "Generate briefing" }));
    expect(await screen.findByText("Group revenue text.")).toBeInTheDocument();
  });
});

describe("manual sync", () => {
  const run = (provider: string, status: string): SyncRun => ({
    id: provider === "toast" ? 1 : 2,
    run_group_id: "group-1",
    provider,
    business_date: "2026-03-28",
    trigger: "manual",
    status,
    started_at: "2026-03-29T05:00:00Z",
    finished_at: null,
    duration_ms: null,
    records_fetched: 0,
    records_upserted: 0,
    pages_fetched: 0,
    attempts: 3,
    error_message: null,
  });

  it("waits for every provider and names the one that failed", async () => {
    const user = userEvent.setup();
    let polls = 0;
    mockApi({
      "/api/v1/sync-runs": (url: URL, init?: RequestInit) => {
        if (init?.method === "POST") {
          return {
            run_group_id: "group-1",
            business_date: "2026-03-28",
            status: "accepted",
            providers: ["toast", "google_ads"],
          };
        }
        if (!url.searchParams.has("run_group_id")) {
          return [];
        }
        polls += 1;
        return polls === 1
          ? [run("toast", "success"), run("google_ads", "running")]
          : [run("toast", "success"), run("google_ads", "failed")];
      },
    });
    renderApp("/integrations");
    await user.click(await screen.findByRole("button", { name: "Sync 28 Mar" }));
    expect(
      await screen.findByText(/1 of 2 sources finished/, {}, { timeout: 3000 }),
    ).toBeInTheDocument();
    expect(
      await screen.findByText(/Google Ads failed after retries/, {}, { timeout: 4000 }),
    ).toBeInTheDocument();
  }, 10000);

  it("explains when another run already holds the lock", async () => {
    const user = userEvent.setup();
    mockApi({
      "/api/v1/sync-runs": (_url: URL, init?: RequestInit) =>
        init?.method === "POST"
          ? new HttpError(409, "another pipeline run is already in progress")
          : [],
    });
    renderApp("/integrations");
    await user.click(await screen.findByRole("button", { name: "Sync 28 Mar" }));
    expect(
      await screen.findByText("another pipeline run is already in progress"),
    ).toBeInTheDocument();
  });
});
