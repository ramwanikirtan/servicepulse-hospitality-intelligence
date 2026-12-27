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

export interface RevenueSummary {
  gross_sales: string | null;
  food_sales: string | null;
  beverage_sales: string | null;
  discounts: string | null;
  refunds: string | null;
  net_revenue: string | null;
  covers: number | null;
  completed_orders: number | null;
  avg_spend_per_guest: string | null;
  avg_order_value: string | null;
}

export interface ServiceMetric {
  service: string;
  gross_sales: string | null;
  food_sales: string | null;
  beverage_sales: string | null;
  discounts: string | null;
  refunds: string | null;
  net_revenue: string | null;
  covers: number | null;
  orders: number | null;
  avg_spend_per_guest: string | null;
}

export interface HourlyMetric {
  hour: number;
  orders: number;
  covers: number | null;
  net_revenue: string | null;
}

export interface LocationRevenue {
  location: string;
  name: string;
  gross_sales: string | null;
  food_sales: string | null;
  beverage_sales: string | null;
  discounts: string | null;
  refunds: string | null;
  net_revenue: string | null;
  covers: number | null;
  completed_orders: number | null;
}

export interface RevenueResponse {
  business_date: string;
  location: string | null;
  currency: string;
  has_data: boolean;
  summary: RevenueSummary;
  service_split: ServiceMetric[];
  hourly: HourlyMetric[];
  location_breakdown: LocationRevenue[];
  daily_trend: TrendPoint[];
}

export interface ReservationGroup {
  reservations: number;
  covers: number;
  no_shows: number;
}

export interface ReservationResponse {
  business_date: string;
  location: string | null;
  has_data: boolean;
  summary: {
    total_reservations: number;
    total_covers: number;
    expected_covers: number;
    eligible_reservations: number | null;
    no_shows: number;
    cancelled: number;
    no_show_rate: number | null;
    cancellation_rate: number | null;
  };
  statuses: (ReservationGroup & { status: string })[];
  services: (ReservationGroup & { service: string })[];
  time_slots: (ReservationGroup & { time_slot: string })[];
  sources: (ReservationGroup & { source: string })[];
}

export interface CampaignMetric {
  provider: string;
  campaign_id: string;
  campaign_name: string;
  location: string;
  impressions: number;
  clicks: number;
  spend: string;
  attributed_revenue: string;
  roas: string | null;
  cpc: string | null;
}

export interface MarketingResponse {
  business_date: string;
  location: string | null;
  currency: string;
  has_data: boolean;
  summary: {
    spend: string;
    attributed_revenue: string;
    roas: string | null;
    cpc: string | null;
    impressions: number;
    clicks: number;
  };
  campaigns: CampaignMetric[];
  daily_trend: {
    business_date: string;
    spend: string | null;
    attributed_revenue: string | null;
    roas: string | null;
  }[];
}

export interface ReportStatement {
  position: number;
  metric_key: string;
  text: string;
  metric_value: string | null;
  metric_unit: string | null;
}

export interface DailyReport {
  id: number;
  business_date: string;
  generated_at: string;
  status: string;
  required_sources: string[];
  successful_sources: string[];
  missing_sources: string[];
  statements: ReportStatement[];
}

export interface AlertItem {
  id: number;
  rule_key: string;
  scope_key: string;
  location: string | null;
  location_name: string | null;
  business_date: string;
  severity: string;
  metric: string;
  observed_value: string | null;
  threshold: string | null;
  unit: string | null;
  explanation: string;
  acknowledged: boolean;
  acknowledged_at: string | null;
}

export interface SyncRun {
  id: number;
  run_group_id: string;
  provider: string;
  business_date: string;
  trigger: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  duration_ms: number | null;
  records_fetched: number;
  records_upserted: number;
  pages_fetched: number;
  attempts: number;
  error_message: string | null;
}

export interface SyncRunAccepted {
  run_group_id: string;
  business_date: string;
  status: string;
  providers: string[];
}

export interface ProviderIntegration {
  provider: string;
  required: boolean;
  latest_status: string | null;
  latest_run: SyncRun | null;
  last_success_at: string | null;
  last_success_business_date: string | null;
  data_warning: string | null;
}

export interface IntegrationResponse {
  business_date: string;
  required_sources: string[];
  successful_sources: string[];
  missing_sources: string[];
  report_status: string | null;
  latest_successful_sync: string | null;
  providers: ProviderIntegration[];
}

export interface JobRun {
  run_group_id: string;
  trigger: string;
  business_date: string;
  status: string;
  failed_providers: number;
  started_at: string;
  finished_at: string | null;
}

export interface JobStatusResponse {
  scheduler: {
    status: "healthy" | "stale" | "never_started";
    started_at: string | null;
    last_seen_at: string | null;
    next_run_at: string | null;
  };
  last_run: JobRun | null;
  last_success: JobRun | null;
  last_scheduled_run: JobRun | null;
}
