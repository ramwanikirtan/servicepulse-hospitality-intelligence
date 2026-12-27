import { CheckCircle2, CircleAlert, LoaderCircle } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { titleCase } from "@/lib/format";

/** Sync and report states always pair colour with an icon and a word. */
export function StatusBadge({ status }: { status: string | null }) {
  if (status === "success" || status === "complete" || status === "healthy") {
    return (
      <Badge variant="success">
        <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
        {titleCase(status)}
      </Badge>
    );
  }
  if (status === "failed" || status === "incomplete" || status === "stale") {
    return (
      <Badge variant={status === "failed" ? "destructive" : "warning"}>
        <CircleAlert className="h-3 w-3" aria-hidden="true" />
        {titleCase(status)}
      </Badge>
    );
  }
  if (status === "running") {
    return (
      <Badge variant="info">
        <LoaderCircle className="h-3 w-3 animate-spin" aria-hidden="true" />
        Running
      </Badge>
    );
  }
  return <Badge variant="secondary">{status ? titleCase(status) : "Never run"}</Badge>;
}
