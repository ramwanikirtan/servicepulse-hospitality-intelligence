import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { HttpError, mockApi, renderApp } from "@/test/render";
import type { MarketingResponse, OverviewResponse, RevenueResponse } from "@/types/api";

const overview: OverviewResponse = {
  demo_date: "2026-03-29",
  business_date: "2026-03-28",
  location: null,
  currency: "GBP",
  has_data: true,
  metrics: {
    net_revenue: "8184.15",
    gross_sales: "8625.60",
    discounts: "219.45",
    refunds: "222.00",
    guest_covers: 218,
    completed_orders: 70,
    avg_spend_per_guest: "37.54",
    avg_order_value: "116.92",
    no_show_rate: 6.2,
    no_shows: 4,
    eligible_reservations: 65,
    revenue_growth_pct: -1.2,
    prior_week_net_revenue: "8283.00",
  },
  expected_covers_today: {
    business_date: "2026-03-29",
    total: 326,
    by_service: { lunch: 99, dinner: 227 },
  },
  revenue_trend: [],
  location_comparison: [],
  freshness: {
    business_date: "2026-03-28",
    required_sources: ["toast"],
    successful_sources: ["toast"],
    missing_sources: [],
    is_stale: false,
  },
  latest_successful_sync: "2026-03-29T05:00:00Z",
  report_status: "complete",
  warnings: [],
};

const emptyRevenue: RevenueResponse = {
  business_date: "2026-03-28",
  location: null,
  currency: "GBP",
  has_data: false,
  summary: {
    gross_sales: null,
    food_sales: null,
    beverage_sales: null,
    discounts: null,
    refunds: null,
    net_revenue: null,
    covers: null,
    completed_orders: null,
    avg_spend_per_guest: null,
    avg_order_value: null,
  },
  service_split: [],
  hourly: [],
  location_breakdown: [],
  daily_trend: [],
};

const marketing: MarketingResponse = {
  business_date: "2026-03-28",
  location: null,
  currency: "GBP",
  has_data: true,
  summary: {
    spend: "0.00",
    attributed_revenue: "0.00",
    roas: null,
    cpc: null,
    impressions: 10,
    clicks: 0,
  },
  campaigns: ["google_ads", "meta_ads"].map((provider) => ({
    provider,
    campaign_id: "same-id",
    campaign_name: `Campaign on ${provider}`,
    location: "soho",
    impressions: 5,
    clicks: 0,
    spend: "0.00",
    attributed_revenue: "0.00",
    roas: null,
    cpc: null,
  })),
  daily_trend: [],
};

describe("every data page", () => {
  it.each([
    ["/", "/api/v1/overview"],
    ["/briefing", "/api/v1/reports/daily"],
    ["/revenue", "/api/v1/revenue"],
    ["/reservations", "/api/v1/reservations"],
    ["/marketing", "/api/v1/marketing"],
    ["/alerts", "/api/v1/alerts"],
  ])("%s shows loading, then the API error with a retry", async (path, endpoint) => {
    let finish: (value: unknown) => void = () => undefined;
    mockApi({ [endpoint]: () => new Promise((resolve) => (finish = resolve)) });
    renderApp(path);
    expect(await screen.findByRole("status", { name: "Loading page" })).toBeInTheDocument();
    finish(new HttpError(500, "Database is down"));
    expect(await screen.findByText("Database is down")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it.each([
    ["/revenue", "/api/v1/revenue", emptyRevenue, "No sales for this selection"],
    [
      "/marketing",
      "/api/v1/marketing",
      { ...marketing, has_data: false, campaigns: [] },
      "No campaign data for this selection",
    ],
    ["/alerts", "/api/v1/alerts", [], "No alerts match this selection"],
  ])("%s explains when there is no data", async (path, endpoint, body, message) => {
    mockApi({ [endpoint]: body });
    renderApp(path);
    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(screen.queryByText("£0.00")).not.toBeInTheDocument();
  });
});

describe("missing figures", () => {
  it("shows N/A instead of zero on the overview", async () => {
    const missing = Object.fromEntries(
      Object.keys(overview.metrics).map((key) => [key, null]),
    ) as unknown as OverviewResponse["metrics"];
    mockApi({ "/api/v1/overview": { ...overview, metrics: missing } });
    renderApp("/");
    const main = within(await screen.findByRole("main"));
    expect((await main.findAllByText("N/A")).length).toBeGreaterThanOrEqual(3);
    expect(main.queryByText("£0")).not.toBeInTheDocument();
    expect(main.queryByText("0.0%")).not.toBeInTheDocument();
  });

  it("shows N/A for ROAS without spend and keeps both platforms' campaigns", async () => {
    mockApi({ "/api/v1/marketing": marketing });
    renderApp("/marketing");
    const table = within(await screen.findByRole("table", { name: "Campaign performance" }));
    expect(table.getByText("Google Ads")).toBeInTheDocument();
    expect(table.getByText("Meta Ads")).toBeInTheDocument();
    expect(table.getAllByText("N/A")).toHaveLength(2);
  });
});

describe("date filter and refresh", () => {
  it("requests the chosen date and can return to the latest sales day", async () => {
    const user = userEvent.setup();
    const fetchMock = mockApi({ "/api/v1/overview": overview });
    renderApp("/");
    await screen.findByText("£8,184");
    const input = screen.getByLabelText("Business date");
    await waitFor(() => expect(input).toHaveValue("2026-03-28"));
    // A date picker sets the whole value at once.
    fireEvent.change(input, { target: { value: "2026-03-20" } });
    const requested = () => fetchMock.mock.calls.map(([url]) => String(url));
    await waitFor(() =>
      expect(requested()).toContain("/api/v1/overview?business_date=2026-03-20"),
    );
    await user.click(await screen.findByRole("button", { name: "Latest sales day" }));
    await waitFor(() => expect(input).toHaveValue("2026-03-28"));
  });

  it("replaces the figures when Refresh is pressed", async () => {
    const user = userEvent.setup();
    let revenue = "8184.15";
    mockApi({
      "/api/v1/overview": () => ({
        ...overview,
        metrics: { ...overview.metrics, net_revenue: revenue },
      }),
    });
    renderApp("/");
    await screen.findByText("£8,184");
    revenue = "9000.00";
    await user.click(screen.getByRole("button", { name: "Refresh" }));
    expect(await screen.findByText("£9,000")).toBeInTheDocument();
    expect(screen.queryByText("£8,184")).not.toBeInTheDocument();
  });
});

describe("nightly sync status", () => {
  const run = {
    run_group_id: "group-1",
    trigger: "schedule",
    business_date: "2026-03-28",
    status: "success",
    failed_providers: 0,
    started_at: "2026-03-29T04:00:00Z",
    finished_at: "2026-03-29T04:01:00Z",
  };

  it("shows a healthy scheduler with its next run and last success", async () => {
    mockApi({
      "/api/v1/sync-runs": [],
      "/api/v1/jobs/status": {
        scheduler: {
          status: "healthy",
          started_at: "2026-03-28T09:00:00Z",
          last_seen_at: "2026-03-29T09:00:00Z",
          next_run_at: "2026-03-30T04:00:00Z",
        },
        last_run: run,
        last_success: run,
        last_scheduled_run: run,
      },
    });
    renderApp("/integrations");
    expect(await screen.findByText("Healthy")).toBeInTheDocument();
    expect(screen.getByText(/30 Mar 2026.*05:00/)).toBeInTheDocument();
    expect(screen.getAllByText(/29 Mar 2026.*05:01.*28 Mar data/)).toHaveLength(2);
  });

  it("says plainly when the scheduler has stopped", async () => {
    mockApi({
      "/api/v1/sync-runs": [],
      "/api/v1/jobs/status": {
        scheduler: {
          status: "stale",
          started_at: "2026-03-28T09:00:00Z",
          last_seen_at: "2026-03-28T10:00:00Z",
          next_run_at: null,
        },
        last_run: null,
        last_success: null,
        last_scheduled_run: null,
      },
    });
    renderApp("/integrations");
    expect(await screen.findByText(/The scheduler is not running/)).toBeInTheDocument();
    expect(screen.getByText("Not scheduled")).toBeInTheDocument();
  });
});
