import { useEffect, useState, type ReactNode } from "react";
import {
  Activity,
  BellRing,
  BookOpenText,
  CalendarCheck2,
  LayoutDashboard,
  Megaphone,
  Menu,
  PlugZap,
  TrendingUp,
  TriangleAlert,
  X,
} from "lucide-react";
import { NavLink, useLocation } from "react-router-dom";

import { apiUrl } from "@/api/client";
import { FilterBar } from "@/components/FilterBar";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useApi } from "@/hooks/useApi";
import { useFilters } from "@/hooks/useFilters";
import { formatLondonTimestamp, formatLongDate, sourceLabel } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { HealthResponse, IntegrationResponse } from "@/types/api";

interface AppShellProps {
  children: ReactNode;
}

const NAV_ITEMS = [
  { label: "Overview", path: "/", icon: LayoutDashboard },
  { label: "Morning briefing", path: "/briefing", icon: BookOpenText },
  { label: "Revenue", path: "/revenue", icon: TrendingUp },
  { label: "Reservations", path: "/reservations", icon: CalendarCheck2 },
  { label: "Marketing", path: "/marketing", icon: Megaphone },
  { label: "Alerts", path: "/alerts", icon: BellRing },
  { label: "Integrations", path: "/integrations", icon: PlugZap },
];

function BrandMark() {
  return (
    <div className="flex items-center gap-3">
      <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-teal-400/15 ring-1 ring-inset ring-teal-400/30">
        <Activity className="h-5 w-5 text-teal-300" aria-hidden="true" />
      </div>
      <div className="leading-tight">
        <p className="text-sm font-semibold tracking-tight text-white">
          ServicePulse
        </p>
        <p className="text-[11px] font-medium uppercase tracking-[0.16em] text-sidebar-muted">
          Operations
        </p>
      </div>
    </div>
  );
}

function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const { search } = useLocation();
  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between px-5 pb-6 pt-6">
        <BrandMark />
        {onNavigate ? (
          <Button
            variant="ghost"
            size="icon"
            className="text-sidebar-muted hover:bg-white/10 hover:text-white lg:hidden"
            onClick={onNavigate}
            aria-label="Close navigation menu"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </Button>
        ) : null}
      </div>

      <nav aria-label="Primary" className="flex-1 space-y-1 overflow-y-auto px-3">
        <p className="px-3 pb-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-sidebar-muted/80">
          Workspace
        </p>
        {NAV_ITEMS.map(({ label, path, icon: Icon }) => (
          <NavLink
            key={path}
            to={{ pathname: path, search }}
            end
            onClick={onNavigate}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-400",
                isActive
                  ? "bg-teal-400/10 text-white ring-1 ring-inset ring-teal-400/20"
                  : "text-sidebar-muted hover:bg-white/5 hover:text-white",
              )
            }
          >
            <Icon className="h-4 w-4 text-teal-300" aria-hidden="true" />
            {label}
          </NavLink>
        ))}
      </nav>

      <div className="m-3 rounded-lg border border-white/10 bg-white/[0.04] p-4">
        <div className="flex items-center gap-2">
          <span className="relative flex h-2 w-2">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-teal-400 opacity-60" />
            <span className="relative inline-flex h-2 w-2 rounded-full bg-teal-400" />
          </span>
          <p className="text-xs font-semibold text-white">Demo workspace</p>
        </div>
        <p className="mt-2 text-[11px] leading-relaxed text-sidebar-muted">
          Six mock providers, including Toast, OpenTable and Google Ads, feed the
          real ingestion pipeline. Figures are illustrative, not live restaurant data.
        </p>
      </div>
    </div>
  );
}

export function AppShell({ children }: AppShellProps) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const { pathname } = useLocation();
  const { date } = useFilters();
  const { data: health } = useApi<HealthResponse>("/health");
  const { data: integrations } = useApi<IntegrationResponse>(
    apiUrl("/api/v1/integrations", { business_date: date }),
  );
  const pageName = NAV_ITEMS.find((item) => item.path === pathname)?.label ?? "Overview";

  useEffect(() => {
    if (!mobileOpen) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMobileOpen(false);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [mobileOpen]);

  return (
    <div className="min-h-screen bg-background text-foreground">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-md focus:bg-white focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-slate-900 focus:shadow-lg"
      >
        Skip to main content
      </a>

      <div
        className={cn(
          "fixed inset-0 z-40 bg-slate-950/60 backdrop-blur-[2px] transition-opacity lg:hidden",
          mobileOpen ? "opacity-100" : "pointer-events-none opacity-0",
        )}
        onClick={() => setMobileOpen(false)}
        aria-hidden="true"
      />

      <aside
        id="app-sidebar"
        className={cn(
          "fixed inset-y-0 left-0 z-50 w-72 bg-sidebar text-sidebar-foreground shadow-2xl transition-transform duration-200 ease-out lg:translate-x-0 lg:shadow-none",
          mobileOpen ? "translate-x-0" : "-translate-x-full",
        )}
      >
        <SidebarContent onNavigate={() => setMobileOpen(false)} />
      </aside>

      <div className="flex min-h-screen flex-col lg:pl-72">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-3 border-b border-slate-200/80 bg-white/90 px-4 backdrop-blur supports-[backdrop-filter]:bg-white/75 sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <Button
              variant="ghost"
              size="icon"
              className="-ml-2 lg:hidden"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              aria-controls="app-sidebar"
              aria-expanded={mobileOpen}
            >
              <Menu className="h-5 w-5" aria-hidden="true" />
            </Button>
            <div className="lg:hidden">
              <span className="text-sm font-semibold tracking-tight text-slate-900">
                ServicePulse
              </span>
            </div>
            <div className="hidden items-center gap-2 text-sm text-slate-500 lg:flex">
              <span>Hospitality operations dashboard</span>
              <span className="text-slate-300" aria-hidden="true">
                /
              </span>
              <span className="font-medium text-slate-900">{pageName}</span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {integrations ? (
              <p className="hidden text-xs text-slate-500 sm:block">
                Last successful sync:{" "}
                <span className="font-medium text-slate-700">
                  {formatLondonTimestamp(integrations.latest_successful_sync)}
                </span>
              </p>
            ) : null}
            <Badge variant="info" className="gap-1.5">
              <span className="h-1.5 w-1.5 rounded-full bg-teal-500" aria-hidden="true" />
              Demo data
            </Badge>
          </div>
        </header>

        <main
          id="main-content"
          className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8"
        >
          <div className="mb-6">
            <FilterBar today={health?.demo_date ?? null} />
          </div>
          {integrations && integrations.missing_sources.length > 0 ? (
            <Alert variant="warning" className="mb-6">
              <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <div>
                <AlertTitle>
                  Incomplete data for {formatLongDate(integrations.business_date)}
                </AlertTitle>
                <AlertDescription>
                  No successful sync from{" "}
                  {integrations.missing_sources.map(sourceLabel).join(", ")}. Figures for
                  this date may be missing or out of date.
                </AlertDescription>
              </div>
            </Alert>
          ) : null}
          {children}
        </main>
      </div>
    </div>
  );
}
