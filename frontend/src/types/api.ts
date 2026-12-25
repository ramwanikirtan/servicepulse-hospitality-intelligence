export interface OverviewMetrics {
  net_revenue: string | null;
  gross_sales: string | null;
  discounts: string | null;
  refunds: string | null;
  guest_covers: number | null;
  completed_orders: number | null;
  avg_spend_per_guest: string | null;
  avg_order_value: string | null;
  no_show_rate: number | null;
  no_shows: number | null;
  eligible_reservations: number | null;
  revenue_growth_pct: number | null;
  prior_week_net_revenue: string | null;
}

export interface TrendPoint {
  business_date: string;
  net_revenue: string | null;
  guest_covers: number | null;
}

export interface LocationComparison {
  location: string;
  name: string;
  capacity: number;
  net_revenue: string | null;
  guest_covers: number | null;
  avg_spend_per_guest: string | null;
  no_show_rate: number | null;
  no_shows: number | null;
  eligible_reservations: number | null;
  revenue_growth_pct: number | null;
}

export interface ExpectedCovers {
  business_date: string;
  total: number;
  by_service: Record<string, number>;
}

export interface Freshness {
  business_date: string;
  required_sources: string[];
  successful_sources: string[];
  missing_sources: string[];
  is_stale: boolean;
}

export interface OverviewResponse {
  demo_date: string;
  business_date: string;
  location: string | null;
  currency: string;
  has_data: boolean;
  metrics: OverviewMetrics;
  expected_covers_today: ExpectedCovers;
  revenue_trend: TrendPoint[];
  location_comparison: LocationComparison[];
  freshness: Freshness;
  latest_successful_sync: string | null;
  report_status: string | null;
  warnings: string[];
}

export interface LocationResponse {
  slug: string;
  name: string;
  capacity: number;
  timezone: string;
}

export interface HealthResponse {
  status: string;
  database: string;
  demo_date: string;
}
