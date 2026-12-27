import { Section } from "@/components/Section";
import { StatusBadge } from "@/components/StatusBadge";
import { useApi } from "@/hooks/useApi";
import { formatLondonTimestamp, formatShortDate, titleCase } from "@/lib/format";
import type { JobRun, JobStatusResponse } from "@/types/api";

function describeRun(run: JobRun | null): string {
  if (!run) {
    return "Never";
  }
  const when = formatLondonTimestamp(run.finished_at ?? run.started_at);
  return `${when} · ${formatShortDate(run.business_date)} data · ${titleCase(run.trigger)}`;
}

/** Whether the nightly scheduler is alive, and how recent syncs went. */
export function JobStatusCard() {
  const { data, error } = useApi<JobStatusResponse>("/api/v1/jobs/status");
  if (!data) {
    return error ? (
      <Section title="Nightly sync">
        <p className="text-sm text-slate-500">Job status is unavailable. {error}</p>
      </Section>
    ) : null;
  }
  const { scheduler, last_run, last_success } = data;
  const facts = [
    ["Scheduler last seen", scheduler.last_seen_at ? formatLondonTimestamp(scheduler.last_seen_at) : "Never"],
    ["Next run", scheduler.next_run_at ? formatLondonTimestamp(scheduler.next_run_at) : "Not scheduled"],
    ["Last sync", describeRun(last_run)],
    ["Last sync with no failures", describeRun(last_success)],
  ];
  return (
    <Section
      title="Nightly sync"
      description={
        scheduler.status === "healthy"
          ? "The scheduler is running."
          : "The scheduler is not running, so data only updates through manual syncs."
      }
      actions={<StatusBadge status={scheduler.status} />}
    >
      <dl className="grid gap-4 text-sm sm:grid-cols-2 xl:grid-cols-4">
        {facts.map(([label, value]) => (
          <div key={label}>
            <dt className="text-slate-500">{label}</dt>
            <dd className="mt-1 font-medium tabular-nums text-slate-900">{value}</dd>
          </div>
        ))}
      </dl>
    </Section>
  );
}
