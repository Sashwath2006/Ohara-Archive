"""Tests for Gate 3: Expedition Report Exporter (Markdown generation)."""

from __future__ import annotations

import uuid

# ── Exporter unit tests ────────────────────────────────────────────────────────


def _make_island(name="Ohara Island", desc="A library of the world."):
    return {"name": name, "description": desc}


def _make_source(title="Poneglyphs Decoded", source_type="pdf", status="complete", chunk_count=42):
    return {
        "id": str(uuid.uuid4()),
        "title": title,
        "source_type": source_type,
        "status": status,
        "chunk_count": chunk_count,
    }


def _make_briefing(source_id: str, status="complete"):
    return {
        "source_id": source_id,
        "status": status,
        "summary": "This source explains how poneglyphs encode history.",
        "key_topics": ["History", "Void Century", "Ancient Kingdom"],
        "questions": ["Q1?", "Q2?", "Q3?", "Q4?", "Q5?"],
    }


def _make_scroll(status="complete"):
    return {
        "status": status,
        "faqs": [{"question": "What is a poneglyph?", "answer": "A stone tablet.", "citation_text": "stone"}],
        "glossary": [{"term": "Poneglyph", "definition": "Ancient stone.", "citation_text": ""}],
        "timeline": [{"date": "800 years ago", "event": "Void Century begins.", "citation_text": ""}],
        "key_facts": [{"fact": "Poneglyphs cannot be destroyed.", "citation_text": "indestructible stone"}],
    }


class TestBuildReport:
    def setup_method(self):
        from ohara.core.exporter import build_report
        self.build = build_report

    def test_report_contains_island_name(self):
        src = _make_source()
        md = self.build(
            island=_make_island(name="Ohara"),
            sources=[src],
            briefings=[_make_briefing(src["id"])],
            scroll=_make_scroll(),
            conversations=[],
        )
        assert "Ohara" in md

    def test_report_contains_source_title(self):
        src = _make_source(title="Deep Sea Archaeology")
        md = self.build(
            island=_make_island(),
            sources=[src],
            briefings=[_make_briefing(src["id"])],
            scroll=_make_scroll(),
            conversations=[],
        )
        assert "Deep Sea Archaeology" in md

    def test_report_contains_summary(self):
        src = _make_source()
        briefing = _make_briefing(src["id"])
        md = self.build(
            island=_make_island(),
            sources=[src],
            briefings=[briefing],
            scroll=None,
            conversations=[],
        )
        assert "poneglyphs encode history" in md

    def test_report_contains_faq(self):
        src = _make_source()
        md = self.build(
            island=_make_island(),
            sources=[src],
            briefings=[],
            scroll=_make_scroll(),
            conversations=[],
        )
        assert "What is a poneglyph?" in md

    def test_report_contains_glossary_term(self):
        src = _make_source()
        md = self.build(
            island=_make_island(),
            sources=[src],
            briefings=[],
            scroll=_make_scroll(),
            conversations=[],
        )
        assert "Poneglyph" in md

    def test_report_contains_timeline(self):
        src = _make_source()
        md = self.build(
            island=_make_island(),
            sources=[src],
            briefings=[],
            scroll=_make_scroll(),
            conversations=[],
        )
        assert "Void Century" in md

    def test_report_contains_key_fact(self):
        src = _make_source()
        md = self.build(
            island=_make_island(),
            sources=[src],
            briefings=[],
            scroll=_make_scroll(),
            conversations=[],
        )
        assert "cannot be destroyed" in md

    def test_report_no_scroll_skips_scroll_section(self):
        md = self.build(
            island=_make_island(),
            sources=[],
            briefings=[],
            scroll=None,
            conversations=[],
        )
        assert "FAQ" not in md

    def test_report_pending_scroll_skips_scroll_section(self):
        scroll = _make_scroll(status="pending")
        md = self.build(
            island=_make_island(),
            sources=[],
            briefings=[],
            scroll=scroll,
            conversations=[],
        )
        assert "FAQ" not in md

    def test_report_pending_briefing_shows_placeholder(self):
        src = _make_source()
        briefing = _make_briefing(src["id"], status="pending")
        md = self.build(
            island=_make_island(),
            sources=[src],
            briefings=[briefing],
            scroll=None,
            conversations=[],
        )
        assert "Not yet generated" in md or "not yet generated" in md

    def test_report_conversation_history_included(self):
        md = self.build(
            island=_make_island(),
            sources=[],
            briefings=[],
            scroll=None,
            conversations=[
                {
                    "title": "My Chat",
                    "messages": [
                        {"role": "user", "content": "Tell me about the void century."},
                        {"role": "assistant", "content": "It was a hidden era."},
                    ],
                }
            ],
        )
        assert "void century" in md
        assert "hidden era" in md

    def test_report_multiple_sources_in_table(self):
        s1 = _make_source(title="Source Alpha")
        s2 = _make_source(title="Source Beta")
        md = self.build(
            island=_make_island(),
            sources=[s1, s2],
            briefings=[],
            scroll=None,
            conversations=[],
        )
        assert "Source Alpha" in md
        assert "Source Beta" in md

    def test_report_ends_with_footer(self):
        md = self.build(
            island=_make_island(),
            sources=[],
            briefings=[],
            scroll=None,
            conversations=[],
        )
        assert "Ohara Archive" in md


# ── render_briefing and render_scroll unit tests ───────────────────────────────


class TestRenderBriefing:
    def test_render_includes_summary(self):
        from ohara.core.exporter import render_briefing

        result = render_briefing(
            {
                "summary": "Important overview.",
                "key_topics": ["A", "B"],
                "questions": ["Q?"],
            }
        )
        assert "Important overview." in result

    def test_render_includes_topics(self):
        from ohara.core.exporter import render_briefing

        result = render_briefing({"summary": "", "key_topics": ["Alpha", "Beta"], "questions": []})
        assert "Alpha" in result
        assert "Beta" in result


class TestRenderScroll:
    def test_render_scroll_includes_faq_header(self):
        from ohara.core.exporter import render_scroll

        result = render_scroll(
            {
                "faqs": [{"question": "Who?", "answer": "Robin.", "citation_text": ""}],
                "glossary": [],
                "timeline": [],
                "key_facts": [],
            }
        )
        assert "FAQ" in result

    def test_render_scroll_includes_citation_text(self):
        from ohara.core.exporter import render_scroll

        result = render_scroll(
            {
                "faqs": [{"question": "Q", "answer": "A", "citation_text": "exact quote here"}],
                "glossary": [],
                "timeline": [],
                "key_facts": [],
            }
        )
        assert "exact quote here" in result
