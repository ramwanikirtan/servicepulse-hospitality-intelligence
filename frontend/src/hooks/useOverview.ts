import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, fetchOverview } from "@/api/client";
import type { OverviewResponse } from "@/types/api";

interface UseOverviewResult {
  data: OverviewResponse | null;
  error: string | null;
  isLoading: boolean;
  isRefreshing: boolean;
  refresh: () => void;
}

export function useOverview(
  businessDate: string | null,
  location: string,
): UseOverviewResult {
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [refreshIndex, setRefreshIndex] = useState(0);
  const hasLoadedRef = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    const alreadyLoaded = hasLoadedRef.current;
    if (alreadyLoaded) {
      setIsRefreshing(true);
    } else {
      setIsLoading(true);
    }
    setError(null);

    fetchOverview(
      {
        businessDate: businessDate ?? undefined,
        location: location || undefined,
      },
      controller.signal,
    )
      .then((body) => {
        if (controller.signal.aborted) {
          return;
        }
        setData(body);
        hasLoadedRef.current = true;
      })
      .catch((caught: unknown) => {
        if (controller.signal.aborted) {
          return;
        }
        if (caught instanceof DOMException && caught.name === "AbortError") {
          return;
        }
        const message =
          caught instanceof ApiError
            ? caught.message
            : "Something went wrong while loading the overview.";
        setError(message);
      })
      .finally(() => {
        if (controller.signal.aborted) {
          return;
        }
        setIsLoading(false);
        setIsRefreshing(false);
      });

    return () => controller.abort();
  }, [businessDate, location, refreshIndex]);

  const refresh = useCallback(() => {
    setRefreshIndex((index) => index + 1);
  }, []);

  return { data, error, isLoading, isRefreshing, refresh };
}
