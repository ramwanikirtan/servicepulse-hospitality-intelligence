import { FileText } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";

import { apiPost, apiUrl, errorMessage } from "@/api/client";
import { ApiContent } from "@/components/ApiContent";
import { EmptyState } from "@/components/EmptyState";
import { PageHeader } from "@/components/PageHeader";
import { Section } from "@/components/Section";
import { StatusBadge } from "@/components/StatusBadge";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { useApi } from "@/hooks/useApi";
import { useFilters } from "@/hooks/useFilters";
import { formatLondonTimestamp, formatMetric, nextDay, titleCase } from "@/lib/format";
import type { DailyReport, LocationResponse, ReportStatement } from "@/types/api";

interface Group {
  title: string;
  description: string;
  /** Page where the figures behind these statements can be checked. */
  page: string;
  match: (key: string) => boolean;
}

const startsWith = (...prefixes: string[]) => (key: string) =>
  prefixes.some((prefix) => key.startsWith(prefix));

const GROUPS: Group[] = [
  {
    title: "Recommended actions",
    description: "Follow-ups for the alerts in this briefing.",
    page: "/alerts",
    match: startsWith("action_"),
  },
  {
    title: "Group performance",
    description: "Compared with the same weekday last week.",
    page: "/revenue",
    match: startsWith("group_"),
  },
  {
    title: "Location performance",
    description: "Net revenue and weekday growth by location.",
    page: "/revenue",
    match: startsWith("location_"),
  },
  {
    title: "Expected demand",
    description: "Booked covers for the day after this business date.",
    page: "/reservations",
    match: startsWith("expected_covers"),
  },
  {
    title: "Operational alerts",
    description: "Rules that triggered, with observed value and threshold.",
    page: "/alerts",
    match: startsWith("alerts_summary", "alert_", "upcoming_"),
  },
  {
    title: "Data freshness",
    description: "Whether every required source has synced.",
    page: "/integrations",
    match: startsWith("data_freshness", "missing_source_"),
  },
];

/** Slug of the location a statement is about, or null for group-level statements. */
function statementLocation(key: string, slugs: string[]): string | null {
  return (
    slugs.find((slug) => key.startsWith(`location_${slug}_`) || key.endsWith(`_${slug}`)) ??
    null
  );
}

/** Demand statements describe the next day, so their data is on that date's pages. */
const isAboutNextDay = startsWith(
  "expected_covers",
  "upcoming_",
  "action_reservation_pressure",
);

function Statement({ statement, link }: { statement: ReportStatement; link: ReactNode }) {
  return (
    <li className="border-b border-slate-100 py-3 last:border-0 last:pb-0">
      <p className="text-sm leading-relaxed text-slate-800">{statement.text}</p>
      <p className="mt-1 flex flex-wrap gap-x-3 text-xs text-slate-500">
        <code>{statement.metric_key}</code>
        {statement.metric_unit ? (
          <span>
            Value: {formatMetric(statement.metric_value, statement.metric_unit)}
          </span>
        ) : null}
        {link}
      </p>
    </li>
  );
}

export function BriefingPage() {
  const { date, location } = useFilters();
  const { search } = useLocation();
  const result = useApi<DailyReport>(
    apiUrl("/api/v1/reports/daily", { business_date: date }),
  );
  const { data: locations } = useApi<LocationResponse[]>("/api/v1/locations");
  const [generating, setGenerating] = useState(false);
  const [generateError, setGenerateError] = useState<string | null>(null);

  const generate = async () => {
    setGenerating(true);
    setGenerateError(null);
    try {
      await apiPost(apiUrl("/api/v1/reports/generate", { business_date: date }));
      result.refresh();
    } catch (error) {
      setGenerateError(errorMessage(error));
    } finally {
      setGenerating(false);
    }
  };

  const generateButton = (
    <Button size="sm" onClick={generate} disabled={generating}>
      <FileText className="h-4 w-4" aria-hidden="true" />
      {generating ? "Generating…" : "Generate briefing"}
    </Button>
  );
  const slugs = (locations ?? []).map((row) => row.slug);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Morning briefing"
        description="A template-based summary: every statement shows the metric it was built from."
        businessDate={result.data?.business_date}
        location={location}
        actions={result.data ? generateButton : null}
      />
      {generateError ? (
        <Alert variant="destructive">
          <AlertDescription>{generateError}</AlertDescription>
        </Alert>
      ) : null}
      {result.errorStatus === 404 ? (
        <EmptyState title="No briefing has been generated for this date">
          <p>{result.error}</p>
          <div className="mt-4 flex justify-center">{generateButton}</div>
        </EmptyState>
      ) : (
        <ApiContent result={result}>
          {(report) => {
            const visible = report.statements.filter((statement) => {
              const about = statementLocation(statement.metric_key, slugs);
              return !location || about === null || about === location;
            });
            return (
              <>
                <div className="flex flex-wrap items-center gap-3 text-sm text-slate-500">
                  <StatusBadge status={report.status} />
                  <span>Generated {formatLondonTimestamp(report.generated_at)}</span>
                  {location ? (
                    <span>
                      Showing group statements and {titleCase(location)} only.
                    </span>
                  ) : null}
                </div>
                <div className="grid gap-4 lg:grid-cols-2">
                  {GROUPS.map((group) => {
                    const statements = visible.filter((row) => group.match(row.metric_key));
                    return statements.length === 0 ? null : (
                      <Section
                        key={group.title}
                        title={group.title}
                        description={group.description}
                      >
                        <ul>
                          {statements.map((statement) => (
                            <Statement
                              key={statement.position}
                              statement={statement}
                              link={
                                <Link
                                  to={{
                                    pathname: group.page,
                                    search: isAboutNextDay(statement.metric_key)
                                      ? apiUrl("", {
                                          date: nextDay(report.business_date),
                                          location,
                                        })
                                      : search,
                                  }}
                                  className="font-medium text-teal-700 underline-offset-2 hover:underline"
                                >
                                  View data
                                </Link>
                              }
                            />
                          ))}
                        </ul>
                      </Section>
                    );
                  })}
                </div>
              </>
            );
          }}
        </ApiContent>
      )}
    </div>
  );
}
