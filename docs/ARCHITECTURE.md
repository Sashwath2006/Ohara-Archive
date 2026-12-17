# Ohara Archive — Architecture Document

> Version 0.1 · Draft · December 2026

---

## 1. System Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│  Browser (Next.js 15)                                               │
│  Island sidebar · Chat · Audio player · Knowledge Web · Scroll      │
└────────────────────────┬────────────────────────────────────────────┘
                         │  HTTPS / WebSocket
┌────────────────────────▼────────────────────────────────────────────┐
│  FastAPI  (Python 3.11)                                             │
│  /ingest  /query  /brief  /scroll  /debate  /graph  /export        │
└───┬──────────────┬──────────────┬──────────────┬────────────────────┘
    │              │              │              │
    ▼              ▼              ▼              ▼
Ingest         Retrieval       LLM           TTS
Worker         Engine          Router        Pipeline
(Celery)       (Core)          (gpt-4o /     (OpenAI tts-1
                               local)         → .mp3)
    │              │
    ▼              ▼
ChromaDB       PostgreSQL
(vectors)      (metadata)
```

---

## 2. Component Breakdown

### 2.1 Ingest Worker

Runs asynchronously via Celery + Redis. Never blocks the API.

```
Source (PDF / URL / YT / paste)
    │
    ├── PDF          → PyMuPDF → text + page numbers
    │                  → if scanned: Mistral OCR fallback
    ├── URL          → Trafilatura → clean article text
    ├── YouTube      → youtube-transcript-api → timestamped transcript
    ├── .docx        → python-docx → paragraphs
    └── paste        → direct text
    │
    ▼
Hierarchical Chunker
    section → paragraph → sentence overlap
    chunk size: 512 tokens, overlap: 64 tokens
    │
    ▼
Embedder
    text-embedding-3-small (OpenAI)
    or mxbai-embed-large (Ollama local mode)
    batch size: 100 chunks
    │
    ▼
ChromaDB
    collection: island_{island_id}
    metadata: source_id, page, char_offset, source_type
```

---

### 2.2 Retrieval Engine

```
User query
    │
    ▼
Query Embedder (same model as ingest)
    │
    ▼
ChromaDB ANN search
    top_k = 20, cosine similarity
    filter: source_ids (if user selected specific sources)
    │
    ▼
Reranker
    bge-reranker-v2-m3 (local cross-encoder)
    or Cohere Rerank v3.5 (production)
    → top_k = 5
    │
    ▼
Context builder
    chunks + metadata → formatted context block
    max context: 8,000 tokens
    │
    ▼
LLM (gpt-4o-mini)
    system: strict grounding prompt
    output: answer + inline citations
    │
    ▼
Citation resolver
    citation → source_id + page + char_offset
    → Poneglyph link (deep link into source viewer)
```

---

### 2.3 LLM Router

Routes tasks to appropriate models based on cost and complexity:

| Task | Model | Reason |
|---|---|---|
| Q&A (routine) | `gpt-4o-mini` | Cheap, fast, 128K context |
| Scholar's Briefing | `gpt-4o-mini` | Structured output, low complexity |
| The Scroll (FAQ/glossary) | `gpt-4o-mini` | Batch, structured |
| Scholars Debate script | `gpt-4o` | High coherence, long output |
| Robin Mode planning | `gpt-4o` | Multi-step reasoning |
| Knowledge Web extraction | `gpt-4o-mini` | Structured JSON output |
| Local / offline mode | `llama3.1:8b` via Ollama | No API key required |

---

### 2.4 TTS Pipeline (Scholars Debate)

```
Dialogue script (JSON: [{speaker, line}, ...])
    │
    ├── Robin lines  → OpenAI tts-1, voice: "nova"  (calm, female)
    └── Clover lines → OpenAI tts-1, voice: "onyx"  (warm, male)
    │
    ▼
Parallel TTS requests (asyncio gather)
    │
    ▼
Audio segments (.mp3 chunks)
    │
    ▼
FFmpeg stitch → single .mp3 with 400ms pause between speakers
    │
    ▼
S3 upload (or local /audio/ folder)
    │
    ▼
Signed URL returned to frontend → HTML5 audio player
    + VTT transcript file for synchronized highlighting
```

---

### 2.5 Knowledge Web

```
All chunks in island
    │
    ▼
LLM: extract (concept, relationship, concept) triples
    prompt: "List the key concepts and how they relate"
    output: structured JSON
    │
    ▼
Graph builder (NetworkX in-memory)
    nodes = concepts, edges = relationships
    │
    ▼
JSON graph → frontend (react-flow)
    interactive: zoom, filter, click-to-source
```

---

## 3. Data Model

### PostgreSQL (Supabase)

```sql
users          (id, email, created_at, plan)
islands        (id, user_id, name, description, created_at, share_token)
sources        (id, island_id, type, name, url, file_path, status, created_at)
source_chunks  (id, source_id, chroma_id, page, char_offset, text_preview)
conversations  (id, island_id, created_at)
messages       (id, conversation_id, role, content, citations_json, created_at)
debates        (id, island_id, audio_url, transcript_url, duration_s, created_at)
```

### ChromaDB

```
Collection: island_{island_id}
  Document:  chunk text
  Embedding: 1536-dim float32 (text-embedding-3-small)
  Metadata:  source_id, source_type, page, char_offset, island_id
```

---

## 4. Model Decisions

### Embedding: `text-embedding-3-small`

- 1,536 dimensions — sufficient for semantic retrieval at island scale
- $0.02 per 1M tokens — cheapest OpenAI embedding option
- Benchmarks: MTEB score 62.3 (vs large: 64.6) — acceptable quality loss for 6× cost savings
- Local fallback: `mxbai-embed-large` via Ollama (MTEB: 64.7, free, 1024-dim)

### Reranker: `bge-reranker-v2-m3`

- Cross-encoder: sees both query and chunk together — far more accurate than cosine similarity alone
- Runs locally (no API cost) — 100ms per rerank batch on CPU
- BEIR benchmark: 57.9 nDCG@10 — best open-source reranker at this size

### LLM: `gpt-4o-mini` primary

- 128K context window — fits entire island summary + Q&A context
- $0.15/$0.60 per 1M tokens — 17× cheaper than gpt-4o
- Function calling + structured JSON output — reliable for briefings, scrolls, graph extraction

### TTS: `openai tts-1`

- Two distinct voices: `nova` (Robin) + `onyx` (Clover)
- Latency: ~1–2s per segment, ~20–30s total for a 5-min episode
- $15 per 1M characters — a 5-min debate ≈ 4,000 chars ≈ $0.06

---

## 5. Scaling Plan

### Phase 1: Solo / Local

```
Single FastAPI process
ChromaDB local file
No queue — synchronous ingest
OpenAI API (pay per use)
```

**Ceiling:** ~5 concurrent users, ~100 sources per island

---

### Phase 2: Personal + Friends (< 50 users)

```
FastAPI (2 replicas, Railway)
Celery + Redis (async ingest)
ChromaDB (single container, persistent volume)
Postgres (Supabase free tier)
S3 (audio files)
```

**Cost at 50 DAU:** ~$30–50/month (Railway + OpenAI + S3)

---

### Phase 3: Small Product (< 5,000 users)

```
FastAPI (auto-scale, 2–8 replicas)
Qdrant Cloud (replace ChromaDB — managed, sharded)
Celery workers (auto-scale 1–4)
Redis (Upstash)
Postgres (Supabase pro)
S3 + CloudFront (audio CDN)
Embedding cache (Redis) — don't re-embed identical chunks
```

**Cost at 1,000 DAU:** ~$500–800/month
**Break-even:** ~$0.10/user/day → $3/month → price at $9–15/month

---

### Phase 4: Enterprise (10,000+ users)

```
Kubernetes (EKS or GKE)
Ray Serve (LLM inference batching)
Qdrant (self-hosted, sharded across 3 nodes)
Kafka (ingest event queue)
CDN (CloudFront for audio, global PoPs)
Model: private GPT-4o endpoint or fine-tuned open-source
SLA: p95 Q&A < 3s, Scholars Debate generation < 60s
```

---

## 6. Local / Offline Mode

Full stack runnable with no API keys:

| Component | Cloud | Local |
|---|---|---|
| Embedding | text-embedding-3-small | mxbai-embed-large (Ollama) |
| LLM | gpt-4o-mini | llama3.1:8b (Ollama) |
| Reranker | Cohere Rerank | bge-reranker-v2-m3 (local) |
| TTS | OpenAI tts-1 | edge-tts (free, 300+ voices) |
| Vector DB | ChromaDB | ChromaDB (same) |
| Storage | S3 | Local filesystem |

Toggle via `OHARA_MODE=local` env variable.

---

## 7. Security

| Concern | Mitigation |
|---|---|
| User data isolation | Per-island ChromaDB collection + row-level Postgres RLS |
| Source file access | Pre-signed S3 URLs with 1h expiry |
| API key exposure | Server-side only — never sent to frontend |
| Shared island links | Read-only token, no write access |
| Rate limiting | FastAPI middleware: 60 req/min per user |
| PII in sources | Warn user on upload — no automatic PII scrubbing in v1 |

---

## 8. Tech Stack Summary

| Layer | Choice | Reason |
|---|---|---|
| Frontend | Next.js 15 + Tailwind + shadcn/ui | App Router, RSC, fast iteration |
| Backend | FastAPI (Python 3.11) | Async, ML-native, easy Celery integration |
| Vector DB | ChromaDB → Qdrant | Local-first, migrate without code changes |
| Embeddings | text-embedding-3-small | Quality/cost balance |
| Reranker | bge-reranker-v2-m3 | Best open-source, zero API cost |
| LLM | gpt-4o-mini + gpt-4o | Tiered by task complexity |
| TTS | OpenAI tts-1 | Low latency, two distinct voices |
| OCR | PyMuPDF + Mistral OCR | Coverage for all PDF types |
| Queue | Celery + Redis | Battle-tested async ingest |
| Auth | Clerk | Fastest to ship, good Next.js SDK |
| DB | PostgreSQL (Supabase) | Managed, free tier, RLS support |
| Storage | Local → S3 + CloudFront | Graduated path |
| Deployment | Railway (API) + Vercel (web) | Zero-config, good free tiers |

