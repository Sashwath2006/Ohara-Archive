"use client";

import * as React from "react";
import { Button } from "@/components/ui/button";

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  React.useEffect(() => {
    console.error("[Ohara] Unhandled error:", error);
  }, [error]);

  return (
    <main className="min-h-screen flex flex-col items-center justify-center bg-background text-center px-6 gap-4">
      <p className="text-4xl">⚠️</p>
      <h1 className="text-xl font-bold">Something went wrong</h1>
      <p className="text-sm text-muted-foreground max-w-sm">
        {error.message ?? "An unexpected error occurred. Try refreshing the page."}
      </p>
      {error.digest && (
        <p className="text-xs font-mono text-muted-foreground">Digest: {error.digest}</p>
      )}
      <Button onClick={reset} size="sm" variant="outline">
        Try again
      </Button>
    </main>
  );
}
