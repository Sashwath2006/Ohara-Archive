"use client";

import * as React from "react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { getIslandId, API_BASE } from "@/lib/api";

type ShareInfo = {
  token: string;
  expires_at: string;
  share_url: string;
};

export function ShareButton() {
  const [loading, setLoading] = React.useState(false);
  const [share, setShare] = React.useState<ShareInfo | null>(null);
  const [copied, setCopied] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const islandId = getIslandId();

  const handleShare = async () => {
    if (!islandId) {
      setError("No island selected");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/islands/${islandId}/share`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ expires_in_days: 30 }),
      });
      if (!res.ok) throw new Error(await res.text());
      const data = await res.json();
      setShare(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create share link");
    } finally {
      setLoading(false);
    }
  };

  const handleCopy = async () => {
    if (!share) return;
    const url = `${window.location.origin}/shared/${share.token}`;
    await navigator.clipboard.writeText(url);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleRevoke = async () => {
    // Reset local state so user can create a new share
    setShare(null);
    setError(null);
  };

  if (!islandId) return null;

  return (
    <div className="flex flex-col gap-2 p-3 border border-border rounded-lg bg-card">
      <p className="text-xs font-medium text-muted-foreground uppercase tracking-wide">Share Island</p>

      {!share ? (
        <Button
          size="sm"
          variant="outline"
          onClick={handleShare}
          disabled={loading}
          className="text-xs"
        >
          {loading ? "Creating…" : "Generate Share Link"}
        </Button>
      ) : (
        <div className="flex flex-col gap-2">
          <div className="flex items-center gap-2">
            <code className="text-xs bg-muted px-2 py-1 rounded flex-1 truncate font-mono">
              {`${typeof window !== "undefined" ? window.location.origin : ""}/shared/${share.token}`}
            </code>
            <Button size="sm" variant="outline" onClick={handleCopy} className="text-xs shrink-0">
              {copied ? "Copied!" : "Copy"}
            </Button>
          </div>
          <div className="flex items-center justify-between">
            <Badge variant="secondary" className="text-xs font-normal">
              Expires {new Date(share.expires_at).toLocaleDateString()}
            </Badge>
            <button
              onClick={handleRevoke}
              className="text-xs text-muted-foreground hover:text-destructive transition-colors"
            >
              Revoke
            </button>
          </div>
        </div>
      )}

      {error && <p className="text-xs text-destructive">{error}</p>}
    </div>
  );
}
