import { CalendarCheck2, CalendarX2, Users, UserX } from "lucide-react";

import { apiUrl } from "@/api/client";
import { ApiContent } from "@/components/ApiContent";
import { DataTable, type Column } from "@/components/DataTable";
import { EmptyState } from "@/components/EmptyState";
import { KpiCard } from "@/components/KpiCard";
import { PageHeader } from "@/components/PageHeader";
import { Section } from "@/components/Section";
import { SeriesChart } from "@/components/SeriesChart";
import { Badge } from "@/components/ui/badge";
import { useApi } from "@/hooks/useApi";
import { useFilters } from "@/hooks/useFilters";
import { formatInteger, formatPercent, sharePct, titleCase } from "@/lib/format";
import type { ReservationGroup, ReservationResponse } from "@/types/api";

function groupColumns<T extends ReservationGroup>(
  header: string,
  name: (row: T) => string,
  total: number,
): Column<T>[] {
  return [
    { header, cell: (row) => titleCase(name(row)) },
    { header: "Bookings", numeric: true, cell: (row) => formatInteger(row.reservations) },
    {
      header: "Share",
      numeric: true,
      cell: (row) => formatPercent(sharePct(row.reservations, total)),
    },
    { header: "Covers", numeric: true, cell: (row) => formatInteger(row.covers) },
    { header: "No-shows", numeric: true, cell: (row) => formatInteger(row.no_shows) },
  ];
}

export function ReservationsPage() {
  const { date, location } = useFilters();
  const result = useApi<ReservationResponse>(
    apiUrl("/api/v1/reservations", { business_date: date, location }),
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Reservations"
        description="Booked covers are kept separate from the covers recorded at the till."
        businessDate={result.data?.business_date}
        location={result.data?.location}
      />
      <ApiContent result={result}>
        {({ has_data, summary, time_slots, statuses, sources, services }) =>
          has_data ? (
            <>
              <section
                aria-label="Reservation figures"
                className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4"
              >
                <KpiCard
                  label="Expected covers"
                  value={formatInteger(summary.expected_covers)}
                  icon={Users}
                  hint="Booked party sizes, excluding cancellations."
                />
                <KpiCard
                  label="Reservations"
                  value={formatInteger(summary.total_reservations)}
                  icon={CalendarCheck2}
                  hint={services
                    .map((row) => `${titleCase(row.service)} ${formatInteger(row.reservations)}`)
                    .join(" · ")}
                />
                <KpiCard
                  label="No-show rate"
                  value={formatPercent(summary.no_show_rate)}
                  icon={UserX}
                  hint={
                    summary.no_show_rate === null
                      ? "N/A until bookings are seated or missed."
                      : `${formatInteger(summary.no_shows)} of ${formatInteger(summary.eligible_reservations)} seated or no-show bookings.`
                  }
                >
                  {summary.no_show_rate !== null && summary.no_show_rate > 5 ? (
                    <Badge variant="warning">Above 5% threshold</Badge>
                  ) : null}
                </KpiCard>
                <KpiCard
                  label="Cancellation rate"
                  value={formatPercent(summary.cancellation_rate)}
                  icon={CalendarX2}
                  hint={`${formatInteger(summary.cancelled)} of ${formatInteger(summary.total_reservations)} bookings cancelled.`}
                />
              </section>

              <Section
                title="Covers by time slot"
                description="London time, including cancelled bookings."
              >
                <SeriesChart
                  kind="bar"
                  series={["Covers"]}
                  rows={time_slots.map((row) => ({
                    label: row.time_slot,
                    values: [row.covers],
                  }))}
                  description="Column chart of booked covers by time slot"
                  formatValue={formatInteger}
                  formatAxis={formatInteger}
                />
              </Section>

              <div className="grid gap-4 lg:grid-cols-2">
                <Section title="Status breakdown">
                  <DataTable
                    caption="Reservations by status"
                    rows={statuses}
                    rowKey={(row) => row.status}
                    columns={groupColumns<(typeof statuses)[number]>("Status", (row) => row.status, summary.total_reservations)}
                  />
                </Section>
                <Section title="Source comparison">
                  <DataTable
                    caption="Reservations by booking source"
                    rows={sources}
                    rowKey={(row) => row.source}
                    columns={groupColumns<(typeof sources)[number]>("Source", (row) => row.source, summary.total_reservations)}
                  />
                </Section>
              </div>
            </>
          ) : (
            <EmptyState title="No reservations for this selection">
              Try another date or location, or sync this date from Integrations.
            </EmptyState>
          )
        }
      </ApiContent>
    </div>
  );
}
