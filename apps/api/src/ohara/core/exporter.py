"""Expedition Report exporter — generates a Markdown report from island data.

The report includes:
  - Island metadata
  - All sources (title, type, status, chunk count)
  - Per-source briefings (if available)
  - The island Scroll (FAQ / glossary / timeline / key facts)
  - Conversation & message history
"""

from __future__ import annotations

from datetime import UTC, datetime


def _now_iso() -> str:
    return datetime.now(tz=UTC).strftime("%Y-%m-%d %H:%M UTC")


def render_briefing(briefing: dict) -> str:
    lines: list[str] = []
    lines.append(f"**Summary:** {briefing.get('summary', '_Not available_')}\n")
    topics = briefing.get("key_topics", [])
    if topics:
        lines.append("**Key Topics:** " + " · ".join(f"`{t}`" for t in topics) + "\n")
    questions = briefing.get("questions", [])
    if questions:
        lines.append("**Study Questions:**")
        for i, q in enumerate(questions, 1):
            lines.append(f"{i}. {q}")
        lines.append("")
    return "\n".join(lines)


def render_scroll(scroll: dict) -> str:
    lines: list[str] = []

    faqs = scroll.get("faqs", [])
    if faqs:
        lines.append("## 📖 FAQ\n")
        for item in faqs:
            lines.append(f"**Q: {item.get('question', '')}**")
            lines.append(f"A: {item.get('answer', '')}")
            if item.get("citation_text"):
                lines.append(f"> _{item['citation_text']}_")
            lines.append("")

    glossary = scroll.get("glossary", [])
    if glossary:
        lines.append("## 📚 Glossary\n")
        for item in glossary:
            lines.append(f"**{item.get('term', '')}** — {item.get('definition', '')}")
            if item.get("citation_text"):
                lines.append(f"> _{item['citation_text']}_")
            lines.append("")

    timeline = scroll.get("timeline", [])
    if timeline:
        lines.append("## 🗓 Timeline\n")
        for item in timeline:
            lines.append(f"- **{item.get('date', '?')}** — {item.get('event', '')}")
            if item.get("citation_text"):
                lines.append(f"  > _{item['citation_text']}_")
        lines.append("")

    key_facts = scroll.get("key_facts", [])
    if key_facts:
        lines.append("## 🔍 Key Facts\n")
        for item in key_facts:
            lines.append(f"- {item.get('fact', '')}")
            if item.get("citation_text"):
                lines.append(f"  > _{item['citation_text']}_")
        lines.append("")

    return "\n".join(lines)


def build_report(
    island: dict,
    sources: list[dict],
    briefings: list[dict],
    scroll: dict | None,
    conversations: list[dict],
) -> str:
    """Build the full Markdown expedition report string.

    Args:
        island:        {"name": str, "description": str, "created_at": str}
        sources:       list of source dicts with keys: title, source_type, status, chunk_count
        briefings:     list of briefing dicts mapped by source_id
        scroll:        scroll dict or None
        conversations: list of {"title": str, "messages": [{"role", "content"}, ...]}
    """
    briefing_map: dict[str, dict] = {str(b.get("source_id", "")): b for b in briefings}

    lines: list[str] = []
    lines.append(f"# 🏴‍☠️ Expedition Report — {island.get('name', 'Island')}\n")
    lines.append(f"_Generated: {_now_iso()}_\n")

    desc = island.get("description", "")
    if desc:
        lines.append(f"> {desc}\n")

    # ── Sources ───────────────────────────────────────────────────────────────
    lines.append("---\n")
    lines.append("## 📂 Sources\n")
    if not sources:
        lines.append("_No sources ingested yet._\n")
    else:
        lines.append("| # | Title | Type | Status | Chunks |")
        lines.append("|---|-------|------|--------|--------|")
        for i, src in enumerate(sources, 1):
            lines.append(
                f"| {i} | {src.get('title','Untitled')} "
                f"| {src.get('source_type','?')} "
                f"| {src.get('status','?')} "
                f"| {src.get('chunk_count', 0)} |"
            )
        lines.append("")

    # ── Briefings ─────────────────────────────────────────────────────────────
    lines.append("---\n")
    lines.append("## 🔖 Source Briefings\n")
    for src in sources:
        src_id = str(src.get("id", ""))
        lines.append(f"### {src.get('title', 'Untitled')}\n")
        briefing = briefing_map.get(src_id)
        if briefing and briefing.get("status") == "complete":
            lines.append(render_briefing(briefing))
        else:
            lines.append("_Briefing not yet generated._\n")

    # ── Scroll ────────────────────────────────────────────────────────────────
    if scroll and scroll.get("status") == "complete":
        lines.append("---\n")
        lines.append("## 📜 The Scroll — Island Study Material\n")
        lines.append(render_scroll(scroll))

    # ── Conversation history ───────────────────────────────────────────────────
    if conversations:
        lines.append("---\n")
        lines.append("## 💬 Conversation History\n")
        for convo in conversations:
            lines.append(f"### {convo.get('title', 'Conversation')}\n")
            for msg in convo.get("messages", []):
                role = "🧑 You" if msg.get("role") == "user" else "🤖 Robin"
                lines.append(f"**{role}:** {msg.get('content', '')}\n")

    lines.append("---\n")
    lines.append("_End of Expedition Report — Ohara Archive_\n")
    return "\n".join(lines)
