"use client";

/**
 * /scroll — Island Scroll: island-wide FAQ, glossary, timeline, and key facts.
 * Allows triggering generation and downloading the Expedition Report as Markdown.
 */

import * as React from "react";
import {
  IslandScroll,
  getScroll,
  triggerScroll,
  downloadReport,
  type ScholarStatus,
} from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

// ── Helpers ───────────────────────────────────────────────────────────────────

function SectionHeader({ children }: { children: React.ReactNode }) {
  return (
    <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-3">
      {children}
    </h3>
  );
}

function EmptySection({ msg }: { msg: string }) {
  return <p className="text-sm text-muted-foreground italic">{msg}</p>;
}

function CitationPill({ text }: { text: string }) {
  if (!text) return null;
  return (
    <span className="ml-2 inline-flex items-center px-1.5 py-0.5 rounded text-[10px] border border-border text-muted-foreground font-mono">
      {text}
    </span>
  );
}

// ── Section renderers ─────────────────────────────────────────────────────────

function FaqSection({ faqs }: { faqs: IslandScroll["faqs"] }) {
  if (!faqs?.length) return <EmptySection msg="No FAQs generated yet." />;
  return (
    <div className="space-y-4">
      {faqs.map((item, i) => (
        <div key={i}>
          <p className="text-sm font-medium text-foreground">
            Q: {item.question}
            <CitationPill text={item.citation_text} />
          </p>
          <p className="text-sm text-muted-foreground mt-0.5 ml-3">A: {item.answer}</p>
        </div>
      ))}
    </div>
  );
}

function GlossarySection({ glossary }: { glossary: IslandScroll["glossary"] }) {
  if (!glossary?.length) return <EmptySection msg="No glossary entries yet." />;
  return (
    <div className="space-y-2">
      {glossary.map((item, i) => (
        <div key={i} className="flex gap-2">
          <span className="text-sm font-semibold min-w-[140px] shrink-0 text-foreground">
            {item.term}
            <CitationPill text={item.citation_text} />
          </span>
          <span className="text-sm text-muted-foreground">{item.definition}</span>
        </div>
      ))}
    </div>
  );
}

function TimelineSection({ timeline }: { timeline: IslandScroll["timeline"] }) {
  if (!timeline?.length) return <EmptySection msg="No timeline events yet." />;
  return (
    <ol className="relative border-l border-border ml-2 space-y-4">
      {timeline.map((item, i) => (
        <li key={i} className="ml-4">
          <div className="absolute w-2.5 h-2.5 bg-[oklch(0.55_0.15_180)] rounded-full -left-1.5 border border-background" />
          <p className="text-xs font-mono text-muted-foreground">
            {item.date}
            <CitationPill text={item.citation_text} />
          </p>
          <p className="text-sm text-foreground mt-0.5">{item.event}</p>
        </li>
      ))}
    </ol>
  );
}

function KeyFactsSection({ key_facts }: { key_facts: IslandScroll["key_facts"] }) {
  if (!key_facts?.length) return <EmptySection msg="No key facts yet." />;
  return (
    <ul className="space-y-2">
      {key_facts.map((item, i) => (
        <li key={i} className="flex gap-2 text-sm">
          <span className="text-[oklch(0.55_0.15_180)] mt-0.5 shrink-0">•</span>
          <span className="text-foreground">
            {item.fact}
            <CitationPill text={item.citation_text} />
          </span>
        </li>
      ))}
    </ul>
  );
}

// ── Tab types ─────────────────────────────────────────────────────────────────

type TabId = "faqs" | "glossary" | "timeline" | "key_facts";
const TABS: { id: TabId; label: string }[] = [
  { id: "faqs", label: "FAQ" },
  { id: "glossary", label: "Glossary" },
  { id: "timeline", label: "Timeline" },
  { id: "key_facts", label: "Key Facts" },
];

// ── Page ──────────────────────────────────────────────────────────────────────

export default function ScrollPage() {
  const [islandId, setIslandId] = React.useState<string | null>(null);
  const [scroll, setScroll] = React.useState<IslandScroll | null>(null);
  const [status, setStatus] = React.useState<ScholarStatus>("pending");
  const [loading, setLoading] = React.useState(false);
  const [triggering, setTriggering] = React.useState(false);
  const [downloading, setDownloading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [activeTab, setActiveTab] = React.useState<TabId>("faqs");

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

  // Load scroll when island changes
  React.useEffect(() => {
    if (!islandId) return;
    setLoading(true);
    setError(null);
    setScroll(null);

    getScroll(islandId)
      .then((s) => {
        setScroll(s);
        setStatus(s.status);
      })
      .catch((e: Error) => {
        if (e.message.startsWith("404")) {
          setStatus("pending");
        } else {
          setError(e.message);
        }
      })
      .finally(() => setLoading(false));
  }, [islandId]);

  // Poll while generating
  React.useEffect(() => {
    if (!islandId || (status !== "processing" && status !== "pending" && scroll !== null)) return;
    if (status !== "processing") return;

    const t = setTimeout(() => {
      getScroll(islandId)
        .then((s) => {
          setScroll(s);
          setStatus(s.status);
        })
        .catch(() => undefined);
    }, 5000);
    return () => clearTimeout(t);
  }, [islandId, status, scroll]);

  const handleTrigger = async () => {
    if (!islandId) return;
    setTriggering(true);
    setError(null);
    try {
      await triggerScroll(islandId);
      setStatus("processing");
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setTriggering(false);
    }
  };

  const handleDownload = async () => {
    if (!islandId) return;
    setDownloading(true);
    try {
      const blob = await downloadReport(islandId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `ohara-report-${islandId}.md`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e: unknown) {
      alert((e as Error).message);
    } finally {
      setDownloading(false);
    }
  };

  if (!islandId) {
    return (
      <div className="flex items-center justify-center h-full text-muted-foreground text-sm">
        Select an island from the sidebar to view the Island Scroll.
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

  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-3xl mx-auto px-6 py-6 space-y-6">
        {/* Header */}
        <div className="flex items-start justify-between gap-4">
          <div>
            <h1 className="text-lg font-semibold">Island Scroll</h1>
            <p className="text-xs text-muted-foreground mt-0.5">
              Island-wide knowledge synthesis — FAQ, glossary, timeline, and key facts.
            </p>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {/* Download report */}
            <button
              onClick={handleDownload}
              disabled={downloading || status !== "complete"}
              className={cn(
                "text-xs px-3 py-1.5 rounded border transition-colors",
                status !== "complete" || downloading
                  ? "opacity-40 cursor-not-allowed border-border text-muted-foreground"
                  : "border-border text-foreground hover:bg-muted",
              )}
            >
              {downloading ? "Exporting…" : "⬇ Expedition Report"}
            </button>

            {/* Generate/re-generate */}
            <button
              onClick={handleTrigger}
              disabled={triggering || status === "processing"}
              className={cn(
                "text-xs px-3 py-1.5 rounded border transition-colors",
                triggering || status === "processing"
                  ? "opacity-40 cursor-not-allowed border-border text-muted-foreground"
                  : "border-[oklch(0.55_0.15_180)] text-[oklch(0.55_0.15_180)] hover:bg-[oklch(0.55_0.15_180)]/10",
              )}
            >
              {triggering
                ? "Dispatching…"
                : status === "processing"
                ? "Generating…"
                : scroll
                ? "Re-generate"
                : "Generate Scroll"}
            </button>
          </div>
        </div>

        {/* Error */}
        {error && (
          <p className="text-sm text-red-600 border border-red-200 bg-red-50 rounded px-3 py-2">
            {error}
          </p>
        )}

        {/* Processing state */}
        {status === "processing" && (
          <div className="border border-amber-200 bg-amber-50 rounded-lg px-4 py-6 text-center">
            <p className="text-sm text-amber-700 font-medium">Robin is reading all the sources…</p>
            <p className="text-xs text-amber-600 mt-1">This may take a minute. The page will auto-refresh.</p>
          </div>
        )}

        {/* Empty state */}
        {!scroll && status !== "processing" && (
          <div className="border border-dashed border-border rounded-lg px-6 py-10 text-center">
            <p className="text-sm text-muted-foreground">No scroll generated yet.</p>
            <p className="text-xs text-muted-foreground mt-1">
              Click &ldquo;Generate Scroll&rdquo; above to synthesize the island&apos;s knowledge.
            </p>
          </div>
        )}

        {/* Scroll content */}
        {scroll && status === "complete" && (
          <div className="space-y-1">
            {/* Tabs */}
            <div className="flex gap-1 border-b border-border pb-0">
              {TABS.map((tab) => (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={cn(
                    "px-4 py-2 text-sm font-medium transition-colors -mb-px border-b-2",
                    activeTab === tab.id
                      ? "border-[oklch(0.55_0.15_180)] text-[oklch(0.55_0.15_180)]"
                      : "border-transparent text-muted-foreground hover:text-foreground",
                  )}
                >
                  {tab.label}
                </button>
              ))}
            </div>

            {/* Tab content */}
            <div className="pt-4">
              {activeTab === "faqs" && <FaqSection faqs={scroll.faqs} />}
              {activeTab === "glossary" && <GlossarySection glossary={scroll.glossary} />}
              {activeTab === "timeline" && <TimelineSection timeline={scroll.timeline} />}
              {activeTab === "key_facts" && <KeyFactsSection key_facts={scroll.key_facts} />}
            </div>

            {/* Scroll metadata */}
            <p className="text-xs text-muted-foreground pt-6 border-t border-border">
              Generated {new Date(scroll.created_at).toLocaleString()} · 
              {scroll.faqs?.length ?? 0} FAQs · {scroll.glossary?.length ?? 0} glossary terms · 
              {scroll.timeline?.length ?? 0} events · {scroll.key_facts?.length ?? 0} key facts
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
