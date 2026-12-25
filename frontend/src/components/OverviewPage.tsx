import { useState } from "react";
import {
  CalendarDays,
  CheckCircle2,
  ChevronDown,
  CircleAlert,
  Clock3,
  Info,
  MapPin,
  PoundSterling,
  Receipt,
  RefreshCw,
  TriangleAlert,
  UserX,
  Users,
} from "lucide-react";

import { ErrorPanel } from "@/components/ErrorPanel";
import { ExpectedCoversCard } from "@/components/ExpectedCoversCard";
import { GrowthBadge } from "@/components/GrowthBadge";
import { KpiCard } from "@/components/KpiCard";
import { LocationComparisonTable } from "@/components/LocationComparisonTable";
import { OverviewSkeleton } from "@/components/OverviewSkeleton";
import { RevenueTrendChart } from "@/components/RevenueTrendChart";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { useLocations } from "@/hooks/useLocations";
import { useOverview } from "@/hooks/useOverview";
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
import { cn } from "@/lib/utils";

const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500/40";

function PageHeading() {
  return (
    <div>
      <h1 className="text-2xl font-semibold tracking-tight text-slate-900 sm:text-3xl">
        Overview
      </h1>
      <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-slate-500">
        Sales, reservations and marketing performance at a glance.
      </p>
    </div>
  );
}

export function OverviewPage() {
  const [businessDate, setBusinessDate] = useState<string | null>(null);
  const [location, setLocation] = useState("");
  const { data, error, isLoading, isRefreshing, refresh } = useOverview(
    businessDate,
    location,
  );
  const locations = useLocations();

  if (isLoading && !data) {
    return (
      <div id="overview" className="space-y-6">
        <PageHeading />
        <OverviewSkeleton />
      </div>
    );
  }

  if (!data) {
    return (
      <div id="overview" className="space-y-6">
        <PageHeading />
        <ErrorPanel
          message={error ?? "Something went wrong while loading the overview."}
          onRetry={refresh}
          isRetrying={isRefreshing}
        />
      </div>
    );
  }

  const currency = data.currency;
  const metrics = data.metrics;
  const effectiveDate = businessDate ?? data.business_date;
  const latestSalesDate = previousDay(data.demo_date);
  const isDemoDate = data.business_date === data.demo_date;
  const isMissingSales = metrics.net_revenue === null;

  const selectedName = data.location
    ? (data.location_comparison.find((row) => row.location === data.location)
        ?.name ?? titleCase(data.location))
    : null;

  const fallbackLocations = data.location_comparison.map((row) => ({
    slug: row.location,
    name: row.name,
    capacity: row.capacity,
    timezone: "",
  }));
  const locationOptions = locations.length > 0 ? locations : fallbackLocations;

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

  const reportVariant =
    data.report_status === "complete"
      ? "success"
      : data.report_status === "incomplete"
        ? "warning"
        : "secondary";
  const reportLabel =
    data.report_status === "complete"
      ? "Complete"
      : data.report_status === "incomplete"
        ? "Incomplete"
        : "Not generated";

  return (
    <div
      id="overview"
      className={cn(
        "space-y-6 transition-opacity",
        isRefreshing && "opacity-80",
      )}
      aria-busy={isRefreshing}
    >
      <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900 sm:text-3xl">
              Overview
            </h1>
            <Badge variant="outline">{formatLongDate(data.business_date)}</Badge>
            {selectedName ? <Badge variant="info">{selectedName}</Badge> : null}
          </div>
          <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-slate-500">
            {selectedName
              ? `Sales, reservations and marketing for ${selectedName}.`
              : "Group sales, reservations and marketing in one place."}
          </p>
        </div>
        <div className="flex items-center gap-1.5 text-xs text-slate-500 lg:pb-1">
          <CalendarDays className="h-3.5 w-3.5" aria-hidden="true" />
          <span>
            Demo date:{" "}
            <span className="font-medium text-slate-700">
              {formatLongDate(data.demo_date)}
            </span>
          </span>
        </div>
      </div>

      <Card>
        <CardContent className="flex flex-col gap-4 p-4 sm:p-5 xl:flex-row xl:items-end xl:justify-between">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="flex flex-col gap-1.5">
              <label
                htmlFor="business-date"
                className="text-xs font-semibold uppercase tracking-[0.08em] text-slate-500"
              >
                Business date
              </label>
              <input
                id="business-date"
                type="date"
                value={effectiveDate}
                max={data.demo_date}
                onChange={(event) => {
                  setBusinessDate(event.target.value || null);
                }}
                className={cn(
                  "h-10 w-full rounded-md border border-slate-200 bg-white px-3 text-sm font-medium text-slate-900 shadow-sm transition focus:border-teal-500 focus:ring-2 focus:ring-teal-500/20 sm:w-44",
                  FOCUS_RING,
                )}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <label
                htmlFor="location-filter"
                className="text-xs font-semibold uppercase tracking-[0.08em] text-slate-500"
              >
                Location
              </label>
              <div className="relative">
                <MapPin
                  className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                  aria-hidden="true"
                />
                <select
                  id="location-filter"
                  value={location}
                  onChange={(event) => setLocation(event.target.value)}
                  className={cn(
                    "h-10 w-full appearance-none rounded-md border border-slate-200 bg-white pl-9 pr-9 text-sm font-medium text-slate-900 shadow-sm transition focus:border-teal-500 focus:ring-2 focus:ring-teal-500/20 sm:w-56",
                    FOCUS_RING,
                  )}
                >
                  <option value="">All locations</option>
                  {locationOptions.map((option) => (
                    <option key={option.slug} value={option.slug}>
                      {option.name}
                    </option>
                  ))}
                </select>
                <ChevronDown
                  className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                  aria-hidden="true"
                />
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {effectiveDate !== latestSalesDate ? (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setBusinessDate(latestSalesDate)}
              >
                Latest sales day
              </Button>
            ) : null}
            <Button
              variant="outline"
              size="sm"
              onClick={refresh}
              disabled={isRefreshing}
            >
              <RefreshCw
                className={cn("h-4 w-4", isRefreshing && "animate-spin")}
                aria-hidden="true"
              />
              {isRefreshing ? "Refreshing…" : "Refresh"}
            </Button>
          </div>
        </CardContent>
      </Card>

      {error ? (
        <Alert variant="destructive">
          <TriangleAlert
            className="mt-0.5 h-4 w-4 shrink-0"
            aria-hidden="true"
          />
          <div className="flex-1">
            <AlertTitle>Couldn't refresh the overview</AlertTitle>
            <AlertDescription>
              Showing the last successfully loaded data. {error}
            </AlertDescription>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={refresh}
            disabled={isRefreshing}
          >
            Retry
          </Button>
        </Alert>
      ) : null}

      {data.freshness.is_stale ? (
        <Alert variant="warning">
          <TriangleAlert
            className="mt-0.5 h-4 w-4 shrink-0"
            aria-hidden="true"
          />
          <div className="flex-1">
            <AlertTitle>
              Some sources are missing for {formatLongDate(data.business_date)}
            </AlertTitle>
            <AlertDescription>
              <p>
                Figures for this date may be incomplete until the next
                successful pipeline run.
              </p>
              <ul className="mt-1.5 list-disc space-y-0.5 pl-4">
                {data.warnings.map((warning) => (
                  <li key={warning}>{warning}</li>
                ))}
              </ul>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {data.freshness.missing_sources.map((source) => (
                  <Badge key={source} variant="warning">
                    {sourceLabel(source)} missing
                  </Badge>
                ))}
              </div>
            </AlertDescription>
          </div>
        </Alert>
      ) : null}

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
              onClick={() => setBusinessDate(latestSalesDate)}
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
          iconClassName="bg-teal-50 text-teal-700"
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
          iconClassName="bg-sky-50 text-sky-700"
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
          iconClassName="bg-indigo-50 text-indigo-700"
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
          iconClassName="bg-amber-50 text-amber-700"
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
        selectedLocation={location}
        onSelectLocation={setLocation}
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
              <Badge variant={reportVariant}>{reportLabel}</Badge>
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
    </div>
  );
}
