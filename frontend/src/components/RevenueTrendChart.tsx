import { BarChart3 } from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  formatCompactMoney,
  formatInteger,
  formatMoney,
  formatShortDate,
  formatTooltipDate,
  parseMoney,
} from "@/lib/format";
import type { TrendPoint } from "@/types/api";

interface ChartPoint {
  date: string;
  label: string;
  netRevenue: number | null;
  covers: number | null;
}

interface RevenueTooltipProps {
  active?: boolean;
  payload?: ReadonlyArray<{ payload?: ChartPoint }>;
  currency: string;
}

function RevenueTooltip({ active, payload, currency }: RevenueTooltipProps) {
  if (!active || !payload || payload.length === 0) {
    return null;
  }
  const point = payload[0]?.payload;
  if (!point) {
    return null;
  }
  return (
    <div className="min-w-[180px] rounded-lg border border-slate-200 bg-white p-3 text-xs shadow-lg">
      <p className="font-semibold text-slate-900">
        {formatTooltipDate(point.date)}
      </p>
      <div className="mt-2 flex items-center justify-between gap-4">
        <span className="text-slate-500">Net revenue</span>
        <span className="font-semibold tabular-nums text-slate-900">
          {formatMoney(point.netRevenue, currency, 2)}
        </span>
      </div>
      <div className="mt-1 flex items-center justify-between gap-4">
        <span className="text-slate-500">Guest covers</span>
        <span className="font-semibold tabular-nums text-slate-900">
          {formatInteger(point.covers)}
        </span>
      </div>
    </div>
  );
}

interface RevenueTrendChartProps {
  points: TrendPoint[];
  currency: string;
}

export function RevenueTrendChart({ points, currency }: RevenueTrendChartProps) {
  const chartData: ChartPoint[] = points.map((point) => ({
    date: point.business_date,
    label: formatShortDate(point.business_date),
    netRevenue: parseMoney(point.net_revenue),
    covers: point.guest_covers,
  }));
  const hasAnyValue = chartData.some((point) => point.netRevenue !== null);

  return (
    <Card className="flex flex-col">
      <CardHeader className="flex-row items-start justify-between gap-3 space-y-0">
        <div>
          <CardTitle>Revenue trend</CardTitle>
          <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">
            Net revenue over the last 14 business days.
          </p>
        </div>
        <Badge variant="secondary">14-day view</Badge>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col">
        {hasAnyValue ? (
          <>
            <div
              className="h-[280px] w-full"
              role="img"
              aria-label="Area chart showing daily net revenue for the last 14 business days"
            >
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart
                  data={chartData}
                  margin={{ top: 12, right: 8, left: 0, bottom: 0 }}
                >
                  <defs>
                    <linearGradient
                      id="revenueGradient"
                      x1="0"
                      y1="0"
                      x2="0"
                      y2="1"
                    >
                      <stop offset="5%" stopColor="#0d9488" stopOpacity={0.28} />
                      <stop offset="95%" stopColor="#0d9488" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid
                    vertical={false}
                    stroke="#e2e8f0"
                    strokeDasharray="3 3"
                  />
                  <XAxis
                    dataKey="label"
                    tickLine={false}
                    axisLine={false}
                    tick={{ fill: "#64748b", fontSize: 12 }}
                    tickMargin={10}
                    minTickGap={20}
                    interval="preserveStartEnd"
                  />
                  <YAxis
                    tickLine={false}
                    axisLine={false}
                    width={58}
                    tick={{ fill: "#64748b", fontSize: 12 }}
                    tickFormatter={(value: number) => formatCompactMoney(value, currency)}
                    domain={[0, "auto"]}
                  />
                  <Tooltip
                    cursor={{ stroke: "#94a3b8", strokeDasharray: "4 4" }}
                    wrapperStyle={{ outline: "none" }}
                    content={<RevenueTooltip currency={currency} />}
                  />
                  <Area
                    type="monotone"
                    dataKey="netRevenue"
                    stroke="#0d9488"
                    strokeWidth={2.5}
                    fill="url(#revenueGradient)"
                    connectNulls={false}
                    dot={false}
                    activeDot={{ r: 4, strokeWidth: 2, stroke: "#ffffff", fill: "#0d9488" }}
                    isAnimationActive={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
            <ul className="sr-only">
              {chartData.map((point) => (
                <li key={point.date}>
                  {formatTooltipDate(point.date)}: net revenue{" "}
                  {formatMoney(point.netRevenue, currency, 2)}, guest covers{" "}
                  {formatInteger(point.covers)}.
                </li>
              ))}
            </ul>
          </>
        ) : (
          <div className="flex min-h-[280px] flex-1 flex-col items-center justify-center rounded-lg border border-dashed border-slate-200 bg-slate-50/50 px-6 py-10 text-center">
            <div className="flex h-11 w-11 items-center justify-center rounded-full bg-white text-slate-400 shadow-sm ring-1 ring-slate-200">
              <BarChart3 className="h-5 w-5" aria-hidden="true" />
            </div>
            <p className="mt-3 text-sm font-medium text-slate-700">
              No revenue recorded in this 14-day window
            </p>
            <p className="mt-1 max-w-xs text-sm leading-relaxed text-slate-500">
              Choose another date or location to see trend data once Toast sales
              have been synced.
            </p>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
