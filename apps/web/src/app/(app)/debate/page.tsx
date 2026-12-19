"use client";

/**
 * /debate — Scholar's Debate: Robin × Nami audio discussion of the island's content.
 * Shows the script transcript + an HTML5 audio player when generation is complete.
 */

import * as React from "react";
import { API_BASE } from "@/lib/api";
import { cn } from "@/lib/utils";

// ── Types ──────────────────────────────────────────────────────────────────────

type DebateStatus = "pending" | "processing" | "tts" | "complete" | "error";

interface DebateScriptLine {
  speaker: "robin" | "nami";
  text: string;
}

interface Debate {
  id: string;
  island_id: string;
  status: DebateStatus;
  script: DebateScriptLine[];
  audio_url: string | null;
  error_message: string | null;
  created_at: string;
}

// ── API helpers ────────────────────────────────────────────────────────────────

async function triggerDebate(islandId: string): Promise<{ task_id: string; status: string }> {
  const res = await fetch(`${API_BASE}/api/islands/${islandId}/debate`, { method: "POST" });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

async function getDebate(islandId: string): Promise<Debate> {
  const res = await fetch(`${API_BASE}/api/islands/${islandId}/debate`);
  if (!res.ok) {
    const err = await res.text();
    throw Object.assign(new Error(err), { status: res.status });
  }
  return res.json();
}

// ── Speaker card ───────────────────────────────────────────────────────────────

const SPEAKER_META = {
  robin: {
    name: "Nico Robin",
    role: "Scholar & Archaeologist",
    avatar: "🕵🏻‍♀️",
    cls: "bg-indigo-50 border-indigo-200",
    nameColor: "text-indigo-800",
    side: "left",
  },
  nami: {
    name: "Nami",
    role: "Navigator & Strategist",
    avatar: "🗺️",
    cls: "bg-teal-50 border-teal-200",
    nameColor: "text-teal-800",
    side: "right",
  },
} as const;

function ScriptLine({ line, index }: { line: DebateScriptLine; index: number }) {
  const meta = SPEAKER_META[line.speaker];
  const isRight = meta.side === "right";

  return (
    <div
      className={cn("flex gap-3 animate-in fade-in-0 slide-in-from-bottom-2", isRight && "flex-row-reverse")}
      style={{ animationDelay: `${index * 40}ms` }}
    >
      {/* Avatar */}
      <div className="shrink-0 w-9 h-9 rounded-full border border-border bg-muted flex items-center justify-center text-lg select-none">
        {meta.avatar}
      </div>

      {/* Bubble */}
      <div className={cn("max-w-[72%] rounded-xl border px-4 py-3", meta.cls)}>
        <p className={cn("text-xs font-semibold mb-1", meta.nameColor)}>
          {meta.name} · <span className="font-normal opacity-70">{meta.role}</span>
        </p>
        <p className="text-sm text-foreground leading-relaxed">{line.text}</p>
      </div>
    </div>
  );
}

// ── Status indicator ───────────────────────────────────────────────────────────

function StatusPill({ status }: { status: DebateStatus }) {
  const map: Record<DebateStatus, { label: string; cls: string }> = {
    pending: { label: "Pending", cls: "bg-muted text-muted-foreground" },
    processing: { label: "Writing script…", cls: "bg-amber-100 text-amber-700 border-amber-200" },
    tts: { label: "Recording voices…", cls: "bg-violet-100 text-violet-700 border-violet-200" },
    complete: { label: "Ready", cls: "bg-emerald-100 text-emerald-700 border-emerald-200" },
    error: { label: "Error", cls: "bg-red-100 text-red-700 border-red-200" },
  };
  const { label, cls } = map[status];
  return (
    <span className={cn("inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border", cls)}>
      {label}
    </span>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────────

export default function DebatePage() {
  const [islandId, setIslandId] = React.useState<string | null>(null);
  const [debate, setDebate] = React.useState<Debate | null>(null);
  const [status, setStatus] = React.useState<DebateStatus>("pending");
  const [loading, setLoading] = React.useState(false);
  const [triggering, setTriggering] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const audioRef = React.useRef<HTMLAudioElement>(null);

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

  // Load debate when island changes
  React.useEffect(() => {
    if (!islandId) return;
    setLoading(true);
    setError(null);
    setDebate(null);

    getDebate(islandId)
      .then((d) => {
        setDebate(d);
        setStatus(d.status);
      })
      .catch((e: Error & { status?: number }) => {
        if (e.status === 404) {
          setStatus("pending");
        } else {
          setError(e.message);
        }
      })
      .finally(() => setLoading(false));
  }, [islandId]);

  // Poll while generating / TTS
  React.useEffect(() => {
    if (!islandId || (status !== "processing" && status !== "tts")) return;

    const t = setTimeout(() => {
      getDebate(islandId)
        .then((d) => {
          setDebate(d);
          setStatus(d.status);
        })
        .catch(() => undefined);
    }, 5000);
    return () => clearTimeout(t);
  }, [islandId, status]);

  const handleTrigger = async () => {
    if (!islandId) return;
    setTriggering(true);
    setError(null);
    try {
      await triggerDebate(islandId);
      setStatus("processing");
      setDebate(null);
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setTriggering(false);
    }
  };

  if (!islandId) {
    return (
      <div className="flex items-center justify-center h-full text-muted-foreground text-sm">
        Select an island from the sidebar to generate a debate.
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

  const isGenerating = status === "processing" || status === "tts";

  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-2xl mx-auto px-6 py-6 space-y-6">

        {/* Header */}
        <div className="flex items-start justify-between gap-4">
          <div>
            <h1 className="text-lg font-semibold">Scholar&apos;s Debate</h1>
            <p className="text-xs text-muted-foreground mt-0.5">
              Robin & Nami discuss the island&apos;s knowledge — script + TTS audio.
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {debate && <StatusPill status={status} />}
            <button
              onClick={handleTrigger}
              disabled={triggering || isGenerating}
              className={cn(
                "text-xs px-3 py-1.5 rounded border transition-colors",
                triggering || isGenerating
                  ? "opacity-40 cursor-not-allowed border-border text-muted-foreground"
                  : "border-[oklch(0.55_0.15_180)] text-[oklch(0.55_0.15_180)] hover:bg-[oklch(0.55_0.15_180)]/10",
              )}
            >
              {triggering
                ? "Dispatching…"
                : isGenerating
                ? status === "processing"
                  ? "Writing script…"
                  : "Recording audio…"
                : debate
                ? "Re-generate"
                : "Generate Debate"}
            </button>
          </div>
        </div>

        {/* Error */}
        {error && (
          <p className="text-sm text-red-600 border border-red-200 bg-red-50 rounded px-3 py-2">
            {error}
          </p>
        )}

        {/* Generating state */}
        {isGenerating && (
          <div className="border border-amber-200 bg-amber-50 rounded-xl px-6 py-10 text-center space-y-1">
            <p className="text-sm text-amber-700 font-medium">
              {status === "processing" ? "Robin is preparing the script…" : "Recording Robin & Nami…"}
            </p>
            <p className="text-xs text-amber-600">This takes about 30–60 seconds. Hang tight.</p>
          </div>
        )}

        {/* Empty state */}
        {!debate && !isGenerating && status === "pending" && (
          <div className="border border-dashed border-border rounded-xl px-8 py-14 text-center space-y-2">
            <p className="text-2xl">🎙️</p>
            <p className="text-sm font-medium">No debate yet</p>
            <p className="text-xs text-muted-foreground">
              Click &ldquo;Generate Debate&rdquo; and Robin will explain the island to Nami — with real voices.
            </p>
          </div>
        )}

        {/* Audio player */}
        {debate?.status === "complete" && debate.audio_url && (
          <div className="border border-border rounded-xl p-4 bg-card space-y-3">
            <div className="flex items-center gap-2">
              <span className="text-sm font-medium">🎧 Audio Overview</span>
              <span className="text-xs text-muted-foreground">
                {debate.script.length} turns · generated {new Date(debate.created_at).toLocaleString()}
              </span>
            </div>
            <audio
              ref={audioRef}
              controls
              className="w-full h-10"
              src={`${API_BASE}${debate.audio_url}`}
              preload="metadata"
            />
          </div>
        )}

        {/* Transcript */}
        {debate && debate.script.length > 0 && (
          <div className="space-y-1">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Transcript
            </h2>
            <div className="space-y-4 pt-2">
              {debate.script.map((line, i) => (
                <ScriptLine key={i} line={line} index={i} />
              ))}
            </div>
          </div>
        )}

        {/* Script-only state (tts in progress) */}
        {debate && debate.script.length > 0 && status === "tts" && (
          <div className="border border-violet-200 bg-violet-50 rounded-lg px-4 py-3 text-center">
            <p className="text-xs text-violet-700">
              Script ready · Recording audio in the background — refresh in a moment.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
