import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { formatLongDate, titleCase } from "@/lib/format";

interface PageHeaderProps {
  title: string;
  description: string;
  businessDate?: string;
  location?: string | null;
  actions?: ReactNode;
}

export function PageHeader({
  title,
  description,
  businessDate,
  location,
  actions,
}: PageHeaderProps) {
  return (
    <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900 sm:text-3xl">
            {title}
          </h1>
          {businessDate ? (
            <Badge variant="outline">{formatLongDate(businessDate)}</Badge>
          ) : null}
          {location ? <Badge variant="info">{titleCase(location)}</Badge> : null}
        </div>
        <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-slate-500">
          {description}
        </p>
      </div>
      {actions}
    </div>
  );
}
