"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { UserButton } from "@clerk/nextjs";
import { Badge } from "@/components/ui/badge";
import { IslandSidebar } from "@/components/IslandSidebar";
import { cn } from "@/lib/utils";

/** Shared layout for /upload, /chat, /briefings, /scroll — island sidebar + top nav */
export default function AppLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [islandId, setIslandId] = React.useState<string | null>(null);

  // Persist selected island across nav
  React.useEffect(() => {
    const stored = sessionStorage.getItem("ohara_island_id");
    if (stored) setIslandId(stored);
  }, []);

  const handleSelect = (id: string) => {
    setIslandId(id);
    sessionStorage.setItem("ohara_island_id", id);
  };

  return (
    <div className="flex flex-col h-screen overflow-hidden">
      {/* Top nav */}
      <nav className="border-b border-border px-5 py-3 flex items-center justify-between shrink-0 bg-background z-10">
        <div className="flex items-center gap-4">
          <Link href="/" className="font-bold text-sm tracking-tight hover:opacity-80 transition-opacity">
            Ohara Archive
          </Link>
          <div className="flex items-center gap-1">
            <NavLink href="/upload" active={pathname === "/upload"}>Upload</NavLink>
            <NavLink href="/chat" active={pathname === "/chat"}>Chat</NavLink>
            <NavLink href="/briefings" active={pathname === "/briefings"}>Briefings</NavLink>
            <NavLink href="/scroll" active={pathname === "/scroll"}>Island Scroll</NavLink>
            <NavLink href="/debate" active={pathname === "/debate"}>Debate</NavLink>
            <NavLink href="/graph" active={pathname === "/graph"}>Knowledge Web</NavLink>
            <NavLink href="/robin" active={pathname === "/robin"}>Robin Mode</NavLink>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <Badge variant="outline" className="font-mono text-xs">Gate 8</Badge>
          <UserButton />
        </div>
      </nav>

      {/* Body: sidebar + content */}
      <div className="flex flex-1 overflow-hidden">
        <IslandSidebar selectedId={islandId} onSelect={handleSelect} />
        {/* Pass islandId down via a data attribute so child pages can read from sessionStorage */}
        <main className="flex-1 overflow-hidden">{children}</main>
      </div>
    </div>
  );
}

function NavLink({ href, active, children }: { href: string; active: boolean; children: React.ReactNode }) {
  return (
    <Link
      href={href}
      className={cn(
        "px-3 py-1.5 text-sm rounded-md transition-colors",
        active
          ? "bg-[oklch(0.55_0.15_180)]/10 text-[oklch(0.55_0.15_180)] font-medium"
          : "text-muted-foreground hover:text-foreground",
      )}
    >
      {children}
    </Link>
  );
}
