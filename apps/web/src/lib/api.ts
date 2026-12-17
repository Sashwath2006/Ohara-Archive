/**
 * Ohara Archive — typed API client
 * Base URL is read from NEXT_PUBLIC_API_URL (defaults to http://localhost:4000)
 */

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:4000";

// ── Types ────────────────────────────────────────────────────────────────────

export interface Island {
  id: string;
  name: string;
  description: string | null;
  created_at: string;
}

export interface Source {
  id: string;
  island_id: string;
  title: string;
  source_type: "pdf" | "url" | "youtube" | "paste";
  status: "pending" | "processing" | "complete" | "error";
  error_message: string | null;
  created_at: string;
}

export interface StatusOut {
  source_id: string;
  status: Source["status"];
  error_message: string | null;
}

export interface Citation {
  source_id: string;
  title: string;
  page: number | null;
  section: string | null;
  snippet: string;
}

// SSE event union
export type SSEEvent =
  | { type: "citation"; citation: Citation }
  | { type: "token"; token: string }
  | { type: "done" }
  | { type: "error"; detail: string };

// ── Helpers ──────────────────────────────────────────────────────────────────

async function req<T>(
  method: string,
  path: string,
  body?: unknown,
): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers: body instanceof FormData ? {} : { "Content-Type": "application/json" },
    body: body instanceof FormData ? body : body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText);
    throw new Error(`${res.status} ${text}`);
  }
  return res.json() as Promise<T>;
}

// ── Islands ──────────────────────────────────────────────────────────────────

export const listIslands = () => req<Island[]>("GET", "/api/v1/islands");

export const createIsland = (name: string, description?: string) =>
  req<Island>("POST", "/api/v1/islands", { name, description });

export const deleteIsland = (id: string) =>
  req<void>("DELETE", `/api/v1/islands/${id}`);

// ── Sources ──────────────────────────────────────────────────────────────────

export const uploadPdf = (islandId: string, file: File): Promise<Source> => {
  const fd = new FormData();
  fd.append("file", file);
  return req<Source>("POST", `/api/v1/islands/${islandId}/sources/upload`, fd);
};

export const ingestUrl = (islandId: string, url: string): Promise<Source> =>
  req<Source>("POST", `/api/v1/islands/${islandId}/sources/url`, { url });

export const ingestPaste = (
  islandId: string,
  content: string,
  title?: string,
): Promise<Source> =>
  req<Source>("POST", `/api/v1/islands/${islandId}/sources/paste`, {
    content,
    title,
  });

export const getSourceStatus = (
  islandId: string,
  sourceId: string,
): Promise<StatusOut> =>
  req<StatusOut>(
    "GET",
    `/api/v1/islands/${islandId}/sources/${sourceId}/status`,
  );

export const listSources = (islandId: string): Promise<Source[]> =>
  req<Source[]>("GET", `/api/v1/islands/${islandId}/sources`);

// ── SSE Query streaming ───────────────────────────────────────────────────────

/**
 * Opens an SSE stream for a query on the given island.
 * Calls onEvent for each parsed event; resolves when "done" is received.
 */
export async function queryStream(
  islandId: string,
  question: string,
  conversationId: string | null,
  onEvent: (e: SSEEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(`${API_BASE}/api/v1/islands/${islandId}/query`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify({ question, conversation_id: conversationId }),
    signal,
  });

  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText);
    throw new Error(`${res.status} ${text}`);
  }

  const reader = res.body?.getReader();
  if (!reader) throw new Error("No response body");

  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    // Split on double-newline (SSE event delimiter)
    const events = buffer.split(/\n\n/);
    buffer = events.pop() ?? "";

    for (const raw of events) {
      const dataLine = raw
        .split("\n")
        .find((l) => l.startsWith("data:"));
      if (!dataLine) continue;
      const json = dataLine.slice(5).trim();
      if (!json || json === "[DONE]") continue;
      try {
        const ev = JSON.parse(json) as SSEEvent;
        onEvent(ev);
        if (ev.type === "done") return;
      } catch {
        // malformed line — skip
      }
    }
  }
}
