import { MousePointerClick, PoundSterling, Target, TrendingUp } from "lucide-react";

import { apiUrl } from "@/api/client";
import { ApiContent } from "@/components/ApiContent";
import { DataTable } from "@/components/DataTable";
import { EmptyState } from "@/components/EmptyState";
import { KpiCard } from "@/components/KpiCard";
import { PageHeader } from "@/components/PageHeader";
import { Section } from "@/components/Section";
import { SeriesChart } from "@/components/SeriesChart";
import { Badge } from "@/components/ui/badge";
import { useApi } from "@/hooks/useApi";
import { useFilters } from "@/hooks/useFilters";
import {
  formatCompactMoney,
  formatInteger,
  formatMetric,
  formatMoney,
  formatShortDate,
  parseMoney,
  sourceLabel,
  titleCase,
} from "@/lib/format";
import type { MarketingResponse } from "@/types/api";

const ROAS_THRESHOLD = 2;

function Roas({ value }: { value: string | null }) {
  const numeric = parseMoney(value);
  return numeric !== null && numeric < ROAS_THRESHOLD ? (
    <Badge variant="warning">{formatMetric(value, "x")} · below 2.0x</Badge>
  ) : (
    formatMetric(value, "x")
  );
}

export function MarketingPage() {
  const { date, location } = useFilters();
  const result = useApi<MarketingResponse>(
    apiUrl("/api/v1/marketing", { business_date: date, location }),
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Marketing"
        description="Attributed revenue is reported by the ad platforms and is never added to till revenue."
        businessDate={result.data?.business_date}
        location={result.data?.location}
      />
      <ApiContent result={result}>
        {({ has_data, summary, campaigns, daily_trend, currency }) => (
          <>
            {has_data ? (
              <section
                aria-label="Marketing figures"
                className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4"
              >
                <KpiCard
                  label="Ad spend"
                  value={formatMoney(summary.spend, currency, 2)}
                  icon={PoundSterling}
                  hint={`${formatMoney(summary.cpc, currency, 2)} per click`}
                />
                <KpiCard
                  label="Attributed revenue"
                  value={formatMoney(summary.attributed_revenue, currency, 2)}
                  icon={TrendingUp}
                  hint="Revenue the ad platforms credit to campaigns."
                />
                <KpiCard
                  label="ROAS"
                  value={formatMetric(summary.roas, "x")}
                  icon={Target}
                  hint="Attributed revenue divided by ad spend."
                >
                  {parseMoney(summary.roas) !== null &&
                  Number(summary.roas) < ROAS_THRESHOLD ? (
                    <Badge variant="warning">Below 2.0x threshold</Badge>
                  ) : null}
                </KpiCard>
                <KpiCard
                  label="Clicks"
                  value={formatInteger(summary.clicks)}
                  icon={MousePointerClick}
                  hint={`From ${formatInteger(summary.impressions)} impressions`}
                />
              </section>
            ) : (
              <EmptyState title="No campaign data for this selection">
                Spend and ROAS are N/A until ad data is synced for this date.
              </EmptyState>
            )}

            <Section
              title="Spend and attributed revenue"
              description="Last 14 days. A gap means an ad platform was not synced that day."
            >
              <SeriesChart
                kind="line"
                series={["Attributed revenue", "Ad spend"]}
                rows={daily_trend.map((row) => ({
                  label: formatShortDate(row.business_date),
                  values: [parseMoney(row.attributed_revenue), parseMoney(row.spend)],
                }))}
                description="Line chart of ad spend and attributed revenue over 14 days"
                formatValue={(value) => formatMoney(value, currency, 2)}
                formatAxis={(value) => formatCompactMoney(value, currency)}
              />
            </Section>

            {has_data ? (
              <Section title="Campaign performance">
                <DataTable
                  caption="Campaign performance"
                  rows={campaigns}
                  rowKey={(row) => `${row.provider}-${row.campaign_id}`}
                  columns={[
                    { header: "Campaign", cell: (row) => row.campaign_name },
                    { header: "Platform", cell: (row) => sourceLabel(row.provider) },
                    { header: "Location", cell: (row) => titleCase(row.location) },
                    { header: "Impressions", numeric: true, cell: (row) => formatInteger(row.impressions) },
                    { header: "Clicks", numeric: true, cell: (row) => formatInteger(row.clicks) },
                    { header: "Spend", numeric: true, cell: (row) => formatMoney(row.spend, currency, 2) },
                    { header: "Attributed", numeric: true, cell: (row) => formatMoney(row.attributed_revenue, currency, 2) },
                    { header: "ROAS", numeric: true, cell: (row) => <Roas value={row.roas} /> },
                  ]}
                />
              </Section>
            ) : null}
          </>
        )}
      </ApiContent>
    </div>
  );
}
