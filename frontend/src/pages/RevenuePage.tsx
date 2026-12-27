import { PoundSterling, Receipt, Tag, Undo2 } from "lucide-react";

import { apiUrl } from "@/api/client";
import { ApiContent } from "@/components/ApiContent";
import { DataTable } from "@/components/DataTable";
import { EmptyState } from "@/components/EmptyState";
import { KpiCard } from "@/components/KpiCard";
import { PageHeader } from "@/components/PageHeader";
import { RevenueTrendChart } from "@/components/RevenueTrendChart";
import { Section } from "@/components/Section";
import { SERIES_COLORS, SeriesChart } from "@/components/SeriesChart";
import { useApi } from "@/hooks/useApi";
import { useFilters } from "@/hooks/useFilters";
import {
  formatCompactMoney,
  formatInteger,
  formatMoney,
  formatPercent,
  parseMoney,
  sharePct,
  titleCase,
} from "@/lib/format";
import type { RevenueResponse, RevenueSummary } from "@/types/api";

function FoodBeverageSplit({ summary }: { summary: RevenueSummary }) {
  const gross = parseMoney(summary.gross_sales);
  const parts = [
    { name: "Food", value: summary.food_sales, color: SERIES_COLORS[0] },
    { name: "Beverage", value: summary.beverage_sales, color: SERIES_COLORS[1] },
  ];
  if (parts.some((part) => part.value === null)) {
    return (
      <p className="text-sm text-slate-500">
        N/A. Some orders on this date were synced before the split was recorded.
        Re-sync the date to fill it in.
      </p>
    );
  }
  return (
    <>
      <div className="flex h-4 gap-0.5" aria-hidden="true">
        {parts.map((part) => (
          <div
            key={part.name}
            className="rounded"
            style={{
              width: `${sharePct(parseMoney(part.value), gross) ?? 0}%`,
              backgroundColor: part.color,
            }}
          />
        ))}
      </div>
      <dl className="mt-4 space-y-2 text-sm">
        {parts.map((part) => (
          <div key={part.name} className="flex items-center justify-between gap-3">
            <dt className="flex items-center gap-2 text-slate-600">
              <span
                className="h-2.5 w-2.5 rounded-sm"
                style={{ backgroundColor: part.color }}
                aria-hidden="true"
              />
              {part.name}
            </dt>
            <dd className="font-medium tabular-nums text-slate-900">
              {formatMoney(part.value, "GBP", 2)}{" "}
              <span className="font-normal text-slate-500">
                ({formatPercent(sharePct(parseMoney(part.value), gross))})
              </span>
            </dd>
          </div>
        ))}
      </dl>
      <p className="mt-4 text-xs text-slate-500">
        Share of gross sales, before discounts and refunds.
      </p>
    </>
  );
}

function hourLabel(hour: number): string {
  return `${String(hour).padStart(2, "0")}:00`;
}

export function RevenuePage() {
  const { date, location } = useFilters();
  const result = useApi<RevenueResponse>(
    apiUrl("/api/v1/revenue", { business_date: date, location }),
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Revenue"
        description="Net revenue is gross sales less discounts and refunds, excluding tax and tips."
        businessDate={result.data?.business_date}
        location={result.data?.location}
      />
      <ApiContent result={result}>
        {(data) => {
          const { summary, currency } = data;
          const money = (value: string | null) => formatMoney(value, currency, 2);
          const active = data.hourly.filter((row) => row.orders > 0).map((row) => row.hour);
          const hours = data.hourly.filter(
            (row) => row.hour >= Math.min(...active) && row.hour <= Math.max(...active),
          );
          return (
            <>
              {data.has_data ? (
                <>
                  <section
                    aria-label="Revenue figures"
                    className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4"
                  >
                    <KpiCard
                      label="Net revenue"
                      value={money(summary.net_revenue)}
                      icon={PoundSterling}
                      hint={`${formatInteger(summary.completed_orders)} orders · average ${money(summary.avg_order_value)}`}
                    />
                    <KpiCard
                      label="Gross sales"
                      value={money(summary.gross_sales)}
                      icon={Receipt}
                      hint={`${formatInteger(summary.covers)} covers · ${money(summary.avg_spend_per_guest)} net per guest`}
                    />
                    <KpiCard
                      label="Discounts"
                      value={money(summary.discounts)}
                      icon={Tag}
                      hint={`${formatPercent(sharePct(parseMoney(summary.discounts), parseMoney(summary.gross_sales)))} of gross sales`}
                    />
                    <KpiCard
                      label="Refunds"
                      value={money(summary.refunds)}
                      icon={Undo2}
                      hint={`${formatPercent(sharePct(parseMoney(summary.refunds), parseMoney(summary.gross_sales)))} of gross sales`}
                    />
                  </section>

                  <div className="grid gap-4 lg:grid-cols-3">
                    <Section
                      className="lg:col-span-2"
                      title="Hourly net revenue"
                      description="By the London hour each order was placed."
                    >
                      <SeriesChart
                        kind="bar"
                        series={["Net revenue"]}
                        rows={hours.map((row) => ({
                          label: hourLabel(row.hour),
                          values: [parseMoney(row.net_revenue)],
                        }))}
                        description="Column chart of net revenue by hour"
                        formatValue={(value) => formatMoney(value, currency, 2)}
                        formatAxis={(value) => formatCompactMoney(value, currency)}
                      />
                    </Section>
                    <Section title="Food vs beverage">
                      <FoodBeverageSplit summary={summary} />
                    </Section>
                  </div>
                </>
              ) : (
                <EmptyState title="No sales for this selection">
                  Revenue figures are N/A until Toast orders are synced for this date.
                </EmptyState>
              )}

              <RevenueTrendChart points={data.daily_trend} currency={currency} />

              {data.has_data ? (
                <>
                  <Section title="Location breakdown">
                    <DataTable
                      caption="Revenue by location"
                      rows={data.location_breakdown}
                      rowKey={(row) => row.location}
                      columns={[
                        { header: "Location", cell: (row) => row.name },
                        { header: "Gross", numeric: true, cell: (row) => money(row.gross_sales) },
                        { header: "Food", numeric: true, cell: (row) => money(row.food_sales) },
                        { header: "Beverage", numeric: true, cell: (row) => money(row.beverage_sales) },
                        { header: "Discounts", numeric: true, cell: (row) => money(row.discounts) },
                        { header: "Refunds", numeric: true, cell: (row) => money(row.refunds) },
                        { header: "Net revenue", numeric: true, cell: (row) => money(row.net_revenue) },
                      ]}
                    />
                  </Section>
                  <Section title="Lunch and dinner">
                    <DataTable
                      caption="Revenue by service"
                      rows={data.service_split}
                      rowKey={(row) => row.service}
                      columns={[
                        { header: "Service", cell: (row) => titleCase(row.service) },
                        { header: "Orders", numeric: true, cell: (row) => formatInteger(row.orders) },
                        { header: "Covers", numeric: true, cell: (row) => formatInteger(row.covers) },
                        { header: "Food", numeric: true, cell: (row) => money(row.food_sales) },
                        { header: "Beverage", numeric: true, cell: (row) => money(row.beverage_sales) },
                        { header: "Net revenue", numeric: true, cell: (row) => money(row.net_revenue) },
                        { header: "Net per guest", numeric: true, cell: (row) => money(row.avg_spend_per_guest) },
                      ]}
                    />
                  </Section>
                </>
              ) : null}
            </>
          );
        }}
      </ApiContent>
    </div>
  );
}
