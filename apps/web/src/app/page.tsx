import Link from "next/link";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";

export default function HomePage() {
  const features = [
    { icon: "📚", title: "Robin Mode",      desc: "Query your sources with RAG-grounded answers. Every claim is cited." },
    { icon: "🎙️", title: "Scholars Debate", desc: "Robin & Clover debate your topic using your sources. Export as audio." },
    { icon: "⚡", title: "Smart Briefing",  desc: "5-minute audio briefing on any uploaded document set." },
    { icon: "🌊", title: "Volume Adaptive", desc: "One PDF or 10,000 pages — Celery workers grow with your data." },
  ];

  const stack = ["FastAPI", "Next.js 15", "ChromaDB", "OpenAI", "Celery", "Redis", "PostgreSQL"];

  return (
    <main className="flex flex-col min-h-screen">
      {/* Nav */}
      <nav className="border-b border-border px-6 py-4 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <span className="text-lg font-bold tracking-tight">Ohara Archive</span>
          <Badge variant="outline" className="text-xs font-mono">v0.1.0 · Gate 1</Badge>
        </div>
        <Badge className="bg-green-100 text-green-800 border-green-200 text-xs">● API online</Badge>
      </nav>

      {/* Hero */}
      <section className="flex flex-col items-center text-center px-6 pt-20 pb-16 max-w-3xl mx-auto">
        <p className="text-sm font-mono text-muted-foreground mb-4 tracking-widest uppercase">
          The scholars left behind a gift — rebuild it.
        </p>
        <h1 className="text-5xl font-bold tracking-tight leading-tight mb-6">
          Every answer,<br />
          <span className="text-[oklch(0.55_0.15_180)]">grounded in your sources.</span>
        </h1>
        <p className="text-muted-foreground text-lg max-w-xl mb-8">
          Upload documents. Ask anything. Listen to Robin and Clover debate. Ohara Archive
          is a local-first research assistant built for anyone who refuses to let knowledge burn.
        </p>
        <div className="flex gap-3 flex-wrap justify-center">
          <Link
            href="/upload"
            className="inline-flex items-center justify-center rounded-lg px-4 h-9 text-sm font-medium bg-[oklch(0.55_0.15_180)] hover:bg-[oklch(0.48_0.15_180)] text-white transition-colors"
          >
            Upload Documents →
          </Link>
          <Link
            href="/chat"
            className="inline-flex items-center justify-center rounded-lg border border-border px-4 h-9 text-sm font-medium bg-background hover:bg-muted transition-colors"
          >
            Open Chat
          </Link>
        </div>
      </section>

      <Separator className="max-w-5xl mx-auto w-full" />

      {/* Feature grid */}
      <section className="px-6 py-16 max-w-5xl mx-auto w-full">
        <h2 className="text-xs font-mono uppercase tracking-widest text-muted-foreground mb-8">Capabilities</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {features.map((f) => (
            <div key={f.title} className="rounded-lg border border-border p-5 bg-card hover:border-[oklch(0.55_0.15_180)] transition-colors">
              <span className="text-2xl mb-3 block">{f.icon}</span>
              <h3 className="font-semibold text-sm mb-1">{f.title}</h3>
              <p className="text-xs text-muted-foreground leading-relaxed">{f.desc}</p>
            </div>
          ))}
        </div>
      </section>

      <Separator className="max-w-5xl mx-auto w-full" />

      {/* Stack pills */}
      <section className="px-6 py-10 max-w-5xl mx-auto w-full">
        <h2 className="text-xs font-mono uppercase tracking-widest text-muted-foreground mb-4">Built with</h2>
        <div className="flex flex-wrap gap-2">
          {stack.map((s) => (
            <Badge key={s} variant="outline" className="font-mono text-xs">{s}</Badge>
          ))}
        </div>
      </section>

      {/* Footer */}
      <footer className="mt-auto border-t border-border px-6 py-4 flex items-center justify-between text-xs text-muted-foreground">
        <span>Ohara Archive · Phase 1 · Gate 1</span>
        <span className="font-mono">GET /health → 200 OK</span>
      </footer>
    </main>
  );
}
