import { MapPin, X } from "lucide-react";

import { GrowthBadge } from "@/components/GrowthBadge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  formatInteger,
  formatLongDate,
  formatMoney,
  formatPercent,
} from "@/lib/format";
import { cn } from "@/lib/utils";
import type { LocationComparison } from "@/types/api";

interface LocationComparisonTableProps {
  rows: LocationComparison[];
  currency: string;
  businessDate: string;
  selectedLocation: string;
  onSelectLocation: (slug: string) => void;
}

const NUMERIC_CELL = "whitespace-nowrap px-4 py-3.5 text-right tabular-nums";
const HEAD_CELL =
  "whitespace-nowrap px-4 py-3 text-xs font-semibold uppercase tracking-[0.06em] text-slate-500";

export function LocationComparisonTable({
  rows,
  currency,
  businessDate,
  selectedLocation,
  onSelectLocation,
}: LocationComparisonTableProps) {
  return (
    <Card>
      <CardHeader className="flex-row flex-wrap items-start justify-between gap-3 space-y-0">
        <div>
          <CardTitle>Location comparison</CardTitle>
          <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">
            Performance by location for {formatLongDate(businessDate)}.
          </p>
        </div>
        {selectedLocation ? (
          <Button
            variant="outline"
            size="sm"
            onClick={() => onSelectLocation("")}
          >
            <X className="h-3.5 w-3.5" aria-hidden="true" />
            Clear location filter
          </Button>
        ) : (
          <p className="pt-1 text-xs text-slate-500">
            Select a location to filter the overview
          </p>
        )}
      </CardHeader>
      <CardContent>
        {rows.length === 0 ? (
          <div className="rounded-lg border border-dashed border-slate-200 bg-slate-50/60 px-4 py-8 text-center text-sm text-slate-500">
            No locations are configured yet.
          </div>
        ) : (
          <div className="-mx-5 overflow-x-auto sm:-mx-6">
            <div className="inline-block min-w-full px-5 align-middle sm:px-6">
              <table className="w-full min-w-[760px] border-separate border-spacing-0 text-sm">
                <caption className="sr-only">
                  Performance by location for {formatLongDate(businessDate)}
                </caption>
                <thead>
                  <tr>
                    <th scope="col" className={cn(HEAD_CELL, "text-left")}>
                      Location
                    </th>
                    <th scope="col" className={cn(HEAD_CELL, "text-right")}>
                      Net revenue
                    </th>
                    <th scope="col" className={cn(HEAD_CELL, "text-right")}>
                      Guest covers
                    </th>
                    <th scope="col" className={cn(HEAD_CELL, "text-right")}>
                      Avg spend / guest
                    </th>
                    <th scope="col" className={cn(HEAD_CELL, "text-right")}>
                      No-show rate
                    </th>
                    <th scope="col" className={cn(HEAD_CELL, "text-right")}>
                      Growth vs prior week
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => {
                    const isSelected = selectedLocation === row.location;
                    return (
                      <tr
                        key={row.location}
                        className={cn(
                          "border-t border-slate-100 transition-colors",
                          isSelected ? "bg-teal-50/50" : "hover:bg-slate-50/70",
                        )}
                      >
                        <th scope="row" className="px-4 py-3.5 text-left font-normal">
                          <button
                            type="button"
                            onClick={() => onSelectLocation(row.location)}
                            aria-pressed={isSelected}
                            title={`Filter the overview by ${row.name}`}
                            className={cn(
                              "group inline-flex items-center gap-2.5 rounded-md text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500/40",
                              isSelected ? "text-teal-800" : "text-slate-900",
                            )}
                          >
                            <span
                              className={cn(
                                "flex h-8 w-8 shrink-0 items-center justify-center rounded-lg transition-colors",
                                isSelected
                                  ? "bg-teal-100 text-teal-700"
                                  : "bg-slate-100 text-slate-500 group-hover:bg-teal-50 group-hover:text-teal-700",
                              )}
                            >
                              <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
                            </span>
                            <span>
                              <span className="block font-semibold leading-tight">
                                {row.name}
                              </span>
                              <span className="mt-0.5 block text-xs font-normal text-slate-500">
                                Capacity {formatInteger(row.capacity)}
                              </span>
                            </span>
                          </button>
                        </th>
                        <td className={cn(NUMERIC_CELL, "font-semibold text-slate-900")}>
                          {row.net_revenue === null ? (
                            <span className="font-normal text-slate-400">N/A</span>
                          ) : (
                            formatMoney(row.net_revenue, currency, 0)
                          )}
                        </td>
                        <td className={cn(NUMERIC_CELL, "text-slate-700")}>
                          {row.guest_covers === null ? (
                            <span className="text-slate-400">N/A</span>
                          ) : (
                            formatInteger(row.guest_covers)
                          )}
                        </td>
                        <td className={cn(NUMERIC_CELL, "text-slate-700")}>
                          {row.avg_spend_per_guest === null ? (
                            <span className="text-slate-400">N/A</span>
                          ) : (
                            formatMoney(row.avg_spend_per_guest, currency, 2)
                          )}
                        </td>
                        <td className={cn(NUMERIC_CELL, "text-slate-700")}>
                          {row.no_show_rate === null ? (
                            <span className="text-slate-400">N/A</span>
                          ) : (
                            <>
                              <span
                                className={cn(
                                  "font-medium",
                                  row.no_show_rate > 5 ? "text-rose-700" : "text-slate-700",
                                )}
                              >
                                {formatPercent(row.no_show_rate)}
                              </span>
                              <span className="mt-0.5 block text-xs text-slate-400">
                                {formatInteger(row.no_shows)} of{" "}
                                {formatInteger(row.eligible_reservations)} eligible
                              </span>
                            </>
                          )}
                        </td>
                        <td className={cn(NUMERIC_CELL, "text-right")}>
                          <div className="flex justify-end">
                            <GrowthBadge
                              value={row.revenue_growth_pct}
                              showComparisonLabel={false}
                              nullLabel="N/A"
                            />
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}
        <p className="mt-4 text-xs leading-relaxed text-slate-500">
          No-show rate is no-shows divided by eligible reservations (seated or
          no-show). Revenue growth compares with the same weekday last week.
        </p>
      </CardContent>
    </Card>
  );
}
