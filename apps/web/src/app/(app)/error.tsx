"use client";

import * as React from "react";
import { Button } from "@/components/ui/button";

export default function AppError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  React.useEffect(() => {
    console.error("[Ohara/app] Unhandled error:", error);
  }, [error]);

  return (
    <div className="flex flex-col items-center justify-center h-full text-center px-6 gap-4">
      <p className="text-3xl">🏴‍☠️</p>
      <h2 className="text-lg font-bold">Something sank</h2>
      <p className="text-sm text-muted-foreground max-w-sm">
        {error.message ?? "An unexpected error occurred in this view."}
      </p>
      <div className="flex gap-2">
        <Button onClick={reset} size="sm" variant="outline">
          Retry
        </Button>
        <Button
          size="sm"
          variant="ghost"
          onClick={() => window.location.reload()}
        >
          Reload page
        </Button>
      </div>
    </div>
  );
}
