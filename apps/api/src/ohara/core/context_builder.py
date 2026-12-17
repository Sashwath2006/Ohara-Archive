"""Context builder — formats reranked chunks for the LLM prompt."""

from __future__ import annotations

from typing import Any

_SYSTEM_PROMPT = """\
You are Robin, the knowledgeable guide of the Ohara Archive.
Answer questions using ONLY the provided context passages.
Cite each fact with its [ref] number, e.g. "According to the documents [1][3]..."
If the context does not contain enough information, say so honestly — do not fabricate.
Respond in clear, concise prose. Use markdown for structure when helpful.
"""


def build_context(hits: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    """
    Turn reranked hits into a formatted context string + citation list.

    Args:
        hits: Reranked hit dicts from reranker.rerank().

    Returns:
        (context_str, citations)
        context_str:  Numbered passages, e.g. "[1] text...\n\n[2] text...\n..."
        citations:    List of {ref, source_id, page, section, text_preview}
    """
    citations: list[dict[str, Any]] = []
    parts: list[str] = []

    for i, hit in enumerate(hits, 1):
        meta = hit.get("metadata", {})
        citations.append(
            {
                "ref": i,
                "source_id": meta.get("source_id", ""),
                "page": meta.get("page", 1),
                "section": meta.get("section", ""),
                "timestamp_s": meta.get("timestamp_s"),
                "url": meta.get("url"),
                "text_preview": hit["text"][:300],
            }
        )
        parts.append(f"[{i}] {hit['text']}")

    context_str = "\n\n".join(parts)
    return context_str, citations


def build_messages(
    question: str,
    context: str,
    history: list[dict[str, str]] | None = None,
) -> list[dict[str, str]]:
    """
    Assemble the message list for the LLM chat completion.

    Args:
        question: The user's current question.
        context:  Numbered context passages from build_context().
        history:  Optional prior messages [{role, content}, ...].

    Returns:
        messages list ready for openai.ChatCompletion.create(messages=...).
    """
    messages: list[dict[str, str]] = [{"role": "system", "content": _SYSTEM_PROMPT}]

    if history:
        messages.extend(history)

    user_content = f"Context passages:\n\n{context}\n\n---\nQuestion: {question}"
    messages.append({"role": "user", "content": user_content})
    return messages
