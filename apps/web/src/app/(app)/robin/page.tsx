"use client";

import { useEffect, useRef, useState } from "react";
import { getIslandId } from "@/lib/api";
import Link from "next/link";

// ── Types ────────────────────────────────────────────────────────────────────

interface ResearchEvent {
  type: string;
  message: string;
  questions?: string[];
  url?: string;
  source_id?: string;
}

interface RobinRun {
  id: string;
  island_id: string;
  topic: string;
  status: "pending" | "processing" | "complete" | "error";
  events: ResearchEvent[];
  sources_added: number;
  error_message?: string;
  created_at: string;
  updated_at: string;
}

// ── API ───────────────────────────────────────────────────────────────────────

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:4000";

async function triggerRobin(
  islandId: string,
  topic: string,
): Promise<{ robin_id: string; task_id: string }> {
  const r = await fetch(`${API}/api/islands/${islandId}/robin`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ topic }),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

async function fetchRobinRun(
  islandId: string,
  robinId: string,
): Promise<RobinRun> {
  const r = await fetch(`${API}/api/islands/${islandId}/robin/${robinId}`);
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

async function fetchRobinList(islandId: string): Promise<RobinRun[]> {
  const r = await fetch(`${API}/api/islands/${islandId}/robin`);
  if (!r.ok) return [];
  return r.json();
}

// ── Event icon ────────────────────────────────────────────────────────────────

function eventIcon(type: string): string {
  const map: Record<string, string> = {
    plan: "🗺️",
    questions: "❓",
    search: "🔍",
    results: "📄",
    rank: "⚖️",
    ingest: "📥",
    complete: "✅",
    error: "❌",
    warn: "⚠️",
  };
  return map[type] ?? "•";
}

// ── Single run component ──────────────────────────────────────────────────────

function RunCard({ run }: { run: RobinRun }) {
  const [open, setOpen] = useState(false);

  return (
    <div className="border border-border rounded-lg p-4 text-sm">
      <div
        className="flex items-start justify-between cursor-pointer gap-2"
        onClick={() => setOpen((v) => !v)}
      >
        <div className="flex-1 min-w-0">
          <p className="font-semibold truncate">{run.topic}</p>
          <p className="text-muted-foreground text-xs mt-0.5">
            {new Date(run.created_at).toLocaleString()} ·{" "}
            {run.sources_added} source{run.sources_added !== 1 ? "s" : ""} added
          </p>
        </div>
        <span
          className={`text-xs px-2 py-0.5 rounded-full border flex-shrink-0 ${
            run.status === "complete"
              ? "border-emerald-300 text-emerald-700 bg-emerald-50"
              : run.status === "error"
              ? "border-red-300 text-red-700 bg-red-50"
              : "border-indigo-300 text-indigo-700 bg-indigo-50"
          }`}
        >
          {run.status}
        </span>
      </div>

      {open && (
        <div className="mt-3 border-t border-border pt-3 space-y-1.5 max-h-64 overflow-y-auto">
          {run.events.map((ev, i) => (
            <div key={i} className="flex gap-2 text-xs">
              <span className="flex-shrink-0">{eventIcon(ev.type)}</span>
              <span className="text-muted-foreground">{ev.message}</span>
            </div>
          ))}
          {run.events.length === 0 && (
            <p className="text-xs text-muted-foreground italic">No events yet.</p>
          )}
        </div>
      )}
    </div>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────

export default function RobinPage() {
  const [islandId, setIslandId] = useState<string | null>(null);
  const [topic, setTopic] = useState("");
  const [runs, setRuns] = useState<RobinRun[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [status, setStatus] = useState<
    "idle" | "starting" | "polling" | "done" | "error"
  >("idle");
  const [error, setError] = useState("");
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const eventsEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const id = getIslandId();
    setIslandId(id);
    if (!id) return;
    fetchRobinList(id).then(setRuns).catch(() => {});
  }, []);

  useEffect(() => {
    eventsEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [runs]);

  const startResearch = async () => {
    if (!islandId || !topic.trim()) return;
    setStatus("starting");
    setError("");
    try {
      const { robin_id } = await triggerRobin(islandId, topic.trim());
      setActiveId(robin_id);
      setStatus("polling");

      pollRef.current = setInterval(async () => {
        try {
          const run = await fetchRobinRun(islandId, robin_id);
          setRuns((prev) => {
            const idx = prev.findIndex((r) => r.id === robin_id);
            if (idx >= 0) {
              const updated = [...prev];
              updated[idx] = run;
              return updated;
            }
            return [run, ...prev];
          });

          if (run.status === "complete" || run.status === "error") {
            clearInterval(pollRef.current!);
            setStatus(run.status === "complete" ? "done" : "error");
            if (run.error_message) setError(run.error_message);
          }
        } catch {
          // keep polling
        }
      }, 3000);
    } catch (e: unknown) {
      setStatus("error");
      setError(e instanceof Error ? e.message : "Unknown error");
    }
  };

  useEffect(() => () => { if (pollRef.current) clearInterval(pollRef.current); }, []);

  const activeRun = runs.find((r) => r.id === activeId);

  if (!islandId) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[60vh] gap-4">
        <p className="text-muted-foreground text-sm">
          No island selected.{" "}
          <Link href="/islands" className="underline">
            Choose an island
          </Link>{" "}
          first.
        </p>
      </div>
    );
  }

  return (
    <div className="flex flex-col h-full gap-5 p-6 max-w-4xl mx-auto">
      {/* Header */}
      <div>
        <h1 className="text-xl font-bold tracking-tight">🤿 Robin Mode</h1>
        <p className="text-muted-foreground text-sm mt-0.5">
          Autonomous research — Robin searches the web and auto-ingests the best sources
        </p>
      </div>

      {/* Input */}
      <div className="flex gap-3 items-stretch">
        <input
          type="text"
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && startResearch()}
          placeholder="Enter a research topic (e.g. Devil Fruits and Haki)"
          disabled={status === "starting" || status === "polling"}
          className="flex-1 px-3 py-2 text-sm border border-border rounded-md bg-white placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-black disabled:opacity-50"
        />
        <button
          onClick={startResearch}
          disabled={
            !topic.trim() || status === "starting" || status === "polling"
          }
          className="px-5 py-2 text-sm font-semibold border border-black rounded-md bg-black text-white hover:bg-zinc-800 disabled:opacity-50 disabled:cursor-not-allowed transition"
        >
          {status === "starting"
            ? "Launching…"
            : status === "polling"
            ? "Researching…"
            : "Research"}
        </button>
      </div>

      {error && (
        <div className="text-sm text-red-600 border border-red-200 bg-red-50 rounded-md px-3 py-2">
          {error}
        </div>
      )}

      {/* Active run events */}
      {activeRun && (
        <div className="border border-indigo-200 bg-indigo-50 rounded-lg p-4">
          <p className="text-sm font-semibold text-indigo-900 mb-2">
            🏃 Live — {activeRun.topic}
          </p>
          <div className="space-y-1.5 max-h-56 overflow-y-auto text-xs">
            {activeRun.events.map((ev, i) => (
              <div key={i} className="flex gap-2">
                <span className="flex-shrink-0">{eventIcon(ev.type)}</span>
                <span className="text-indigo-800">{ev.message}</span>
              </div>
            ))}
            {activeRun.status === "processing" && (
              <div className="flex gap-2 animate-pulse">
                <span>⏳</span>
                <span className="text-indigo-600">Thinking…</span>
              </div>
            )}
            {activeRun.status === "complete" && (
              <div className="mt-2 font-semibold text-emerald-700">
                ✅ Done — {activeRun.sources_added} source
                {activeRun.sources_added !== 1 ? "s" : ""} queued for ingest
              </div>
            )}
            <div ref={eventsEndRef} />
          </div>
        </div>
      )}

      {/* Past runs */}
      {runs.length > 0 && (
        <div>
          <h2 className="text-sm font-semibold mb-2">Research history</h2>
          <div className="space-y-2">
            {runs.map((r) => (
              <RunCard key={r.id} run={r} />
            ))}
          </div>
        </div>
      )}

      {runs.length === 0 && status === "idle" && (
        <div className="flex-1 flex items-center justify-center border border-dashed border-border rounded-lg min-h-[200px]">
          <div className="text-center text-muted-foreground">
            <p className="text-4xl mb-3">📚</p>
            <p className="text-sm">
              Enter a topic above and Robin will search the web,<br />
              pick the best sources, and auto-ingest them.
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
