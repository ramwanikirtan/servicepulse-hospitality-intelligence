import { Check, CircleAlert, TriangleAlert } from "lucide-react";
import { useState } from "react";

import { apiPost, apiUrl, errorMessage } from "@/api/client";
import { ApiContent } from "@/components/ApiContent";
import { DataTable } from "@/components/DataTable";
import { EmptyState } from "@/components/EmptyState";
import { PageHeader } from "@/components/PageHeader";
import { Section } from "@/components/Section";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SelectField } from "@/components/ui/select-field";
import { useApi } from "@/hooks/useApi";
import { useFilters } from "@/hooks/useFilters";
import {
  formatLondonTimestamp,
  formatMetric,
  previousDay,
  sourceLabel,
  titleCase,
} from "@/lib/format";
import type { AlertItem, HealthResponse } from "@/types/api";

export function AlertsPage() {
  const { date, location, setDate } = useFilters();
  const [severity, setSeverity] = useState("");
  const [acknowledged, setAcknowledged] = useState("");
  const [savingId, setSavingId] = useState<number | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const { data: health } = useApi<HealthResponse>("/health");
  const result = useApi<AlertItem[]>(
    apiUrl("/api/v1/alerts", { business_date: date, location, severity, acknowledged }),
  );
  const today = health?.demo_date;

  const acknowledge = async (id: number) => {
    setSavingId(id);
    setSaveError(null);
    try {
      await apiPost(`/api/v1/alerts/${id}/acknowledge`);
      result.refresh();
    } catch (error) {
      setSaveError(errorMessage(error));
    } finally {
      setSavingId(null);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Alerts"
        description="Each rule fires at most once per location and date. Acknowledging keeps the alert as a record."
        businessDate={date ?? (today ? previousDay(today) : undefined)}
        location={location}
      />
      <div className="flex flex-wrap items-end gap-3">
        <SelectField
          label="Severity"
          value={severity}
          onChange={setSeverity}
          options={[
            { value: "", label: "All severities" },
            { value: "critical", label: "Critical" },
            { value: "warning", label: "Warning" },
          ]}
        />
        <SelectField
          label="Status"
          value={acknowledged}
          onChange={setAcknowledged}
          options={[
            { value: "", label: "Open and acknowledged" },
            { value: "false", label: "Open" },
            { value: "true", label: "Acknowledged" },
          ]}
        />
        {today && date !== today ? (
          <Button variant="outline" size="sm" onClick={() => setDate(today)}>
            Today's capacity alerts
          </Button>
        ) : null}
      </div>
      {saveError ? (
        <Alert variant="destructive">
          <AlertDescription>The alert was not acknowledged. {saveError}</AlertDescription>
        </Alert>
      ) : null}
      <ApiContent result={result}>
        {(alerts) =>
          alerts.length === 0 ? (
            <EmptyState title="No alerts match this selection">
              {location
                ? "Connector failures affect the whole group, so they only appear for all locations."
                : "Either no rule triggered or no data has been synced for this date."}
            </EmptyState>
          ) : (
            <Section title={`${alerts.length} alert${alerts.length === 1 ? "" : "s"}`}>
              <DataTable
                caption="Operational alerts"
                rows={alerts}
                rowKey={(row) => row.id}
                columns={[
                  {
                    header: "Alert",
                    cell: (row) => (
                      <div className="min-w-[220px]">
                        <p>{titleCase(row.rule_key)}</p>
                        <p className="mt-0.5 font-normal leading-relaxed text-slate-500">
                          {row.explanation}
                        </p>
                      </div>
                    ),
                  },
                  {
                    header: "Severity",
                    cell: (row) => (
                      <Badge variant={row.severity === "critical" ? "destructive" : "warning"}>
                        {row.severity === "critical" ? (
                          <CircleAlert className="h-3 w-3" aria-hidden="true" />
                        ) : (
                          <TriangleAlert className="h-3 w-3" aria-hidden="true" />
                        )}
                        {titleCase(row.severity)}
                      </Badge>
                    ),
                  },
                  {
                    header: "Scope",
                    cell: (row) => row.location_name ?? sourceLabel(row.scope_key),
                  },
                  {
                    header: "Observed",
                    numeric: true,
                    cell: (row) => formatMetric(row.observed_value, row.unit),
                  },
                  {
                    header: "Threshold",
                    numeric: true,
                    cell: (row) => formatMetric(row.threshold, row.unit),
                  },
                  {
                    header: "Status",
                    cell: (row) =>
                      row.acknowledged ? (
                        <span className="text-xs text-slate-500">
                          Acknowledged {formatLondonTimestamp(row.acknowledged_at)}
                        </span>
                      ) : (
                        <Button
                          size="sm"
                          onClick={() => acknowledge(row.id)}
                          disabled={savingId !== null}
                          aria-label={`Acknowledge ${titleCase(row.rule_key)} for ${row.location_name ?? sourceLabel(row.scope_key)}`}
                        >
                          <Check className="h-4 w-4" aria-hidden="true" />
                          {savingId === row.id ? "Saving…" : "Acknowledge"}
                        </Button>
                      ),
                  },
                ]}
              />
            </Section>
          )
        }
      </ApiContent>
    </div>
  );
}
