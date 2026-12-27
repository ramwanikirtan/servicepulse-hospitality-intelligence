import { useSearchParams } from "react-router-dom";

interface Filters {
  /** Undefined means "the API default", which is the latest sales day. */
  date: string | undefined;
  location: string | undefined;
  setDate: (date: string | undefined) => void;
  setLocation: (location: string | undefined) => void;
}

/** Filters live in the URL so they survive navigation, reloads and sharing. */
export function useFilters(): Filters {
  const [params, setParams] = useSearchParams();
  const rawDate = params.get("date");

  const setParam = (key: string, value: string | undefined) => {
    setParams((current) => {
      const next = new URLSearchParams(current);
      if (value) {
        next.set(key, value);
      } else {
        next.delete(key);
      }
      return next;
    });
  };

  return {
    date: rawDate && /^\d{4}-\d{2}-\d{2}$/.test(rawDate) ? rawDate : undefined,
    location: params.get("location") ?? undefined,
    setDate: (date) => setParam("date", date),
    setLocation: (location) => setParam("location", location),
  };
}
