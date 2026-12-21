"""Core: generate a Scholar's Debate script between Robin and Nami.

Robin is the scholar — precise, well-cited, slightly wry.
Nami is the navigator — sharp, curious, occasionally impatient.

Returns a list of dicts: [{"speaker": "robin"|"nami", "text": "..."}]
"""

from __future__ import annotations

import json

import structlog

from ohara.core.config import settings

log = structlog.get_logger(__name__)

_SYSTEM_PROMPT = """\
You are a scriptwriter for an audio educational podcast set in the world of One Piece.
The two speakers are:

• Robin (Nico Robin) — the scholar, archaeologist, and historian aboard the Straw Hat Pirates.
  She is precise, articulate, and weaves citations and historical context into every answer.
  She speaks in complete, well-constructed sentences. Calm and slightly wry.

• Nami — the navigator and strategist. Curious, direct, occasionally impatient with jargon,
  but sharp enough to ask the right follow-up questions. She represents the learner.

You will produce a JSON array of exactly {turn_count} dialogue turns,
strictly alternating between Nami and Robin, starting with Nami.

Each element: {{"speaker": "nami"|"robin", "text": "..."}}

Rules:
- Nami opens with a question about what this research island contains.
- Robin answers with factual depth drawn from the source material below.
- Keep each turn between 30 and 90 words.
- Stay strictly grounded in the material provided. Never invent facts.
- Do NOT include markdown, code fences, or any prose outside the JSON array.
- Output valid JSON only.
"""

_USER_TEMPLATE = """\
Island name: {island_name}

{sources_block}

{scroll_block}

Write the debate script now.
"""


def _build_sources_block(briefings: list[dict]) -> str:
    if not briefings:
        return "No source briefings available."
    lines = ["Source summaries:"]
    for i, b in enumerate(briefings[:6], 1):
        title = b.get("title", "Untitled")
        summary = b.get("summary", "")
        topics = ", ".join(b.get("key_topics", [])[:5])
        lines.append(f"[{i}] {title}")
        if summary:
            lines.append(f"    Summary: {summary[:300]}")
        if topics:
            lines.append(f"    Topics: {topics}")
    return "\n".join(lines)


def _build_scroll_block(scroll: dict | None) -> str:
    if not scroll:
        return ""
    parts: list[str] = []

    key_facts = scroll.get("key_facts", [])
    if key_facts:
        facts_text = "; ".join(
            item.get("fact", "") for item in key_facts[:5] if item.get("fact")
        )
        if facts_text:
            parts.append(f"Key facts: {facts_text}")

    faqs = scroll.get("faqs", [])
    if faqs:
        qa_lines = []
        for item in faqs[:3]:
            q = item.get("question", "")
            a = item.get("answer", "")
            if q and a:
                qa_lines.append(f"  Q: {q}  A: {a[:150]}")
        if qa_lines:
            parts.append("Key FAQs:\n" + "\n".join(qa_lines))

    return "\n".join(parts) if parts else ""


def generate_debate_script(
    island_name: str,
    briefings: list[dict],
    scroll: dict | None = None,
    turn_count: int = 10,
) -> list[dict]:
    """Call the LLM and return parsed dialogue turns."""
    from openai import OpenAI  # noqa: PLC0415 — intentional lazy import
    client = OpenAI(api_key=settings.OPENAI_API_KEY)

    system = _SYSTEM_PROMPT.format(turn_count=turn_count)
    user = _USER_TEMPLATE.format(
        island_name=island_name,
        sources_block=_build_sources_block(briefings),
        scroll_block=_build_scroll_block(scroll),
    )

    log.info("debater.llm_call", island=island_name, turns=turn_count)
    response = client.chat.completions.create(
        model=settings.OPENAI_CHAT_MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=0.7,
        response_format={"type": "json_object"},
    )

    raw = response.choices[0].message.content or "{}"
    # LLM sometimes wraps in {"script": [...]}
    parsed = json.loads(raw)
    if isinstance(parsed, list):
        script = parsed
    elif isinstance(parsed, dict):
        # unwrap any single-key wrapper
        for v in parsed.values():
            if isinstance(v, list):
                script = v
                break
        else:
            script = []
    else:
        script = []

    # Validate structure — keep only well-formed turns
    cleaned = []
    for turn in script:
        if (
            isinstance(turn, dict)
            and turn.get("speaker") in {"robin", "nami"}
            and isinstance(turn.get("text"), str)
            and turn["text"].strip()
        ):
            cleaned.append({"speaker": turn["speaker"], "text": turn["text"].strip()})

    log.info("debater.script_ready", turns=len(cleaned))
    return cleaned
