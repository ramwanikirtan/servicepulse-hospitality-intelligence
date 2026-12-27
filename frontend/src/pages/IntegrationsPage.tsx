import { RefreshCcwDot } from "lucide-react";
import { useState } from "react";

import { apiUrl } from "@/api/client";
import { ApiContent } from "@/components/ApiContent";
import { DataTable } from "@/components/DataTable";
import { JobStatusCard } from "@/components/JobStatusCard";
import { PageHeader } from "@/components/PageHeader";
import { Section } from "@/components/Section";
import { StatusBadge } from "@/components/StatusBadge";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SelectField } from "@/components/ui/select-field";
import { useApi } from "@/hooks/useApi";
import { useFilters } from "@/hooks/useFilters";
import { useManualSync, type SyncState } from "@/hooks/useManualSync";
import {
  formatInteger,
  formatLondonTimestamp,
  formatLongDate,
  formatShortDate,
  retryCount,
  sourceLabel,
  titleCase,
} from "@/lib/format";
import type { IntegrationResponse, ProviderIntegration, SyncRun } from "@/types/api";

function SyncMessage({ state }: { state: SyncState }) {
  if (state.phase === "idle") {
    return null;
  }
  if (state.phase === "running") {
    return (
      <Alert variant="info" role="status">
        <AlertDescription>
          Sync in progress
          {state.total === null ? "…" : `: ${state.finished} of ${state.total} sources finished.`}
        </AlertDescription>
      </Alert>
    );
  }
  if (state.phase === "error") {
    return (
      <Alert variant="destructive">
        <div>
          <AlertTitle>Sync not completed</AlertTitle>
          <AlertDescription>{state.message}</AlertDescription>
        </div>
      </Alert>
    );
  }
  return state.failed.length > 0 ? (
    <Alert variant="warning">
      <div>
        <AlertTitle>Sync finished with failures</AlertTitle>
        <AlertDescription>
          {state.failed.map(sourceLabel).join(", ")} failed after retries. The other
          sources were updated.
        </AlertDescription>
      </div>
    </Alert>
  ) : (
    <Alert variant="info" role="status">
      <AlertDescription>Sync finished. Every source succeeded.</AlertDescription>
    </Alert>
  );
}

function ProviderCard({ row }: { row: ProviderIntegration }) {
  const run = row.latest_run;
  const facts = [
    ["Last successful sync", formatLondonTimestamp(row.last_success_at)],
    ["Latest run for", run ? formatShortDate(run.business_date) : "N/A"],
    [
      "Records fetched / saved",
      run ? `${formatInteger(run.records_fetched)} / ${formatInteger(run.records_upserted)}` : "N/A",
    ],
    ["Retries", run ? formatInteger(retryCount(run)) : "N/A"],
  ];
  return (
    <Section
      title={sourceLabel(row.provider)}
      description={row.required ? "Required for the daily report" : "Optional source"}
      actions={<StatusBadge status={row.latest_status} />}
    >
      <dl className="space-y-2 text-sm">
        {facts.map(([label, value]) => (
          <div key={label} className="flex justify-between gap-4">
            <dt className="text-slate-500">{label}</dt>
            <dd className="text-right font-medium tabular-nums text-slate-900">{value}</dd>
          </div>
        ))}
      </dl>
      {run?.error_message ? (
        <p className="mt-3 break-words text-xs text-rose-700">{run.error_message}</p>
      ) : null}
      {row.data_warning ? (
        <Badge variant="warning" className="mt-3 whitespace-normal">
          {row.data_warning}
        </Badge>
      ) : null}
    </Section>
  );
}

export function IntegrationsPage() {
  const { date } = useFilters();
  const [scope, setScope] = useState("date");
  const [provider, setProvider] = useState("");
  const [status, setStatus] = useState("");
  const integrations = useApi<IntegrationResponse>(
    apiUrl("/api/v1/integrations", { business_date: date }),
  );
  const businessDate = integrations.data?.business_date;
  const history = useApi<SyncRun[]>(
    apiUrl("/api/v1/sync-runs", {
      business_date: scope === "date" ? (date ?? businessDate) : undefined,
      provider,
      status,
    }),
  );
  const sync = useManualSync(integrations.refresh);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Integrations"
        description="Provider health is group-wide, so the location filter does not apply here."
        businessDate={businessDate}
        actions={
          businessDate ? (
            <Button
              onClick={() => sync.start(businessDate)}
              disabled={sync.state.phase === "running"}
            >
              <RefreshCcwDot className="h-4 w-4" aria-hidden="true" />
              {sync.state.phase === "running"
                ? "Syncing…"
                : `Sync ${formatShortDate(businessDate)}`}
            </Button>
          ) : null
        }
      />
      <SyncMessage state={sync.state} />
      <ApiContent result={integrations}>
        {(data) => (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {data.providers.map((row) => (
              <ProviderCard key={row.provider} row={row} />
            ))}
          </div>
        )}
      </ApiContent>

      <JobStatusCard />

      {integrations.data ? (
        <Section
          title="Run history"
          description={
            scope === "date"
              ? `Runs for ${formatLongDate(integrations.data.business_date)}, newest first.`
              : "The latest 50 runs, newest first."
          }
          actions={
            <div className="flex flex-wrap gap-3">
              <SelectField
                label="Dates"
                value={scope}
                onChange={setScope}
                options={[
                  { value: "date", label: "Selected date" },
                  { value: "all", label: "All dates" },
                ]}
              />
              <SelectField
                label="Source"
                value={provider}
                onChange={setProvider}
                options={[
                  { value: "", label: "All sources" },
                  ...integrations.data.providers.map((row) => ({
                    value: row.provider,
                    label: sourceLabel(row.provider),
                  })),
                ]}
              />
              <SelectField
                label="Result"
                value={status}
                onChange={setStatus}
                options={[
                  { value: "", label: "All results" },
                  { value: "success", label: "Success" },
                  { value: "failed", label: "Failed" },
                ]}
              />
            </div>
          }
        >
          {history.data === null ? (
            <p className="py-6 text-center text-sm text-slate-500">
              {history.error ?? "Loading run history…"}
            </p>
          ) : (
            <DataTable
              caption="Sync run history"
              rows={history.data}
              rowKey={(row) => row.id}
              empty="No runs match these filters."
              columns={[
                { header: "Source", cell: (row) => sourceLabel(row.provider) },
                { header: "Business date", cell: (row) => formatShortDate(row.business_date) },
                {
                  header: "Result",
                  cell: (row) => (
                    <>
                      <StatusBadge status={row.status} />
                      {row.error_message ? (
                        <p className="mt-1 max-w-xs break-words text-xs text-slate-500">
                          {row.error_message}
                        </p>
                      ) : null}
                    </>
                  ),
                },
                { header: "Trigger", cell: (row) => titleCase(row.trigger) },
                { header: "Started", cell: (row) => formatLondonTimestamp(row.started_at) },
                {
                  header: "Duration",
                  numeric: true,
                  cell: (row) =>
                    row.duration_ms === null ? "N/A" : `${(row.duration_ms / 1000).toFixed(2)}s`,
                },
                { header: "Fetched", numeric: true, cell: (row) => formatInteger(row.records_fetched) },
                { header: "Saved", numeric: true, cell: (row) => formatInteger(row.records_upserted) },
                { header: "Retries", numeric: true, cell: (row) => formatInteger(retryCount(row)) },
              ]}
            />
          )}
        </Section>
      ) : null}
    </div>
  );
}
