"""initial schema

Revision ID: 0001
Revises: 
Create Date: 2026-12-20

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── Enums ──────────────────────────────────────────────────────────────
    source_type_enum = postgresql.ENUM(
        "pdf", "url", "youtube", "paste", "docx", "pptx",
        name="source_type_enum", create_type=False,
    )
    source_status_enum = postgresql.ENUM(
        "pending", "processing", "complete", "error",
        name="source_status_enum", create_type=False,
    )
    scholar_status_enum = postgresql.ENUM(
        "pending", "processing", "complete", "error",
        name="scholar_status_enum", create_type=False,
    )
    debate_status_enum = postgresql.ENUM(
        "pending", "processing", "tts", "complete", "error",
        name="debate_status_enum", create_type=False,
    )
    knowledge_graph_status_enum = postgresql.ENUM(
        "pending", "processing", "complete", "error",
        name="knowledge_graph_status_enum", create_type=False,
    )
    robin_research_status_enum = postgresql.ENUM(
        "pending", "processing", "complete", "error",
        name="robin_research_status_enum", create_type=False,
    )

    # Create enums first (Postgres requires this for non-inline enums)
    source_type_enum.create(op.get_bind(), checkfirst=True)
    source_status_enum.create(op.get_bind(), checkfirst=True)
    scholar_status_enum.create(op.get_bind(), checkfirst=True)
    debate_status_enum.create(op.get_bind(), checkfirst=True)
    knowledge_graph_status_enum.create(op.get_bind(), checkfirst=True)
    robin_research_status_enum.create(op.get_bind(), checkfirst=True)

    # ── islands ────────────────────────────────────────────────────────────
    op.create_table(
        "islands",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text, nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
        ),
        sa.Column("owner_id", sa.String(255), nullable=True),
    )
    op.create_index("ix_islands_owner_id", "islands", ["owner_id"])

    # ── sources ────────────────────────────────────────────────────────────
    op.create_table(
        "sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "island_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("islands.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_type", source_type_enum, nullable=False),
        sa.Column("title", sa.String(512), nullable=False, server_default="Untitled"),
        sa.Column("location", sa.Text, nullable=False, server_default=""),
        sa.Column("status", source_status_enum, nullable=False, server_default="pending"),
        sa.Column("error_message", sa.Text, nullable=False, server_default=""),
        sa.Column("chunk_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("task_id", sa.String(255), nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
        ),
    )

    # ── conversations ──────────────────────────────────────────────────────
    op.create_table(
        "conversations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "island_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("islands.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(512), nullable=False, server_default="New conversation"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
        ),
    )

    # ── messages ───────────────────────────────────────────────────────────
    op.create_table(
        "messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "conversation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("citations", sa.JSON, nullable=False, server_default="[]"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
        ),
    )

    # ── briefings ──────────────────────────────────────────────────────────
    op.create_table(
        "briefings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "source_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("sources.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "island_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("islands.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("summary", sa.Text, nullable=False, server_default=""),
        sa.Column("key_topics", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("questions", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("status", scholar_status_enum, nullable=False, server_default="pending"),
        sa.Column("error_message", sa.Text, nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
        ),
    )

    # ── scrolls ────────────────────────────────────────────────────────────
    op.create_table(
        "scrolls",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "island_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("islands.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("faqs", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("glossary", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("timeline", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("key_facts", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("status", scholar_status_enum, nullable=False, server_default="pending"),
        sa.Column("error_message", sa.Text, nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
        ),
    )

    # ── debates ────────────────────────────────────────────────────────────
    op.create_table(
        "debates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "island_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("islands.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("script", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("status", debate_status_enum, nullable=False, server_default="pending"),
        sa.Column("audio_path", sa.Text, nullable=False, server_default=""),
        sa.Column("error_message", sa.Text, nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
        ),
    )

    # ── knowledge_graphs ───────────────────────────────────────────────────
    op.create_table(
        "knowledge_graphs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "island_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("islands.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("nodes", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("edges", sa.JSON, nullable=False, server_default="[]"),
        sa.Column(
            "status",
            knowledge_graph_status_enum,
            nullable=False,
            server_default="pending",
        ),
        sa.Column("error_message", sa.Text, nullable=False, server_default=""),
        sa.Column("task_id", sa.String(255), nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
        ),
    )

    # ── robin_research ─────────────────────────────────────────────────────
    op.create_table(
        "robin_research",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "island_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("islands.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("topic", sa.Text, nullable=False),
        sa.Column(
            "status",
            robin_research_status_enum,
            nullable=False,
            server_default="pending",
        ),
        sa.Column("events", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("sources_added", sa.Integer, nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text, nullable=False, server_default=""),
        sa.Column("task_id", sa.String(255), nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
        ),
    )

    # ── island_shares ──────────────────────────────────────────────────────
    op.create_table(
        "island_shares",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "island_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("islands.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token", sa.String(64), nullable=False, unique=True),
        sa.Column("created_by", sa.String(255), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked", sa.Boolean, nullable=False, server_default="false"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_island_shares_token", "island_shares", ["token"])


def downgrade() -> None:
    op.drop_table("island_shares")
    op.drop_table("robin_research")
    op.drop_table("knowledge_graphs")
    op.drop_table("debates")
    op.drop_table("scrolls")
    op.drop_table("briefings")
    op.drop_table("messages")
    op.drop_table("conversations")
    op.drop_table("sources")
    op.drop_table("islands")

    op.execute("DROP TYPE IF EXISTS robin_research_status_enum")
    op.execute("DROP TYPE IF EXISTS knowledge_graph_status_enum")
    op.execute("DROP TYPE IF EXISTS debate_status_enum")
    op.execute("DROP TYPE IF EXISTS scholar_status_enum")
    op.execute("DROP TYPE IF EXISTS source_status_enum")
    op.execute("DROP TYPE IF EXISTS source_type_enum")
