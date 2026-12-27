import {
  CheckCircle2,
  CircleAlert,
  Clock3,
  Info,
  PoundSterling,
  Receipt,
  UserX,
  Users,
} from "lucide-react";

import { apiUrl } from "@/api/client";
import { ApiContent } from "@/components/ApiContent";
import { ExpectedCoversCard } from "@/components/ExpectedCoversCard";
import { GrowthBadge } from "@/components/GrowthBadge";
import { KpiCard } from "@/components/KpiCard";
import { LocationComparisonTable } from "@/components/LocationComparisonTable";
import { PageHeader } from "@/components/PageHeader";
import { RevenueTrendChart } from "@/components/RevenueTrendChart";
import { StatusBadge } from "@/components/StatusBadge";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { useApi } from "@/hooks/useApi";
import { useFilters } from "@/hooks/useFilters";
import {
  formatInteger,
  formatLondonTimestamp,
  formatLongDate,
  formatMoney,
  formatPercent,
  formatShortDate,
  previousDay,
  sourceLabel,
  titleCase,
} from "@/lib/format";
import type { OverviewResponse } from "@/types/api";

export function OverviewPage() {
  const { date, location } = useFilters();
  const result = useApi<OverviewResponse>(
    apiUrl("/api/v1/overview", { business_date: date, location }),
  );
  return (
    <div className="space-y-6">
      <PageHeader
        title="Overview"
        description="Sales, reservations and expected demand at a glance."
        businessDate={result.data?.business_date}
        location={result.data?.location}
      />
      <ApiContent result={result}>
        {(data) => <OverviewContent data={data} />}
      </ApiContent>
    </div>
  );
}

function OverviewContent({ data }: { data: OverviewResponse }) {
  const { setDate, setLocation } = useFilters();
  const currency = data.currency;
  const metrics = data.metrics;
  const effectiveDate = data.business_date;
  const latestSalesDate = previousDay(data.demo_date);
  const isDemoDate = data.business_date === data.demo_date;
  const isMissingSales = metrics.net_revenue === null;

  const selectedName = data.location
    ? (data.location_comparison.find((row) => row.location === data.location)
        ?.name ?? titleCase(data.location))
    : null;

  const capacity =
    data.location_comparison.length > 0
      ? data.location_comparison.reduce((sum, row) => sum + row.capacity, 0)
      : null;
  const capacityLabel = selectedName ?? "Group";

  const missingSalesCopy = isDemoDate
    ? "Sales appear after today's service closes in the demo dataset."
    : data.has_data
      ? "No completed sales recorded for this selection."
      : "No sales data for this selection.";

  return (
    <>
      {isDemoDate && isMissingSales ? (
        <Alert variant="info">
          <Info className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <div>
            <AlertTitle>Today's sales are still in progress</AlertTitle>
            <AlertDescription>
              In the demo dataset, sales are finalised after the business day
              closes, so sales metrics show N/A for{" "}
              {formatLongDate(data.demo_date)}. Today's expected covers are still
              available below.
            </AlertDescription>
          </div>
        </Alert>
      ) : null}

      {!data.has_data ? (
        <Alert variant="info">
          <Info className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <div className="flex-1">
            <AlertTitle>No data for this selection</AlertTitle>
            <AlertDescription>
              There are no sales, reservations or marketing records for{" "}
              {formatLongDate(data.business_date)}{" "}
              {selectedName ? `at ${selectedName}` : "across any location"}.
            </AlertDescription>
          </div>
          {effectiveDate !== latestSalesDate ? (
            <Button
              variant="outline"
              size="sm"
              onClick={() => setDate(latestSalesDate)}
            >
              Go to latest sales day
            </Button>
          ) : null}
        </Alert>
      ) : null}

      <section
        aria-label="Key performance indicators"
        className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4"
      >
        <KpiCard
          label="Net revenue"
          value={formatMoney(metrics.net_revenue, currency, 0)}
          icon={PoundSterling}
          hint={
            isMissingSales ? missingSalesCopy : "Net of discounts and refunds."
          }
        >
          {isMissingSales ? null : (
            <>
              <GrowthBadge value={metrics.revenue_growth_pct} />
              <p className="mt-2.5 text-xs leading-relaxed text-slate-500">
                Gross {formatMoney(metrics.gross_sales, currency, 0)} · Discounts{" "}
                {formatMoney(metrics.discounts, currency, 0)} · Refunds{" "}
                {formatMoney(metrics.refunds, currency, 0)}
              </p>
            </>
          )}
        </KpiCard>

        <KpiCard
          label="Guest covers"
          value={formatInteger(metrics.guest_covers)}
          icon={Users}
          hint={
            isMissingSales
              ? missingSalesCopy
              : `${formatInteger(metrics.completed_orders)} completed orders · Avg order ${formatMoney(metrics.avg_order_value, currency, 2)}`
          }
        />

        <KpiCard
          label="Avg spend per guest"
          value={formatMoney(metrics.avg_spend_per_guest, currency, 2)}
          icon={Receipt}
          hint={
            metrics.avg_spend_per_guest === null
              ? "Appears once guest covers are recorded."
              : "Net revenue divided by guest covers."
          }
        />

        <KpiCard
          label="No-show rate"
          value={formatPercent(metrics.no_show_rate)}
          icon={UserX}
          hint={
            metrics.no_show_rate === null
              ? "No eligible reservations on this date."
              : `${formatInteger(metrics.no_shows)} no-shows from ${formatInteger(metrics.eligible_reservations)} eligible bookings.`
          }
        >
          {metrics.no_show_rate !== null ? (
            <div className="flex flex-wrap gap-2">
              {metrics.no_show_rate > 5 ? (
                <Badge variant="warning">Above 5% target</Badge>
              ) : (
                <Badge variant="success">Within 5% target</Badge>
              )}
            </div>
          ) : null}
        </KpiCard>
      </section>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <RevenueTrendChart
            points={data.revenue_trend}
            currency={currency}
          />
        </div>
        <ExpectedCoversCard
          expected={data.expected_covers_today}
          capacity={capacity}
          capacityLabel={capacityLabel}
          isLocationFiltered={Boolean(data.location)}
        />
      </div>

      <LocationComparisonTable
        rows={data.location_comparison}
        currency={currency}
        businessDate={data.business_date}
        selectedLocation={data.location ?? ""}
        onSelectLocation={(slug) => setLocation(slug || undefined)}
      />

      <Card>
        <CardContent className="flex flex-col gap-4 p-4 sm:p-5 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.08em] text-slate-500">
              Required sources · {formatShortDate(data.business_date)}
            </p>
            <div className="mt-2 flex flex-wrap gap-2">
              {data.freshness.required_sources.map((source) => {
                const synced = data.freshness.successful_sources.includes(source);
                return (
                  <Badge
                    key={source}
                    variant={synced ? "success" : "destructive"}
                  >
                    {synced ? (
                      <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                    ) : (
                      <CircleAlert className="h-3 w-3" aria-hidden="true" />
                    )}
                    {sourceLabel(source)} {synced ? "synced" : "missing"}
                  </Badge>
                );
              })}
            </div>
          </div>
          <div className="flex flex-col gap-1.5 text-xs text-slate-500 lg:items-end">
            <div className="flex items-center gap-2">
              <span>Daily report</span>
              <StatusBadge status={data.report_status} />
            </div>
            <p className="inline-flex items-center gap-1.5">
              <Clock3 className="h-3.5 w-3.5" aria-hidden="true" />
              Last successful sync:{" "}
              <span className="font-medium text-slate-700">
                {formatLondonTimestamp(data.latest_successful_sync)}
              </span>
            </p>
          </div>
        </CardContent>
      </Card>
    </>
  );
}
