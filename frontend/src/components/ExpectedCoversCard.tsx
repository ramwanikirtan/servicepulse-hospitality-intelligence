import { CalendarCheck2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatInteger, formatLongDate, formatShortDate, titleCase } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { ExpectedCovers } from "@/types/api";

interface ExpectedCoversCardProps {
  expected: ExpectedCovers;
  capacity: number | null;
  capacityLabel: string;
  isLocationFiltered: boolean;
}

function serviceEntries(byService: Record<string, number>) {
  const preferred = ["lunch", "dinner"];
  const ordered = preferred
    .filter((service) => service in byService)
    .map((service) => [service, byService[service]] as const);
  const extras = Object.entries(byService).filter(
    ([service]) => !preferred.includes(service),
  );
  return [...ordered, ...extras];
}

export function ExpectedCoversCard({
  expected,
  capacity,
  capacityLabel,
  isLocationFiltered,
}: ExpectedCoversCardProps) {
  const entries = serviceEntries(expected.by_service);
  const hasCapacity = capacity !== null && capacity > 0;

  return (
    <Card className="flex flex-col">
      <CardHeader className="flex-row items-start justify-between space-y-0">
        <div>
          <CardTitle>Expected covers today</CardTitle>
          <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">
            Booked party sizes for {formatLongDate(expected.business_date)}.
          </p>
        </div>
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-teal-50 text-teal-700">
          <CalendarCheck2 className="h-4 w-4" aria-hidden="true" />
        </div>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col">
        <div className="flex items-end justify-between gap-2">
          <div className="flex items-baseline gap-2">
            <span className="text-3xl font-semibold tracking-tight text-slate-900 tabular-nums">
              {formatInteger(expected.total)}
            </span>
            <span className="text-sm text-slate-500">guests expected</span>
          </div>
          <Badge variant="info">Today · {formatShortDate(expected.business_date)}</Badge>
        </div>

        <div className="mt-5 space-y-4">
          {entries.length === 0 ? (
            <p className="rounded-lg border border-dashed border-slate-200 bg-slate-50/60 px-3 py-4 text-sm text-slate-500">
              No covers expected for today's services yet.
            </p>
          ) : (
            entries.map(([service, covers]) => {
              const ratio = hasCapacity ? covers / capacity : 0;
              const overBy = hasCapacity ? covers - capacity : 0;
              const over = overBy > 0;
              const near = !over && ratio >= 0.85;
              const barWidth = hasCapacity
                ? Math.min(100, Math.round(ratio * 100))
                : 0;

              return (
                <div key={service}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium text-slate-700">
                      {titleCase(service)}
                    </span>
                    <span className="text-sm tabular-nums text-slate-500">
                      <span className="font-semibold text-slate-900">
                        {formatInteger(covers)}
                      </span>
                      {hasCapacity ? ` / ${formatInteger(capacity)} seats` : " covers"}
                    </span>
                  </div>
                  {hasCapacity ? (
                    <>
                      <div
                        className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-slate-100"
                        role="progressbar"
                        aria-label={`${titleCase(service)} expected covers`}
                        aria-valuemin={0}
                        aria-valuemax={capacity}
                        aria-valuenow={Math.min(covers, capacity)}
                      >
                        <div
                          className={cn(
                            "h-full rounded-full transition-all",
                            over
                              ? "bg-rose-500"
                              : near
                                ? "bg-amber-500"
                                : "bg-teal-500",
                          )}
                          style={{ width: `${barWidth}%` }}
                        />
                      </div>
                      {over ? (
                        <p className="mt-1.5 text-xs font-medium text-rose-700">
                          Over capacity by {formatInteger(overBy)} covers
                        </p>
                      ) : near ? (
                        <p className="mt-1.5 text-xs font-medium text-amber-700">
                          Close to capacity ({barWidth}% booked)
                        </p>
                      ) : null}
                    </>
                  ) : null}
                </div>
              );
            })
          )}
        </div>

        <div className="mt-auto pt-5">
          <p className="text-xs leading-relaxed text-slate-500">
            {hasCapacity ? (
              isLocationFiltered ? (
                <>
                  Compared with {capacityLabel}'s capacity of{" "}
                  {formatInteger(capacity)} per service.
                </>
              ) : (
                <>
                  Combined capacity across visible locations is{" "}
                  {formatInteger(capacity)} per service. Select a location for a
                  precise capacity check.
                </>
              )
            ) : null}{" "}
            Cancelled reservations are excluded.
          </p>
        </div>
      </CardContent>
    </Card>
  );
}
