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

// ── Scholar types ─────────────────────────────────────────────────────────────

export type ScholarStatus = "pending" | "processing" | "complete" | "error";

export interface Briefing {
  id: string;
  source_id: string;
  island_id: string;
  status: ScholarStatus;
  summary: string | null;
  key_topics: string[];
  questions: string[];
  error_message: string | null;
  created_at: string;
}

export interface BriefingTriggerOut {
  briefing_id: string;
  task_id: string;
  status: ScholarStatus;
}

export interface IslandScroll {
  id: string;
  island_id: string;
  status: ScholarStatus;
  faqs: { question: string; answer: string; citation_text: string }[];
  glossary: { term: string; definition: string; citation_text: string }[];
  timeline: { date: string; event: string; citation_text: string }[];
  key_facts: { fact: string; citation_text: string }[];
  error_message: string | null;
  created_at: string;
}

export interface ScrollTriggerOut {
  scroll_id: string;
  task_id: string;
  status: ScholarStatus;
}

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

export const listIslands = () => req<Island[]>("GET", "/api/islands");

export const createIsland = (name: string, description?: string) =>
  req<Island>("POST", "/api/islands", { name, description });

export const deleteIsland = (id: string) =>
  req<void>("DELETE", `/api/islands/${id}`);

// ── Sources ──────────────────────────────────────────────────────────────────

export const uploadPdf = (islandId: string, file: File): Promise<Source> => {
  const fd = new FormData();
  fd.append("file", file);
  return req<Source>("POST", `/api/islands/${islandId}/sources/upload`, fd);
};

export const ingestUrl = (islandId: string, url: string): Promise<Source> =>
  req<Source>("POST", `/api/islands/${islandId}/sources/url`, { url });

export const ingestPaste = (
  islandId: string,
  content: string,
  title?: string,
): Promise<Source> =>
  req<Source>("POST", `/api/islands/${islandId}/sources/paste`, {
    content,
    title,
  });

export const getSourceStatus = (
  islandId: string,
  sourceId: string,
): Promise<StatusOut> =>
  req<StatusOut>(
    "GET",
    `/api/islands/${islandId}/sources/${sourceId}/status`,
  );

export const listSources = (
  islandId: string,
  params?: { q?: string; status?: string; source_type?: string },
): Promise<Source[]> => {
  const qs = new URLSearchParams();
  if (params?.q) qs.set("q", params.q);
  if (params?.status) qs.set("status", params.status);
  if (params?.source_type) qs.set("source_type", params.source_type);
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return req<Source[]>("GET", `/api/islands/${islandId}/sources${query}`);
};

export const deleteSource = (islandId: string, sourceId: string): Promise<void> =>
  fetch(`${API_BASE}/api/islands/${islandId}/sources/${sourceId}`, {
    method: "DELETE",
  }).then((res) => {
    if (!res.ok && res.status !== 204) throw new Error(`${res.status}`);
  });

/** Upload a .docx or .pptx file for ingest. */
export const uploadDocument = (islandId: string, file: File): Promise<Source> => {
  const fd = new FormData();
  fd.append("file", file);
  fd.append("title", file.name);
  return req<Source>("POST", `/api/islands/${islandId}/sources/upload/document`, fd);
};

/** Reset an error-state source to pending and re-enqueue its ingest task. */
export const retrySource = (islandId: string, sourceId: string): Promise<Source> =>
  req<Source>("POST", `/api/islands/${islandId}/sources/${sourceId}/retry`);

/**
 * Open an SSE stream that delivers status ticks until the source reaches
 * a terminal state (complete | error). Returns a cleanup function.
 */
export function watchSourceStatus(
  islandId: string,
  sourceId: string,
  onUpdate: (update: StatusOut) => void,
): () => void {
  const url = `${API_BASE}/api/islands/${islandId}/sources/${sourceId}/status/stream`;
  const es = new EventSource(url);

  es.onmessage = (e: MessageEvent<string>) => {
    try {
      const data = JSON.parse(e.data) as StatusOut & { error?: string };
      if ("error" in data) {
        es.close();
        return;
      }
      onUpdate({ source_id: sourceId, status: data.status, error_message: data.error_message });
      if (data.status === "complete" || data.status === "error") {
        es.close();
      }
    } catch {
      /* ignore malformed frame */
    }
  };

  es.onerror = () => es.close();

  return () => es.close();
}

// ── Scholar — Briefings ───────────────────────────────────────────────────────

export const triggerBriefing = (
  islandId: string,
  sourceId: string,
): Promise<BriefingTriggerOut> =>
  req<BriefingTriggerOut>(
    "POST",
    `/api/islands/${islandId}/briefings/${sourceId}`,
  );

export const getBriefing = (
  islandId: string,
  sourceId: string,
): Promise<Briefing> =>
  req<Briefing>("GET", `/api/islands/${islandId}/briefings/${sourceId}`);

export const listBriefings = (islandId: string): Promise<Briefing[]> =>
  req<Briefing[]>("GET", `/api/islands/${islandId}/briefings`);

// ── Scholar — Scroll ──────────────────────────────────────────────────────────

export const triggerScroll = (islandId: string): Promise<ScrollTriggerOut> =>
  req<ScrollTriggerOut>("POST", `/api/islands/${islandId}/scroll`);

export const getScroll = (islandId: string): Promise<IslandScroll> =>
  req<IslandScroll>("GET", `/api/islands/${islandId}/scroll`);

// ── Scholar — Export ──────────────────────────────────────────────────────────

/** Returns a Blob of the Markdown report — caller triggers download. */
export async function downloadReport(islandId: string): Promise<Blob> {
  const res = await fetch(
    `${API_BASE}/api/islands/${islandId}/export/report`,
    { method: "GET" },
  );
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText);
    throw new Error(`${res.status} ${text}`);
  }
  return res.blob();
}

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
  const res = await fetch(`${API_BASE}/api/islands/${islandId}/query`, {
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

// ── Island session helpers ─────────────────────────────────────────────────

/** Returns the current island ID from sessionStorage, or null. */
export function getIslandId(): string | null {
  if (typeof window === "undefined") return null;
  return sessionStorage.getItem("ohara_island_id");
}
