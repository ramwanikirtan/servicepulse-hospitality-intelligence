import { describe, expect, it } from "vitest";

import {
  formatLondonTimestamp,
  formatMoney,
  formatPercent,
  formatMetric,
  formatSignedPercent,
  nextDay,
  previousDay,
  retryCount,
  sharePct,
  sourceLabel,
} from "@/lib/format";

describe("format helpers", () => {
  it("shows N/A for missing money, percent and timestamps", () => {
    expect(formatMoney(null)).toBe("N/A");
    expect(formatPercent(null)).toBe("N/A");
    expect(formatSignedPercent(undefined)).toBe("N/A");
    expect(formatLondonTimestamp(null)).toBe("Not synced yet");
  });

  it("formats money and percentages from API strings", () => {
    expect(formatMoney("8184.15", "GBP", 0)).toBe("£8,184");
    expect(formatMoney("37.54", "GBP", 2)).toBe("£37.54");
    expect(formatPercent(7.142, 1)).toBe("7.1%");
    expect(formatSignedPercent(-1.21)).toBe("-1.2%");
    expect(formatSignedPercent(4.5)).toBe("+4.5%");
  });

  it("formats London timestamps across the spring DST change", () => {
    expect(formatLondonTimestamp("2026-03-29T00:30:00Z")).toMatch(/29 Mar 2026.*00:30/);
    expect(formatLondonTimestamp("2026-03-29T01:30:00Z")).toMatch(/29 Mar 2026.*02:30/);
  });

  it("moves to the previous calendar day across month boundaries", () => {
    expect(previousDay("2026-03-01")).toBe("2026-02-28");
    expect(previousDay("2026-03-29")).toBe("2026-03-28");
    expect(nextDay("2026-03-28")).toBe("2026-03-29");
    expect(nextDay("2026-12-31")).toBe("2027-01-01");
  });

  it("labels known providers", () => {
    expect(sourceLabel("toast")).toBe("Toast");
    expect(sourceLabel("opentable")).toBe("OpenTable");
    expect(sourceLabel("google_ads")).toBe("Google Ads");
    expect(sourceLabel("resy")).toBe("Resy");
    expect(sourceLabel("meta_ads")).toBe("Meta Ads");
    expect(sourceLabel("quickbooks")).toBe("QuickBooks");
  });

  it("formats a metric using its stored unit", () => {
    expect(formatMetric("8184.1500", "GBP")).toBe("£8,184.15");
    expect(formatMetric("-30.0000", "%")).toBe("-30.0%");
    expect(formatMetric("1.2385", "x")).toBe("1.24x");
    expect(formatMetric("140.0000", "covers")).toBe("140 covers");
    expect(formatMetric(null, "GBP")).toBe("N/A");
  });

  it("returns null shares for zero or missing totals", () => {
    expect(sharePct(5, 20)).toBe(25);
    expect(sharePct(0, 0)).toBeNull();
    expect(sharePct(null, 20)).toBeNull();
  });

  it("counts only requests beyond the minimum as retries", () => {
    expect(retryCount({ status: "success", attempts: 4, pages_fetched: 3 })).toBe(1);
    expect(retryCount({ status: "failed", attempts: 3, pages_fetched: 0 })).toBe(2);
    expect(retryCount({ status: "failed", attempts: 0, pages_fetched: 0 })).toBe(0);
  });
});
