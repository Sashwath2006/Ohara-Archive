"use client";

/**
 * /briefings — Scholar's Toolkit: per-source AI briefings for the active island.
 * Shows each source with its briefing status, summary, key topics, and 5 questions.
 * Supports manual re-trigger and inline expand/collapse.
 */

import * as React from "react";
import { useRouter } from "next/navigation";
import {
  API_BASE,
  Briefing,
  Source,
  listSources,
  listBriefings,
  triggerBriefing,
  type ScholarStatus,
} from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

// ── Status badge ──────────────────────────────────────────────────────────────

function StatusBadge({ status }: { status: ScholarStatus }) {
  const map: Record<ScholarStatus, { label: string; cls: string }> = {
    pending: { label: "Pending", cls: "bg-muted text-muted-foreground" },
    processing: { label: "Generating…", cls: "bg-amber-100 text-amber-700 border-amber-200" },
    complete: { label: "Ready", cls: "bg-emerald-100 text-emerald-700 border-emerald-200" },
    error: { label: "Error", cls: "bg-red-100 text-red-700 border-red-200" },
  };
  const { label, cls } = map[status] ?? map.pending;
  return (
    <span className={cn("inline-flex items-center px-2 py-0.5 rounded text-xs font-medium border", cls)}>
      {label}
    </span>
  );
}

// ── BriefingCard ──────────────────────────────────────────────────────────────

function BriefingCard({
  source,
  briefing,
  onTrigger,
  triggering,
  onQuestion,
}: {
  source: Source;
  briefing: Briefing | undefined;
  onTrigger: () => void;
  triggering: boolean;
  onQuestion: (q: string) => void;
}) {
  const [open, setOpen] = React.useState(false);

  const status: ScholarStatus = briefing?.status ?? "pending";
  const hasContent = status === "complete" && briefing?.summary;

  return (
    <div className="border border-border rounded-lg bg-card overflow-hidden">
      {/* Header row */}
      <div className="flex items-center gap-3 px-4 py-3">
        <div className="flex-1 min-w-0">
          <p className="text-sm font-medium truncate">{source.title}</p>
          <p className="text-xs text-muted-foreground capitalize">{source.source_type}</p>
        </div>
        <StatusBadge status={status} />
        {hasContent && (
          <button
            onClick={() => setOpen((v) => !v)}
            className="text-xs text-[oklch(0.55_0.15_180)] hover:underline shrink-0"
          >
            {open ? "Collapse" : "Expand"}
          </button>
        )}
        <button
          onClick={onTrigger}
          disabled={triggering || status === "processing"}
          className={cn(
            "text-xs px-3 py-1 rounded border transition-colors shrink-0",
            triggering || status === "processing"
              ? "opacity-40 cursor-not-allowed border-border text-muted-foreground"
              : "border-[oklch(0.55_0.15_180)] text-[oklch(0.55_0.15_180)] hover:bg-[oklch(0.55_0.15_180)]/10",
          )}
        >
          {triggering ? "Dispatching…" : briefing ? "Re-generate" : "Generate"}
        </button>
      </div>

      {/* Expanded content */}
      {open && briefing && status === "complete" && (
        <div className="border-t border-border px-4 py-4 space-y-4">
          {/* Summary */}
          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-1">
              Summary
            </h4>
            <p className="text-sm leading-relaxed text-foreground">{briefing.summary}</p>
          </div>

          {/* Key topics */}
          {briefing.key_topics.length > 0 && (
            <div>
              <h4 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-2">
                Key Topics
              </h4>
              <div className="flex flex-wrap gap-1.5">
                {briefing.key_topics.map((t, i) => (
                  <Badge key={i} variant="outline" className="text-xs">{t}</Badge>
                ))}
              </div>
            </div>
          )}

          {/* Study questions */}
          {briefing.questions.length > 0 && (
            <div>
              <h4 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-2">
                Study Questions
              </h4>
              <ol className="space-y-1.5 list-decimal list-inside">
                {briefing.questions.map((q, i) => (
                  <li key={i} className="text-sm text-foreground">
                    <button
                      onClick={() => onQuestion(q)}
                      className="text-left hover:text-[oklch(0.55_0.15_180)] hover:underline transition-colors"
                      title="Ask this in Chat"
                    >
                      {q}
                    </button>
                  </li>
                ))}
              </ol>
            </div>
          )}

          {briefing.error_message && (
            <p className="text-xs text-red-600">{briefing.error_message}</p>
          )}
        </div>
      )}
    </div>
  );
}

// ── Page ──────────────────────────────────────────────────────────────────────

export default function BriefingsPage() {
  const router = useRouter();
  const [islandId, setIslandId] = React.useState<string | null>(null);
  const [sources, setSources] = React.useState<Source[]>([]);
  const [briefings, setBriefings] = React.useState<Briefing[]>([]);
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [triggering, setTriggering] = React.useState<Record<string, boolean>>({});

  // Read island from sessionStorage
  React.useEffect(() => {
    const id = sessionStorage.getItem("ohara_island_id");
    if (id) setIslandId(id);

    const onStorage = (e: StorageEvent) => {
      if (e.key === "ohara_island_id" && e.newValue) setIslandId(e.newValue);
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  // Load sources + briefings when island changes
  React.useEffect(() => {
    if (!islandId) return;
    setLoading(true);
    setError(null);

    Promise.all([listSources(islandId), listBriefings(islandId)])
      .then(([srcs, brs]) => {
        // Only show sources that finished ingestion
        setSources(srcs.filter((s) => s.status === "complete"));
        setBriefings(brs);
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [islandId]);

  // Poll for in-progress briefings every 5 s
  React.useEffect(() => {
    if (!islandId) return;
    const hasProcessing = briefings.some((b) => b.status === "processing" || b.status === "pending");
    if (!hasProcessing) return;

    const t = setTimeout(() => {
      listBriefings(islandId)
        .then(setBriefings)
        .catch(() => undefined);
    }, 5000);
    return () => clearTimeout(t);
  }, [islandId, briefings]);

  const handleTrigger = async (sourceId: string) => {
    if (!islandId) return;
    setTriggering((prev) => ({ ...prev, [sourceId]: true }));
    try {
      await triggerBriefing(islandId, sourceId);
      // Refresh briefing list
      const brs = await listBriefings(islandId);
      setBriefings(brs);
    } catch (e: unknown) {
      alert((e as Error).message);
    } finally {
      setTriggering((prev) => ({ ...prev, [sourceId]: false }));
    }
  };

  if (!islandId) {
    return (
      <div className="flex items-center justify-center h-full text-muted-foreground text-sm">
        Select an island from the sidebar to view briefings.
      </div>
    );
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full text-muted-foreground text-sm">
        Loading…
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex items-center justify-center h-full text-red-600 text-sm">
        {error}
      </div>
    );
  }

  if (sources.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-2 text-muted-foreground">
        <p className="text-sm">No completed sources in this island yet.</p>
        <p className="text-xs">Upload and ingest documents first.</p>
      </div>
    );
  }

  const briefingMap = new Map(briefings.map((b) => [b.source_id, b]));

  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-3xl mx-auto px-6 py-6 space-y-4">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-lg font-semibold">Scholar&apos;s Briefings</h1>
            <p className="text-xs text-muted-foreground mt-0.5">
              AI-generated summaries, key topics, and study questions per source.
            </p>
          </div>
        </div>

        {/* Source cards */}
        <div className="space-y-3">
          {sources.map((src) => (
            <BriefingCard
              key={src.id}
              source={src}
              briefing={briefingMap.get(src.id)}
              onTrigger={() => handleTrigger(src.id)}
              triggering={triggering[src.id] ?? false}
              onQuestion={(q) => {
                sessionStorage.setItem("ohara_prefill_question", q);
                router.push("/chat");
              }}
            />
          ))}
        </div>
      </div>
    </div>
  );
}
