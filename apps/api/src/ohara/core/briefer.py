"""LLM-based briefing generator for a single source.

Given a list of text chunks from one source, produces:
  - summary      : 3-5 sentence overview
  - key_topics   : 5-7 key concepts / keywords
  - questions    : 5 comprehension questions a student should answer
"""

from __future__ import annotations

import json

import structlog

log = structlog.get_logger(__name__)

_BRIEFING_SYSTEM = """\
You are Robin, the archaeologist of the Straw Hat crew.
Given source text chunks, produce a structured briefing as JSON with these fields:
  "summary"    : a 3-5 sentence overview of the source
  "key_topics" : a list of 5-7 key concepts or topics covered
  "questions"  : a list of exactly 5 comprehension questions a student should be able to answer

Return ONLY valid JSON matching exactly:
{"summary": "...", "key_topics": ["..."], "questions": ["...", "...", "...", "...", "..."]}
"""

_SCROLL_SYSTEM = """\
You are Robin, the archaeologist of the Straw Hat crew.
Given source text chunks from an entire island (knowledge base), produce study material as JSON:
  "faqs"      : list of 10 Q&A pairs, each {"question":"...","answer":"...","citation_text":"..."}
  "glossary"  : list of 8 key terms, each {"term":"...","definition":"...","citation_text":"..."}
  "timeline"  : list of up to 8 chronological events (can be empty if not applicable),
                each {"date":"...","event":"...","citation_text":"..."}
  "key_facts" : list of 10 important facts, each {"fact":"...","citation_text":"..."}

citation_text should be a brief direct quote (≤40 words) from the source that supports the item.
Return ONLY valid JSON with keys: faqs, glossary, timeline, key_facts.
"""


def _openai_client():
    from openai import OpenAI

    from ohara.core.config import settings

    return OpenAI(api_key=settings.OPENAI_API_KEY), settings.OPENAI_CHAT_MODEL


def generate_briefing(title: str, chunks: list[str]) -> dict:
    """Call the LLM to produce a briefing dict for one source.

    Args:
        title:  Human-readable source title.
        chunks: Up to 20 text chunks from the source.

    Returns:
        dict with keys: summary, key_topics, questions
    """
    log.info("briefer.start", title=title, chunks=len(chunks))
    client, model = _openai_client()

    # Hard-cap context at 20 chunks to stay within token budget
    context = "\n\n---\n\n".join(chunks[:20])
    user_msg = f"Source title: {title}\n\nContent:\n{context}"

    response = client.chat.completions.create(
        model=model,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": _BRIEFING_SYSTEM},
            {"role": "user", "content": user_msg},
        ],
        temperature=0.3,
        max_tokens=1024,
    )
    raw = response.choices[0].message.content or "{}"
    result = json.loads(raw)

    # Ensure expected keys exist and are correctly typed
    summary = str(result.get("summary", ""))
    key_topics = [str(t) for t in result.get("key_topics", [])]
    questions = [str(q) for q in result.get("questions", [])]

    log.info("briefer.done", title=title, topics=len(key_topics), questions=len(questions))
    return {"summary": summary, "key_topics": key_topics, "questions": questions}


def generate_scroll(chunks: list[str]) -> dict:
    """Call the LLM to produce the island-wide Scroll from all source chunks.

    Args:
        chunks: Combined chunks from all sources in an island (capped at 60).

    Returns:
        dict with keys: faqs, glossary, timeline, key_facts
    """
    log.info("scroller.start", chunks=len(chunks))
    client, model = _openai_client()

    context = "\n\n---\n\n".join(chunks[:60])
    user_msg = f"Island source content:\n\n{context}"

    response = client.chat.completions.create(
        model=model,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": _SCROLL_SYSTEM},
            {"role": "user", "content": user_msg},
        ],
        temperature=0.3,
        max_tokens=3000,
    )
    raw = response.choices[0].message.content or "{}"
    result = json.loads(raw)

    def _ensure_list(val) -> list:
        return val if isinstance(val, list) else []

    out = {
        "faqs": _ensure_list(result.get("faqs")),
        "glossary": _ensure_list(result.get("glossary")),
        "timeline": _ensure_list(result.get("timeline")),
        "key_facts": _ensure_list(result.get("key_facts")),
    }
    log.info(
        "scroller.done",
        faqs=len(out["faqs"]),
        glossary=len(out["glossary"]),
        timeline=len(out["timeline"]),
        key_facts=len(out["key_facts"]),
    )
    return out
