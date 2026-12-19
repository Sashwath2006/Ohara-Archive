"use client";

import * as React from "react";
import { useParams } from "next/navigation";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { API_BASE } from "@/lib/api";

type IslandMeta = {
  island_id: string;
  name: string;
  description: string | null;
  share_token: string;
  expires_at: string;
};

type Source = {
  id: string;
  title: string;
  source_type: string;
  status: string;
  chunk_count: number;
};

type ChatMessage = {
  role: "user" | "assistant";
  content: string;
};

export default function SharedIslandPage() {
  const params = useParams<{ token: string }>();
  const token = params.token;

  const [meta, setMeta] = React.useState<IslandMeta | null>(null);
  const [sources, setSources] = React.useState<Source[]>([]);
  const [messages, setMessages] = React.useState<ChatMessage[]>([]);
  const [question, setQuestion] = React.useState("");
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const bottomRef = React.useRef<HTMLDivElement>(null);

  // Load island metadata + sources
  React.useEffect(() => {
    if (!token) return;

    async function load() {
      try {
        const [metaRes, srcRes] = await Promise.all([
          fetch(`${API_BASE}/api/shared/${token}`),
          fetch(`${API_BASE}/api/shared/${token}/sources`),
        ]);
        if (!metaRes.ok) {
          const body = await metaRes.json().catch(() => ({}));
          setError(body.detail ?? "Share link invalid or expired");
          return;
        }
        setMeta(await metaRes.json());
        if (srcRes.ok) setSources(await srcRes.json());
      } catch {
        setError("Could not load island — check your connection");
      }
    }

    load();
  }, [token]);

  React.useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!question.trim() || loading) return;

    const userMsg: ChatMessage = { role: "user", content: question };
    setMessages((prev) => [...prev, userMsg]);
    setQuestion("");
    setLoading(true);

    try {
      const res = await fetch(`${API_BASE}/api/shared/${token}/query`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: userMsg.content }),
      });

      if (!res.ok) throw new Error(await res.text());

      // Stream SSE response
      const reader = res.body?.getReader();
      const decoder = new TextDecoder();
      let assistantContent = "";

      setMessages((prev) => [...prev, { role: "assistant", content: "" }]);

      while (reader) {
        const { done, value } = await reader.read();
        if (done) break;
        const chunk = decoder.decode(value, { stream: true });
        for (const line of chunk.split("\n")) {
          if (line.startsWith("data: ")) {
            const payload = line.slice(6).trim();
            if (payload === "[DONE]") break;
            try {
              const { token: tok } = JSON.parse(payload);
              if (tok) {
                assistantContent += tok;
                setMessages((prev) => {
                  const updated = [...prev];
                  updated[updated.length - 1] = {
                    role: "assistant",
                    content: assistantContent,
                  };
                  return updated;
                });
              }
            } catch {
              // skip malformed events
            }
          }
        }
      }
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: `Error: ${err instanceof Error ? err.message : "Query failed"}`,
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  if (error) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background">
        <div className="max-w-md text-center space-y-3 p-6">
          <p className="text-4xl">🏴‍☠️</p>
          <h1 className="text-xl font-bold">Share Link Expired or Invalid</h1>
          <p className="text-sm text-muted-foreground">{error}</p>
        </div>
      </div>
    );
  }

  if (!meta) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background">
        <p className="text-sm text-muted-foreground animate-pulse">Loading island…</p>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background flex flex-col">
      {/* Header */}
      <header className="border-b border-border px-6 py-4 flex items-center justify-between bg-background">
        <div className="flex items-center gap-3">
          <span className="font-bold text-sm tracking-tight">Ohara Archive</span>
          <span className="text-muted-foreground text-sm">·</span>
          <span className="font-medium text-sm">{meta.name}</span>
          <Badge variant="outline" className="text-xs font-normal">Shared View</Badge>
        </div>
        <p className="text-xs text-muted-foreground">
          Expires {new Date(meta.expires_at).toLocaleDateString()}
        </p>
      </header>

      <div className="flex flex-1 overflow-hidden">
        {/* Sources sidebar */}
        <aside className="w-56 border-r border-border p-4 overflow-y-auto shrink-0 hidden md:block">
          <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground mb-3">
            Sources ({sources.length})
          </p>
          <ul className="space-y-2">
            {sources.map((s) => (
              <li key={s.id} className="flex flex-col gap-0.5">
                <span className="text-xs font-medium truncate" title={s.title}>
                  {s.title}
                </span>
                <span className="text-xs text-muted-foreground">
                  {s.chunk_count} chunks
                </span>
              </li>
            ))}
            {sources.length === 0 && (
              <li className="text-xs text-muted-foreground">No sources yet</li>
            )}
          </ul>
        </aside>

        {/* Chat area */}
        <div className="flex flex-col flex-1 overflow-hidden">
          {/* Messages */}
          <div className="flex-1 overflow-y-auto p-6 space-y-4">
            {messages.length === 0 && (
              <div className="flex flex-col items-center justify-center h-full text-center space-y-2">
                <p className="text-3xl">📖</p>
                <p className="font-medium text-sm">Ask anything about this island</p>
                {meta.description && (
                  <p className="text-xs text-muted-foreground max-w-xs">{meta.description}</p>
                )}
              </div>
            )}
            {messages.map((msg, i) => (
              <div
                key={i}
                className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
              >
                <div
                  className={`max-w-[70%] rounded-xl px-4 py-2.5 text-sm whitespace-pre-wrap ${
                    msg.role === "user"
                      ? "bg-[oklch(0.55_0.15_180)] text-white"
                      : "bg-muted text-foreground border border-border"
                  }`}
                >
                  {msg.content}
                  {msg.role === "assistant" && loading && i === messages.length - 1 && (
                    <span className="animate-pulse">▋</span>
                  )}
                </div>
              </div>
            ))}
            <div ref={bottomRef} />
          </div>

          {/* Input */}
          <div className="border-t border-border p-4">
            <form onSubmit={handleSubmit} className="flex gap-2">
              <input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask a question about this island…"
                disabled={loading}
                className="flex-1 rounded-lg border border-border bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-[oklch(0.55_0.15_180)] disabled:opacity-50"
              />
              <Button type="submit" disabled={loading || !question.trim()} size="sm">
                {loading ? "…" : "Ask"}
              </Button>
            </form>
            <p className="text-xs text-muted-foreground mt-2 text-center">
              Read-only shared view — sign in to create your own islands
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
