import { useEffect, useRef, useState } from "react";

import { apiPost, apiRequest, apiUrl, errorMessage } from "@/api/client";
import type { SyncRun, SyncRunAccepted } from "@/types/api";

export type SyncState =
  | { phase: "idle" }
  | { phase: "running"; finished: number; total: number | null }
  | { phase: "done"; failed: string[] }
  | { phase: "error"; message: string };

const POLL_MS = 1000;
const MAX_POLLS = 120;

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/** Starts a pipeline run and polls its rows, reporting only what the API confirms. */
export function useManualSync(onFinished: () => void) {
  const [state, setState] = useState<SyncState>({ phase: "idle" });
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const start = async (businessDate: string) => {
    setState({ phase: "running", finished: 0, total: null });
    try {
      const accepted = await apiPost<SyncRunAccepted>(
        apiUrl("/api/v1/sync-runs", { business_date: businessDate }),
      );
      const total = accepted.providers.length;
      for (let poll = 0; poll < MAX_POLLS && mounted.current; poll += 1) {
        await wait(POLL_MS);
        const runs = await apiRequest<SyncRun[]>(
          apiUrl("/api/v1/sync-runs", { run_group_id: accepted.run_group_id }),
        );
        const finished = runs.filter((run) => run.status !== "running");
        if (!mounted.current) {
          return;
        }
        if (finished.length >= total) {
          // Alerts and the briefing are rebuilt just after the last provider.
          await wait(POLL_MS);
          if (!mounted.current) {
            return;
          }
          setState({
            phase: "done",
            failed: finished
              .filter((run) => run.status === "failed")
              .map((run) => run.provider),
          });
          onFinished();
          return;
        }
        setState({ phase: "running", finished: finished.length, total });
      }
      if (mounted.current) {
        setState({
          phase: "error",
          message:
            "The sync has not finished yet. Check the run history for its latest status.",
        });
      }
    } catch (error) {
      if (mounted.current) {
        setState({ phase: "error", message: errorMessage(error) });
      }
    }
  };

  return { state, start };
}
