import { createContext, useContext } from "react";

interface RefreshValue {
  /** Changes whenever every visible request should be repeated. */
  version: number;
  refresh: () => void;
}

export const RefreshContext = createContext<RefreshValue>({
  version: 0,
  refresh: () => undefined,
});

export function useRefresh(): RefreshValue {
  return useContext(RefreshContext);
}
