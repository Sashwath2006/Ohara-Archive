# Ohara Archive — Implementation Plan

> Living document. Updated after every completed milestone.
> Last updated: 2026-12-20 · Gate 11 COMPLETE ✅

---

## Legend

| Symbol | Meaning |
|---|---|
| ✅ | Complete |
| 🔄 | In progress |
| ⏳ | Planned — not started |
| 🚫 | Blocked |
| 💡 | Decision recorded |

---

## Current Status

**Phase:** 12 — Production Hardening (Gate 12 COMPLETE ✅)
**Active gate:** Gate 12 ✅ — Security headers, rate limiting, deep health, Celery timeouts, Neon pool tuning  
**Next gate:** Gate 13 — TBD (monitoring / observability / performance)

---

## Gate 8 — SSE Status Stream + Delete + Empty States ✅ COMPLETE

**Commit:** 322f9aa  
**Tests:** 97/97 passing (9 new Gate 8 tests)

---

## Gate 9 — DOCX/PPTX Adapters + Retry + Briefing Chips ✅ COMPLETE

**Commit:** (pending — this gate)  
**Tests:** 109/109 passing (12 new Gate 9 tests)

### Features
1. **DOCX/PPTX ingest adapters** (`apps/api/src/ohara/ingest/docx.py`, `pptx.py`)
   - `parse_docx` groups paragraphs into ~3000-char logical pages with section tracking
   - `parse_pptx` extracts title + body per slide, groups 3 slides per `RawChunk`
   - Lazy imports; `python-docx` + `python-pptx` added to `pyproject.toml`
   - `SourceType.docx` + `SourceType.pptx` added to `StrEnum`; dispatch in `ingest.py`
2. **Document upload endpoint** `POST /api/islands/{id}/sources/upload/document`
   - Accepts `.docx` / `.pptx`, saves to `UPLOAD_DIR`, creates Source, enqueues Celery task
   - Frontend: "DOCX / PPTX" tab in `upload/page.tsx`, `uploadDocument` in `api.ts`
3. **Retry endpoint** `POST /api/islands/{id}/sources/{src_id}/retry`
   - Resets `status → pending`, `error_message → ""`, `task_id → ""`; re-enqueues ingest
   - Returns 409 if source not in `error` state; 404 if not found
   - Frontend: Retry (↺) button on error rows in `upload/page.tsx`, `retrySource` in `api.ts`
4. **Briefing question chips** (`briefings/page.tsx`)
   - Suggested questions rendered as `<button>` with teal hover underline
   - Click → `sessionStorage.setItem("ohara_prefill_question", q)` → `router.push("/chat")`
   - Chat page reads + clears the key on mount, sets `input` state and focuses `inputRef`

### Deliverables
| # | Deliverable | Status |
|---|---|---|
| 1 | `apps/api/src/ohara/ingest/docx.py` | ✅ |
| 2 | `apps/api/src/ohara/ingest/pptx.py` | ✅ |
| 3 | `SourceType.docx` / `.pptx` in `models.py` | ✅ |
| 4 | Dispatch branches in `tasks/ingest.py` | ✅ |
| 5 | `upload_document` endpoint in `routers/sources.py` | ✅ |
| 6 | `retry_source` endpoint in `routers/sources.py` | ✅ |
| 7 | `uploadDocument` + `retrySource` in `apps/web/src/lib/api.ts` | ✅ |
| 8 | DOCX/PPTX tab + retry button in `upload/page.tsx` | ✅ |
| 9 | Clickable briefing chips in `briefings/page.tsx` | ✅ |
| 10 | Prefill `useEffect` in `chat/page.tsx` | ✅ |
| 11 | `tests/test_gate9.py` — 12 tests | ✅ |

### Deliverables
| # | Deliverable | Status |
|---|---|---|
| 1 | SSE `GET /{source_id}/status/stream` endpoint in `sources.py` | ✅ |
| 2 | `deleteSource` + `watchSourceStatus` in `apps/web/src/lib/api.ts` | ✅ |
| 3 | Delete button + SSE-driven live status in `upload/page.tsx` | ✅ |
| 4 | Empty state for no-islands in `IslandSidebar.tsx` | ✅ |
| 5 | Gate 8 badge in `layout.tsx` | ✅ |
| 6 | `test_gate8.py` — 9 tests (delete 204/404, list empty/multi, SSE complete/error/not_found, islands empty) | ✅ |
| 7 | `sse-starlette>=2.1.0` confirmed in `pyproject.toml` | ✅ |

### Architecture Decisions
- **SSE over polling**: Replaced 2-second interval polling with `EventSourceResponse` stream from `GET /api/islands/{island_id}/sources/{source_id}/status/stream`; closes automatically on terminal state (`complete` / `error`)
- **`get_session_factory` for SSE**: SSE generator creates its own session per poll tick (can't hold open session across `asyncio.sleep`) — requires factory, not DI-injected `get_session`
- **ChromaDB cleanup on delete**: `DELETE /{source_id}` removes DB row and calls `vs.delete_source()` — ChromaDB failures are logged as warnings, not 500s
- **Empty states**: "No documents yet" CTA in upload page; animated empty-island state in sidebar

**Gate 6 fully delivered (backend + frontend):**

*Backend (new files in Gate 6):*
- `core/auth.py` — Clerk JWKS JWT verification; `get_optional_user_id` / `get_current_user_id` / `require_user_id` FastAPI deps
- `routers/share.py` — `POST /api/islands/{id}/share` (create token), `GET /api/islands/{id}/share` (list), `DELETE /api/islands/{id}/share/{id}` (revoke), `GET /api/shared/{token}` (public meta), `GET /api/shared/{token}/sources`, `POST /api/shared/{token}/query` (public SSE Q&A)
- `db/models.py` — `IslandShare` ORM appended via `cat >>`
- `main.py` — `share_router` registered
- `pyproject.toml` — `python-jose[cryptography]>=3.3.0`
- Tests: 80/80 passing (Gate 5 baseline 67 + Gate 6 13 new) · ruff lint clean

*Frontend (Gate 6):*
- `app/layout.tsx` — `ClerkProvider` wrapping root layout
- `middleware.ts` — Clerk middleware protecting all `(app)/*` routes; `/shared/[token]` explicitly public
- `app/(app)/layout.tsx` — `UserButton` in top nav; badge bumped to Gate 6
- `components/ShareButton.tsx` — generate/copy/revoke share links
- `components/IslandSidebar.tsx` — ShareButton integrated when island selected
- `app/shared/[token]/page.tsx` — public read-only island page with SSE Q&A chat

**Blocking issues:** None  
**Next action:** Gate 7 — (TBD)

*Backend (new files in Gate 3):*
- ORM: `ScholarStatus` StrEnum · `Briefing` · `IslandScroll` · `ConceptLink` appended to `db/models.py`
- Pydantic schemas: `schemas/scholar.py` (6 schemas)
- Core: `core/briefer.py` — `generate_briefing` + `generate_scroll` (Robin persona, JSON-only LLM output)
- Core: `core/exporter.py` — `render_briefing`, `render_scroll`, `render_export` (pure Python Markdown)
- Celery tasks: `tasks/briefing.py` (queue `briefing`) · `tasks/scroll.py` (queue `briefing`)
- Router: `routers/scholar.py` — 6 routes: POST/GET briefings per source · POST/GET scroll · GET export report
- `tasks/ingest.py` patched — auto-dispatches briefing task on ingest success
- `main.py` patched — scholar router registered
- Tests: 48/48 passing (Gate 2 baseline 15 + Gate 3 33 new) · ruff lint clean · tsc 0 errors

*Frontend (Gate 3):*
- `lib/api.ts` extended — `Briefing`, `IslandScroll`, `ScholarStatus` types + 6 new API calls + `downloadReport`
- `app/(app)/layout.tsx` — added Briefings + Island Scroll nav links; badge bumped to Gate 3
- `app/(app)/briefings/page.tsx` — per-source briefing cards (expand/collapse, re-trigger, 5 s poll for in-progress)
- `app/(app)/scroll/page.tsx` — island scroll tabs (FAQ · Glossary · Timeline · Key Facts) + Expedition Report download

**Blocking issues:** None  
**Next action:** Gate 4 — Scholar's Debate (TTS audio overview)

**Gate 2 fully delivered (backend + frontend):**

*Backend (commit `78b5818`):*
- DB layer: Island/Source/Conversation/Message ORM models + async session + init_db()
- Ingest adapters: pdf.py (PyMuPDF), url.py (trafilatura), youtube.py (v1.x API), paste.py
- Core pipeline: chunker (512-tok, 64-overlap, section-aware, global chunk_index) · embedder (OpenAI + Ollama) · ChromaDB vectorstore · retriever · bge-reranker-v2-m3 · context_builder (Robin prompt, numbered citations)
- Celery task: `ingest_source` (sync engine, parse → chunk → embed → upsert → status update)
- Pydantic schemas: island, source, query request/response
- FastAPI routers: islands CRUD · sources (upload/URL/YT/paste) · query (SSE streaming)
- Tests: 15/15 passing · ruff lint clean

*Frontend (this commit):*
- `lib/api.ts` — typed API client + SSE ReadableStream reader
- `components/IslandSidebar.tsx` — island CRUD + sessionStorage persistence
- `app/(app)/layout.tsx` — shared shell: top nav + island sidebar
- `app/(app)/upload/page.tsx` — PDF drag-drop / URL+YouTube / paste tabs · 2 s source status polling
- `app/(app)/chat/page.tsx` — SSE streaming chat · `[N]` citation chips · expandable citation panel
- `lib/utils.ts` — `cn()` via clsx + tailwind-merge
- Installed: clsx, tailwind-merge · Next.js build: 0 errors · tsc: 0 errors

**Blocking issues:** None  
**Next action:** Gate 3 — Scholar's Toolkit (briefing, scroll, Poneglyph links, export)

---

## Gates (High-level milestones)

| Gate | Name | Done when | Status |
|---|---|---|---|
| **0** | Docs & Planning | README + PRODUCT + ARCHITECTURE + KPIs + PLAN + WORKFLOW written | ✅ |
|| **1** | Repo Scaffold | Monorepo running locally, Next.js + FastAPI both reachable | ✅ |
|| **2** | Core Archive | PDF/URL/YT ingest → embed → ChromaDB → grounded Q&A with citations | ✅ |
|| **3** | Scholar's Toolkit | Briefing + Scroll + Poneglyph links + Expedition Report export | ✅ |
| **4** | Scholars Debate | Dialogue script → TTS → stitched .mp3 → in-browser player | ⏳ |
| **5** | Knowledge Web | Concept graph (react-flow) + Robin Mode (autonomous research) | ⏳ |
| **6** | Multi-user & Islands | Clerk auth + island sharing + S3 + Qdrant migration | ⏳ |

---

## Phase 0 — Documentation & Planning ✅

**Goal:** Write all foundational docs before writing a line of code.

| Task | Status | Notes |
|---|---|---|
| Write `README.md` | ✅ | Project overview, features, stack, roadmap |
| Write `docs/PRODUCT.md` | ✅ | Vision, personas, feature specs, user stories |
| Write `docs/ARCHITECTURE.md` | ✅ | System diagram, components, models, scaling plan |
| Write `docs/KPIs.md` | ✅ | Retrieval, latency, audio, engagement, cost targets |
| Write `docs/PLAN.md` | ✅ | This file |
| Write `docs/WORKFLOW.md` | ✅ | Complete system workflow — 8 flows, volume adaptation, error handling, data lineage |
| Decide stack | ✅ | Next.js 15 + FastAPI + ChromaDB + OpenAI + Celery + Redis |
| Decide model choices | ✅ | text-embedding-3-small + bge-reranker-v2-m3 + gpt-4o-mini + tts-1 |
| Decide scaling path | ✅ | ChromaDB (local) → Qdrant (prod); local Ollama toggle |

**Completed:** 2026-12-17

---

## Phase 1 — Repo Scaffold ⏳

**Goal:** Monorepo initialized. `GET /health` on FastAPI returns 200. Next.js home page loads. Both talk to each other.

**Estimated effort:** 1 day

### 1.1 Monorepo structure

| Task | Status | Notes |
|---|---|---|
| Init git repo | ⏳ | `git init` in `Ohara Archive/` |
| Create `apps/api/` (FastAPI) | ⏳ | `pyproject.toml`, `src/ohara/`, `.venv` |
| Create `apps/web/` (Next.js) | ⏳ | `npx create-next-app@latest` |
| Create `packages/core/` | ⏳ | Shared Python: chunking, embedding, retrieval |
| Create `packages/ingest/` | ⏳ | Source adapters |
| Create `packages/tts/` | ⏳ | Scholars Debate audio pipeline |
| Add root `Makefile` | ⏳ | `make dev`, `make test`, `make lint`, `make format` |
| Add `docker-compose.yml` | ⏳ | FastAPI + Next.js + Redis + ChromaDB |
| Add `.env.example` | ⏳ | `OPENAI_API_KEY`, `OHARA_MODE`, `REDIS_URL` etc. |

### 1.2 FastAPI skeleton

| Task | Status | Notes |
|---|---|---|
| `GET /health` endpoint | ⏳ | Returns `{status: ok, version: 0.1.0}` |
| CORS middleware | ⏳ | Allow Next.js dev origin |
| Pydantic settings (`.env`) | ⏳ | `pydantic-settings` |
| Logging setup | ⏳ | Structured JSON logs |
| Error handler (global) | ⏳ | Returns `{error, detail}` JSON |
| Celery app init | ⏳ | Connects to Redis |

### 1.3 Next.js skeleton

| Task | Status | Notes |
|---|---|---|
| Tailwind CSS configured | ⏳ | |
| shadcn/ui initialized | ⏳ | `npx shadcn-ui@latest init` |
| `GET /api/health` proxy → FastAPI | ⏳ | Confirms frontend ↔ backend link |
| Home page (placeholder) | ⏳ | Ohara Archive title + "Rebuild the library" tagline |
| Island sidebar layout | ⏳ | Left nav + main content area |
| Theme: dark parchment + teal accent | ⏳ | CSS variables: `--background`, `--accent` |

**Gate 1 done when:** `make dev` spins up everything; browser shows home page; `/health` returns 200.

---

## Phase 2 — Core Archive ⏳

**Goal:** Upload a PDF, ask a question, get a cited answer.

**Estimated effort:** 1 week

### 2.1 Ingest pipeline

| Task | Status | Notes |
|---|---|---|
| `packages/ingest/pdf.py` — PyMuPDF adapter | ⏳ | Returns `[{text, page, source_id}]` |
| `packages/ingest/url.py` — Trafilatura adapter | ⏳ | Returns `[{text, url, source_id}]` |
| `packages/ingest/youtube.py` — transcript adapter | ⏳ | `youtube-transcript-api`, timestamped chunks |
| `packages/ingest/paste.py` — plain text adapter | ⏳ | Direct split |
| `packages/core/chunker.py` — hierarchical chunker | ⏳ | 512 tokens, 64 overlap, section-aware |
| `packages/core/embedder.py` — embedding wrapper | ⏳ | OpenAI + Ollama toggle, batch 100 |
| `packages/core/vectorstore.py` — ChromaDB wrapper | ⏳ | Per-island collection, upsert, delete |
| Celery task: `ingest_source` | ⏳ | Async: parse → chunk → embed → store |
| `POST /islands/{id}/sources` API | ⏳ | Accepts file / URL / paste, enqueues task |
| `GET /islands/{id}/sources/{source_id}/status` | ⏳ | Returns ingest job status |

### 2.2 Retrieval engine

| Task | Status | Notes |
|---|---|---|
| `packages/core/retriever.py` — ANN search | ⏳ | ChromaDB query, top-20, cosine |
| `packages/core/reranker.py` — cross-encoder | ⏳ | bge-reranker-v2-m3, top-5 |
| `packages/core/context_builder.py` | ⏳ | Formats chunks for LLM prompt |
| Grounding prompt | ⏳ | Strict: answer only from context; say "not found" if absent |
| Citation resolver | ⏳ | Maps `[1]` → `{source_id, page, char_offset}` |

### 2.3 Q&A API

| Task | Status | Notes |
|---|---|---|
| `POST /islands/{id}/query` | ⏳ | Returns `{answer, citations[]}`, streaming |
| Streaming SSE response | ⏳ | First token < 1.5s |
| Void detection | ⏳ | Returns "not in archive" message with 0 citations |
| Conversation history (in-memory) | ⏳ | Last 5 turns passed as context |
| `GET /islands/{id}/conversations` | ⏳ | List past sessions |

### 2.4 Frontend — Upload + Chat

| Task | Status | Notes |
|---|---|---|
| Source upload panel | ⏳ | Drag-drop PDF, URL input, paste area |
| Upload progress indicator | ⏳ | Polling `/status` every 2s |
| Chat interface | ⏳ | Message list + input + streaming response |
| Citation chips | ⏳ | Inline `[source, p.4]` chips in answer |
| Source viewer panel | ⏳ | Opens PDF/text at cited passage (Poneglyph link) |
| Island sidebar | ⏳ | List islands, switch, create new |

### 2.5 Tests

| Task | Status | Notes |
|---|---|---|
| `tests/test_chunker.py` | ⏳ | Chunk size, overlap, non-empty |
| `tests/test_embedder.py` | ⏳ | Mocked OpenAI, correct shape |
| `tests/test_retriever.py` | ⏳ | Returns top-k, correct metadata |
| `tests/test_reranker.py` | ⏳ | Reorders correctly |
| `tests/test_ingest_pdf.py` | ⏳ | Sample PDF → chunks |
| `tests/test_query_api.py` | ⏳ | End-to-end: ingest → query → cited answer |
| Retrieval golden eval (manual) | ⏳ | 20 Q&A pairs, Precision@5 ≥ 0.80 |

**Gate 2 done when:** Upload a 10-page PDF → ask 5 questions → get cited answers with Precision@5 ≥ 0.80, p95 latency ≤ 3s.

---

## Phase 3 — Scholar's Toolkit ⏳

**Goal:** Auto-generate briefings, study tools, and export.

**Estimated effort:** 1 week

### 3.1 Scholar's Briefing

| Task | Status | Notes |
|---|---|---|
| Briefing prompt (LLM) | ⏳ | Summary + key topics + 5 Qs, structured JSON |
| Celery task: `generate_briefing` | ⏳ | Auto-triggered after ingest completes |
| `GET /islands/{id}/sources/{id}/briefing` | ⏳ | Returns briefing JSON |
| Briefing card in UI | ⏳ | Shows on source click in sidebar |

### 3.2 The Scroll (Study Tools)

| Task | Status | Notes |
|---|---|---|
| FAQ generator (LLM) | ⏳ | 10 cited Q&A pairs per island |
| Glossary generator (LLM) | ⏳ | Key terms defined from sources |
| Timeline extractor (LLM) | ⏳ | Chronological events, cited |
| Key Facts extractor (LLM) | ⏳ | Bulleted claims, cited |
| `POST /islands/{id}/scroll` | ⏳ | Triggers generation, returns scroll JSON |
| Scroll UI panel | ⏳ | Tabbed: FAQ / Glossary / Timeline / Key Facts |

### 3.3 Poneglyph Links

| Task | Status | Notes |
|---|---|---|
| Citation → passage resolver | ⏳ | `{source_id, page, char_offset}` → highlighted text |
| PDF viewer with highlight | ⏳ | `react-pdf` + scroll-to-passage |
| URL source viewer | ⏳ | Cached page with passage highlighted |

### 3.4 Expedition Report (Export)

| Task | Status | Notes |
|---|---|---|
| Markdown report generator | ⏳ | Island name + sources + briefings + Q&A history |
| `GET /islands/{id}/export/report` | ⏳ | Returns `.md` file download |
| ZIP export | ⏳ | Sources + report + scroll |

### 3.5 Tests

| Task | Status | Notes |
|---|---|---|
| `tests/test_briefing.py` | ⏳ | Mocked LLM, correct structure |
| `tests/test_scroll.py` | ⏳ | FAQ/glossary/timeline non-empty, all cited |
| `tests/test_export.py` | ⏳ | Markdown contains all sources |

**Gate 3 done when:** A 5-source island generates Briefings for all sources and a full Scroll in < 30s total.

---

## Phase 4 — Scholars Debate ⏳

**Goal:** Generate a 5-minute Robin ↔ Clover audio podcast from island sources.

**Estimated effort:** 1 week

### 4.1 Dialogue Script Generator

| Task | Status | Notes |
|---|---|---|
| Talking points extractor (LLM) | ⏳ | Structured key claims from island |
| Dialogue prompt (LLM: gpt-4o) | ⏳ | Robin + Clover exchange, 10–15 turns |
| Focus area param | ⏳ | User can specify topic focus |
| Length param | ⏳ | 2 / 5 / 10 minute targets → token budget |
| `POST /islands/{id}/debate` | ⏳ | Accepts `{length_min, focus}`, returns job_id |

### 4.2 TTS Pipeline

| Task | Status | Notes |
|---|---|---|
| `packages/tts/synthesizer.py` | ⏳ | OpenAI tts-1: nova (Robin) + onyx (Clover) |
| Async parallel TTS (asyncio) | ⏳ | All lines requested concurrently |
| FFmpeg stitch | ⏳ | 400ms pause between speakers |
| VTT transcript generator | ⏳ | Synchronized highlighting |
| `.mp3` → local `/audio/` or S3 | ⏳ | Configurable via env |
| `GET /islands/{id}/debate/{id}` | ⏳ | Returns `{audio_url, transcript_url, duration_s}` |

### 4.3 Frontend — Audio Player

| Task | Status | Notes |
|---|---|---|
| Audio player component | ⏳ | Play/pause, seek, speed (0.75×/1×/1.25×/1.5×) |
| Transcript panel | ⏳ | Synchronized with playback, speaker labels |
| Debate generation UI | ⏳ | Length + focus inputs, progress indicator |
| Download button | ⏳ | Save .mp3 locally |

### 4.4 Tests

| Task | Status | Notes |
|---|---|---|
| `tests/test_dialogue_gen.py` | ⏳ | Mocked LLM, correct speaker alternation |
| `tests/test_tts.py` | ⏳ | Mocked OpenAI TTS, file written |
| `tests/test_stitch.py` | ⏳ | FFmpeg output is valid .mp3 |
| Grounding eval (manual) | ⏳ | 3 episodes, ≥ 95% claims traceable |

**Gate 4 done when:** A 5-min Scholars Debate episode generated from a 5-source island, plays in browser, grounding ≥ 95%.

---

## Phase 5 — Knowledge Web ⏳

**Goal:** Visual concept graph + autonomous Robin Mode research.

**Estimated effort:** 1 week

### 5.1 Knowledge Web (Mind Map)

| Task | Status | Notes |
|---|---|---|
| Concept triple extractor (LLM) | ⏳ | `(concept, relationship, concept)` JSON |
| `packages/core/graph_builder.py` | ⏳ | NetworkX in-memory graph |
| `GET /islands/{id}/graph` | ⏳ | Returns `{nodes[], edges[]}` JSON |
| `react-flow` graph component | ⏳ | Interactive: zoom, pan, click-to-source |
| Node → source filter | ⏳ | Click node → highlight which sources mention it |
| Relationship type filter | ⏳ | supports / contradicts / extends / defines |

### 5.2 Robin Mode (Autonomous Research)

| Task | Status | Notes |
|---|---|---|
| Research planner (LLM) | ⏳ | Topic → 5–10 sub-questions |
| Search integration | ⏳ | Tavily API or Brave Search API |
| Auto-ingest from search results | ⏳ | Scrape + standard ingest pipeline |
| `POST /islands/{id}/robin` | ⏳ | Accepts `{topic}`, returns job_id |
| Robin Mode progress UI | ⏳ | Live feed: "Searching…" → "Ingesting X…" → "Done" |

### 5.3 Tests

| Task | Status | Notes |
|---|---|---|
| `tests/test_graph.py` | ⏳ | Triples extracted, graph valid |
| `tests/test_robin.py` | ⏳ | Mocked search + ingest, 5 sources added |

**Gate 5 done when:** Knowledge Web renders for a 10-source island; Robin Mode ingests 5 web sources for a given topic autonomously.

---

## Phase 6 — Multi-user & Islands ⏳

**Goal:** Auth, sharing, production storage, Qdrant migration.

**Estimated effort:** 1 week

### 6.1 Auth

| Task | Status | Notes |
|---|---|---|
| Clerk integration (Next.js) | ⏳ | `@clerk/nextjs` |
| Clerk JWT validation (FastAPI) | ⏳ | Middleware: `user_id` from token |
| User row on first login | ⏳ | Supabase `users` table |
| Protect all island routes | ⏳ | Only island owner can read/write |

### 6.2 Island Sharing

| Task | Status | Notes |
|---|---|---|
| Share token generation | ⏳ | Signed, read-only, revocable |
| `GET /shared/{token}/query` | ⏳ | Public Q&A on shared island |
| Share link UI | ⏳ | Copy link button in island settings |

### 6.3 Storage Migration

| Task | Status | Notes |
|---|---|---|
| S3 bucket setup | ⏳ | Source files + audio files |
| CloudFront CDN | ⏳ | Audio delivery |
| ChromaDB → Qdrant migration script | ⏳ | Re-embed not needed; migrate vectors |
| Qdrant Cloud collection-per-island | ⏳ | |

### 6.4 Supabase Schema

| Task | Status | Notes |
|---|---|---|
| `users` table | ⏳ | |
| `islands` table | ⏳ | |
| `sources` table | ⏳ | |
| `source_chunks` table | ⏳ | |
| `conversations` + `messages` tables | ⏳ | |
| `debates` table | ⏳ | |
| Row-level security policies | ⏳ | Users see only their islands |

**Gate 6 done when:** 3 real users each create islands, share one, and Q&A works through share link; audio files served from CloudFront.

---

## Decisions Log

| Date | Decision | Rationale |
|---|---|---|
| 2026-12-17 | Stack: Next.js 15 + FastAPI + ChromaDB + Celery + Redis | ML-native backend, React ecosystem frontend, local-first vector store |
| 2026-12-17 | Embedding: `text-embedding-3-small` (cloud) / `mxbai-embed-large` (local) | Quality/cost balance; local parity acceptable |
| 2026-12-17 | Reranker: `bge-reranker-v2-m3` from day 1 | Retrieval quality matters more than the marginal latency cost |
| 2026-12-17 | LLM: `gpt-4o-mini` routine / `gpt-4o` for Debate + Robin Mode | Tiered by complexity; keeps cost ≤ $0.10/episode |
| 2026-12-17 | TTS: OpenAI `tts-1`, voices nova (Robin) + onyx (Clover) | Low latency, two distinct voices, no extra API |
| 2026-12-17 | Local mode toggle: `OHARA_MODE=local` env var | Offline-capable; Ollama for embed + LLM, edge-tts for TTS |
| 2026-12-17 | Auth: Clerk | Fastest to ship; good Next.js SDK |
| 2026-12-17 | Vector DB: ChromaDB → Qdrant migration path | No code rewrite; same interface |

---

## Errors & Fixes Log

*None yet — project pre-implementation.*

---

## Update Protocol

After every completed task or gate:
1. Mark tasks ✅ with completion date
2. Update "Current Status" block at the top
3. Add any new decisions to the Decisions Log
4. Add any bugs/fixes to the Errors & Fixes Log
5. Commit: `docs: update PLAN.md — Gate N complete`


---

## Gate 10 — Search & Filter + URL Bug Fixes ✅

**Commit:** TBD (after this commit)  
**Tests:** 10 new tests → 119/119 total

### Features shipped

| Area | Change |
|---|---|
| `GET /api/islands/{id}/sources` | Added `q` (title search, case-insensitive), `status`, `source_type` query params; 422 on invalid enum values |
| `apps/web/src/lib/api.ts` | `listSources()` now accepts `{ q?, status?, source_type? }` params |
| Upload page | Search bar (title substring) + status dropdown + type dropdown; "Clear filters" button with count badge; "No sources match your filters" empty state |
| `graph/page.tsx` | Fixed hardcoded `localhost:4000` → `API_BASE` from `@/lib/api` |
| `robin/page.tsx` | Fixed hardcoded `localhost:4000` → `API_BASE` from `@/lib/api` |

### Tests added (`test_gate10.py`)

- `test_list_sources_no_filter_returns_all`
- `test_list_sources_q_matches_title`
- `test_list_sources_q_case_insensitive`
- `test_list_sources_q_no_match_returns_empty`
- `test_list_sources_status_filter`
- `test_list_sources_source_type_filter`
- `test_list_sources_combined_filters`
- `test_list_sources_invalid_status_422`
- `test_list_sources_invalid_source_type_422`
- `test_list_sources_empty_q_returns_all`

## Gate 11 — Deployment Config ✅

| Artefact | Change | Notes |
|---|---|---|
| `apps/api/Dockerfile` | Copies `uv.lock`; `uv sync --frozen`; copies `migrations/` + `alembic.ini`; CMD runs `alembic upgrade head &&` before uvicorn | Reproducible builds + auto-schema on first deploy |
| `railway.toml` | `startCommand` includes migration; documents Celery worker with all 7 queues; documents ChromaDB Railway service setup | 3-service Railway project |
| `apps/web/vercel.json` | Added `NEXT_PUBLIC_API_URL` env placeholder | Frontend knows where the API lives |
| `apps/api/src/ohara/core/celery.py` | Uncommented all 6 task includes; added all 6 queue routes; auto-detects `rediss://` for Upstash TLS SSL config | Tasks actually register on worker boot |
| `migrations/versions/0001_initial_schema.py` | Full hand-written initial Alembic migration (10 tables, 6 enums) | Zero-migration first deploy to Neon |
| `DEPLOY.md` | Step-by-step guide: Neon → Upstash → Clerk → Railway (3 services) → Vercel + troubleshooting table | |

**Tests:** 18 new config-lint tests in `tests/test_gate11.py` — 137/137 total ✅  
**Commit:** `1ddfd2b`

## Gate 12 — Production Hardening ✅

| Artefact | Change | Notes |
|---|---|---|
| `apps/api/src/ohara/middleware/__init__.py` | NEW — package init | - |
| `apps/api/src/ohara/middleware/security.py` | NEW — `SecurityHeadersMiddleware` | HSTS (non-DEBUG only), X-Frame-Options: DENY, X-Content-Type-Options: nosniff, Referrer-Policy, X-XSS-Protection, Content-Security-Policy, Permissions-Policy |
| `apps/api/src/ohara/middleware/request_id.py` | NEW — `RequestIDMiddleware` | Reads/generates UUID4 `X-Request-ID`, binds `request_id`+`method`+`path` to structlog contextvars per request |
| `apps/api/src/ohara/core/limiter.py` | NEW — shared `slowapi.Limiter` | `key_func=get_remote_address`; default 60/minute; docs on heavy (10/min) + strict (5/min) limits |
| `apps/api/src/ohara/main.py` | MODIFIED — middleware wired | `SecurityHeadersMiddleware`, `RequestIDMiddleware`, `SlowAPIMiddleware`; `app.state.limiter`; `RateLimitExceeded` handler |
| `apps/api/src/ohara/routers/health.py` | MODIFIED — deep health | `GET /health` (liveness, fast) + `GET /health/deep` (readiness — pings DB/Redis/ChromaDB; per-service latency_ms; 503 on any failure) |
| `apps/api/src/ohara/db/session.py` | MODIFIED — Neon pool | `pool_size=5, max_overflow=10, pool_recycle=300, pool_pre_ping=True` |
| `apps/api/src/ohara/core/config.py` | MODIFIED — fail-fast validators | `validate_clerk_key` + `validate_openai_key` only raise when `OHARA_MODE=cloud`; `validate_mode` enforces cloud/local |
| `apps/api/src/ohara/tasks/ingest.py` | MODIFIED — timeouts | `soft_time_limit=300, time_limit=360` |
| `apps/api/src/ohara/tasks/briefing.py` | MODIFIED — timeouts | `soft_time_limit=180, time_limit=240` |
| `apps/api/src/ohara/tasks/debate.py` | MODIFIED — timeouts | `soft_time_limit=480, time_limit=600` (longest — LLM + TTS stitch) |
| `apps/api/src/ohara/tasks/graph.py` | MODIFIED — timeouts | `soft_time_limit=240, time_limit=300` |
| `apps/api/src/ohara/tasks/research.py` | MODIFIED — timeouts | `soft_time_limit=300, time_limit=360` |
| `apps/api/src/ohara/tasks/scroll.py` | MODIFIED — timeouts | `soft_time_limit=180, time_limit=240` |
| `apps/api/src/ohara/routers/sources.py` | MODIFIED — rate limits | `@limiter.limit("10/minute")` on `/upload` and POST `/` |
| `apps/api/src/ohara/routers/query.py` | MODIFIED — rate limits | `@limiter.limit("20/minute")` on `/query` |
| `apps/api/src/ohara/routers/debate.py` | MODIFIED — rate limits | `@limiter.limit("5/minute")` on `POST /{island_id}/debate` |
| `apps/api/tests/conftest.py` | NEW — test bootstrap | Sets `OHARA_MODE=local` env before Settings singleton loads; prevents validator errors in local runs |
| `pyproject.toml` / `uv.lock` | MODIFIED — `slowapi` added | rate limiting library |

### Rate limit tiers
| Tier | Limit | Routes |
|---|---|---|
| Default | 60/min | All routes |
| Heavy | 20/min | `POST /query` |
| Ingest | 10/min | `POST /sources`, `POST /sources/upload` |
| Strict | 5/min | `POST /debate` |

### Celery timeout matrix
| Task | soft | hard | Reason |
|---|---|---|---|
| ingest | 300 s | 360 s | Parse + chunk + embed large docs |
| briefing | 180 s | 240 s | LLM summary over chunks |
| debate | 480 s | 600 s | LLM dialogue + TTS stitch (longest) |
| graph | 240 s | 300 s | NER + KG extraction |
| research | 300 s | 360 s | Web search + LLM synthesis |
| scroll | 180 s | 240 s | Short LLM briefing |

**Tests:** 59 new Gate 12 tests in `tests/test_gate12.py` — 196/196 total ✅  
**Commit:** TBD
