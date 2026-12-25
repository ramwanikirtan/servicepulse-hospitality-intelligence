import { useEffect, useState } from "react";

import { fetchLocations } from "@/api/client";
import type { LocationResponse } from "@/types/api";

export function useLocations(): LocationResponse[] {
  const [locations, setLocations] = useState<LocationResponse[]>([]);

  useEffect(() => {
    const controller = new AbortController();
    fetchLocations(controller.signal)
      .then((rows) => {
        if (!controller.signal.aborted) {
          setLocations(rows);
        }
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, []);

  return locations;
}
