# Ohara Archive — Product Document

> Version 0.1 · Draft · December 2026

---

## 1. Vision

Ohara Archive is a source-grounded document intelligence platform. Its defining constraint — shared with Google NotebookLM — is that it **never answers beyond what it has read**. Every sentence the system produces is traceable to a specific passage in a user-uploaded source. There are no hallucinations, no general-knowledge guesses.

The product is themed around the library of Ohara from One Piece: a destroyed archive of scholars who sought the truth of history at any cost. The Archive rebuilds that library for anyone who uploads to it.

---

## 2. Problem

| Pain | Current workaround | Why it fails |
|---|---|---|
| Reading 10+ docs to find one answer | Ctrl+F across tabs | Slow, misses semantic matches |
| LLMs confidently making things up | Prompt engineering | Unreliable at scale |
| No audio format for dense reading material | Manual podcast / audiobook | Doesn't exist for custom docs |
| Knowledge scattered across PDFs, URLs, videos | Copy-paste into one doc | Loses structure and citations |
| No way to see how ideas connect across sources | Manual mind-mapping | Hours of work |

---

## 3. Target Users

| Persona | Use case |
|---|---|
| **Student / Researcher** | Upload papers, ask questions, generate study guides |
| **Developer** | Ingest docs, RFCs, internal wikis — query like a codebase |
| **Knowledge worker** | Upload reports, meeting notes, Notion exports — daily Q&A |
| **Content creator** | Turn a folder of research into a podcast script |
| **Self-learner** | Drop a YouTube course + textbook → interactive tutor |

---

## 4. Features

### 4.1 Source Ingestion

| Source | Adapter | Status |
|---|---|---|
| PDF (text layer) | PyMuPDF | Phase 1 |
| PDF (scanned) | PyMuPDF → Mistral OCR fallback | Phase 1 |
| URL / website | Trafilatura | Phase 1 |
| YouTube video | `youtube-transcript-api` | Phase 1 |
| Plain text / Markdown | Direct | Phase 1 |
| `.docx` / `.pptx` | python-docx / python-pptx | Phase 1 |
| Google Docs | OAuth import | Phase 5 |
| Notion page | Notion API | Phase 5 |

Each source is chunked into overlapping segments, embedded, and stored in the island's vector collection. Original files are preserved for citation jump-links.

---

### 4.2 Ask the Archive (Grounded Q&A)

The core feature. The user types a question; the system:

1. Embeds the query
2. Retrieves top-20 candidate chunks (vector search)
3. Reranks to top-5 (cross-encoder)
4. Passes chunks + query to LLM with a strict grounding prompt
5. Returns the answer with inline citations `[Source: Paper.pdf, p.4]`
6. Each citation is a clickable Poneglyph link that highlights the passage

**Grounding contract:** if the answer cannot be found in the retrieved chunks, the system returns "The Archive does not contain information on this" rather than generating from general knowledge. This is called **The Void**.

---

### 4.3 Scholar's Briefing (Auto-generated on upload)

Triggered automatically when a source is added to an island. Produces:

- **Summary** — 3–5 sentence overview of the source
- **Key topics** — 5–8 bullet points
- **Suggested questions** — 5 questions the document can answer
- **Source type tag** — paper / article / lecture / report / reference

Displayed as a card in the island sidebar.

---

### 4.4 The Scroll (Study Tools)

On-demand generation across all sources in an island:

| Tool | Output |
|---|---|
| **Study Guide** | Topic-by-topic breakdown with explanations |
| **FAQ** | 10 most likely questions + answers, all cited |
| **Glossary** | Key terms defined using the sources' own language |
| **Timeline** | Chronological events extracted from sources |
| **Key Facts** | Bulleted list of the most important claims |

---

### 4.5 The Scholars Debate (Audio Overview)

The flagship differentiator. A generated podcast episode from the island's sources.

**Format:** Two voices — Robin (calm, analytical, contextualizes) and Clover (curious, simplifies, pushes back) — have a 5–10 minute conversation about the uploaded material.

**Pipeline:**
```
Island sources
    → Structured talking points (LLM: gpt-4o)
    → Dialogue script: Robin ↔ Clover exchange (LLM: gpt-4o)
    → TTS per line: Robin voice + Clover voice (OpenAI tts-1)
    → Audio segments stitched → .mp3
    → In-browser player with transcript sync
```

**Controls:** user can request focus areas ("focus on the methodology section"), adjust length (2 / 5 / 10 minutes), and regenerate.

---

### 4.6 Knowledge Web (Mind Map)

Visual graph of concepts and their relationships across all sources in an island.

- Nodes = key concepts (extracted by LLM)
- Edges = relationships (supports / contradicts / extends / defines)
- Click a node → see which sources mention it
- Filter by source, topic, or relationship type

Built with `react-flow` (interactive) or `vis.js`.

---

### 4.7 Islands (Notebooks)

Each Island is an isolated knowledge base:

| Property | Detail |
|---|---|
| **Isolation** | Separate vector collection per island — no cross-contamination |
| **Sharing** | Generate a read-only share link |
| **Export** | Download as `.zip` (sources + generated content + Q&A history) |
| **Poneglyphs** | Pin sources as "core truth" — always retrieved first |
| **Capacity** | Up to 500 sources per island (soft cap) |

---

### 4.8 Robin Mode (Autonomous Research)

User provides a topic → Robin Mode:
1. Generates a research plan (5–10 sub-questions)
2. Web-searches each sub-question
3. Scrapes + ingests the top results
4. Produces a Scholar's Briefing for the whole session
5. Drops all sources into the island for follow-up Q&A

Powered by: search API (Tavily or Brave) + Trafilatura scraper + standard ingest pipeline.

---

## 5. User Stories

| As a… | I want to… | So that… |
|---|---|---|
| Student | Upload 5 papers and ask "what do they all agree on?" | I save hours of comparative reading |
| Developer | Query my team's internal docs like a search engine | I find answers without reading 20 wikis |
| Researcher | Get a cited answer with a jump-link to the exact passage | I can verify every claim instantly |
| Content creator | Generate a podcast episode from my research folder | I have a shareable audio version of my work |
| Self-learner | Generate a glossary and FAQ from a textbook PDF | I have a custom study guide in seconds |
| Knowledge worker | Ask "what did the Q3 report say about churn?" | I don't have to open and search the report |

---

## 6. Constraints and Non-Goals

**Constraints:**
- The system **must not** answer beyond uploaded sources in Q&A mode
- Citations **must** link to verifiable passages — no approximate references
- Audio must be generated from the actual source content, not general knowledge

**Non-goals (v1):**
- Real-time collaboration (edit same island simultaneously)
- Mobile app (web only for now)
- Fine-tuning any model on user data
- Support for audio/video file upload (YouTube transcript only for now)

---

## 7. Phased Roadmap

| Phase | Features | Milestone |
|---|---|---|
| **1 — Core Archive** | Ingest (PDF/URL/YT/paste), embed, ChromaDB, grounded Q&A, basic Next.js UI | First working Q&A |
| **2 — Scholar's Toolkit** | Briefing, Scroll (FAQ/glossary/timeline), Poneglyph links, Expedition Report export | Full study workflow |
| **3 — Scholars Debate** | Dialogue script gen, TTS pipeline, in-browser audio player with transcript | First audio episode |
| **4 — Knowledge Web** | Concept graph, Robin Mode (autonomous research) | Full research workflow |
| **5 — Multi-user** | Clerk auth, island sharing, S3, Qdrant migration, Supabase | Production-ready |

