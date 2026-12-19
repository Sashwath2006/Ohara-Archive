"""Autonomous researcher for Robin Mode.

Given a topic, plans sub-questions via LLM, searches via Tavily,
returns a ranked list of URLs to auto-ingest.
"""

from __future__ import annotations

import json

import structlog

log = structlog.get_logger(__name__)

_PLAN_SYSTEM = """\
You are Robin, Straw Hat archaeologist. A researcher has asked you to study a topic.
Break it down into 5-7 focused research sub-questions that together would give comprehensive coverage.
Each sub-question should be specific enough for a web search to return useful results.

Return ONLY valid JSON:
{"questions": ["...", "...", ...]}
"""

_RANK_SYSTEM = """\
You are Robin. Given a list of search results for a research topic, select the most valuable URLs to ingest.
Prefer: authoritative sources, in-depth articles, research papers, documentation.
Avoid: social media, short news blurbs, login-walled pages.

Return ONLY valid JSON:
{"selected": [{"url": "...", "title": "...", "reason": "..."}, ...]}
Limit to at most 2 URLs per question (best quality only).
"""


def _openai_client():
    from openai import OpenAI

    from ohara.core.config import settings

    return OpenAI(api_key=settings.OPENAI_API_KEY), settings.OPENAI_CHAT_MODEL


def plan_research(topic: str) -> list[str]:
    """Use LLM to generate 5-7 sub-questions from a research topic.

    Args:
        topic: The research topic (from the user).

    Returns:
        list of sub-question strings
    """
    log.info("researcher.plan.start", topic=topic)
    client, model = _openai_client()

    response = client.chat.completions.create(
        model=model,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": _PLAN_SYSTEM},
            {"role": "user", "content": f"Research topic: {topic}"},
        ],
        temperature=0.4,
        max_tokens=512,
    )
    raw = response.choices[0].message.content or "{}"
    result = json.loads(raw)
    questions = [str(q).strip() for q in result.get("questions", []) if str(q).strip()]
    log.info("researcher.plan.done", question_count=len(questions))
    return questions[:7]


def search_question(question: str, topic: str) -> list[dict]:
    """Run a Tavily search for one sub-question.

    Returns:
        list of {url, title, content_snippet}
    """
    from ohara.core.config import settings

    if not settings.TAVILY_API_KEY:
        log.warning("researcher.search.no_key", question=question)
        return []

    try:
        from tavily import TavilyClient  # type: ignore[import-untyped]

        client = TavilyClient(api_key=settings.TAVILY_API_KEY)
        query = f"{topic}: {question}"
        response = client.search(
            query=query,
            search_depth="basic",
            max_results=5,
            include_answer=False,
        )
        results = response.get("results", [])
        return [
            {
                "url": r.get("url", ""),
                "title": r.get("title", "")[:200],
                "content_snippet": r.get("content", "")[:500],
            }
            for r in results
            if r.get("url", "").startswith("http")
        ]
    except Exception as exc:
        log.warning("researcher.search.failed", question=question, error=str(exc))
        return []


def rank_and_select(topic: str, all_results: list[dict]) -> list[dict]:
    """LLM selects the best URLs from all search results.

    Args:
        topic: Original research topic.
        all_results: Combined results from all sub-question searches.

    Returns:
        list of {url, title, reason} — at most 10 URLs
    """
    if not all_results:
        return []

    log.info("researcher.rank.start", result_count=len(all_results))
    client, model = _openai_client()

    # Deduplicate by URL
    seen_urls: set[str] = set()
    deduped = []
    for r in all_results:
        if r["url"] not in seen_urls:
            seen_urls.add(r["url"])
            deduped.append(r)

    # Summarise for LLM
    items_text = "\n\n".join(
        f"URL: {r['url']}\nTitle: {r['title']}\nSnippet: {r['content_snippet']}"
        for r in deduped[:30]
    )
    user_msg = f"Research topic: {topic}\n\nSearch results:\n{items_text}"

    response = client.chat.completions.create(
        model=model,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": _RANK_SYSTEM},
            {"role": "user", "content": user_msg},
        ],
        temperature=0.1,
        max_tokens=1024,
    )
    raw = response.choices[0].message.content or "{}"
    result = json.loads(raw)
    selected = [
        {
            "url": str(s.get("url", "")).strip(),
            "title": str(s.get("title", "")).strip()[:200],
            "reason": str(s.get("reason", "")).strip()[:300],
        }
        for s in result.get("selected", [])
        if str(s.get("url", "")).startswith("http")
    ]
    log.info("researcher.rank.done", selected_count=len(selected))
    return selected[:10]
