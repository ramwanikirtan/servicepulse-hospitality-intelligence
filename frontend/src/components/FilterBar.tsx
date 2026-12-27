import { RefreshCw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { SelectField } from "@/components/ui/select-field";
import { useApi } from "@/hooks/useApi";
import { useFilters } from "@/hooks/useFilters";
import { useRefresh } from "@/hooks/useRefresh";
import { previousDay } from "@/lib/format";
import { FIELD_CLASS } from "@/lib/utils";
import type { LocationResponse } from "@/types/api";

/** Global date and location filters, shown above every page. */
export function FilterBar({ today }: { today: string | null }) {
  const { date, location, setDate, setLocation } = useFilters();
  const { refresh } = useRefresh();
  const { data: locations } = useApi<LocationResponse[]>("/api/v1/locations");
  const latestSalesDay = today ? previousDay(today) : null;

  return (
    <div className="flex flex-wrap items-end gap-3">
      <label className="flex flex-col gap-1 text-xs font-medium text-slate-500">
        Business date
        <input
          type="date"
          className={FIELD_CLASS}
          value={date ?? latestSalesDay ?? ""}
          max={today ?? undefined}
          onChange={(event) => setDate(event.target.value || undefined)}
        />
      </label>
      <SelectField
        label="Location"
        value={location ?? ""}
        onChange={(value) => setLocation(value || undefined)}
        options={[
          { value: "", label: "All locations" },
          ...(locations ?? []).map((row) => ({ value: row.slug, label: row.name })),
        ]}
      />
      {date && date !== latestSalesDay ? (
        <Button variant="ghost" size="sm" onClick={() => setDate(undefined)}>
          Latest sales day
        </Button>
      ) : null}
      <Button variant="outline" size="sm" onClick={refresh}>
        <RefreshCw className="h-4 w-4" aria-hidden="true" />
        Refresh
      </Button>
    </div>
  );
}
