"""Pydantic schemas for Query / Q&A endpoints."""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    conversation_id: uuid.UUID | None = None
    # Override top-k at request time (optional)
    top_k: int | None = Field(None, ge=1, le=50)


class CitationOut(BaseModel):
    ref: int
    source_id: str
    page: int | None = None
    section: str = ""
    timestamp_s: float | None = None
    url: str | None = None
    text_preview: str


class QueryResponse(BaseModel):
    """Used for non-streaming response (fallback)."""

    answer: str
    citations: list[CitationOut]
    conversation_id: uuid.UUID


class ConversationOut(BaseModel):
    id: uuid.UUID
    island_id: uuid.UUID
    title: str
    created_at: Any

    model_config = {"from_attributes": True}
