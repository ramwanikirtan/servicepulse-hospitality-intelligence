import { RefreshCw, TriangleAlert } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";

interface ErrorPanelProps {
  message: string;
  onRetry: () => void;
  isRetrying: boolean;
}

export function ErrorPanel({ message, onRetry, isRetrying }: ErrorPanelProps) {
  return (
    <Card className="mx-auto max-w-xl">
      <CardContent className="flex flex-col items-center px-6 py-10 text-center">
        <div className="flex h-12 w-12 items-center justify-center rounded-full bg-rose-50 text-rose-600 ring-1 ring-rose-100">
          <TriangleAlert className="h-5 w-5" aria-hidden="true" />
        </div>
        <h2 className="mt-4 text-lg font-semibold text-slate-900">
          We couldn't load the overview
        </h2>
        <p className="mt-2 max-w-md text-sm leading-relaxed text-slate-500">
          {message}
        </p>
        <Button className="mt-6" onClick={onRetry} disabled={isRetrying}>
          <RefreshCw
            className={isRetrying ? "h-4 w-4 animate-spin" : "h-4 w-4"}
            aria-hidden="true"
          />
          Try again
        </Button>
      </CardContent>
    </Card>
  );
}
