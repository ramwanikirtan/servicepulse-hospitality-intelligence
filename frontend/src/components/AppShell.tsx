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
  X,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

interface AppShellProps {
  children: ReactNode;
}

const UPCOMING_NAV = [
  { label: "Daily Briefing", icon: BookOpenText },
  { label: "Revenue & Covers", icon: TrendingUp },
  { label: "Reservations", icon: CalendarCheck2 },
  { label: "Marketing", icon: Megaphone },
  { label: "Alerts", icon: BellRing },
  { label: "Integrations", icon: PlugZap },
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
        <a
          href="#overview"
          aria-current="page"
          onClick={onNavigate}
          className="flex items-center gap-3 rounded-lg bg-teal-400/10 px-3 py-2.5 text-sm font-medium text-white ring-1 ring-inset ring-teal-400/20"
        >
          <LayoutDashboard className="h-4 w-4 text-teal-300" aria-hidden="true" />
          Overview
        </a>

        <p className="px-3 pb-2 pt-6 text-[11px] font-semibold uppercase tracking-[0.14em] text-sidebar-muted/80">
          Coming in later phases
        </p>
        {UPCOMING_NAV.map((item) => {
          const Icon = item.icon;
          return (
            <div
              key={item.label}
              aria-disabled="true"
              title={`${item.label} is not available in phase 1`}
              className="flex cursor-not-allowed items-center justify-between gap-2 rounded-lg px-3 py-2.5 text-sm text-sidebar-muted opacity-70"
            >
              <span className="flex items-center gap-3">
                <Icon className="h-4 w-4" aria-hidden="true" />
                {item.label}
              </span>
              <span className="rounded-full border border-white/10 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-sidebar-muted">
                Soon
              </span>
            </div>
          );
        })}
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
          Mock Toast, OpenTable and Google Ads providers feed the real ingestion
          pipeline. Figures are illustrative, not live restaurant data.
        </p>
      </div>
    </div>
  );
}

export function AppShell({ children }: AppShellProps) {
  const [mobileOpen, setMobileOpen] = useState(false);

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
              <span className="font-medium text-slate-900">Overview</span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Badge variant="warning" className="gap-1.5">
              <span className="h-1.5 w-1.5 rounded-full bg-amber-500" aria-hidden="true" />
              Demo data
            </Badge>
          </div>
        </header>

        <main
          id="main-content"
          className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8"
        >
          {children}
        </main>
      </div>
    </div>
  );
}
