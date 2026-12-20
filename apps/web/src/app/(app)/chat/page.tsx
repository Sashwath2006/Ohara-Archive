"use client";

import * as React from "react";
import { Send, Loader2, AlertCircle, BookOpen, User, Bot } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import { queryStream, type Citation, type SSEEvent } from "@/lib/api";

// ── Citation chip ─────────────────────────────────────────────────────────────

function CitationChip({
  num,
  citation,
  onClick,
  active,
}: {
  num: number;
  citation: Citation;
  onClick: () => void;
  active: boolean;
}) {
  return (
    <button
      onClick={onClick}
      className={cn(
        "inline-flex items-center justify-center w-5 h-5 rounded text-[10px] font-mono font-bold transition-colors align-super ml-0.5",
        active
          ? "bg-[oklch(0.55_0.15_180)] text-white"
          : "bg-[oklch(0.55_0.15_180)]/15 text-[oklch(0.55_0.15_180)] hover:bg-[oklch(0.55_0.15_180)]/30",
      )}
      title={citation.title}
    >
      {num}
    </button>
  );
}

// ── Citation panel ────────────────────────────────────────────────────────────

function CitationPanel({ citations, activeCitation }: { citations: Citation[]; activeCitation: number | null }) {
  if (!citations.length) return null;
  return (
    <div className="border-t border-border bg-muted/30 px-5 py-4 shrink-0">
      <p className="text-[10px] font-mono uppercase tracking-widest text-muted-foreground mb-3">
        Sources ({citations.length})
      </p>
      <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
        {citations.map((c, i) => (
          <div
            key={c.source_id + i}
            className={cn(
              "rounded-md border px-3 py-2 text-xs transition-colors",
              activeCitation === i + 1
                ? "border-[oklch(0.55_0.15_180)] bg-[oklch(0.55_0.15_180)]/5"
                : "border-border bg-background",
            )}
          >
            <div className="flex items-start gap-2">
              <span className="font-mono font-bold text-[oklch(0.55_0.15_180)] shrink-0">[{i + 1}]</span>
              <div className="min-w-0">
                <p className="font-medium text-foreground truncate">{c.title}</p>
                {(c.page || c.section) && (
                  <p className="text-muted-foreground">
                    {c.section && <span>{c.section}</span>}
                    {c.section && c.page && " · "}
                    {c.page && <span>p.{c.page}</span>}
                  </p>
                )}
                <p className="text-muted-foreground mt-1 line-clamp-2">{c.snippet}</p>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

// ── Message types ─────────────────────────────────────────────────────────────

interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  streaming?: boolean;
}

// Render assistant content with citation chips inline
// Pattern: [1], [2], etc. get replaced with CitationChip
function AssistantContent({
  content,
  citations,
  activeCitation,
  setActiveCitation,
}: {
  content: string;
  citations: Citation[];
  activeCitation: number | null;
  setActiveCitation: (n: number | null) => void;
}) {
  // Split on [N] citation markers
  const parts = content.split(/(\[\d+\])/g);
  return (
    <span>
      {parts.map((part, i) => {
        const match = part.match(/^\[(\d+)\]$/);
        if (match) {
          const num = parseInt(match[1], 10);
          const citation = citations[num - 1];
          if (citation) {
            return (
              <CitationChip
                key={i}
                num={num}
                citation={citation}
                active={activeCitation === num}
                onClick={() => setActiveCitation(activeCitation === num ? null : num)}
              />
            );
          }
        }
        return <span key={i}>{part}</span>;
      })}
    </span>
  );
}

// ── Empty state ───────────────────────────────────────────────────────────────

function EmptyState({ noIsland }: { noIsland: boolean }) {
  return (
    <div className="flex flex-col items-center justify-center h-full gap-4 text-center px-8">
      <div className="w-12 h-12 rounded-full bg-[oklch(0.55_0.15_180)]/10 flex items-center justify-center">
        <BookOpen className="w-6 h-6 text-[oklch(0.55_0.15_180)]" />
      </div>
      {noIsland ? (
        <>
          <p className="text-sm font-medium">No island selected</p>
          <p className="text-xs text-muted-foreground max-w-xs">
            Create or select an island in the sidebar, then upload some sources on the Upload page before chatting.
          </p>
        </>
      ) : (
        <>
          <p className="text-sm font-medium">Ask a question</p>
          <p className="text-xs text-muted-foreground max-w-xs">
            Your answer will be grounded in the sources you've uploaded to this island, with inline citations.
          </p>
        </>
      )}
    </div>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────

export default function ChatPage() {
  const [islandId, setIslandId] = React.useState<string | null>(null);
  const [conversationId, setConversationId] = React.useState<string | null>(null);
  const [messages, setMessages] = React.useState<Message[]>([]);
  const [input, setInput] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [activeCitation, setActiveCitation] = React.useState<number | null>(null);

  const bottomRef = React.useRef<HTMLDivElement>(null);
  const abortRef = React.useRef<AbortController | null>(null);
  const inputRef = React.useRef<HTMLTextAreaElement>(null);

  // Read islandId from sessionStorage
  React.useEffect(() => {
    const id = sessionStorage.getItem("ohara_island_id");
    if (id) setIslandId(id);

    const handler = () => {
      const newId = sessionStorage.getItem("ohara_island_id");
      setIslandId(newId);
      // Reset conversation when island changes
      setMessages([]);
      setConversationId(null);
    };
    window.addEventListener("storage", handler);
    return () => window.removeEventListener("storage", handler);
  }, []);

  // Prefill from briefings page (ohara_prefill_question)
  React.useEffect(() => {
    const q = sessionStorage.getItem("ohara_prefill_question");
    if (q) {
      setInput(q);
      sessionStorage.removeItem("ohara_prefill_question");
      // Focus the textarea so the user can immediately hit Enter
      setTimeout(() => inputRef.current?.focus(), 50);
    }
  }, []);

  // Auto-scroll to bottom on new content
  React.useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const send = async () => {
    if (!islandId || !input.trim() || busy) return;
    setError(null);

    const userMsg: Message = {
      id: crypto.randomUUID(),
      role: "user",
      content: input.trim(),
      citations: [],
    };
    const assistantMsgId = crypto.randomUUID();
    const assistantMsg: Message = {
      id: assistantMsgId,
      role: "assistant",
      content: "",
      citations: [],
      streaming: true,
    };

    setMessages((prev) => [...prev, userMsg, assistantMsg]);
    setInput("");
    setBusy(true);
    setActiveCitation(null);

    abortRef.current = new AbortController();
    const citations: Citation[] = [];
    let tokenBuffer = "";

    try {
      await queryStream(
        islandId,
        userMsg.content,
        conversationId,
        (ev: SSEEvent) => {
          if (ev.type === "citation") {
            citations.push(ev.citation);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId ? { ...m, citations: [...citations] } : m,
              ),
            );
          } else if (ev.type === "token") {
            tokenBuffer += ev.token;
            const snap = tokenBuffer;
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId ? { ...m, content: snap } : m,
              ),
            );
          } else if (ev.type === "done") {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId ? { ...m, streaming: false } : m,
              ),
            );
          } else if (ev.type === "error") {
            setError(ev.detail);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? { ...m, streaming: false, content: m.content || "⚠ An error occurred." }
                  : m,
              ),
            );
          }
        },
        abortRef.current.signal,
      );
    } catch (e) {
      if ((e as Error).name !== "AbortError") {
        const msg = (e as Error).message ?? "Network error";
        setError(msg);
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMsgId
              ? { ...m, streaming: false, content: m.content || "⚠ Failed to get a response." }
              : m,
          ),
        );
      }
    } finally {
      setBusy(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  };

  // Last assistant message for citation panel
  const lastAssistant = [...messages].reverse().find((m) => m.role === "assistant");

  const noIsland = !islandId;

  return (
    <div className="flex flex-col h-full overflow-hidden">
      {/* Page header */}
      <div className="px-6 py-3.5 border-b border-border shrink-0 flex items-center justify-between">
        <div>
          <h1 className="text-sm font-semibold tracking-tight">Chat</h1>
          <p className="text-[11px] text-muted-foreground">Answers grounded in your island's sources</p>
        </div>
        {messages.length > 0 && (
          <Button
            variant="outline"
            size="sm"
            className="text-xs h-7"
            onClick={() => { setMessages([]); setConversationId(null); setActiveCitation(null); }}
          >
            New conversation
          </Button>
        )}
      </div>

      {/* Message list */}
      <div className="flex-1 overflow-y-auto px-6 py-6 space-y-6">
        {messages.length === 0 ? (
          <EmptyState noIsland={noIsland} />
        ) : (
          messages.map((msg) => (
            <div
              key={msg.id}
              className={cn("flex gap-3", msg.role === "user" ? "flex-row-reverse" : "flex-row")}
            >
              {/* Avatar */}
              <div
                className={cn(
                  "w-7 h-7 rounded-full flex items-center justify-center shrink-0 mt-0.5",
                  msg.role === "user"
                    ? "bg-foreground text-background"
                    : "bg-[oklch(0.55_0.15_180)]/15 text-[oklch(0.55_0.15_180)]",
                )}
              >
                {msg.role === "user"
                  ? <User className="w-3.5 h-3.5" />
                  : <Bot className="w-3.5 h-3.5" />}
              </div>

              {/* Bubble */}
              <div
                className={cn(
                  "max-w-[75%] rounded-xl px-4 py-3 text-sm leading-relaxed",
                  msg.role === "user"
                    ? "bg-foreground text-background rounded-tr-sm"
                    : "bg-muted border border-border rounded-tl-sm",
                )}
              >
                {msg.role === "assistant" ? (
                  <>
                    <AssistantContent
                      content={msg.content}
                      citations={msg.citations}
                      activeCitation={activeCitation}
                      setActiveCitation={setActiveCitation}
                    />
                    {msg.streaming && (
                      <span className="inline-block w-1.5 h-4 bg-[oklch(0.55_0.15_180)] animate-pulse ml-0.5 align-middle rounded-sm" />
                    )}
                    {msg.citations.length > 0 && !msg.streaming && (
                      <div className="mt-2 flex flex-wrap gap-1">
                        {msg.citations.map((c, i) => (
                          <CitationChip
                            key={i}
                            num={i + 1}
                            citation={c}
                            active={activeCitation === i + 1}
                            onClick={() => setActiveCitation(activeCitation === i + 1 ? null : i + 1)}
                          />
                        ))}
                        <span className="text-[10px] text-muted-foreground self-center ml-1">
                          {msg.citations.length} source{msg.citations.length !== 1 ? "s" : ""}
                        </span>
                      </div>
                    )}
                  </>
                ) : (
                  msg.content
                )}
              </div>
            </div>
          ))
        )}
        <div ref={bottomRef} />
      </div>

      {/* Citation panel for last assistant message */}
      {lastAssistant && lastAssistant.citations.length > 0 && (
        <CitationPanel citations={lastAssistant.citations} activeCitation={activeCitation} />
      )}

      {/* Error bar */}
      {error && (
        <div className="mx-6 mb-2 flex items-center gap-2 text-xs text-red-700 bg-red-50 border border-red-200 rounded px-3 py-2 shrink-0">
          <AlertCircle className="w-3.5 h-3.5 shrink-0" />
          {error}
          <button onClick={() => setError(null)} className="ml-auto text-red-500 hover:text-red-700">✕</button>
        </div>
      )}

      {/* Input bar */}
      <div className="px-6 pb-6 pt-3 shrink-0 border-t border-border bg-background">
        <div className="flex gap-2 items-end">
          <Textarea
            ref={inputRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={noIsland ? "Select an island to start chatting…" : "Ask anything about your sources… (Enter to send, Shift+Enter for newline)"}
            disabled={noIsland || busy}
            className="flex-1 min-h-[52px] max-h-40 resize-none text-sm"
            rows={2}
          />
          <Button
            onClick={send}
            disabled={noIsland || busy || !input.trim()}
            className="h-9 w-9 p-0 bg-[oklch(0.55_0.15_180)] hover:bg-[oklch(0.48_0.15_180)] text-white shrink-0"
          >
            {busy
              ? <Loader2 className="w-4 h-4 animate-spin" />
              : <Send className="w-4 h-4" />}
          </Button>
        </div>
        <p className="text-[10px] text-muted-foreground mt-1.5 pl-0.5">
          Answers cite sources as [1], [2] — click to expand. Enter sends · Shift+Enter for newline.
        </p>
      </div>
    </div>
  );
}
