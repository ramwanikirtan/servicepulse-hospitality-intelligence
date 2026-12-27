import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

/** Validated for colour-blind separation and contrast on white. */
export const SERIES_COLORS = ["#0d9488", "#4f46e5"] as const;

export interface ChartRow {
  label: string;
  values: (number | null)[];
}

interface SeriesChartProps {
  kind: "bar" | "line";
  /** One name per entry in each row's `values`. */
  series: string[];
  rows: ChartRow[];
  description: string;
  formatValue: (value: number | null) => string;
  formatAxis: (value: number) => string;
}

export function SeriesChart({
  kind,
  series,
  rows,
  description,
  formatValue,
  formatAxis,
}: SeriesChartProps) {
  const Chart = kind === "bar" ? BarChart : LineChart;
  return (
    <>
      <div className="h-[260px] w-full" role="img" aria-label={description}>
        <ResponsiveContainer width="100%" height="100%">
          <Chart data={rows} margin={{ top: 12, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid vertical={false} stroke="#e2e8f0" />
            <XAxis
              dataKey="label"
              tickLine={false}
              axisLine={false}
              tick={{ fill: "#64748b", fontSize: 12 }}
              tickMargin={10}
              minTickGap={16}
            />
            <YAxis
              tickLine={false}
              axisLine={false}
              width={58}
              allowDecimals={false}
              tick={{ fill: "#64748b", fontSize: 12 }}
              tickFormatter={formatAxis}
              domain={[0, "auto"]}
            />
            <Tooltip
              cursor={kind === "bar" ? { fill: "#f1f5f9" } : { stroke: "#94a3b8" }}
              contentStyle={{ borderRadius: 8, borderColor: "#e2e8f0", fontSize: 12 }}
              itemStyle={{ color: "#0f172a" }}
              formatter={(value) => formatValue(value as number | null)}
            />
            {series.length > 1 ? (
              <Legend
                iconType="plainline"
                formatter={(name) => <span className="text-xs text-slate-600">{name}</span>}
              />
            ) : null}
            {series.map((name, index) =>
              kind === "bar" ? (
                <Bar
                  key={name}
                  name={name}
                  dataKey={(row: ChartRow) => row.values[index]}
                  fill={SERIES_COLORS[index]}
                  maxBarSize={24}
                  radius={[4, 4, 0, 0]}
                  isAnimationActive={false}
                />
              ) : (
                <Line
                  key={name}
                  name={name}
                  dataKey={(row: ChartRow) => row.values[index]}
                  stroke={SERIES_COLORS[index]}
                  strokeWidth={2}
                  dot={false}
                  activeDot={{ r: 4, stroke: "#ffffff", strokeWidth: 2 }}
                  isAnimationActive={false}
                />
              ),
            )}
          </Chart>
        </ResponsiveContainer>
      </div>
      <ul className="sr-only">
        {rows.map((row) => (
          <li key={row.label}>
            {row.label}:{" "}
            {series
              .map((name, index) => `${name} ${formatValue(row.values[index])}`)
              .join(", ")}
          </li>
        ))}
      </ul>
    </>
  );
}
