"""Pydantic schemas for Gate 3: Scholar's Toolkit (briefing, scroll, export)."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel

# ── Briefing ──────────────────────────────────────────────────────────────────


class BriefingTriggerOut(BaseModel):
    briefing_id: uuid.UUID
    task_id: str
    status: str = "pending"


class BriefingOut(BaseModel):
    id: uuid.UUID
    source_id: uuid.UUID
    island_id: uuid.UUID
    summary: str
    key_topics: list[str]
    questions: list[str]
    status: str
    error_message: str
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Scroll items ──────────────────────────────────────────────────────────────


class FAQItem(BaseModel):
    question: str
    answer: str
    citation_text: str = ""


class GlossaryItem(BaseModel):
    term: str
    definition: str
    citation_text: str = ""


class TimelineItem(BaseModel):
    date: str
    event: str
    citation_text: str = ""


class FactItem(BaseModel):
    fact: str
    citation_text: str = ""


# ── Scroll ────────────────────────────────────────────────────────────────────


class ScrollTriggerOut(BaseModel):
    scroll_id: uuid.UUID
    task_id: str
    status: str = "pending"


class ScrollOut(BaseModel):
    id: uuid.UUID
    island_id: uuid.UUID
    faqs: list[FAQItem]
    glossary: list[GlossaryItem]
    timeline: list[TimelineItem]
    key_facts: list[FactItem]
    status: str
    error_message: str
    created_at: datetime

    model_config = {"from_attributes": True}
