# Ohara Archive — KPIs & Target Metrics

> Version 0.1 · Draft · December 2026

---

## 1. North Star Metric

> **Weekly Active Islands** — the number of distinct islands with at least one Q&A session or Scholars Debate generated in the last 7 days.

A live, used island means a user found real value. An uploaded-but-never-queried source is a vanity metric. This measures genuine engagement.

---

## 2. Retrieval Quality Metrics

These are the most critical — a RAG system is only as good as what it retrieves.

| Metric | Description | Target | Measurement |
|---|---|---|---|
| **Retrieval Precision@5** | Fraction of top-5 retrieved chunks that are relevant to the query | ≥ 0.80 | Human eval on 100 test queries |
| **Retrieval Recall@20** | Fraction of relevant passages found in top-20 before reranking | ≥ 0.90 | Human eval on same set |
| **Reranker NDCG@5** | Normalized discounted cumulative gain after reranking | ≥ 0.75 | Automated against labeled set |
| **Citation accuracy** | Fraction of cited passages that actually contain the stated claim | ≥ 0.95 | Human spot-check, 50 answers |
| **Void rate** | Fraction of unanswerable queries correctly identified as "not in archive" | ≥ 0.90 | Adversarial test set (out-of-scope Qs) |
| **Hallucination rate** | Fraction of answer sentences not traceable to retrieved chunks | ≤ 0.02 | Automated NLI verification |

---

## 3. Latency Targets (p95)

Measured from request received to first token / response complete.

| Operation | p50 target | p95 target | Notes |
|---|---|---|---|
| **Q&A (streaming first token)** | ≤ 1.5s | ≤ 3.0s | Includes embed + retrieve + rerank |
| **Q&A (full answer)** | ≤ 5s | ≤ 8s | Typical 200-word answer |
| **Scholar's Briefing** | ≤ 10s | ≤ 20s | Per source, triggered on upload |
| **The Scroll (FAQ + glossary)** | ≤ 15s | ≤ 30s | Full island, 10 sources |
| **Scholars Debate (5 min episode)** | ≤ 45s | ≤ 90s | Script gen + TTS + stitch |
| **Scholars Debate (10 min episode)** | ≤ 90s | ≤ 150s | |
| **Knowledge Web generation** | ≤ 10s | ≤ 20s | Per island, 10 sources |
| **Source ingest (10-page PDF)** | ≤ 8s | ≤ 15s | Async — doesn't block UI |
| **Source ingest (YouTube, 30 min)** | ≤ 12s | ≤ 20s | Transcript fetch + embed |

---

## 4. Audio Quality Metrics (Scholars Debate)

| Metric | Description | Target | Measurement |
|---|---|---|---|
| **Script factual grounding** | Fraction of debate claims traceable to source chunks | ≥ 0.95 | Automated NLI check against sources |
| **Script coherence score** | Does the dialogue flow naturally? | ≥ 4.0 / 5.0 | Human eval, 10-point rubric |
| **TTS naturalness MOS** | Mean Opinion Score for voice quality | ≥ 3.8 / 5.0 | 5-listener panel per voice |
| **Speaker distinctiveness** | Can listeners tell Robin and Clover apart? | ≥ 90% | Binary human eval |
| **Coverage** | Fraction of key source topics mentioned in debate | ≥ 0.80 | Automated topic extraction comparison |
| **Audio file size (5 min)** | MP3 output size | ≤ 8 MB | Automated |
| **Generation cost per episode** | LLM + TTS cost for 5-min debate | ≤ $0.10 | Tracked per run |

---

## 5. Ingest Pipeline Metrics

| Metric | Target | Notes |
|---|---|---|
| **PDF parse success rate** | ≥ 98% | Text-layer PDFs |
| **Scanned PDF OCR success rate** | ≥ 92% | Via Mistral OCR fallback |
| **URL scrape success rate** | ≥ 85% | Some sites block scrapers |
| **YouTube transcript availability** | ≥ 90% | Videos without captions fail gracefully |
| **Chunk quality (non-empty, > 50 tokens)** | ≥ 99% | Filter at ingest |
| **Duplicate chunk rate** | ≤ 1% | Content-hash dedup |
| **Embedding batch throughput** | ≥ 500 chunks/min | OpenAI batch API |

---

## 6. Product / Engagement Metrics

### Acquisition
| Metric | Target (Month 3) | Target (Month 6) |
|---|---|---|
| Registered users | 500 | 2,000 |
| Islands created | 1,000 | 6,000 |
| Total sources ingested | 10,000 | 60,000 |

### Engagement
| Metric | Target | Description |
|---|---|---|
| **D7 retention** | ≥ 40% | Users active 7 days after signup |
| **D30 retention** | ≥ 20% | Users active 30 days after signup |
| **Queries per active user per week** | ≥ 15 | Signals genuine Q&A usage |
| **Scholars Debates generated per week** | ≥ 20% of active islands | Audio feature adoption |
| **Sources per island (avg)** | ≥ 5 | Multi-source reasoning usage |
| **Scroll usage rate** | ≥ 30% of islands | Study tool adoption |

### Satisfaction
| Metric | Target | Method |
|---|---|---|
| **Answer helpfulness rating** | ≥ 4.2 / 5.0 | Thumbs up/down + 5-star on 10% of answers |
| **NPS** | ≥ 40 | Quarterly survey, > 50 responses |
| **Citation trust rate** | ≥ 85% find citations useful | In-app survey |
| **Scholars Debate listen-through rate** | ≥ 60% | Audio player progress tracking |

---

## 7. Cost & Efficiency Targets

| Metric | Target | Notes |
|---|---|---|
| **Cost per Q&A query** | ≤ $0.002 | Embed + retrieve + rerank + LLM |
| **Cost per Scholar's Briefing** | ≤ $0.003 | LLM generation only |
| **Cost per Scholars Debate (5 min)** | ≤ $0.10 | LLM script + TTS |
| **Cost per active user per day** | ≤ $0.10 | At 50 queries/day |
| **Embedding cache hit rate** | ≥ 70% | Identical chunks across users |
| **Break-even subscription price** | ≤ $9/month | At 50 DAU, Phase 2 infra |
| **Gross margin at 1,000 paying users** | ≥ 60% | At $12/month avg plan |

---

## 8. Reliability & Availability

| Metric | Target | Notes |
|---|---|---|
| **API uptime** | ≥ 99.5% | Excluding planned maintenance |
| **Ingest job failure rate** | ≤ 1% | With 2 retries |
| **ChromaDB query error rate** | ≤ 0.1% | Per 10,000 queries |
| **Audio generation failure rate** | ≤ 2% | TTS or stitch failures |
| **Data loss events** | 0 | Source files backed up to S3 |
| **p99 Q&A latency** | ≤ 10s | No completely unresponsive queries |

---

## 9. Local / Offline Mode Parity

For users running fully offline via Ollama, the quality degradation should be acceptable:

| Metric | Cloud target | Local target | Expected gap |
|---|---|---|---|
| Retrieval Precision@5 | ≥ 0.80 | ≥ 0.72 | mxbai vs text-embedding-3-small |
| Answer quality (human eval) | ≥ 4.2/5 | ≥ 3.7/5 | llama3.1:8b vs gpt-4o-mini |
| Q&A p95 latency | ≤ 3.0s | ≤ 8.0s | Local inference slower |
| TTS naturalness MOS | ≥ 3.8/5 | ≥ 3.2/5 | edge-tts vs OpenAI tts-1 |

---

## 10. Evaluation Protocol

### Retrieval Quality (monthly)
1. Maintain a golden test set: 100 (question, source, expected answer chunk) triples
2. Run automated retrieval eval: Precision@5, Recall@20, NDCG@5
3. Manual citation spot-check: 50 randomly sampled answers reviewed by a human

### Audio Quality (per major release)
1. Generate 5 Scholars Debate episodes from diverse source types
2. 3-person listening panel scores: coherence, distinctiveness, coverage, naturalness
3. Automated NLI grounding check against source chunks

### Cost tracking (continuous)
1. Log token counts per request (LLM + embedding)
2. Daily cost dashboard: cost/query, cost/user, cost/debate
3. Alert if cost/query exceeds 2× target

### Latency (continuous)
1. Instrument all API endpoints with p50/p95/p99 tracking
2. Weekly latency regression report
3. Alert if p95 Q&A > 5s for 3 consecutive minutes

---

## 11. Success Criteria by Phase

| Phase | Done when… |
|---|---|
| **Phase 1** | 10 Q&A queries on a real PDF return cited answers with Precision@5 ≥ 0.80 |
| **Phase 2** | Scholar's Briefing + Scroll generated for a 5-source island in < 30s |
| **Phase 3** | A 5-minute Scholars Debate episode generated and played in browser, grounding ≥ 95% |
| **Phase 4** | Knowledge Web renders for a 10-source island; Robin Mode ingests 5 web sources autonomously |
| **Phase 5** | 10 real users each with 2+ active islands, D7 retention ≥ 40%, NPS ≥ 40 |

