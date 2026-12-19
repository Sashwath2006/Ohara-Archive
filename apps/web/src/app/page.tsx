import Link from "next/link";
import { SignedIn, SignedOut, SignInButton } from "@clerk/nextjs";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";

export default function HomePage() {
  const features = [
    { icon: "📚", title: "RAG Chat",          desc: "Ask anything about your sources. Every answer is grounded and cited." },
    { icon: "🎙️", title: "Scholars Debate",   desc: "Robin & Clover debate your topic using your documents. Export as audio." },
    { icon: "⚡", title: "Smart Briefing",    desc: "5-minute audio briefing on any uploaded document set." },
    { icon: "🕸️", title: "Knowledge Web",     desc: "Auto-generated concept graph — visualise what your sources know." },
    { icon: "🤖", title: "Robin Mode",        desc: "Autonomous researcher: web search + source synthesis." },
    { icon: "🔗", title: "Island Sharing",    desc: "Share a read-only link — anyone can Q&A without an account." },
  ];

  const stack = ["FastAPI", "Next.js 15", "ChromaDB", "OpenAI", "Celery", "Redis", "PostgreSQL", "Clerk"];

  return (
    <main className="flex flex-col min-h-screen">
      {/* Nav */}
      <nav className="border-b border-border px-6 py-4 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <span className="text-lg font-bold tracking-tight">Ohara Archive</span>
          <Badge variant="outline" className="text-xs font-mono">v0.7.0 · Gate 7</Badge>
        </div>
        <div className="flex items-center gap-2">
          <SignedOut>
            <SignInButton mode="redirect">
              <button className="inline-flex items-center justify-center rounded-lg border border-border px-3 h-8 text-sm font-medium bg-background hover:bg-muted transition-colors">
                Sign in
              </button>
            </SignInButton>
          </SignedOut>
          <SignedIn>
            <Link
              href="/upload"
              className="inline-flex items-center justify-center rounded-lg px-3 h-8 text-sm font-medium bg-[oklch(0.55_0.15_180)] hover:bg-[oklch(0.48_0.15_180)] text-white transition-colors"
            >
              Open App →
            </Link>
          </SignedIn>
        </div>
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
          <SignedOut>
            <SignInButton mode="redirect">
              <button className="inline-flex items-center justify-center rounded-lg px-5 h-10 text-sm font-medium bg-[oklch(0.55_0.15_180)] hover:bg-[oklch(0.48_0.15_180)] text-white transition-colors">
                Get started — it&apos;s free →
              </button>
            </SignInButton>
            <Link
              href="/sign-up"
              className="inline-flex items-center justify-center rounded-lg border border-border px-5 h-10 text-sm font-medium bg-background hover:bg-muted transition-colors"
            >
              Create account
            </Link>
          </SignedOut>
          <SignedIn>
            <Link
              href="/upload"
              className="inline-flex items-center justify-center rounded-lg px-5 h-10 text-sm font-medium bg-[oklch(0.55_0.15_180)] hover:bg-[oklch(0.48_0.15_180)] text-white transition-colors"
            >
              Open App →
            </Link>
            <Link
              href="/chat"
              className="inline-flex items-center justify-center rounded-lg border border-border px-5 h-10 text-sm font-medium bg-background hover:bg-muted transition-colors"
            >
              Open Chat
            </Link>
          </SignedIn>
        </div>
      </section>

      <Separator className="max-w-5xl mx-auto w-full" />

      {/* Feature grid */}
      <section className="px-6 py-16 max-w-5xl mx-auto w-full">
        <h2 className="text-xs font-mono uppercase tracking-widest text-muted-foreground mb-8">Capabilities</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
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
        <span>Ohara Archive · Gate 7</span>
        <span className="font-mono">GET /health → 200 OK</span>
      </footer>
    </main>
  );
}
