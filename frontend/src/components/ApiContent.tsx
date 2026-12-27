import { TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";

import { ErrorPanel } from "@/components/ErrorPanel";
import { PageSkeleton } from "@/components/PageSkeleton";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import type { ApiResult } from "@/hooks/useApi";
import { cn } from "@/lib/utils";

interface ApiContentProps<T> {
  result: ApiResult<T>;
  children: (data: T) => ReactNode;
}

/** The loading, error and refresh-failed states shared by every page. */
export function ApiContent<T>({ result, children }: ApiContentProps<T>) {
  const { data, error, isLoading, isRefreshing, refresh } = result;

  if (isLoading) {
    return <PageSkeleton />;
  }
  if (data === null) {
    return (
      <ErrorPanel
        message={error ?? "Something went wrong while loading this page."}
        onRetry={refresh}
        isRetrying={isRefreshing}
      />
    );
  }
  return (
    <div
      className={cn("space-y-6 transition-opacity", isRefreshing && "opacity-70")}
      aria-busy={isRefreshing}
    >
      {error ? (
        <Alert variant="destructive">
          <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <div className="flex-1">
            <AlertTitle>Couldn't refresh this page</AlertTitle>
            <AlertDescription>
              Showing the last successfully loaded data. {error}
            </AlertDescription>
          </div>
          <Button variant="outline" size="sm" onClick={refresh} disabled={isRefreshing}>
            Retry
          </Button>
        </Alert>
      ) : null}
      {children(data)}
    </div>
  );
}
