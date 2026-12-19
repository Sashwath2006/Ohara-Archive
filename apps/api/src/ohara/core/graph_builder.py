"""Knowledge graph builder: extract concept triples from island chunks → NetworkX → JSON.

LLM extracts (concept, relationship, concept) triples grounded in island text.
Relationships: supports | contradicts | extends | defines | relates_to
Output: {nodes: [{id, label, sources}], edges: [{id, source, target, label}]}
"""

from __future__ import annotations

import hashlib
import json

import structlog

log = structlog.get_logger(__name__)

_GRAPH_SYSTEM = """\
You are Robin, Straw Hat archaeologist and expert in knowledge cartography.
Given source text chunks from an island knowledge base, extract concept triples.

A triple is: (concept_a, relationship, concept_b)
Relationships MUST be one of: supports | contradicts | extends | defines | relates_to

Rules:
- Each concept: 1–5 words, noun phrase, no pronouns
- Each chunk may produce 0–3 triples
- Maximum 60 triples total
- Skip trivial or redundant triples
- Concepts that appear in multiple triples will become connected nodes

Return ONLY valid JSON:
{"triples": [{"a": "...", "rel": "...", "b": "...", "chunk_idx": 0}, ...]}
"""

_REL_COLORS = {
    "supports": "#10b981",      # emerald
    "contradicts": "#ef4444",   # red
    "extends": "#6366f1",       # indigo
    "defines": "#f59e0b",       # amber
    "relates_to": "#64748b",    # slate
}


def _openai_client():
    from openai import OpenAI

    from ohara.core.config import settings

    return OpenAI(api_key=settings.OPENAI_API_KEY), settings.OPENAI_CHAT_MODEL


def _stable_id(label: str) -> str:
    """Short stable node ID from a concept label."""
    return hashlib.sha1(label.strip().lower().encode()).hexdigest()[:10]  # noqa: S324


def extract_triples(chunks: list[str]) -> list[dict]:
    """Call the LLM to extract concept triples from island chunks.

    Args:
        chunks: Text chunks from all island sources (capped at 50).

    Returns:
        list of {a, rel, b, chunk_idx}
    """
    if not chunks:
        return []

    log.info("graph.extract_triples.start", chunk_count=len(chunks))
    client, model = _openai_client()

    # Annotate chunks with their index so LLM can reference them
    annotated = "\n\n".join(f"[chunk {i}]\n{c}" for i, c in enumerate(chunks[:50]))
    user_msg = f"Island source chunks:\n\n{annotated}"

    response = client.chat.completions.create(
        model=model,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": _GRAPH_SYSTEM},
            {"role": "user", "content": user_msg},
        ],
        temperature=0.2,
        max_tokens=2000,
    )
    raw = response.choices[0].message.content or "{}"
    result = json.loads(raw)
    triples = result.get("triples", [])

    # Validate / clean
    valid: list[dict] = []
    valid_rels = {"supports", "contradicts", "extends", "defines", "relates_to"}
    seen: set[tuple] = set()

    for t in triples:
        a = str(t.get("a", "")).strip()
        b = str(t.get("b", "")).strip()
        rel = str(t.get("rel", "")).strip().lower()
        if not a or not b or rel not in valid_rels:
            continue
        key = (a.lower(), rel, b.lower())
        if key in seen:
            continue
        seen.add(key)
        valid.append({"a": a, "rel": rel, "b": b, "chunk_idx": int(t.get("chunk_idx", 0))})

    log.info("graph.extract_triples.done", triple_count=len(valid))
    return valid


def build_graph(triples: list[dict], chunk_to_source: dict[int, str] | None = None) -> dict:
    """Build a serialisable graph from concept triples.

    Args:
        triples: Output of extract_triples().
        chunk_to_source: Optional mapping {chunk_idx: source_id} for node provenance.

    Returns:
        {nodes: [{id, label, sources: [source_id]}],
         edges: [{id, source, target, label, color}]}
    """
    # Accumulate node labels + their source provenance
    node_sources: dict[str, set[str]] = {}

    for t in triples:
        for concept in (t["a"], t["b"]):
            nid = _stable_id(concept)
            node_sources.setdefault(nid, set())
            node_sources[nid]  # ensure key exists

        # Attach source provenance if mapping available
        chunk_idx = t.get("chunk_idx", -1)
        if chunk_to_source and chunk_idx in chunk_to_source:
            src = chunk_to_source[chunk_idx]
            for concept in (t["a"], t["b"]):
                nid = _stable_id(concept)
                node_sources[nid].add(src)

    # Build label lookup
    id_to_label: dict[str, str] = {}
    for t in triples:
        for concept in (t["a"], t["b"]):
            nid = _stable_id(concept)
            id_to_label.setdefault(nid, concept)

    nodes = [
        {"id": nid, "label": id_to_label[nid], "sources": list(srcs)}
        for nid, srcs in node_sources.items()
    ]

    edges = []
    edge_seen: set[str] = set()
    for t in triples:
        aid = _stable_id(t["a"])
        bid = _stable_id(t["b"])
        edge_id = f"{aid}__{t['rel']}__{bid}"
        if edge_id in edge_seen:
            continue
        edge_seen.add(edge_id)
        edges.append({
            "id": edge_id,
            "source": aid,
            "target": bid,
            "label": t["rel"],
            "color": _REL_COLORS.get(t["rel"], "#94a3b8"),
        })

    log.info("graph.build.done", nodes=len(nodes), edges=len(edges))
    return {"nodes": nodes, "edges": edges}
