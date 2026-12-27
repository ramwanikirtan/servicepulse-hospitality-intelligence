export function parseMoney(value: string | null | undefined): number | null {
  if (value === null || value === undefined || value === "") {
    return null;
  }
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

export function formatMoney(
  value: string | number | null | undefined,
  currency = "GBP",
  decimals = 0,
): string {
  const numeric = typeof value === "number" ? value : parseMoney(value);
  if (numeric === null) {
    return "N/A";
  }
  return new Intl.NumberFormat("en-GB", {
    style: "currency",
    currency,
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(numeric);
}

export function formatCompactMoney(
  value: number | null,
  currency = "GBP",
): string {
  if (value === null) {
    return "N/A";
  }
  return new Intl.NumberFormat("en-GB", {
    style: "currency",
    currency,
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(value);
}

export function formatInteger(value: number | null | undefined): string {
  if (value === null || value === undefined) {
    return "N/A";
  }
  return new Intl.NumberFormat("en-GB").format(value);
}

export function formatPercent(
  value: number | null | undefined,
  decimals = 1,
): string {
  if (value === null || value === undefined) {
    return "N/A";
  }
  return `${value.toFixed(decimals)}%`;
}

export function formatSignedPercent(value: number | null | undefined): string {
  if (value === null || value === undefined) {
    return "N/A";
  }
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toFixed(1)}%`;
}

function parseIsoDate(isoDate: string): Date {
  return new Date(`${isoDate}T00:00:00`);
}

export function formatShortDate(isoDate: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
  }).format(parseIsoDate(isoDate));
}

export function formatLongDate(isoDate: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(parseIsoDate(isoDate));
}

export function formatTooltipDate(isoDate: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    weekday: "short",
    day: "numeric",
    month: "short",
  }).format(parseIsoDate(isoDate));
}

export function formatDayAndMonth(isoDate: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(parseIsoDate(isoDate));
}

export function formatLondonTimestamp(isoTimestamp: string | null): string {
  if (!isoTimestamp) {
    return "Not synced yet";
  }
  const date = new Date(isoTimestamp);
  if (Number.isNaN(date.getTime())) {
    return isoTimestamp;
  }
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: "Europe/London",
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

export function previousDay(isoDate: string): string {
  return shiftDay(isoDate, -1);
}

export function nextDay(isoDate: string): string {
  return shiftDay(isoDate, 1);
}

function shiftDay(isoDate: string, days: number): string {
  const date = parseIsoDate(isoDate);
  date.setDate(date.getDate() + days);
  const year = date.getFullYear();
  const month = `${date.getMonth() + 1}`.padStart(2, "0");
  const day = `${date.getDate()}`.padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export function titleCase(value: string): string {
  return value
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

export function sourceLabel(source: string): string {
  switch (source) {
    case "toast":
      return "Toast";
    case "opentable":
      return "OpenTable";
    case "google_ads":
      return "Google Ads";
    case "meta_ads":
      return "Meta Ads";
    case "quickbooks":
      return "QuickBooks";
    default:
      return titleCase(source);
  }
}

/** Format an alert or briefing value using the unit stored beside it. */
export function formatMetric(
  value: string | null | undefined,
  unit: string | null | undefined,
): string {
  const numeric = parseMoney(value);
  if (numeric === null) {
    return "N/A";
  }
  switch (unit) {
    case "GBP":
      return formatMoney(numeric, "GBP", 2);
    case "%":
      return `${numeric.toFixed(1)}%`;
    case "x":
      return `${numeric.toFixed(2)}x`;
    default:
      return `${formatInteger(numeric)}${unit ? ` ${unit}` : ""}`;
  }
}

/** Share of a total as a percentage, or null when the total is zero or unknown. */
export function sharePct(part: number | null, total: number | null): number | null {
  return part === null || total === null || total === 0 ? null : (part / total) * 100;
}

/** Extra HTTP requests beyond the ones a clean run would have needed. */
export function retryCount(run: {
  status: string;
  attempts: number;
  pages_fetched: number;
}): number {
  const needed = run.status === "success" ? run.pages_fetched : 1;
  return Math.max(0, run.attempts - needed);
}
