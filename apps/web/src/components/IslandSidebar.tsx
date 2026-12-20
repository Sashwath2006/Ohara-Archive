"use client";

import * as React from "react";
import { Plus, BookOpen, Loader2, Trash2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { type Island, listIslands, createIsland, deleteIsland } from "@/lib/api";
import { ShareButton } from "@/components/ShareButton";

interface Props {
  selectedId: string | null;
  onSelect: (id: string) => void;
}

export function IslandSidebar({ selectedId, onSelect }: Props) {
  const [islands, setIslands] = React.useState<Island[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [creating, setCreating] = React.useState(false);
  const [newName, setNewName] = React.useState("");

  const load = React.useCallback(async () => {
    try {
      const data = await listIslands();
      setIslands(data);
      // Auto-select first if nothing selected
      if (!selectedId && data.length > 0) onSelect(data[0].id);
    } catch {
      /* API might be offline in dev */
    } finally {
      setLoading(false);
    }
  }, [selectedId, onSelect]);

  React.useEffect(() => { load(); }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    setCreating(true);
    try {
      const island = await createIsland(newName.trim());
      setIslands((prev) => [island, ...prev]);
      setNewName("");
      onSelect(island.id);
    } catch {
      /* handle silently */
    } finally {
      setCreating(false);
    }
  };

  const handleDelete = async (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    try {
      await deleteIsland(id);
      setIslands((prev) => prev.filter((i) => i.id !== id));
      if (selectedId === id) onSelect(islands.find((i) => i.id !== id)?.id ?? "");
    } catch { /* ignore */ }
  };

  return (
    <aside className="flex flex-col h-full border-r border-border w-56 shrink-0 bg-sidebar">
      {/* Header */}
      <div className="px-4 py-4 border-b border-border">
        <div className="flex items-center gap-2 mb-1">
          <BookOpen className="w-4 h-4 text-[oklch(0.55_0.15_180)]" />
          <span className="text-xs font-mono font-semibold uppercase tracking-widest text-muted-foreground">Islands</span>
        </div>
        <p className="text-[11px] text-muted-foreground leading-relaxed">
          Each island is a separate knowledge base.
        </p>
      </div>

      {/* Island list */}
      <div className="flex-1 overflow-y-auto py-2">
        {loading ? (
          <div className="flex justify-center py-6">
            <Loader2 className="w-4 h-4 animate-spin text-muted-foreground" />
          </div>
        ) : islands.length === 0 ? (
          <div className="flex flex-col items-center justify-center gap-3 px-4 py-8 text-center">
            <div className="w-10 h-10 rounded-xl bg-[oklch(0.55_0.15_180)]/10 flex items-center justify-center">
              <BookOpen className="w-5 h-5 text-[oklch(0.55_0.15_180)]" />
            </div>
            <div>
              <p className="text-xs font-semibold text-foreground">No islands yet</p>
              <p className="text-[11px] text-muted-foreground mt-0.5 leading-relaxed">
                Create your first island below to start building a knowledge base.
              </p>
            </div>
            {/* Arrow pointing to the form */}
            <span className="text-[10px] text-muted-foreground animate-bounce">↓</span>
          </div>
        ) : (
          islands.map((island) => (
            <button
              key={island.id}
              onClick={() => onSelect(island.id)}
              className={cn(
                "group w-full flex items-center justify-between gap-2 px-4 py-2.5 text-left transition-colors text-sm",
                selectedId === island.id
                  ? "bg-[oklch(0.55_0.15_180)]/10 text-[oklch(0.55_0.15_180)] font-medium"
                  : "text-foreground hover:bg-muted",
              )}
            >
              <span className="truncate">{island.name}</span>
              <button
                onClick={(e) => handleDelete(e, island.id)}
                className="opacity-0 group-hover:opacity-100 transition-opacity text-muted-foreground hover:text-destructive p-0.5 rounded"
                aria-label="Delete island"
              >
                <Trash2 className="w-3 h-3" />
              </button>
            </button>
          ))
        )}
      </div>

      {/* Share button — shown when an island is selected */}
      {selectedId && (
        <div className="px-3 py-3 border-t border-border">
          <ShareButton />
        </div>
      )}

      {/* New island form */}
      <form onSubmit={handleCreate} className="px-3 py-3 border-t border-border">
        <div className="flex gap-1.5">
          <Input
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="New island…"
            className="h-8 text-xs"
            disabled={creating}
          />
          <Button
            type="submit"
            size="sm"
            disabled={creating || !newName.trim()}
            className="h-8 w-8 p-0 bg-[oklch(0.55_0.15_180)] hover:bg-[oklch(0.48_0.15_180)] text-white shrink-0"
          >
            {creating ? <Loader2 className="w-3 h-3 animate-spin" /> : <Plus className="w-3 h-3" />}
          </Button>
        </div>
      </form>
    </aside>
  );
}
