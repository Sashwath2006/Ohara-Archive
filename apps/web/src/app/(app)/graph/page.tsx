"use client";

import { useEffect, useRef, useState } from "react";
import { getIslandId } from "@/lib/api";
import Link from "next/link";

// ── Types ────────────────────────────────────────────────────────────────────

interface GraphNode {
  id: string;
  label: string;
  sources: string[];
}

interface GraphEdge {
  id: string;
  source: string;
  target: string;
  label: string;
  color: string;
}

interface KnowledgeGraph {
  id: string;
  island_id: string;
  status: string;
  nodes: GraphNode[];
  edges: GraphEdge[];
  error_message?: string;
  updated_at: string;
}

type LayoutNode = GraphNode & { x: number; y: number };

// ── API ───────────────────────────────────────────────────────────────────────

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:4000";

async function triggerGraph(islandId: string): Promise<{ task_id: string }> {
  const r = await fetch(`${API}/api/islands/${islandId}/graph`, {
    method: "POST",
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

async function fetchGraph(islandId: string): Promise<KnowledgeGraph> {
  const r = await fetch(`${API}/api/islands/${islandId}/graph`);
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

// ── Force layout (simple spring) ─────────────────────────────────────────────

function computeLayout(
  nodes: GraphNode[],
  edges: GraphEdge[],
  W: number,
  H: number,
): LayoutNode[] {
  if (!nodes.length) return [];
  const cx = W / 2;
  const cy = H / 2;
  const radius = Math.min(W, H) * 0.38;

  const pos: Record<string, { x: number; y: number }> = {};
  nodes.forEach((n, i) => {
    const angle = (2 * Math.PI * i) / nodes.length - Math.PI / 2;
    pos[n.id] = {
      x: cx + radius * Math.cos(angle),
      y: cy + radius * Math.sin(angle),
    };
  });

  // 20 spring iterations
  for (let iter = 0; iter < 20; iter++) {
    // Repulsion
    for (let i = 0; i < nodes.length; i++) {
      for (let j = i + 1; j < nodes.length; j++) {
        const a = pos[nodes[i].id];
        const b = pos[nodes[j].id];
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const dist = Math.sqrt(dx * dx + dy * dy) || 1;
        const force = (5000 / (dist * dist)) * 0.5;
        a.x -= (dx / dist) * force;
        a.y -= (dy / dist) * force;
        b.x += (dx / dist) * force;
        b.y += (dy / dist) * force;
      }
    }
    // Attraction along edges
    for (const e of edges) {
      const a = pos[e.source];
      const b = pos[e.target];
      if (!a || !b) continue;
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const dist = Math.sqrt(dx * dx + dy * dy) || 1;
      const force = (dist - 100) * 0.03;
      a.x += (dx / dist) * force;
      a.y += (dy / dist) * force;
      b.x -= (dx / dist) * force;
      b.y -= (dy / dist) * force;
    }
    // Keep inside bounds
    for (const n of nodes) {
      const p = pos[n.id];
      p.x = Math.max(60, Math.min(W - 60, p.x));
      p.y = Math.max(40, Math.min(H - 40, p.y));
    }
  }

  return nodes.map((n) => ({ ...n, x: pos[n.id].x, y: pos[n.id].y }));
}

// ── Graph canvas ──────────────────────────────────────────────────────────────

function GraphCanvas({
  graph,
  onNodeClick,
  selected,
}: {
  graph: KnowledgeGraph;
  onNodeClick: (n: LayoutNode) => void;
  selected: string | null;
}) {
  const [dims, setDims] = useState({ w: 900, h: 560 });
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const obs = new ResizeObserver((entries) => {
      const { width, height } = entries[0].contentRect;
      setDims({ w: Math.max(width, 400), h: Math.max(height, 300) });
    });
    obs.observe(el);
    return () => obs.disconnect();
  }, []);

  const layoutNodes = computeLayout(graph.nodes, graph.edges, dims.w, dims.h);
  const posMap = Object.fromEntries(layoutNodes.map((n) => [n.id, n]));

  return (
    <div ref={containerRef} className="w-full h-full">
      <svg
        width={dims.w}
        height={dims.h}
        className="block"
        style={{ background: "transparent" }}
      >
        <defs>
          {/* arrowhead marker per color */}
          {graph.edges.map((e) => (
            <marker
              key={`marker-${e.id}`}
              id={`arrow-${e.id}`}
              markerWidth="8"
              markerHeight="8"
              refX="20"
              refY="3"
              orient="auto"
            >
              <path d="M0,0 L0,6 L8,3 z" fill={e.color} />
            </marker>
          ))}
        </defs>

        {/* Edges */}
        {graph.edges.map((e) => {
          const a = posMap[e.source];
          const b = posMap[e.target];
          if (!a || !b) return null;
          const mx = (a.x + b.x) / 2;
          const my = (a.y + b.y) / 2;
          return (
            <g key={e.id}>
              <line
                x1={a.x}
                y1={a.y}
                x2={b.x}
                y2={b.y}
                stroke={e.color}
                strokeWidth={1.5}
                strokeOpacity={0.7}
                markerEnd={`url(#arrow-${e.id})`}
              />
              <text
                x={mx}
                y={my - 4}
                fontSize="9"
                fill={e.color}
                textAnchor="middle"
                className="select-none"
              >
                {e.label}
              </text>
            </g>
          );
        })}

        {/* Nodes */}
        {layoutNodes.map((n) => {
          const isSelected = selected === n.id;
          const r = 22;
          return (
            <g
              key={n.id}
              transform={`translate(${n.x},${n.y})`}
              onClick={() => onNodeClick(n)}
              className="cursor-pointer"
            >
              <circle
                r={r}
                fill={isSelected ? "#6366f1" : "#fff"}
                stroke={isSelected ? "#6366f1" : "#18181b"}
                strokeWidth={isSelected ? 2.5 : 1.5}
              />
              <text
                textAnchor="middle"
                dominantBaseline="middle"
                fontSize="10"
                fontWeight={isSelected ? "700" : "500"}
                fill={isSelected ? "#fff" : "#18181b"}
                className="select-none"
                style={{ pointerEvents: "none" }}
              >
                {n.label.length > 10 ? n.label.slice(0, 9) + "…" : n.label}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────

export default function GraphPage() {
  const [islandId, setIslandId] = useState<string | null>(null);
  const [graph, setGraph] = useState<KnowledgeGraph | null>(null);
  const [selected, setSelected] = useState<LayoutNode | null>(null);
  const [status, setStatus] = useState<
    "idle" | "building" | "polling" | "done" | "error"
  >("idle");
  const [error, setError] = useState("");
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    const id = getIslandId();
    setIslandId(id);
    if (!id) return;

    // Try to load existing graph
    fetchGraph(id)
      .then((g) => {
        setGraph(g);
        setStatus(g.status === "complete" ? "done" : "idle");
      })
      .catch(() => setStatus("idle"));
  }, []);

  const startBuild = async () => {
    if (!islandId) return;
    setStatus("building");
    setError("");
    setSelected(null);
    try {
      await triggerGraph(islandId);
      setStatus("polling");
      pollRef.current = setInterval(async () => {
        try {
          const g = await fetchGraph(islandId);
          if (g.status === "complete") {
            clearInterval(pollRef.current!);
            setGraph(g);
            setStatus("done");
          } else if (g.status === "error") {
            clearInterval(pollRef.current!);
            setError(g.error_message ?? "Graph build failed");
            setStatus("error");
          }
        } catch {
          // keep polling
        }
      }, 4000);
    } catch (e: unknown) {
      setStatus("error");
      setError(e instanceof Error ? e.message : "Unknown error");
    }
  };

  useEffect(() => () => { if (pollRef.current) clearInterval(pollRef.current); }, []);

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
    <div className="flex flex-col h-full gap-4 p-6">
      {/* Header */}
      <div className="flex items-center justify-between flex-shrink-0">
        <div>
          <h1 className="text-xl font-bold tracking-tight">
            🗺️ Knowledge Web
          </h1>
          <p className="text-muted-foreground text-sm mt-0.5">
            Concept graph extracted from island sources
          </p>
        </div>
        <button
          onClick={startBuild}
          disabled={status === "building" || status === "polling"}
          className="px-4 py-2 text-sm font-semibold border border-black rounded-md bg-white hover:bg-zinc-50 disabled:opacity-50 disabled:cursor-not-allowed transition"
        >
          {status === "polling" ? "Building…" : status === "done" && graph ? "Rebuild" : "Build Graph"}
        </button>
      </div>

      {/* Status bar */}
      {error && (
        <div className="text-sm text-red-600 border border-red-200 bg-red-50 rounded-md px-3 py-2">
          {error}
        </div>
      )}
      {status === "polling" && (
        <div className="text-sm text-muted-foreground animate-pulse">
          Robin is weaving the web of knowledge…
        </div>
      )}

      {/* Main layout */}
      {graph && graph.status === "complete" ? (
        <div className="flex gap-4 flex-1 min-h-0">
          {/* Canvas */}
          <div className="flex-1 border border-border rounded-lg overflow-hidden min-h-0">
            <GraphCanvas
              graph={graph}
              selected={selected?.id ?? null}
              onNodeClick={(n) => setSelected((prev) => prev?.id === n.id ? null : n)}
            />
          </div>

          {/* Side panel */}
          <div className="w-64 flex-shrink-0 flex flex-col gap-3">
            {/* Legend */}
            <div className="border border-border rounded-lg p-3 text-xs">
              <p className="font-semibold mb-2">Relationship types</p>
              {[
                { label: "supports", color: "#10b981" },
                { label: "contradicts", color: "#ef4444" },
                { label: "extends", color: "#6366f1" },
                { label: "defines", color: "#f59e0b" },
                { label: "relates_to", color: "#64748b" },
              ].map(({ label, color }) => (
                <div key={label} className="flex items-center gap-2 mt-1">
                  <span
                    className="inline-block w-3 h-3 rounded-full flex-shrink-0"
                    style={{ background: color }}
                  />
                  <span className="text-muted-foreground">{label}</span>
                </div>
              ))}
            </div>

            {/* Stats */}
            <div className="border border-border rounded-lg p-3 text-xs">
              <p className="font-semibold mb-1">Stats</p>
              <p className="text-muted-foreground">{graph.nodes.length} concepts</p>
              <p className="text-muted-foreground">{graph.edges.length} relationships</p>
              <p className="text-muted-foreground mt-1">
                Built {new Date(graph.updated_at).toLocaleString()}
              </p>
            </div>

            {/* Selected node info */}
            {selected && (
              <div className="border border-indigo-300 bg-indigo-50 rounded-lg p-3 text-xs">
                <p className="font-semibold text-indigo-900 mb-1">{selected.label}</p>
                {selected.sources.length > 0 && (
                  <>
                    <p className="text-indigo-700 mb-1">Found in:</p>
                    {selected.sources.map((s) => (
                      <p key={s} className="text-indigo-600 font-mono truncate">
                        {s.slice(0, 20)}…
                      </p>
                    ))}
                  </>
                )}
                {/* Connected edges */}
                <p className="text-indigo-700 mt-2 mb-1">Connections:</p>
                {graph.edges
                  .filter((e) => e.source === selected.id || e.target === selected.id)
                  .slice(0, 5)
                  .map((e) => {
                    const other = e.source === selected.id ? e.target : e.source;
                    const otherNode = graph.nodes.find((n) => n.id === other);
                    const dir = e.source === selected.id ? "→" : "←";
                    return (
                      <p key={e.id} className="text-indigo-600">
                        {dir} <span style={{ color: e.color }}>{e.label}</span>{" "}
                        {otherNode?.label ?? other.slice(0, 8)}
                      </p>
                    );
                  })}
              </div>
            )}
          </div>
        </div>
      ) : (
        <div className="flex-1 flex items-center justify-center border border-dashed border-border rounded-lg">
          <div className="text-center text-muted-foreground">
            <p className="text-4xl mb-3">🌐</p>
            <p className="text-sm">
              {status === "idle"
                ? 'Click "Build Graph" to extract the knowledge web from island sources.'
                : status === "building"
                ? "Triggering graph build…"
                : "Waiting for Robin to finish…"}
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
