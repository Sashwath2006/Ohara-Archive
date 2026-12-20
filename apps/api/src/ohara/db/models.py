"""SQLAlchemy ORM models for Ohara Archive."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    JSON,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class SourceStatus(StrEnum):
    pending = "pending"
    processing = "processing"
    complete = "complete"
    error = "error"


class SourceType(StrEnum):
    pdf = "pdf"
    url = "url"
    youtube = "youtube"
    paste = "paste"
    docx = "docx"
    pptx = "pptx"


class Island(Base):
    """A named workspace — analogous to a NotebookLM notebook."""

    __tablename__ = "islands"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Clerk user_id of the owner — nullable so pre-auth islands still work
    owner_id: Mapped[str | None] = mapped_column(
        String(255), nullable=True, index=True, default=None
    )

    sources: Mapped[list[Source]] = relationship(
        "Source", back_populates="island", cascade="all, delete-orphan"
    )
    conversations: Mapped[list[Conversation]] = relationship(
        "Conversation", back_populates="island", cascade="all, delete-orphan"
    )


class Source(Base):
    """A document or URL ingested into an island."""

    __tablename__ = "sources"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    island_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("islands.id", ondelete="CASCADE"), nullable=False
    )
    source_type: Mapped[str] = mapped_column(
        Enum(SourceType, name="source_type_enum"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(512), default="Untitled")
    # For PDF/paste: local file path; for URL/YT: the original URL
    location: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(
        Enum(SourceStatus, name="source_status_enum"),
        default=SourceStatus.pending,
        nullable=False,
    )
    error_message: Mapped[str] = mapped_column(Text, default="")
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    # Celery task id for status polling
    task_id: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    island: Mapped[Island] = relationship("Island", back_populates="sources")


class Conversation(Base):
    """A Q&A session within an island."""

    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    island_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("islands.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(512), default="New conversation")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    island: Mapped[Island] = relationship("Island", back_populates="conversations")
    messages: Mapped[list[Message]] = relationship(
        "Message", back_populates="conversation", cascade="all, delete-orphan"
    )


class Message(Base):
    """A single message (user or assistant) in a conversation."""

    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False)  # "user" | "assistant"
    content: Mapped[str] = mapped_column(Text, nullable=False)
    # List of {ref, source_id, page, text_preview}
    citations: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    conversation: Mapped[Conversation] = relationship(
        "Conversation", back_populates="messages"
    )


# ── Gate 3: Scholar's Toolkit ──────────────────────────────────────────────


class ScholarStatus(StrEnum):
    pending = "pending"
    processing = "processing"
    complete = "complete"
    error = "error"


class Briefing(Base):
    """LLM-generated briefing for a single Source (summary + topics + questions)."""

    __tablename__ = "briefings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    island_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("islands.id", ondelete="CASCADE"), nullable=False
    )
    summary: Mapped[str] = mapped_column(Text, default="")
    key_topics: Mapped[list] = mapped_column(JSON, default=list)   # list[str]
    questions: Mapped[list] = mapped_column(JSON, default=list)    # list[str]
    status: Mapped[str] = mapped_column(
        Enum(ScholarStatus, name="scholar_status_enum"),
        default=ScholarStatus.pending,
        nullable=False,
    )
    error_message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Scroll(Base):
    """LLM-generated island-wide study scroll: FAQ / glossary / timeline / key facts."""

    __tablename__ = "scrolls"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    island_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("islands.id", ondelete="CASCADE"), nullable=False
    )
    faqs: Mapped[list] = mapped_column(JSON, default=list)       # list[{question,answer,citation_text}]
    glossary: Mapped[list] = mapped_column(JSON, default=list)   # list[{term,definition,citation_text}]
    timeline: Mapped[list] = mapped_column(JSON, default=list)   # list[{date,event,citation_text}]
    key_facts: Mapped[list] = mapped_column(JSON, default=list)  # list[{fact,citation_text}]
    status: Mapped[str] = mapped_column(
        Enum(ScholarStatus, name="scholar_status_enum", create_constraint=False),
        default=ScholarStatus.pending,
        nullable=False,
    )
    error_message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


# ── Gate 4: Scholar's Debate ────────────────────────────────────────────────


class DebateStatus(StrEnum):
    pending = "pending"
    processing = "processing"
    tts = "tts"
    complete = "complete"
    error = "error"


class Debate(Base):
    """TTS audio debate between Robin and Nami grounded in island sources."""

    __tablename__ = "debates"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    island_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("islands.id", ondelete="CASCADE"), nullable=False
    )
    # list[{"speaker": "robin"|"nami", "text": "..."}]
    script: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(
        Enum(DebateStatus, name="debate_status_enum"),
        default=DebateStatus.pending,
        nullable=False,
    )
    audio_path: Mapped[str] = mapped_column(Text, default="")
    error_message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


# ── Gate 5: Knowledge Web ───────────────────────────────────────────────────


class KnowledgeGraphStatus(StrEnum):
    pending = "pending"
    processing = "processing"
    complete = "complete"
    error = "error"


class KnowledgeGraph(Base):
    """LLM-extracted concept graph for an island (cached, rebuildable)."""

    __tablename__ = "knowledge_graphs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    island_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("islands.id", ondelete="CASCADE"), nullable=False
    )
    # list[{id, label, sources: [source_id]}]
    nodes: Mapped[list] = mapped_column(JSON, default=list)
    # list[{id, source, target, label, color}]
    edges: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(
        Enum(KnowledgeGraphStatus, name="knowledge_graph_status_enum"),
        default=KnowledgeGraphStatus.pending,
        nullable=False,
    )
    error_message: Mapped[str] = mapped_column(Text, default="")
    task_id: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


# ── Gate 5: Robin Mode ──────────────────────────────────────────────────────


class RobinResearchStatus(StrEnum):
    pending = "pending"
    processing = "processing"
    complete = "complete"
    error = "error"


class RobinResearch(Base):
    """A single Robin Mode autonomous research run for an island."""

    __tablename__ = "robin_research"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    island_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("islands.id", ondelete="CASCADE"), nullable=False
    )
    topic: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        Enum(RobinResearchStatus, name="robin_research_status_enum"),
        default=RobinResearchStatus.pending,
        nullable=False,
    )
    # list[{type, message, ...extra}] — live progress log
    events: Mapped[list] = mapped_column(JSON, default=list)
    sources_added: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str] = mapped_column(Text, default="")
    task_id: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


# ── Gate 6: Island Sharing ────────────────────────────────────────────────────


class IslandShare(Base):
    """Read-only share link for a public island view."""

    __tablename__ = "island_shares"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    island_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("islands.id", ondelete="CASCADE"), nullable=False
    )
    # URL-safe random token (32 bytes → 43 chars)
    token: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    created_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
