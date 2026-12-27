import { useEffect, useState } from "react";

import { ApiError, apiRequest, errorMessage } from "@/api/client";
import { useRefresh } from "@/hooks/useRefresh";

interface ApiState<T> {
  url: string;
  data: T | null;
  error: string | null;
  errorStatus: number | null;
  loading: boolean;
}

export interface ApiResult<T> {
  data: T | null;
  error: string | null;
  errorStatus: number | null;
  isLoading: boolean;
  isRefreshing: boolean;
  refresh: () => void;
}

/** GET a URL, and again whenever it changes or a refresh is requested. */
export function useApi<T>(url: string): ApiResult<T> {
  const { version, refresh } = useRefresh();
  const [state, setState] = useState<ApiState<T>>({
    url,
    data: null,
    error: null,
    errorStatus: null,
    loading: true,
  });

  useEffect(() => {
    const controller = new AbortController();
    setState((previous) => ({ ...previous, loading: true }));

    apiRequest<T>(url, { signal: controller.signal })
      .then((data) => {
        if (!controller.signal.aborted) {
          setState({ url, data, error: null, errorStatus: null, loading: false });
        }
      })
      .catch((caught: unknown) => {
        if (controller.signal.aborted) {
          return;
        }
        setState((previous) => ({
          url,
          // Old figures are only kept if they belong to the same date and location.
          data: previous.url === url ? previous.data : null,
          error: errorMessage(caught),
          errorStatus: caught instanceof ApiError ? caught.status : null,
          loading: false,
        }));
      });

    return () => controller.abort();
  }, [url, version]);

  return {
    data: state.data,
    error: state.error,
    errorStatus: state.errorStatus,
    isLoading: state.loading && state.data === null,
    isRefreshing: state.loading && state.data !== null,
    refresh,
  };
}
