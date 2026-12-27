import { Minus, TrendingDown, TrendingUp } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { formatSignedPercent } from "@/lib/format";

interface GrowthBadgeProps {
  value: number | null;
  showComparisonLabel?: boolean;
  nullLabel?: string;
}

export function GrowthBadge({
  value,
  showComparisonLabel = true,
  nullLabel = "No prior-week baseline",
}: GrowthBadgeProps) {
  if (value === null) {
    return <Badge variant="secondary">{nullLabel}</Badge>;
  }

  const positive = value > 0;
  const negative = value < 0;
  // Red matches the alert rule: only a fall of more than 15% is a warning.
  const variant = positive ? "success" : value < -15 ? "destructive" : "secondary";
  const Icon = positive ? TrendingUp : negative ? TrendingDown : Minus;

  return (
    <Badge variant={variant}>
      <Icon className="h-3 w-3" aria-hidden="true" />
      {formatSignedPercent(value)}
      {showComparisonLabel ? (
        <span className="font-normal opacity-80">vs prior week</span>
      ) : null}
    </Badge>
  );
}
