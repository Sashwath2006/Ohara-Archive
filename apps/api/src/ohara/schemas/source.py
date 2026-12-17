"""Pydantic schemas for Source (ingest) endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class SourceType(StrEnum):
    pdf = "pdf"
    url = "url"
    youtube = "youtube"
    paste = "paste"


class SourceCreate(BaseModel):
    """Body for POST /islands/{id}/sources when type is url/youtube/paste."""

    source_type: SourceType
    # For url / youtube: the URL string
    url: str | None = None
    # For paste: raw text content
    content: str | None = None
    # Human-readable title (optional — auto-detected if omitted)
    title: str = Field(default="", max_length=512)


class SourceOut(BaseModel):
    id: uuid.UUID
    island_id: uuid.UUID
    source_type: str
    title: str
    location: str
    status: str
    error_message: str
    chunk_count: int
    task_id: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SourceStatusOut(BaseModel):
    id: uuid.UUID
    status: str
    chunk_count: int
    error_message: str
    task_id: str
