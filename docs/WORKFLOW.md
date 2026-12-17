# Ohara Archive — Complete System Workflow

> Version 0.1 · December 2026
> This document describes every flow in the system end-to-end, including how the system detects and adapts to volume at each layer.

---

## Table of Contents

1. [System Topology](#1-system-topology)
2. [Flow 1 — User Onboarding](#2-flow-1--user-onboarding)
3. [Flow 2 — Source Ingest](#3-flow-2--source-ingest)
4. [Flow 3 — Grounded Q&A](#4-flow-3--grounded-qa)
5. [Flow 5 — Scholar's Briefing](#5-flow-4--scholars-briefing)
6. [Flow 5 — The Scroll (Study Tools)](#6-flow-5--the-scroll-study-tools)
7. [Flow 6 — Scholars Debate (Audio)](#7-flow-6--scholars-debate-audio)
8. [Flow 7 — Knowledge Web](#8-flow-7--knowledge-web)
9. [Flow 8 — Robin Mode (Autonomous Research)](#9-flow-8--robin-mode-autonomous-research)
10. [Volume Adaptation Strategy](#10-volume-adaptation-strategy)
11. [Error Handling & Fallbacks](#11-error-handling--fallbacks)
12. [Data Flow Summary](#12-data-flow-summary)

---

## 1. System Topology

The system is split into three runtime planes that communicate over HTTP and a message queue:

```
┌────────────────────────────────────────────────────────────────────────────┐
│  FRONTEND PLANE (Next.js 15, Vercel)                                       │
│                                                                            │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │
│  │  Island UI   │  │  Chat / Q&A  │  │ Audio Player │  │ Graph / Web  │  │
│  └──────────────┘  └──────────────┘  └──────────────┘  └──────────────┘  │
│               │               │               │               │            │
└───────────────┼───────────────┼───────────────┼───────────────┼────────────┘
                │         HTTPS + SSE           │               │
┌───────────────┼───────────────────────────────┼───────────────┼────────────┐
│  API PLANE (FastAPI, Railway)                                              │
│                                                                            │
│  ┌────────────────────────────────────────────────────────────────────┐   │
│  │  Router Layer                                                      │   │
│  │  /ingest  /query  /brief  /scroll  /debate  /graph  /robin        │   │
│  └───────────────────────────────┬────────────────────────────────────┘   │
│                                  │                                         │
│   ┌──────────────┐   ┌───────────▼──────────┐   ┌──────────────────────┐  │
│   │  Ingest      │   │  Retrieval Engine    │   │  LLM Router          │  │
│   │  Dispatcher  │   │  embed→ANN→rerank    │   │  gpt-4o-mini / 4o    │  │
│   └──────┬───────┘   └──────────────────────┘   └──────────────────────┘  │
│          │ enqueue                                                          │
└──────────┼─────────────────────────────────────────────────────────────────┘
           │
┌──────────▼─────────────────────────────────────────────────────────────────┐
│  WORKER PLANE (Celery + Redis, Railway)                                    │
│                                                                            │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │
│  │ ingest_pdf   │  │ ingest_url   │  │ ingest_yt    │  │ gen_debate   │  │
│  └──────────────┘  └──────────────┘  └──────────────┘  └──────────────┘  │
│               │                                                            │
│        writes to:                                                          │
│  ┌──────────────────┐    ┌──────────────────┐    ┌──────────────────┐    │
│  │   ChromaDB       │    │   PostgreSQL      │    │   S3 / Local     │    │
│  │  (vectors)       │    │  (metadata)       │    │  (files, audio)  │    │
│  └──────────────────┘    └──────────────────┘    └──────────────────┘    │
└────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Flow 1 — User Onboarding

```
User visits app
      │
      ▼
Is authenticated? ──No──► Clerk sign-in / sign-up
      │                         │
      │                         ▼
      │                   JWT issued
      │                         │
      ▼◄────────────────────────┘
Check user record in Postgres
      │
      ├── Exists? ──► Load user's islands → Island sidebar
      │
      └── New user? ──► INSERT into users table
                              │
                              ▼
                        Create default Island
                        "My First Archive"
                              │
                              ▼
                        Onboarding modal:
                        - Drag a PDF, paste a URL,
                          or drop a YouTube link
                        - Skip → empty Island
                              │
                              ▼
                        Home: empty Island
                        with upload panel prominent
```

**State stored:** `users(id, email, plan)`, `islands(id, user_id, name)`

---

## 3. Flow 2 — Source Ingest

This is the most critical flow. It runs asynchronously in all cases.

### 3.1 Upload entry points

```
User action:
  ┌─────────────────────────────────────────────────────┐
  │ A. Drag-drop PDF/DOCX/PPTX onto upload panel        │
  │ B. Paste URL into URL input field                   │
  │ C. Paste raw text into paste area                   │
  │ D. Enter YouTube URL                                │
  │ E. Robin Mode (automated — see Flow 8)              │
  └────────────────────────┬────────────────────────────┘
                           │
                           ▼
         POST /islands/{island_id}/sources
         body: { type, file|url|text, name }
                           │
                           ▼
              Validate: island belongs to user
              Generate: source_id (UUID)
              INSERT: sources row (status=queued)
                           │
                           ▼
              Enqueue Celery task: ingest_source(source_id)
                           │
                           ▼
              Return: { source_id, status: "queued" }
              Frontend polls: GET /sources/{id}/status every 2s
```

### 3.2 Celery worker — parse stage

```
ingest_source(source_id) task:
      │
      ├── type == "pdf"
      │       │
      │       ▼
      │   PyMuPDF: open file
      │       │
      │       ├── has text layer? ──Yes──► extract text per page
      │       │                             [{text, page_num, char_offset}]
      │       │
      │       └── scanned only? ──► Mistral OCR API
      │                               render page as image → OCR → text
      │                               (fallback, billed per page)
      │
      ├── type == "url"
      │       │
      │       ▼
      │   Trafilatura: fetch + clean
      │       ├── Success ──► [{text, url, section}]
      │       └── Fail (429/bot wall) ──► Playwright headless fallback
      │                                     ├── Success ──► text
      │                                     └── Fail ──► mark source error
      │
      ├── type == "youtube"
      │       │
      │       ▼
      │   youtube-transcript-api
      │       ├── Success ──► [{text, start_s, duration_s}]
      │       └── No captions ──► Whisper transcribe (audio download)
      │                            (heavy: queued as separate task)
      │
      ├── type == "docx"
      │       ▼
      │   python-docx: paragraphs + headings ──► [{text, section}]
      │
      └── type == "paste"
              ▼
          Direct text ──► [{text}]
```

### 3.3 Celery worker — chunk stage

```
Raw text segments
      │
      ▼
Hierarchical Chunker
      │
      Step 1: Section split (by heading, double newline, page break)
      Step 2: Per section → sentence tokenizer (spacy sent_tokenize)
      Step 3: Sliding window
              window_size  = 512 tokens (cl100k_base)
              overlap      = 64 tokens
              min_chunk    = 50 tokens (discard smaller)
      Step 4: Tag each chunk:
              {
                text,
                source_id,
                island_id,
                section_title,
                page       (PDF) | timestamp_s (YouTube) | null,
                char_offset,
                chunk_index,
                token_count
              }
      │
      ▼
Dedup check:
      hash = sha256(text.strip().lower())
      if hash exists in source_chunks for this island → skip
      (prevents re-embedding when same doc uploaded twice)
```

### 3.4 Celery worker — embed stage

```
Chunks (deduplicated)
      │
      ▼
OHARA_MODE check:
      │
      ├── cloud ──► OpenAI Embeddings API
      │               model: text-embedding-3-small
      │               batch: 100 chunks per request
      │               dimensions: 1536
      │               rate limit: 1M tokens/min → throttle if >500 chunks
      │
      └── local ──► Ollama HTTP API
                      model: mxbai-embed-large
                      dimensions: 1024
                      sequential (no batch API)
      │
      ▼
Embedding vectors: [[float32 × 1536], ...]
```

### 3.5 Celery worker — store stage

```
Vectors + chunks
      │
      ▼
ChromaDB upsert:
      collection: island_{island_id}
      documents:  [chunk.text, ...]
      embeddings: [vector, ...]
      ids:        [chunk_id, ...]
      metadatas:  [{source_id, page, char_offset, section_title, island_id}, ...]
      │
      ▼
PostgreSQL INSERT:
      source_chunks(id, source_id, chroma_id, page, char_offset, text_preview)
      (text_preview = first 200 chars — for citation display without re-fetching)
      │
      ▼
UPDATE sources SET status='ready', chunk_count=N, indexed_at=now()
      │
      ▼
Trigger: generate_briefing(source_id)   ← asynchronous, next task
      │
      ▼
Frontend poll sees status='ready' → island sidebar refreshes
```

**Total ingest time targets:**
- 10-page text PDF: ≤ 8s
- 30-min YouTube: ≤ 15s (transcript) / ≤ 5min (Whisper)
- 50-page scanned PDF: ≤ 60s (OCR)

---

## 4. Flow 3 — Grounded Q&A

This is the user-facing core. Every word in the answer must be traceable to a source.

### 4.1 Query reception

```
User types question → hits Enter
      │
      ▼
POST /islands/{island_id}/query
body: {
  question: "...",
  conversation_id: "..." (or null for new),
  source_filter: ["source_id_1"] (optional — scope to specific sources)
}
      │
      ▼
Validate: island belongs to user
Load: conversation history (last 5 turns from Postgres)
Augment question: prepend last 2 assistant turns as context
      │
      ▼
SSE stream opened to frontend
(user sees typing indicator immediately)
```

### 4.2 Retrieval

```
Question text
      │
      ▼
Embed query:
      same model as ingest (cloud/local toggle)
      cache: Redis key = sha256(question) → skip if hit < 10min old
      │
      ▼
ChromaDB ANN search:
      collection: island_{island_id}
      query_embedding: [float32 × 1536]
      n_results: 20
      where: {source_id: {$in: source_filter}} if filter set
      metric: cosine
      returns: [{id, document, metadata, distance}, ...]
      │
      ▼
Pre-filter: remove chunks with distance > 0.85 (too dissimilar)
      │
      ▼
Reranker:
      model: bge-reranker-v2-m3 (local cross-encoder)
      input: [(question, chunk_text), ...] × 20 pairs
      output: relevance score per pair
      select: top 5 by reranker score
      │
      ▼
top_5_chunks = [{text, source_id, page, char_offset, section_title}, ...]
```

### 4.3 Context assembly

```
top_5_chunks
      │
      ▼
Context builder:
      Format each chunk as:

      [SOURCE 1: Paper.pdf, page 4]
      "...chunk text here..."

      [SOURCE 2: https://example.com]
      "...chunk text here..."

      Total context budget: 6,000 tokens (leaves room for question + answer)
      If total > 6,000: truncate from lowest-ranked chunk inward
      │
      ▼
System prompt:
      "You are the Ohara Archive. Answer ONLY from the provided sources.
       Every sentence must end with [N] where N is the source number.
       If the answer is not in the sources, respond exactly:
       'The Archive does not contain information on this — [THE VOID]'
       Do not use general knowledge. Do not guess."
      │
      ▼
Messages array:
      [{role: system, content: system_prompt},
       ...conversation_history (last 5 turns),
       {role: user, content: formatted_context + "\n\nQuestion: " + question}]
```

### 4.4 Generation + streaming

```
LLM call:
      model: gpt-4o-mini (cloud) or llama3.1:8b (local)
      stream: true
      max_tokens: 800
      temperature: 0.1 (low — grounded answers need stability)
      │
      ▼
SSE stream tokens → frontend renders progressively
      │
      ▼
Post-process full response:
      1. Parse inline citations: [1], [2], [3]
      2. Resolve each [N] →
            source_chunks lookup by rank → {source_id, page, char_offset}
      3. Build citation objects:
            [{ref: 1, source_name, page, char_offset, text_preview}]
      4. Detect Void: if "[THE VOID]" in response → set void_flag=true
      │
      ▼
Final SSE event: { answer, citations[], void_flag, tokens_used }
      │
      ▼
Postgres INSERT:
      messages(conversation_id, role='assistant', content, citations_json)
```

### 4.5 Poneglyph link resolution

```
User clicks citation chip [Source: Paper.pdf, p.4]
      │
      ▼
GET /sources/{source_id}/passage?page=4&char_offset=1234
      │
      ▼
API reads original file from storage (S3 or local)
      │
      ├── PDF ──► return: {page: 4, highlight_rect: [x, y, w, h]}
      │             frontend: react-pdf renders page, highlights passage
      │
      └── URL ──► return: {url, text_snippet}
                    frontend: opens cached page, Ctrl+F to snippet
```

---

## 5. Flow 4 — Scholar's Briefing

Triggered automatically after every successful source ingest. User never has to ask for it.

```
ingest_source completes → status='ready'
      │
      ▼
Enqueue: generate_briefing(source_id)
      │
      ▼
Retrieve: top 30 chunks from this source (the whole document, sampled)
      │
      ▼
LLM call (gpt-4o-mini):
      prompt: "Summarize this document. Return JSON:
              {
                summary: '3-5 sentence overview',
                key_topics: ['topic1', ...] (5-8),
                suggested_questions: ['Q1', ...] (5),
                source_type: 'paper|article|lecture|report|reference'
              }"
      temperature: 0.2
      max_tokens: 600
      │
      ▼
Parse JSON response (with retry if malformed)
      │
      ▼
Postgres INSERT: source_briefings(source_id, summary, key_topics_json,
                                  questions_json, source_type)
      │
      ▼
WebSocket push (or next poll): briefing_ready event → frontend
      │
      ▼
UI: briefing card appears in source sidebar
    - Collapsible summary
    - Topic pills
    - Suggested question chips (clickable → fires Q&A)
```

---

## 6. Flow 5 — The Scroll (Study Tools)

On-demand — user clicks "Generate Scroll" for an island.

```
User clicks "Generate Scroll"
      │
      ▼
POST /islands/{island_id}/scroll
      │
      ▼
Retrieve: representative chunks across all sources in island
      Strategy: top 3 chunks per source, ordered by chunk_index
      Cap: 60 chunks max (≈30,000 tokens of source material)
      │
      ▼
Four parallel LLM calls (asyncio.gather):

  ┌─── FAQ generator ──────────────────────────────────────────────┐
  │   "Generate 10 Q&A pairs from these sources.                   │
  │    Each answer must cite [source, page].                       │
  │    Return JSON: [{question, answer, citations[]}]"             │
  └────────────────────────────────────────────────────────────────┘

  ┌─── Glossary generator ──────────────────────────────────────────┐
  │   "Extract key terms. Define each using the source's            │
  │    exact language. Return JSON: [{term, definition, source}]"   │
  └─────────────────────────────────────────────────────────────────┘

  ┌─── Timeline extractor ──────────────────────────────────────────┐
  │   "Extract chronological events. Only use what is stated.       │
  │    Return JSON: [{date_or_period, event, source}]"              │
  └─────────────────────────────────────────────────────────────────┘

  ┌─── Key Facts extractor ─────────────────────────────────────────┐
  │   "List the 15 most important claims. Each must be cited.       │
  │    Return JSON: [{fact, source, page}]"                         │
  └─────────────────────────────────────────────────────────────────┘
      │
      ▼ (all 4 complete)
Postgres INSERT: island_scrolls(island_id, faq_json, glossary_json,
                                timeline_json, facts_json, generated_at)
      │
      ▼
Return scroll to frontend
UI: tabbed panel — FAQ | Glossary | Timeline | Key Facts
    Each entry has clickable Poneglyph citation chips
```

---

## 7. Flow 6 — Scholars Debate (Audio Pipeline)

The most complex flow. Generates a full spoken podcast episode from island sources.

### 7.1 Script generation

```
User clicks "Generate Debate"
      Params: { length_min: 5, focus: "methodology" (optional) }
      │
      ▼
POST /islands/{island_id}/debate
Enqueue: generate_debate(island_id, length_min, focus)
      │
      ▼
STEP 1 — Talking points (gpt-4o):
      Retrieve: top 40 chunks from island (diverse, all sources)
      Prompt:
        "Extract 8-12 structured talking points from these sources.
         For each: {point, evidence_quote, source, complexity_level}.
         complexity: simple | intermediate | nuanced.
         Focus on: {focus}. Prioritize surprising or contested claims."
      Output: [{point, evidence, source, complexity}] × 10
      │
      ▼
STEP 2 — Dialogue script (gpt-4o):
      Token budget:
        2 min  → 300 words  → ~15 exchanges
        5 min  → 750 words  → ~35 exchanges
        10 min → 1500 words → ~70 exchanges
      Prompt:
        "Write a natural dialogue between Robin and Clover.
         Robin: calm, analytical, connects ideas to broader context.
         Clover: curious, simplifies, asks Robin to clarify, pushes back.
         Rules:
         - Every factual claim must come from the talking points provided.
         - No invented facts. No general knowledge.
         - Start mid-thought — no 'Welcome to...' intro.
         - Each turn: 1-3 sentences only.
         - Alternate: Robin → Clover → Robin → Clover
         Return JSON: [{speaker: 'robin'|'clover', line: '...'}]"
      │
      ▼
Validate script:
      - Even alternation (robin/clover/robin/clover)
      - Min 10 turns, max 80 turns
      - Each line 10–200 chars
      - If fails → retry once with stricter prompt
```

### 7.2 TTS synthesis

```
Script: [{speaker, line}] × N turns
      │
      ▼
asyncio.gather — all TTS requests in parallel:

      Robin lines ──► OpenAI tts-1
                        voice: "nova"
                        speed: 0.95 (slight slow for authority)
                        format: mp3

      Clover lines ──► OpenAI tts-1
                        voice: "onyx"
                        speed: 1.0
                        format: mp3

      Each: { audio_bytes, duration_ms }
      │
      ▼
Save segments: /audio/debate_{id}/seg_{index}_{speaker}.mp3
```

### 7.3 Stitch + export

```
Audio segments (ordered by index)
      │
      ▼
FFmpeg stitch:
      - 400ms silence between turns
      - 800ms silence at paragraph breaks (every 5 turns)
      - Normalize audio: -16 LUFS (broadcast standard)
      - Encode: mp3, 128kbps, 44.1kHz stereo
      Command:
        ffmpeg -i "concat:{seg files}" -af loudnorm=I=-16 output.mp3
      │
      ▼
VTT transcript file:
      WEBVTT
      00:00:00.000 --> 00:00:03.400
      <v Robin>First line text here.

      00:00:03.800 --> 00:00:07.200
      <v Clover>Response text here.
      ...
      │
      ▼
Upload: S3 (prod) or local /audio/ folder (dev)
      │
      ▼
Postgres INSERT:
      debates(island_id, audio_url, transcript_url,
              duration_s, script_json, length_min, focus)
      │
      ▼
Return: { debate_id, audio_url, transcript_url, duration_s }
      │
      ▼
Frontend: audio player with:
      - Play / pause / seek
      - Speed: 0.75× | 1× | 1.25× | 1.5×
      - Synchronized transcript (VTT WebVTT API)
      - Speaker label highlight (Robin vs Clover color)
      - Download .mp3 button
```

**Grounding verification (async, after delivery):**
```
Script lines
      │
      ▼
NLI check (DeBERTa-v3-small):
      For each factual line:
        premise = relevant source chunks
        hypothesis = line text
        label: entailment / neutral / contradiction
      │
      ▼
grounding_score = entailment_count / total_lines
Postgres UPDATE: debates SET grounding_score=N
(surfaced in UI as "Archive Grounding: 97%")
```

---

## 8. Flow 7 — Knowledge Web

Builds a visual concept graph from all sources in an island.

```
User opens Knowledge Web tab (or POST /islands/{id}/graph)
      │
      ▼
Check cache: graph generated < 24h ago?
      ├── Yes ──► return cached graph JSON
      └── No  ──► generate fresh
                        │
                        ▼
            Retrieve: 60 chunks (diverse, all sources)
                        │
                        ▼
            LLM call (gpt-4o-mini):
              "Extract all key concepts and relationships.
               Return JSON:
               {
                 nodes: [{id, label, source_ids[]}],
                 edges: [{from, to, relation, source_ids[]}]
               }
               Relation types: supports | contradicts | extends |
                               defines | causes | requires | examples"
              max 40 nodes, 60 edges
                        │
                        ▼
            NetworkX graph (in-memory):
              Merge duplicate nodes (fuzzy label match > 85%)
              Compute: degree centrality per node
              Rank: top 20 nodes by degree = "core concepts"
                        │
                        ▼
            Return: {nodes[], edges[], core_concepts[]}
                        │
                        ▼
Frontend (react-flow):
  - Nodes: circles, sized by degree centrality
  - Edges: colored by relation type
  - Core concepts: larger, labeled
  - Click node → highlight which sources reference it
  - Click edge → see source chunk that established the relation
  - Filter sidebar: by source | by relation type
  - Zoom / pan / fit-to-screen
```

---

## 9. Flow 8 — Robin Mode (Autonomous Research)

User provides a topic → Archive researches and ingests web sources autonomously.

```
User: POST /islands/{id}/robin
      body: { topic: "cost-aware test case prioritization" }
      │
      ▼
STEP 1 — Research plan (gpt-4o):
      "Break this topic into 5-8 specific research sub-questions.
       Each should be searchable independently.
       Return JSON: [{sub_question, search_query}]"
      │
      ▼
STEP 2 — Search (parallel, asyncio.gather):
      For each sub_question:
        Tavily API search(query=search_query, max_results=3)
        Returns: [{url, title, snippet}]
      │
      ▼
STEP 3 — Deduplicate:
      Collect all URLs
      Remove: already-ingested URLs for this island
      Remove: duplicates across sub-questions
      Cap: 15 unique URLs max
      │
      ▼
STEP 4 — Ingest (sequential, rate-limited):
      For each URL:
        POST /islands/{id}/sources
        type: "url", url: url, name: title
        (uses standard ingest flow — Trafilatura → chunk → embed → store)
        Wait: 500ms between requests (politeness)
      │
      ▼
STEP 5 — Synthesis briefing (gpt-4o):
      After all sources ingested:
        "Synthesize a research overview from all these sources.
         What do they collectively say about '{topic}'?
         What are the main threads? What is contested?
         Cite every claim. Return markdown."
      │
      ▼
Return: {
  sources_added: 12,
  source_ids: [...],
  synthesis: "markdown report...",
  sub_questions_covered: 7
}
      │
      ▼
UI live feed (SSE during process):
  "Planning research..." → "Searching (5/8)..." →
  "Ingesting arxiv.org/..." → "Ingesting..." → "Synthesizing..." → "Done"
  Sources appear in sidebar as they complete
```

---

## 10. Volume Adaptation Strategy

This is how the system stays performant as document volume grows — from one PDF to a million. No code rewrite required at any tier boundary; each transition is a configuration change.

### 10.1 Volume tiers and behaviour

```
TIER 0: Prototype (1 – 500 chunks per island, < 10 islands)
─────────────────────────────────────────────────────────────
  Vector DB:    ChromaDB (in-process, file-backed)
  Retrieval:    Flat ANN, top-20, full rerank
  Workers:      Synchronous ingest (no Celery needed)
  Embedding:    Sequential, 1 request at a time
  Storage:      Local filesystem
  Cost/query:   ~$0.001
  Latency:      p95 Q&A < 2s
  Deploy:       Single Railway dyno


TIER 1: Personal (500 – 100K chunks per island, < 100 islands)
───────────────────────────────────────────────────────────────
  Vector DB:    ChromaDB (persistent, Docker volume)
  Retrieval:    Flat ANN, top-20, full rerank
                + Redis cache for repeated queries (10min TTL)
  Workers:      Celery (2 workers), Redis queue
  Embedding:    OpenAI batch API (100 chunks/req, parallel reqs)
  Storage:      Local → S3 for audio files
  Cost/query:   ~$0.002
  Latency:      p95 Q&A < 3s
  Deploy:       2 Railway dynos (API + worker)


TIER 2: Small Product (100K – 10M chunks, < 10K islands)
──────────────────────────────────────────────────────────
  Vector DB:    Qdrant Cloud (managed, single collection per island)
                HNSW index: ef_construction=200, m=16
  Retrieval:    Flat ANN still works at this scale (Qdrant fast)
                + Metadata pre-filter before ANN
                  (filter by source_id if user scoped query)
                + Redis query cache (1h TTL, shared across users)
  Workers:      Celery (4-8 workers, auto-scale)
  Embedding:    Parallel OpenAI batch API + embedding cache
                  cache key = sha256(chunk_text)
                  hit rate target: ≥70% (identical chunks reused)
  Storage:      S3 + CloudFront CDN (audio delivery)
  Cost/query:   ~$0.003 (Qdrant overhead + cache savings)
  Latency:      p95 Q&A < 3s
  Deploy:       Railway auto-scale 2-8 API replicas


TIER 3: Serious Product (10M – 1B chunks, any island count)
────────────────────────────────────────────────────────────
  Vector DB:    Qdrant (self-hosted, sharded across 3 nodes)
                Shard strategy: island_id mod N_shards
                Replication factor: 2 (HA)
  Retrieval:    TWO-STAGE (critical change at this tier):
                Stage 1 — Document-level retrieval:
                  Each source has a "document embedding" = mean of chunk embeddings
                  ANN search at document level first → top-10 source_ids
                Stage 2 — Chunk-level retrieval:
                  Filter ANN to only those 10 source_ids
                  → top-20 chunks → rerank → top-5
                Why: avoids scanning all chunks in a giant island
  Workers:      Celery + Ray (distributed task execution)
  Embedding:    OpenAI Batch API (async, 24h SLA, 50% cheaper)
                + Local embedding cluster for hot paths
  LLM:          Ray Serve: batch inference, request coalescing
  Storage:      S3 (multi-region), CloudFront
  Cost/query:   ~$0.004 (two-stage offset by cache + batch)
  Latency:      p95 Q&A < 4s (extra stage adds ~300ms)
  Deploy:       Kubernetes (EKS), Horizontal Pod Autoscaler


TIER 4: Enterprise (1B+ chunks)
────────────────────────────────
  Vector DB:    Qdrant (10+ nodes) + pgvector for structured lookups
  Retrieval:    THREE-STAGE:
                Stage 0 — Topic routing:
                  Island has N topic clusters (k-means on chunk embeddings)
                  Query embedding → nearest cluster(s)
                  Only search chunks in matching cluster(s)
                Stage 1 — Document-level (within cluster)
                Stage 2 — Chunk-level + rerank
  Ingest:       Kafka (event streaming), distributed chunking workers
  Embedding:    Private embedding endpoint (fine-tuned on domain)
  LLM:          Private GPT-4o endpoint or fine-tuned open-source
  Storage:      S3 (multi-region) + CDN (Fastly/Cloudflare)
  Cost/query:   ~$0.001 (private infra amortizes over volume)
  Latency:      p95 Q&A < 3s (topic routing massive speedup)
```

### 10.2 Automatic tier detection

The system detects current load and adjusts routing without restarts:

```python
# packages/core/retrieval_strategy.py

def get_strategy(island_id: str, db: DB) -> RetrievalStrategy:
    stats = db.get_island_stats(island_id)
    total_chunks = stats.chunk_count

    if total_chunks < 50_000:
        return FlatRetrievalStrategy(top_k_ann=20, top_k_rerank=5)

    elif total_chunks < 5_000_000:
        return FilteredFlatStrategy(
            top_k_ann=20, top_k_rerank=5,
            use_source_filter=True,
            use_query_cache=True
        )

    elif total_chunks < 500_000_000:
        return TwoStageStrategy(
            doc_top_k=10, chunk_top_k=20, final_top_k=5
        )

    else:
        return ThreeStageStrategy(
            cluster_top_k=3, doc_top_k=10, chunk_top_k=20, final_top_k=5
        )
```

### 10.3 Embedding cache

Prevents re-embedding identical content across users or repeated uploads:

```
Chunk arrives for embedding
      │
      ▼
Cache key = sha256(chunk_text.strip().lower())
      │
      ├── Redis GET key ──► Hit: return cached vector (saves API cost)
      │
      └── Miss ──► call embedding API
                        │
                        ▼
                   Redis SET key vector (TTL: 7 days)
                        │
                        ▼
                   Return vector

Target: ≥70% hit rate across the platform
(common textbooks, papers, Wikipedia pages reused by many users)
```

### 10.4 Ingest queue pressure handling

```
Normal load (< 10 jobs queued):
      Standard Celery worker, process immediately

Medium load (10-100 jobs):
      Celery auto-spawn extra workers (up to max_workers)
      Priority queue: briefing tasks > debate tasks > ingest tasks

High load (100+ jobs):
      Rate-limit ingest API: 429 with Retry-After header
      Batch embedding: group chunks from multiple jobs per API call
      Progressive UI: "Your source is queued, we'll notify you"

Extreme load (1000+ jobs, enterprise):
      Kafka topic: ohara.ingest
      Consumer group: ingest-workers (auto-scale via KEDA)
      Dead letter queue: failed jobs after 3 retries → alert
```

---

## 11. Error Handling & Fallbacks

```
LAYER          ERROR                     FALLBACK
─────────────────────────────────────────────────────────────
Parse          PDF no text layer         Mistral OCR
Parse          URL blocked/429           Playwright headless
Parse          YT no captions            Whisper (async, slow)
Parse          Corrupt file              Mark source as error, notify user

Embedding      OpenAI API down           Retry 3× with backoff →
                                         switch to local Ollama (if configured)
Embedding      Rate limit                Queue, process in batches with delay

Retrieval      0 results                 Return "The Archive has no sources yet"
Retrieval      All chunks filtered out   Remove filter, search all island chunks

LLM            API timeout               Retry once → truncate context → retry
LLM            Response not JSON         Retry with stricter prompt (1 attempt)
LLM            [THE VOID] returned       Show Void message, suggest adding sources

TTS            API error                 Retry 2× → mark segment as failed
TTS            Stitch fails (FFmpeg)     Return partial audio + text transcript
TTS            > 60s generation          Stream partial audio as it generates

Vector DB      ChromaDB collection miss  Auto-create + mark sources for re-ingest
Vector DB      Qdrant node down          Route to replica node
Vector DB      Index corrupt             Delete + rebuild from source_chunks table

Storage        S3 upload fails           Store locally, background retry
Storage        Audio URL expired         Regenerate signed URL on access
```

---

## 12. Data Flow Summary

One diagram that shows where data lives at each stage:

```
USER INPUT
    │
    │  file / url / text / youtube
    ▼
PARSE (Celery worker)
    │  raw text segments [{text, page, source_id}]
    ▼
CHUNK (Celery worker)
    │  [{text, chunk_id, source_id, page, char_offset, token_count}]
    ▼
EMBED (Celery worker → OpenAI / Ollama)
    │  [{chunk_id, vector: float32[1536]}]
    ▼
STORE
    ├── ChromaDB/Qdrant: {chunk_id, vector, metadata}      ← searchable
    ├── Postgres: source_chunks {id, source_id, page, char_offset, text_preview}
    └── S3/disk: original file                             ← for Poneglyph links

──────────────────────── QUERY PATH ────────────────────────

USER QUESTION
    │
    ▼
EMBED QUERY → Redis cache check → OpenAI / Ollama
    │
    ▼
ANN SEARCH (ChromaDB/Qdrant)
    │  top-20 candidate chunks
    ▼
RERANK (bge-reranker-v2-m3)
    │  top-5 chunks
    ▼
CONTEXT BUILDER → formatted prompt
    │
    ▼
LLM (gpt-4o-mini / llama3.1:8b)
    │  streaming tokens + [citation refs]
    ▼
CITATION RESOLVER → Postgres lookup → {source_name, page, char_offset}
    │
    ▼
SSE STREAM → frontend: answer + citation chips
    │
    ▼
Postgres: messages(conversation_id, content, citations_json)

──────────────────────── AUDIO PATH ─────────────────────────

ISLAND SOURCES
    │
    ▼
CHUNK SAMPLE (top 40, diverse)
    │
    ▼
LLM: talking points (gpt-4o)
    │
    ▼
LLM: dialogue script (gpt-4o)  [{speaker, line}]
    │
    ▼
TTS (OpenAI tts-1, parallel)   [{audio_bytes, duration_ms}]
    │
    ▼
STITCH (FFmpeg)                .mp3 + .vtt transcript
    │
    ▼
STORE: S3 / local              audio_url, transcript_url
    │
    ▼
Postgres: debates(island_id, audio_url, transcript_url, grounding_score)
    │
    ▼
FRONTEND: HTML5 audio player + synchronized VTT transcript
```

---

*End of WORKFLOW.md — updated after each gate is completed.*
