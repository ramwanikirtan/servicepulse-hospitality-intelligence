import type { LocationResponse, OverviewResponse } from "@/types/api";

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export interface OverviewQuery {
  businessDate?: string;
  location?: string;
}

async function readErrorDetail(response: Response): Promise<string> {
  try {
    const body: unknown = await response.json();
    if (body && typeof body === "object" && "detail" in body) {
      const detail = (body as { detail: unknown }).detail;
      if (typeof detail === "string") {
        return detail;
      }
      if (Array.isArray(detail) && detail.length > 0) {
        const first = detail[0] as { msg?: unknown };
        if (typeof first?.msg === "string") {
          return first.msg;
        }
      }
    }
  } catch {
    // Ignore non-JSON error bodies and use the status fallback below.
  }
  return `The API responded with status ${response.status}.`;
}

export async function fetchOverview(
  query: OverviewQuery,
  signal?: AbortSignal,
): Promise<OverviewResponse> {
  const search = new URLSearchParams();
  if (query.businessDate) {
    search.set("business_date", query.businessDate);
  }
  if (query.location) {
    search.set("location", query.location);
  }
  const queryString = search.toString();
  const url = `${API_BASE}/api/v1/overview${queryString ? `?${queryString}` : ""}`;

  let response: Response;
  try {
    response = await fetch(url, {
      signal,
      headers: { Accept: "application/json" },
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new ApiError(
      "Unable to reach the ServicePulse API. Check that the backend is running and try again.",
      0,
    );
  }

  if (!response.ok) {
    throw new ApiError(await readErrorDetail(response), response.status);
  }

  return (await response.json()) as OverviewResponse;
}

export async function fetchLocations(
  signal?: AbortSignal,
): Promise<LocationResponse[]> {
  const response = await fetch(`${API_BASE}/api/v1/locations`, {
    signal,
    headers: { Accept: "application/json" },
  });
  if (!response.ok) {
    throw new ApiError(await readErrorDetail(response), response.status);
  }
  return (await response.json()) as LocationResponse[];
}
