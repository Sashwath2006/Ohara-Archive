"use client";

import * as React from "react";
import { Upload, Link2, FileText, CheckCircle2, AlertCircle, Loader2, Clock } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import {
  uploadPdf,
  ingestUrl,
  ingestPaste,
  listSources,
  getSourceStatus,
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

function DropZone({ onFiles }: { onFiles: (files: FileList) => void }) {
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
        <p className="text-sm font-medium">Drop PDF files here</p>
        <p className="text-xs text-muted-foreground mt-1">or click to browse — multiple files supported</p>
      </div>
      <input
        ref={inputRef}
        type="file"
        accept="application/pdf"
        multiple
        className="hidden"
        onChange={(e) => e.target.files && onFiles(e.target.files)}
      />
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

  // Read islandId from sessionStorage
  React.useEffect(() => {
    const id = sessionStorage.getItem("ohara_island_id");
    if (id) setIslandId(id);

    // Listen for island changes from the sidebar
    const handler = () => {
      const newId = sessionStorage.getItem("ohara_island_id");
      if (newId !== id) setIslandId(newId);
    };
    window.addEventListener("storage", handler);
    return () => window.removeEventListener("storage", handler);
  }, []);

  // Poll sources on island change
  React.useEffect(() => {
    if (!islandId) return;
    setSources([]);
    let alive = true;

    const refresh = async () => {
      try {
        const list = await listSources(islandId);
        if (!alive) return;
        setSources(list);
      } catch { /* API offline */ }
    };

    refresh();
    const timer = setInterval(refresh, 2500);
    return () => { alive = false; clearInterval(timer); };
  }, [islandId]);

  // Poll status for non-terminal sources
  React.useEffect(() => {
    if (!islandId) return;
    const pending = sources.filter(
      (s) => s.status === "pending" || s.status === "processing",
    );
    if (!pending.length) return;

    let alive = true;
    const timer = setInterval(async () => {
      const updates = await Promise.allSettled(
        pending.map((s) => getSourceStatus(islandId, s.id)),
      );
      if (!alive) return;
      setSources((prev) =>
        prev.map((s) => {
          const idx = pending.findIndex((p) => p.id === s.id);
          if (idx === -1) return s;
          const result = updates[idx];
          if (result.status === "fulfilled") {
            return { ...s, status: result.value.status, error_message: result.value.error_message };
          }
          return s;
        }),
      );
    }, 2500);

    return () => { alive = false; clearInterval(timer); };
  }, [islandId, sources]);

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

  const noIsland = !islandId;

  return (
    <div className="flex flex-col h-full overflow-hidden">
      {/* Page header */}
      <div className="px-8 pt-7 pb-5 border-b border-border shrink-0">
        <h1 className="text-lg font-semibold tracking-tight">Add Sources</h1>
        <p className="text-sm text-muted-foreground mt-0.5">
          Upload PDFs, paste URLs, or add text to your selected island.
        </p>
        {noIsland && (
          <p className="text-xs text-amber-600 mt-2 font-medium">
            ← Create or select an island in the sidebar first.
          </p>
        )}
      </div>

      {/* Scrollable body */}
      <div className="flex-1 overflow-y-auto px-8 py-6 space-y-8">
        {error && (
          <div className="flex items-center gap-2 text-sm text-red-700 bg-red-50 border border-red-200 rounded-md px-4 py-2.5">
            <AlertCircle className="w-4 h-4 shrink-0" />
            {error}
          </div>
        )}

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
          </TabsList>

          {/* PDF */}
          <TabsContent value="pdf">
            <div className={cn(noIsland || uploading ? "opacity-50 pointer-events-none" : "")}>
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
            <form onSubmit={handleUrl} className={cn("space-y-3", noIsland ? "opacity-50 pointer-events-none" : "")}>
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
            <form onSubmit={handlePaste} className={cn("space-y-3", noIsland ? "opacity-50 pointer-events-none" : "")}>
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
        </Tabs>

        {/* Sources table */}
        {sources.length > 0 && (
          <div>
            <h2 className="text-xs font-mono uppercase tracking-widest text-muted-foreground mb-3">
              Sources ({sources.length})
            </h2>
            <div className="rounded-lg border border-border overflow-hidden">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border bg-muted/40">
                    <th className="text-left px-4 py-2.5 text-xs font-medium text-muted-foreground">Title</th>
                    <th className="text-left px-4 py-2.5 text-xs font-medium text-muted-foreground">Type</th>
                    <th className="text-left px-4 py-2.5 text-xs font-medium text-muted-foreground">Status</th>
                    <th className="text-left px-4 py-2.5 text-xs font-medium text-muted-foreground">Added</th>
                  </tr>
                </thead>
                <tbody>
                  {sources.map((src, i) => (
                    <tr key={src.id} className={cn("border-b border-border last:border-0", i % 2 === 0 ? "" : "bg-muted/20")}>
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
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {!noIsland && sources.length === 0 && (
          <div className="flex flex-col items-center justify-center py-16 text-center">
            <p className="text-sm text-muted-foreground">No sources yet — add one above.</p>
          </div>
        )}
      </div>
    </div>
  );
}
