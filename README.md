# 🏛️ Ohara Archive

> *"The scholars of Ohara were not criminals. They just wanted to know the truth."*
> — Nico Robin

**Ohara Archive** is a local-first, source-grounded document intelligence system — a NotebookLM alternative themed around the destroyed library of Ohara from One Piece. Upload any document, website, or video; ask questions grounded entirely in your sources; generate podcast-style audio briefings; and build a living knowledge base that never hallucinates beyond what it has read.

---

## ✨ What It Does

| Feature | Description |
|---|---|
| **Ask the Archive** | Grounded Q&A — every answer cites the exact source passage, nothing invented |
| **Scholar's Briefing** | Auto-generated summary, key topics, and 5 suggested questions on upload |
| **The Scroll** | Study tools: FAQ, glossary, timeline, key facts — all from your sources |
| **Poneglyph Links** | Click any citation → jump to the exact passage in the original document |
| **The Scholars Debate** | Two AI voices (Robin + Clover) debate your documents — a generated podcast episode |
| **Knowledge Web** | Visual concept graph showing how ideas across your documents connect |
| **Expedition Report** | One-click export of everything in a notebook as a clean markdown document |
| **Islands** | Separate notebooks (called Islands) per topic — isolated, shareable, exportable |

---

## 🗺️ Source Types Supported

- 📄 PDF (text-layer and scanned via OCR)
- 🌐 URL / website
- 🎥 YouTube video (via transcript)
- 📝 Plain text / Markdown / `.docx` / `.pptx`
- 🔗 Google Docs / Notion (import)
- 📋 Direct paste

---

## 🛠️ Tech Stack (Recommended)

| Layer | Technology |
|---|---|
| Frontend | Next.js 15 (App Router) + Tailwind CSS + shadcn/ui |
| Backend | FastAPI (Python 3.11) |
| Vector Database | ChromaDB (local) → Qdrant Cloud (production) |
| Embeddings | `text-embedding-3-small` (OpenAI) / `mxbai-embed-large` (Ollama, local) |
| Reranker | `bge-reranker-v2-m3` (local) / Cohere Rerank v3.5 (production) |
| LLM | `gpt-4o-mini` (routine) + `gpt-4o` (Scholars Debate, deep research) |
| TTS | OpenAI `tts-1` / ElevenLabs (character voices) |
| OCR | PyMuPDF → Mistral OCR fallback (scanned PDFs) |
| Queue | Celery + Redis (async ingest) |
| Auth | Clerk |
| Storage | Local filesystem → AWS S3 + CloudFront (production) |
| Database | PostgreSQL via Supabase (users, islands, source metadata) |

---

## 🏴‍☠️ Terminology

| Ohara Term | Real meaning |
|---|---|
| **Island** | A notebook / collection of related sources |
| **Scholar** | An AI agent (summarizer, fact-checker, connector) |
| **Poneglyph** | A pinned / starred source — always retrieved first |
| **The Void** | A detected knowledge gap — what your archive doesn't know |
| **Robin Mode** | Autonomous web research — fetches and ingests sources on its own |
| **Scholars Debate** | Dual-voice AI podcast generated from your sources |
| **Buster Call** | Low-confidence answer flag — treat with caution |

---

## 📁 Repository Layout (planned)

```
ohara-archive/
  apps/
    web/              Next.js frontend
    api/              FastAPI backend
  packages/
    core/             Chunking, embedding, retrieval, reranking (pure Python)
    tts/              Scholars Debate audio pipeline
    ingest/           Source adapters: PDF, URL, YouTube, paste
  docs/
    PRODUCT.md        Product vision, user stories, roadmap
    ARCHITECTURE.md   System design, component breakdown, model decisions
    KPIs.md           Success metrics and performance targets
  infra/
    docker-compose.yml  Local full-stack setup
    railway.toml        Production deployment config
```

---

## 🗓️ Roadmap

| Phase | Scope | Target |
|---|---|---|
| **1 — The Archive Core** | Ingest + embed + grounded Q&A + basic UI | Week 1–2 |
| **2 — Scholar's Toolkit** | Briefing, Scroll, Poneglyph links, export | Week 3 |
| **3 — The Scholars Debate** | Audio pipeline: script → TTS → player | Week 4 |
| **4 — Knowledge Web** | Mind map, timeline, Robin Mode | Week 5 |
| **5 — Multi-user & Islands** | Auth, sharing, S3, Qdrant migration | Week 6 |

---

## 📄 Documentation

- [`docs/PRODUCT.md`](docs/PRODUCT.md) — Product vision, feature breakdown, user stories
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — System design and model decisions
- [`docs/KPIs.md`](docs/KPIs.md) — KPIs, target metrics, and success criteria

---

## Author

Sashwath — B.Tech Artificial Intelligence and Data Science, Sri Ramakrishna Engineering College, Coimbatore.
Straw Hat Pirates fan. Builder of things. 🏴‍☠️

---

## Licence

Apache License 2.0
