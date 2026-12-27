import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";

import App from "@/App";

type Reply = unknown | ((url: URL, init?: RequestInit) => unknown);

export class HttpError {
  constructor(
    readonly status: number,
    readonly detail: string,
  ) {}
}

const DEFAULTS: Record<string, Reply> = {
  "/health": { status: "ok", database: "ok", demo_date: "2026-03-29" },
  "/api/v1/locations": [
    { slug: "mayfair", name: "Mayfair", capacity: 120, timezone: "Europe/London" },
    { slug: "soho", name: "Soho", capacity: 85, timezone: "Europe/London" },
  ],
  "/api/v1/integrations": {
    business_date: "2026-03-28",
    required_sources: ["toast"],
    successful_sources: ["toast"],
    missing_sources: [],
    report_status: "complete",
    latest_successful_sync: "2026-03-29T05:00:00Z",
    providers: [],
  },
  "/api/v1/jobs/status": {
    scheduler: { status: "never_started", started_at: null, last_seen_at: null, next_run_at: null },
    last_run: null,
    last_success: null,
    last_scheduled_run: null,
  },
};

/** Answer fetch() by path. Returning an HttpError produces that status. */
export function mockApi(routes: Record<string, Reply>) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    const reply = { ...DEFAULTS, ...routes }[url.pathname];
    const body = typeof reply === "function" ? await reply(url, init) : reply;
    if (body === undefined) {
      return new Response(JSON.stringify({ detail: `No mock for ${url}` }), { status: 500 });
    }
    if (body instanceof HttpError) {
      return new Response(JSON.stringify({ detail: body.detail }), { status: body.status });
    }
    return new Response(JSON.stringify(body), { status: 200 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export function renderApp(path = "/") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}
