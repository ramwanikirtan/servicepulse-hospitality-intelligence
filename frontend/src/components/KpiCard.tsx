import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { cn } from "@/lib/utils";

interface KpiCardProps {
  label: string;
  value: string;
  icon: LucideIcon;
  hint: ReactNode;
  children?: ReactNode;
  iconClassName?: string;
}

export function KpiCard({
  label,
  value,
  icon: Icon,
  hint,
  children,
  iconClassName,
}: KpiCardProps) {
  const isMissing = value === "N/A";

  return (
    <Card className="flex flex-col transition-shadow hover:shadow-card-hover">
      <CardHeader className="flex-row items-center justify-between space-y-0 pb-2">
        <p className="text-xs font-semibold uppercase tracking-[0.08em] text-slate-500">
          {label}
        </p>
        <div
          className={cn(
            "flex h-9 w-9 items-center justify-center rounded-lg bg-slate-100 text-slate-600",
            iconClassName,
          )}
        >
          <Icon className="h-4 w-4" aria-hidden="true" />
        </div>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col">
        <p
          className={cn(
            "text-2xl font-semibold tracking-tight tabular-nums sm:text-[28px] sm:leading-tight",
            isMissing ? "text-slate-400" : "text-slate-900",
          )}
        >
          {value}
        </p>
        <p className="mt-1.5 text-sm leading-relaxed text-slate-500">{hint}</p>
        {children ? <div className="mt-4">{children}</div> : null}
      </CardContent>
    </Card>
  );
}
