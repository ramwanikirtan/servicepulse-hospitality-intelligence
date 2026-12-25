import { describe, expect, it } from "vitest";

import {
  formatLondonTimestamp,
  formatMoney,
  formatPercent,
  formatSignedPercent,
  previousDay,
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
  });

  it("labels known providers", () => {
    expect(sourceLabel("toast")).toBe("Toast");
    expect(sourceLabel("opentable")).toBe("OpenTable");
    expect(sourceLabel("google_ads")).toBe("Google Ads");
  });
});
