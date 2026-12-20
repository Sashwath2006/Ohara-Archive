"use client";

import * as React from "react";
import {
  Upload, Link2, FileText, CheckCircle2, AlertCircle,
  Loader2, Clock, Trash2, ArrowRight, PlusCircle, RotateCcw, Search, X,
} from "lucide-react";
import Link from "next/link";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import {
  uploadPdf,
  uploadDocument,
  ingestUrl,
  ingestPaste,
  listSources,
  deleteSource,
  retrySource,
  watchSourceStatus,
  type Source,
} from "@/lib/api";

// ── Status badge ──────────────────────────────────────────────────────────────

function StatusBadge({ status }: { status: Source["status"] }) {
  const map: Record<Source["status"], { label: string; icon: React.ReactNode; cls: string }> = {
    pending:    { label: "Queued",     icon: <Clock className="w-3 h-3" />,       cls: "bg-muted text-muted-foreground border-border" },
    processing: { label: "Processing", icon: <Loader2 className="w-3 h-3 animate-spin" />, cls: "bg-blue-50 text-blue-700 border-blue-200" },
    complete:   { label: "Ready",      icon: <CheckCircle2 className="w-3 h-3" />, cls: "bg-green-50 text-green-700 border-green-200" },
    error:      { label: "Error",      icon: <AlertCircle className="w-3 h-3" />,  cls: "bg-red-50 text-red-700 border-red-200" },
  };
  const { label, icon, cls } = map[status];
  return (
    <span className={cn("inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium border", cls)}>
      {icon}{label}
    </span>
  );
}

// ── Drag-drop zone ────────────────────────────────────────────────────────────

function DropZone({
  onFiles,
  accept = "application/pdf",
  label = "Drop PDF files here",
  hint = "or click to browse — multiple files supported",
}: {
  onFiles: (files: FileList) => void;
  accept?: string;
  label?: string;
  hint?: string;
}) {
  const [over, setOver] = React.useState(false);
  const inputRef = React.useRef<HTMLInputElement>(null);

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setOver(false);
    if (e.dataTransfer.files.length) onFiles(e.dataTransfer.files);
  };

  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={handleDrop}
      onClick={() => inputRef.current?.click()}
      className={cn(
        "flex flex-col items-center justify-center gap-3 rounded-lg border-2 border-dashed p-10 cursor-pointer transition-colors",
        over
          ? "border-[oklch(0.55_0.15_180)] bg-[oklch(0.55_0.15_180)]/5"
          : "border-border hover:border-[oklch(0.55_0.15_180)]/50 hover:bg-muted/50",
      )}
    >
      <Upload className="w-8 h-8 text-muted-foreground" />
      <div className="text-center">
        <p className="text-sm font-medium">{label}</p>
        <p className="text-xs text-muted-foreground mt-1">{hint}</p>
      </div>
      <input
        ref={inputRef}
        type="file"
        accept={accept}
        multiple
        className="hidden"
        onChange={(e) => e.target.files && onFiles(e.target.files)}
      />
    </div>
  );
}

// ── No-island onboarding state ────────────────────────────────────────────────

function NoIslandState() {
  return (
    <div className="flex flex-col items-center justify-center py-20 text-center gap-6">
      <div className="w-16 h-16 rounded-2xl bg-[oklch(0.55_0.15_180)]/10 flex items-center justify-center">
        <PlusCircle className="w-8 h-8 text-[oklch(0.55_0.15_180)]" />
      </div>
      <div className="max-w-sm space-y-2">
        <p className="text-base font-semibold">No island selected</p>
        <p className="text-sm text-muted-foreground leading-relaxed">
          Islands are your research workspaces. Create one in the sidebar on the left,
          then come back here to add your sources.
        </p>
      </div>
      {/* Step guide */}
      <div className="flex items-start gap-3 bg-muted/50 border border-border rounded-xl px-5 py-4 text-left max-w-xs">
        <ol className="space-y-2 text-xs text-muted-foreground">
          <li className="flex items-center gap-2">
            <span className="w-5 h-5 rounded-full bg-[oklch(0.55_0.15_180)]/15 text-[oklch(0.55_0.15_180)] font-bold text-[10px] flex items-center justify-center shrink-0">1</span>
            Click <strong className="text-foreground">+ New Island</strong> in the sidebar
          </li>
          <li className="flex items-center gap-2">
            <span className="w-5 h-5 rounded-full bg-[oklch(0.55_0.15_180)]/15 text-[oklch(0.55_0.15_180)] font-bold text-[10px] flex items-center justify-center shrink-0">2</span>
            Give it a name (e.g. &ldquo;AI Research&rdquo;)
          </li>
          <li className="flex items-center gap-2">
            <span className="w-5 h-5 rounded-full bg-[oklch(0.55_0.15_180)]/15 text-[oklch(0.55_0.15_180)] font-bold text-[10px] flex items-center justify-center shrink-0">3</span>
            Add PDFs, URLs, or text here
          </li>
          <li className="flex items-center gap-2">
            <span className="w-5 h-5 rounded-full bg-[oklch(0.55_0.15_180)]/15 text-[oklch(0.55_0.15_180)] font-bold text-[10px] flex items-center justify-center shrink-0">4</span>
            Chat, generate briefings, debate!
          </li>
        </ol>
      </div>
    </div>
  );
}

// ── No-sources state ──────────────────────────────────────────────────────────

function NoSourcesState() {
  return (
    <div className="flex flex-col items-center justify-center py-12 text-center gap-4">
      <div className="w-12 h-12 rounded-xl bg-muted flex items-center justify-center">
        <FileText className="w-6 h-6 text-muted-foreground" />
      </div>
      <div className="space-y-1">
        <p className="text-sm font-medium">Island is empty</p>
        <p className="text-xs text-muted-foreground">
          Add a PDF, URL, or paste text above to get started.
        </p>
      </div>
      <div className="flex items-center gap-2 text-xs text-[oklch(0.55_0.15_180)]">
        <ArrowRight className="w-3.5 h-3.5 rotate-[-90deg]" />
        <span>Upload section is above ↑</span>
      </div>
    </div>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────

export default function UploadPage() {
  const [islandId, setIslandId] = React.useState<string | null>(null);
  const [sources, setSources] = React.useState<Source[]>([]);
  const [uploading, setUploading] = React.useState(false);
  const [urlValue, setUrlValue] = React.useState("");
  const [urlBusy, setUrlBusy] = React.useState(false);
  const [pasteTitle, setPasteTitle] = React.useState("");
  const [pasteContent, setPasteContent] = React.useState("");
  const [pasteBusy, setPasteBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [deleting, setDeleting] = React.useState<Set<string>>(new Set());
  const [retrying, setRetrying] = React.useState<Set<string>>(new Set());
  const [docBusy, setDocBusy] = React.useState(false);

  // ── Search + filter state ─────────────────────────────────────────────────
  const [searchQuery, setSearchQuery] = React.useState("");
  const [statusFilter, setStatusFilter] = React.useState<Source["status"] | "">("");
  const [typeFilter, setTypeFilter] = React.useState<Source["source_type"] | "">("");

  // Active SSE streams: source_id → cleanup fn
  const streamsRef = React.useRef<Map<string, () => void>>(new Map());

  // ── Read islandId from sessionStorage ────────────────────────────────────
  React.useEffect(() => {
    const id = sessionStorage.getItem("ohara_island_id");
    if (id) setIslandId(id);

    const handler = () => {
      const newId = sessionStorage.getItem("ohara_island_id");
      setIslandId(newId);
    };
    window.addEventListener("storage", handler);
    return () => window.removeEventListener("storage", handler);
  }, []);

  // ── Fetch source list on island change ───────────────────────────────────
  React.useEffect(() => {
    if (!islandId) { setSources([]); return; }
    setSources([]);
    // Close any open streams from the previous island
    for (const close of streamsRef.current.values()) close();
    streamsRef.current.clear();

    let alive = true;
    const refresh = async () => {
      try {
        const list = await listSources(islandId);
        if (!alive) return;
        setSources(list);
      } catch { /* API offline */ }
    };
    refresh();
    // Safety-net poll every 10 s (SSE handles real-time updates)
    const timer = setInterval(refresh, 10_000);
    return () => { alive = false; clearInterval(timer); };
  }, [islandId]);

  // ── Open SSE streams for in-flight sources ───────────────────────────────
  React.useEffect(() => {
    if (!islandId) return;

    const inFlight = sources.filter(
      (s) => s.status === "pending" || s.status === "processing",
    );

    // Open a stream for each newly-in-flight source
    for (const src of inFlight) {
      if (streamsRef.current.has(src.id)) continue;
      const close = watchSourceStatus(islandId, src.id, (update) => {
        setSources((prev) =>
          prev.map((s) =>
            s.id === update.source_id
              ? { ...s, status: update.status, error_message: update.error_message }
              : s,
          ),
        );
        // Self-clean from ref when terminal
        if (update.status === "complete" || update.status === "error") {
          streamsRef.current.get(update.source_id)?.();
          streamsRef.current.delete(update.source_id);
        }
      });
      streamsRef.current.set(src.id, close);
    }
  }, [islandId, sources]);

  // ── Cleanup streams on unmount ────────────────────────────────────────────
  React.useEffect(() => {
    return () => {
      for (const close of streamsRef.current.values()) close();
      streamsRef.current.clear();
    };
  }, []);

  // ── Handlers ─────────────────────────────────────────────────────────────
  const addSource = (src: Source) => setSources((prev) => [src, ...prev]);

  const handleFiles = async (files: FileList) => {
    if (!islandId) { setError("Select or create an island first."); return; }
    setError(null);
    setUploading(true);
    try {
      for (const file of Array.from(files)) {
        const src = await uploadPdf(islandId, file);
        addSource(src);
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setUploading(false);
    }
  };

  const handleUrl = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!islandId) { setError("Select or create an island first."); return; }
    if (!urlValue.trim()) return;
    setError(null);
    setUrlBusy(true);
    try {
      const src = await ingestUrl(islandId, urlValue.trim());
      addSource(src);
      setUrlValue("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setUrlBusy(false);
    }
  };

  const handlePaste = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!islandId) { setError("Select or create an island first."); return; }
    if (!pasteContent.trim()) return;
    setError(null);
    setPasteBusy(true);
    try {
      const src = await ingestPaste(islandId, pasteContent.trim(), pasteTitle.trim() || undefined);
      addSource(src);
      setPasteTitle("");
      setPasteContent("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setPasteBusy(false);
    }
  };

  const handleDocFiles = async (files: FileList) => {
    if (!islandId) { setError("Select or create an island first."); return; }
    setError(null);
    setDocBusy(true);
    try {
      for (const file of Array.from(files)) {
        const src = await uploadDocument(islandId, file);
        addSource(src);
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setDocBusy(false);
    }
  };

  const handleRetry = async (src: Source) => {
    if (!islandId || retrying.has(src.id)) return;
    setRetrying((prev) => new Set(prev).add(src.id));
    try {
      const updated = await retrySource(islandId, src.id);
      setSources((prev) => prev.map((s) => s.id === updated.id ? updated : s));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setRetrying((prev) => { const n = new Set(prev); n.delete(src.id); return n; });
    }
  };

  const handleDelete = async (src: Source) => {
    if (!islandId || deleting.has(src.id)) return;
    setDeleting((prev) => new Set(prev).add(src.id));
    // Close any open SSE stream for this source
    streamsRef.current.get(src.id)?.();
    streamsRef.current.delete(src.id);
    try {
      await deleteSource(islandId, src.id);
      setSources((prev) => prev.filter((s) => s.id !== src.id));
    } catch (e) {
      setError((e as Error).message);
      setDeleting((prev) => { const n = new Set(prev); n.delete(src.id); return n; });
    }
  };

  const noIsland = !islandId;

  // ── Derived filtered list ─────────────────────────────────────────────────
  const filteredSources = React.useMemo(() => {
    const q = searchQuery.toLowerCase().trim();
    return sources.filter((s) => {
      if (q && !s.title.toLowerCase().includes(q)) return false;
      if (statusFilter && s.status !== statusFilter) return false;
      if (typeFilter && s.source_type !== typeFilter) return false;
      return true;
    });
  }, [sources, searchQuery, statusFilter, typeFilter]);

  return (
    <div className="flex flex-col h-full overflow-hidden">
      {/* Page header */}
      <div className="px-8 pt-7 pb-5 border-b border-border shrink-0">
        <h1 className="text-lg font-semibold tracking-tight">Add Sources</h1>
        <p className="text-sm text-muted-foreground mt-0.5">
          Upload PDFs, paste URLs, or add text to your selected island.
        </p>
      </div>

      {/* Scrollable body */}
      <div className="flex-1 overflow-y-auto px-8 py-6 space-y-8">
        {/* Error banner */}
        {error && (
          <div className="flex items-center gap-2 text-sm text-red-700 bg-red-50 border border-red-200 rounded-md px-4 py-2.5">
            <AlertCircle className="w-4 h-4 shrink-0" />
            {error}
            <button onClick={() => setError(null)} className="ml-auto text-red-500 hover:text-red-700">✕</button>
          </div>
        )}

        {/* No island — full onboarding view */}
        {noIsland ? (
          <NoIslandState />
        ) : (
          <>
            {/* Input tabs */}
            <Tabs defaultValue="pdf">
              <TabsList>
                <TabsTrigger value="pdf">
                  <span className="flex items-center gap-1.5"><Upload className="w-3.5 h-3.5" />PDF Upload</span>
                </TabsTrigger>
                <TabsTrigger value="url">
                  <span className="flex items-center gap-1.5"><Link2 className="w-3.5 h-3.5" />URL / YouTube</span>
                </TabsTrigger>
                <TabsTrigger value="paste">
                  <span className="flex items-center gap-1.5"><FileText className="w-3.5 h-3.5" />Paste Text</span>
                </TabsTrigger>
                <TabsTrigger value="document">
                  <span className="flex items-center gap-1.5"><Upload className="w-3.5 h-3.5" />DOCX / PPTX</span>
                </TabsTrigger>
              </TabsList>

              {/* PDF */}
              <TabsContent value="pdf">
                <div className={cn(uploading ? "opacity-50 pointer-events-none" : "")}>
                  <DropZone onFiles={handleFiles} />
                  {uploading && (
                    <p className="flex items-center gap-2 text-xs text-muted-foreground mt-3">
                      <Loader2 className="w-3 h-3 animate-spin" /> Uploading…
                    </p>
                  )}
                </div>
              </TabsContent>

              {/* URL */}
              <TabsContent value="url">
                <form onSubmit={handleUrl} className="space-y-3">
                  <div>
                    <label className="text-xs font-medium text-muted-foreground mb-1.5 block">
                      Webpage or YouTube URL
                    </label>
                    <div className="flex gap-2">
                      <Input
                        value={urlValue}
                        onChange={(e) => setUrlValue(e.target.value)}
                        placeholder="https://… or https://youtube.com/watch?v=…"
                        className="flex-1"
                        disabled={urlBusy}
                      />
                      <Button
                        type="submit"
                        disabled={urlBusy || !urlValue.trim()}
                        className="bg-[oklch(0.55_0.15_180)] hover:bg-[oklch(0.48_0.15_180)] text-white shrink-0"
                      >
                        {urlBusy ? <Loader2 className="w-4 h-4 animate-spin" /> : "Add"}
                      </Button>
                    </div>
                  </div>
                </form>
              </TabsContent>

              {/* Paste */}
              <TabsContent value="paste">
                <form onSubmit={handlePaste} className="space-y-3">
                  <div>
                    <label className="text-xs font-medium text-muted-foreground mb-1.5 block">Title (optional)</label>
                    <Input
                      value={pasteTitle}
                      onChange={(e) => setPasteTitle(e.target.value)}
                      placeholder="Notes from Chapter 3…"
                      disabled={pasteBusy}
                    />
                  </div>
                  <div>
                    <label className="text-xs font-medium text-muted-foreground mb-1.5 block">Content</label>
                    <Textarea
                      value={pasteContent}
                      onChange={(e) => setPasteContent(e.target.value)}
                      placeholder="Paste your text here…"
                      className="min-h-[160px]"
                      disabled={pasteBusy}
                    />
                  </div>
                  <Button
                    type="submit"
                    disabled={pasteBusy || !pasteContent.trim()}
                    className="bg-[oklch(0.55_0.15_180)] hover:bg-[oklch(0.48_0.15_180)] text-white"
                  >
                    {pasteBusy ? <Loader2 className="w-4 h-4 animate-spin mr-2" /> : null}
                    Add to island
                  </Button>
                </form>
              </TabsContent>

              {/* Document (docx / pptx) */}
              <TabsContent value="document">
                <div className={cn(docBusy ? "opacity-50 pointer-events-none" : "")}>
                  <DropZone
                    onFiles={handleDocFiles}
                    accept=".docx,.pptx,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/vnd.openxmlformats-officedocument.presentationml.presentation"
                    label="Drop Word or PowerPoint files here"
                    hint=".docx and .pptx supported — multiple files OK"
                  />
                  {docBusy && (
                    <p className="flex items-center gap-2 text-xs text-muted-foreground mt-3">
                      <Loader2 className="w-3 h-3 animate-spin" /> Uploading…
                    </p>
                  )}
                </div>
              </TabsContent>
            </Tabs>

            {/* Sources table */}
            {sources.length > 0 ? (
              <div>
                <h2 className="text-xs font-mono uppercase tracking-widest text-muted-foreground mb-3">
                  Sources ({sources.length})
                </h2>

                {/* Search + filter toolbar */}
                <div className="flex flex-wrap items-center gap-2 mb-3">
                  {/* Search input */}
                  <div className="relative flex-1 min-w-[180px]">
                    <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted-foreground pointer-events-none" />
                    <input
                      type="text"
                      placeholder="Search by title…"
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      className="w-full pl-8 pr-7 py-1.5 text-sm border border-border rounded-md bg-transparent focus:outline-none focus:ring-1 focus:ring-[oklch(0.55_0.15_180)]"
                    />
                    {searchQuery && (
                      <button
                        onClick={() => setSearchQuery("")}
                        className="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
                      >
                        <X className="w-3 h-3" />
                      </button>
                    )}
                  </div>

                  {/* Status filter */}
                  <select
                    value={statusFilter}
                    onChange={(e) => setStatusFilter(e.target.value as Source["status"] | "")}
                    className="text-sm border border-border rounded-md px-2.5 py-1.5 bg-transparent focus:outline-none focus:ring-1 focus:ring-[oklch(0.55_0.15_180)] text-muted-foreground"
                  >
                    <option value="">All statuses</option>
                    <option value="pending">Queued</option>
                    <option value="processing">Processing</option>
                    <option value="complete">Ready</option>
                    <option value="error">Error</option>
                  </select>

                  {/* Type filter */}
                  <select
                    value={typeFilter}
                    onChange={(e) => setTypeFilter(e.target.value as Source["source_type"] | "")}
                    className="text-sm border border-border rounded-md px-2.5 py-1.5 bg-transparent focus:outline-none focus:ring-1 focus:ring-[oklch(0.55_0.15_180)] text-muted-foreground"
                  >
                    <option value="">All types</option>
                    <option value="pdf">PDF</option>
                    <option value="url">URL</option>
                    <option value="paste">Paste</option>
                    <option value="docx">DOCX</option>
                    <option value="pptx">PPTX</option>
                  </select>

                  {/* Active filter count + clear all */}
                  {(searchQuery || statusFilter || typeFilter) && (
                    <button
                      onClick={() => { setSearchQuery(""); setStatusFilter(""); setTypeFilter(""); }}
                      className="text-xs text-[oklch(0.55_0.15_180)] hover:underline flex items-center gap-1"
                    >
                      <X className="w-3 h-3" />
                      Clear filters
                      {filteredSources.length !== sources.length && (
                        <span className="text-muted-foreground">
                          ({filteredSources.length}/{sources.length})
                        </span>
                      )}
                    </button>
                  )}
                </div>

                <div className="rounded-lg border border-border overflow-hidden">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-border bg-muted/40">
                        <th className="text-left px-4 py-2.5 text-xs font-medium text-muted-foreground">Title</th>
                        <th className="text-left px-4 py-2.5 text-xs font-medium text-muted-foreground">Type</th>
                        <th className="text-left px-4 py-2.5 text-xs font-medium text-muted-foreground">Status</th>
                        <th className="text-left px-4 py-2.5 text-xs font-medium text-muted-foreground">Added</th>
                        <th className="px-4 py-2.5" />
                      </tr>
                    </thead>
                    <tbody>
                      {filteredSources.length === 0 ? (
                        <tr>
                          <td colSpan={5} className="px-4 py-8 text-center text-sm text-muted-foreground">
                            No sources match your filters.
                          </td>
                        </tr>
                      ) : filteredSources.map((src, i) => (
                        <tr
                          key={src.id}
                          className={cn(
                            "border-b border-border last:border-0 transition-opacity",
                            i % 2 === 0 ? "" : "bg-muted/20",
                            deleting.has(src.id) ? "opacity-40 pointer-events-none" : "",
                          )}
                        >
                          <td className="px-4 py-2.5 font-medium truncate max-w-xs">{src.title}</td>
                          <td className="px-4 py-2.5">
                            <Badge variant="outline" className="font-mono text-xs capitalize">{src.source_type}</Badge>
                          </td>
                          <td className="px-4 py-2.5">
                            <StatusBadge status={src.status} />
                            {src.error_message && (
                              <p className="text-xs text-red-600 mt-0.5 truncate max-w-[200px]">{src.error_message}</p>
                            )}
                          </td>
                          <td className="px-4 py-2.5 text-xs text-muted-foreground font-mono">
                            {new Date(src.created_at).toLocaleTimeString()}
                          </td>
                          <td className="px-4 py-2.5 text-right flex items-center justify-end gap-1">
                            {src.status === "error" && (
                              <button
                                onClick={() => handleRetry(src)}
                                title="Retry ingest"
                                className="p-1.5 rounded text-muted-foreground hover:text-blue-600 hover:bg-blue-50 transition-colors"
                              >
                                {retrying.has(src.id)
                                  ? <Loader2 className="w-3.5 h-3.5 animate-spin" />
                                  : <RotateCcw className="w-3.5 h-3.5" />}
                              </button>
                            )}
                            <button
                              onClick={() => handleDelete(src)}
                              title="Delete source"
                              className="p-1.5 rounded text-muted-foreground hover:text-red-600 hover:bg-red-50 transition-colors"
                            >
                              {deleting.has(src.id)
                                ? <Loader2 className="w-3.5 h-3.5 animate-spin" />
                                : <Trash2 className="w-3.5 h-3.5" />}
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {/* After sources — next-step nudge */}
                <div className="mt-4 flex items-center gap-2 text-xs text-muted-foreground">
                  <CheckCircle2 className="w-3.5 h-3.5 text-green-600" />
                  Sources ready? Head to{" "}
                  <Link href="/chat" className="text-[oklch(0.55_0.15_180)] hover:underline font-medium inline-flex items-center gap-0.5">
                    Chat <ArrowRight className="w-3 h-3" />
                  </Link>
                  {" "}or{" "}
                  <Link href="/briefings" className="text-[oklch(0.55_0.15_180)] hover:underline font-medium inline-flex items-center gap-0.5">
                    Briefings <ArrowRight className="w-3 h-3" />
                  </Link>
                </div>
              </div>
            ) : (
              <NoSourcesState />
            )}
          </>
        )}
      </div>
    </div>
  );
}
